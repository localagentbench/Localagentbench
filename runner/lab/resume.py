"""Crash-safe, resumable run log for the LAB runner (added 2026-12-08).

Problem it fixes: the runner used to open `<run_id>.log.jsonl` with "w" and buffer writes, so a container restart
mid-run lost the buffered tail (a 0-byte log on 2026-12-07) and a re-launch repeated all 300 task-trials.

Contract
- Every finished (trial, task) is one JSON line, written with flush + os.fsync (see `append_record`).
- `scan_log` reads an existing log and keeps only complete, valid lines. A truncated or corrupt LAST line is
  dropped (and saved next to the log); a corrupt line in the middle, or a duplicate (trial, task), is a hard error
  because the scores would silently differ from an uninterrupted run.
- A small sidecar `<run_id>.runstate` (JSON, NOT *.json so result globbing never picks it up) stores the run
  configuration fingerprint and the list of segments (one per start/resume). A resumed run only continues if the
  strict fields match; the result .json then carries `x_resume` for transparency.
"""
import datetime, glob, hashlib, json, os, time

STRICT = ("model", "temp", "seed", "ctx", "trials", "harness", "tasks_sha256", "suite_version", "quant", "gguf_sha256")
SOFT = ("engine", "engine_version", "agent", "agent_version", "tier_gb")
LOG_EXT = ".log.jsonl"


class ResumeError(Exception):
    pass


def now_iso():
    return datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds")


def run_id_from_log(path):
    b = os.path.basename(path)
    if not b.endswith(LOG_EXT):
        raise ResumeError(f"not a {LOG_EXT} file: {path}")
    return b[:-len(LOG_EXT)]


def state_path(log_path):
    return log_path[:-len(LOG_EXT)] + ".runstate"


def result_path(log_path):
    return log_path[:-len(LOG_EXT)] + ".json"


def tasks_sha(tasks):
    return hashlib.sha256("\n".join(t["id"] for t in tasks).encode()).hexdigest()


def fingerprint(a, tasks, harness, agent, agent_version, suite_version):
    return {"model": a.model, "temp": a.temp, "seed": a.seed, "ctx": a.ctx, "trials": a.trials, "harness": harness,
            "tasks_sha256": tasks_sha(tasks), "n_tasks": len(tasks), "suite_version": suite_version, "quant": a.quant,
            "gguf_sha256": a.gguf_sha256, "engine": a.engine, "engine_version": a.engine_version, "agent": agent,
            "agent_version": agent_version, "tier_gb": a.tier_gb}


def _valid(rec):
    return (isinstance(rec, dict) and isinstance(rec.get("trial"), int) and not isinstance(rec.get("trial"), bool)
            and isinstance(rec.get("task"), str) and isinstance(rec.get("result"), dict)
            and isinstance(rec.get("sec"), (int, float)))


def scan_log(path, keep_dropped=True):
    """Return dict(records, good_bytes, dropped_bytes, dropped_to). Truncates the file to the last good byte.
    Raises ResumeError on mid-file corruption or duplicate (trial, task)."""
    if not os.path.exists(path):
        raise ResumeError(f"log not found: {path}")
    with open(path, "rb") as _f: raw = _f.read()
    records, seen, good, pos = [], set(), 0, 0
    lines = raw.split(b"\n")
    # a final element without trailing newline is an incomplete line (b"" when the file ends with "\n")
    complete, tail = lines[:-1], lines[-1]
    bad_at = None
    for i, ln in enumerate(complete):
        end = pos + len(ln) + 1
        if not ln.strip():
            if bad_at is None: good = end
            pos = end; continue
        try:
            rec = json.loads(ln.decode("utf-8"))
            ok = _valid(rec)
        except Exception:
            ok = False
        if not ok:
            if bad_at is None: bad_at = (i + 1, pos)
        elif bad_at is not None:
            raise ResumeError(f"corrupt line {bad_at[0]} in the middle of {path}; refusing to resume (inspect/repair by hand)")
        else:
            k = (rec["trial"], rec["task"])
            if k in seen:
                raise ResumeError(f"duplicate record (trial={k[0]}, task={k[1]}) at line {i + 1} of {path}")
            seen.add(k); records.append(rec); good = end
        pos = end
    dropped = len(raw) - good
    dropped_to = None
    if dropped:
        if keep_dropped:
            dropped_to = f"{path}.dropped-{time.strftime('%Y%m%d-%H%M%S')}"
            with open(dropped_to, "wb") as f: f.write(raw[good:]); f.flush(); os.fsync(f.fileno())
        with open(path, "r+b") as f:
            f.truncate(good); f.flush(); os.fsync(f.fileno())
    return {"records": records, "good_bytes": good, "dropped_bytes": dropped, "dropped_to": dropped_to}


def check_records_against_tasks(records, tasks, trials):
    ids = {t["id"] for t in tasks}
    bad = sorted({(r["trial"], r["task"]) for r in records if r["task"] not in ids or not (0 <= r["trial"] < trials)})
    if bad:
        raise ResumeError(f"log has records outside the current task set / trials: {bad[:5]}")


def append_record(f, rec):
    """Write one JSON line and force it to disk before the next task starts."""
    f.write(json.dumps(rec, default=str) + "\n"); f.flush(); os.fsync(f.fileno())


def write_state(log_path, state):
    p = state_path(log_path); tmp = p + ".tmp"
    with open(tmp, "w") as f:
        json.dump(state, f, indent=1); f.flush(); os.fsync(f.fileno())
    os.replace(tmp, p)


def read_state(log_path):
    p = state_path(log_path)
    if not os.path.exists(p): return None
    try: return json.load(open(p))
    except Exception: return None


def strict_diff(saved, current):
    return {k: (saved.get(k), current.get(k)) for k in STRICT if saved.get(k) != current.get(k)}


def find_auto(out_dir, model_slug, fp):
    """Newest unfinished log in out_dir for this model whose sidecar strict-matches fp, else None."""
    cands = sorted(glob.glob(os.path.join(out_dir, f"*-{model_slug}-*{LOG_EXT}")), key=os.path.getmtime, reverse=True)
    for c in cands:
        if os.path.exists(result_path(c)): continue
        st = read_state(c)
        if st and not st.get("completed") and not strict_diff(st.get("fingerprint") or {}, fp):
            return c
    return None


def begin_segment(log_path, fp, hardware, scan, resumed):
    """Create or update the sidecar for a (re)start and return the state dict."""
    st = read_state(log_path) if resumed else None
    seg = {"started_at": now_iso(), "records_before": len(scan["records"]) if scan else 0, "dropped_bytes": scan["dropped_bytes"] if scan else 0,
           "hardware": hardware, "engine_version": fp.get("engine_version"), "pid": os.getpid()}
    if scan and scan.get("dropped_to"): seg["dropped_to"] = os.path.basename(scan["dropped_to"])
    if st is None:
        st = {"run_id": run_id_from_log(log_path), "fingerprint": fp, "first_started_at": seg["started_at"], "segments": [],
              "config_verified": not resumed}
    st["segments"].append(seg); st["completed"] = False
    write_state(log_path, st)
    return st


def resume_summary(st):
    segs = st["segments"]
    return {"resumed": len(segs) > 1, "resume_count": len(segs) - 1, "first_started_at": st.get("first_started_at"),
            "config_verified": st.get("config_verified", True), "segments": segs,
            "note": "Merged from several process segments; per-task seconds come from the log, tokens_per_sec covers only the final segment."}
