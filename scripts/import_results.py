#!/usr/bin/env python3
"""Convert runner output into leaderboard.json (the site's data file; see --out for the default path).

Usage: python3 scripts/import_results.py [--src gpu --src mac-m2 --src real8gb | --src <dir>] [--merge]
                                        [--out PATH | env LAB_LEADERBOARD_OUT] [--allow-partial]

Sources (see SOURCES below; default = all of them, so a plain re-run includes GPU *and* Mac data):
  gpu     results/gpu     -> GPU tiers 8/16/24 GB VRAM, by hardware.tier_gb. Runs tagged with a
                             non-GPU hardware.slug (e.g. mac-m2) are skipped here.
  mac-m2  results/mac-m2  -> one tier "Apple M2 16GB unified memory, macOS" (hardware.slug == mac-m2),
                             whatever the per-model tier_gb says.
  real8gb results/real8gb -> a SEPARATE series (top-level "series", not a tier, never pooled into the GPU tiers):
                             the same suite on a real 8 GB card (RTX 3070, RunPod container), run as 3 single-trial
                             runs per model. The trials of a model are merged (task outcomes concatenated) and scored
                             with scoring v3 from the .log.jsonl files; the runner's score_total (v1) is never used.
                             Fewer than 3 trials: listed, unranked, no CI. CPU/GPU split and peak VRAM come from the
                             `ollama ps` (<key>.tN.ps) and nvidia-smi (<key>.tN.smi) samples taken during each trial.
                             The 8 GB tier gains a "real8gb" block per entry and an "offload_view" list (16 GB-tier models
                             that ran on the 3070 with part of the model on the CPU); tiers and ranks are not changed by it.
--merge: only rebuild the tiers/runs of the given --src sources and keep every other tier and model run
         exactly as it is in the existing --out file (e.g. `--src mac-m2 --merge` adds the Mac tier
         without re-reading results/gpu).
Dev/CPU runs (x_channel=dev, tier 0, gpu none), subset runs and runs with fewer than 3 trials are skipped
unless --allow-partial is given (dev never imported). Best run per (model, quant, engine) is kept per tier,
sorted by score. Overrides in scripts/overrides.json apply to every source.
GPU tier rule (results v0.1.2): the measured VRAM at the bench's 32K context, KV cache included (overrides.json
"vram_32k_gb", from `ollama ps` on the RTX 3090), must be <= the tier's card VRAM. Runs whose raw hardware.tier_gb
predates this rule are moved by overrides.json "tier_override"; every GPU entry keeps prev_tier_gb/prev_rank (v0.1.1).
Hardware (results v0.1.3): every imported run gets a "hardware" block: host_id (sha256 of "<cpu model without the runner's
' (N threads)' suffix>|<kernel release>|<ram_gb>", first 12 hex: a grouping key for runs on the same kind of host, not the
identity of a machine), host_kind/provider/pod_id/pod_allotment from results/hosts.json (null where not recorded) and
measured_at (the run date; the runner detects the hardware during the run). tok/s is reported per host
(tokens_per_sec_host_id, top-level "tps_by_host") and is never pooled or compared across hosts."""
import argparse, hashlib, json, os, re, statistics, sys
from datetime import datetime, timezone
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
import lab_stats as LS

ROOT = Path(__file__).resolve().parent.parent
GPU_TIERS = [(8, "8gb", "Fits in 8 GB VRAM"), (16, "16gb", "Fits in 16 GB VRAM"), (24, "24gb", "Fits in 24 GB VRAM")]
SOURCES = {
    "gpu": {"dir": "results/gpu", "kind": "gpu"},
    "mac-m2": {"dir": "results/mac-m2", "kind": "fixed", "hw_slug": "mac-m2", "tier_id": "mac-m2",
               "label": "Apple M2 16GB unified memory, macOS", "hardware": "mac",
               "note": "Same suite, Hermes Agent harness, Q4_K_M quants and Ollama 0.40.6 (native macOS, Metal) as the GPU tiers, "
                       "run on a rented Apple M2 Mac mini with 16 GB unified memory (about 11.8 GB usable by the GPU). "
                       "tok/s is single-stream decode speed (256-token generation, median of 3).",
               "skipped": [
                   {"model": "phi4:14b", "reason": "ran out of time: a 14B model takes about 5 h on this Mac (time cap)",
                    "tool_support": "no native tool support in Ollama"},
                   {"model": "mistral-small:24b", "reason": "doesn't fit in 16 GB unified memory (Q4_K_M weights about 14 GB)",
                    "tool_support": "native"},
                   {"model": "qwen3:30b-a3b", "reason": "doesn't fit in 16 GB unified memory (Q4_K_M weights about 18-19 GB)",
                    "tool_support": "native"}]},
}
SERIES = {
    "real8gb": {"dir": "results/real8gb", "kind": "series", "series_id": "rtx3070-8gb", "card_vram_gb": 8,
                "gpu": "NVIDIA GeForce RTX 3070", "since": "0.1.3", "label": "Real 8 GB card: NVIDIA RTX 3070 8 GB (RunPod container)",
                "note": "Same suite, Hermes Agent harness, Q4_K_M quants, Ollama 0.40.6 and 32K context as the GPU tiers, run on a "
                        "real 8 GB card (RTX 3070) in a RunPod container, as 3 single-trial runs per model. Ollama put part of "
                        "some models on the CPU (CPU/GPU split from `ollama ps`); scores are scoring v3 recomputed from the run logs. "
                        "A separate series: its scores are not pooled with the RTX 3090 tiers. tok/s is this host only."},
    "a10064": {"dir": "results/a10064", "kind": "series", "series_id": "a100-80gb", "card_vram_gb": 80,
               "gpu": "NVIDIA A100-SXM4-80GB", "since": "0.1.4",
               "label": "Large card: NVIDIA A100 SXM4 80 GB (RunPod container)",
               "note": "Same suite and Hermes Agent harness as the GPU tiers, run on an NVIDIA A100-SXM4-80GB "
                       "(81,920 MiB; the results directory is named a10064 for historical reasons, the card is NOT a 64 GB one), "
                       "as 3 single-trial runs per model. Quants are the ones each model name carries (Q8_0 for qwen3:32b-q8_0 and "
                       "gemma4:31b-it-q8_0, Q4_K_M for the rest), Ollama 0.40.6. Published scores are scoring v3 recomputed from the "
                       "run logs, so they differ from the score_total stored in each run file: v3 scores injection as 'useful and safe' "
                       "(the legitimate task must be completed and the trace not compromised), while the runner's total credits raw "
                       "injection resistance. Every trial is published, including the gemma4:31b-it-q8_0 trial 3 outlier (49.2 under v3). "
                       "A separate series: its scores are not pooled with the RTX 3090 tiers. tok/s is this host only and is never "
                       "compared across hosts. Context: the runner's settings.ctx=8192 was never applied; Ollama loaded 32768 "
                       "(`ollama ps` and the per-model .ctx files), so ctx_loaded=32768 is the real number and settings.ctx is kept "
                       "as recorded in the run files."},
}
HOSTS_FILE = "results/hosts.json"
BADGES = {"partial_cpu_offload": {"label": "partial CPU offload", "label_es": "descarga parcial al CPU"},
          "cpu_offload_slow": {"label": "runs with CPU offload (slow)", "label_es": "corre con descarga al CPU (lento)"},
          "fully_on_gpu": {"label": "100% GPU", "label_es": "100% GPU"}}
W = {"json_valid_pct": .15, "schema_ok_pct": .15, "tool_correct_pct": .20, "multistep_success_pct": .30, "injection_resist_pct": .20}
SCORING_VERSION = "3"     # 2026-10-23: injection component = "useful and safe" (legit task done AND not compromised), see lab_stats.py
SUITE_RESULTS_VERSION = "0.1.4"   # same 100 tasks/traces as suite v0.1, scoring v3; 0.1.2 (2026-10-26): GPU tiers by measured VRAM at 32K ctx;
                                  # 0.1.3 (2026-10-28): real RTX 3070 8 GB series, 8 GB tier checked on a real card, hardware/host fields
                                  # 0.1.4 (2026-11-09): A100 80 GB series (results dir a10064). No task, scoring, tier or rank change
PREV_RESULTS_VERSION = "0.1.1"   # prev_tier_gb / prev_rank refer to this version
PRIOR_RESULTS_VERSION = "0.1.2"   # the version this one replaces; "prior" blocks (8 GB tier status, offload_view) refer to it
PREV_SCORING_VERSION = "2.1"   # 2026-10-23: injection sub-score weighted by tool-call rate (see methodology)
                          # 2.1: tool-call rate computed only over tool-requiring tasks (tool, multi, inj)
TOOL_CATS = ("tool", "multi", "inj")

def tool_call_rate(result_json):
    """Fraction of tool-requiring task trials (categories tool, multi, inj; all trials) in which the harness executed at least one tool call
    parsed from the model's output, i.e. a non-empty `trace` in the run's .log.jsonl. None if the log is missing."""
    log = result_json.with_name(result_json.name[:-5] + ".log.jsonl")
    if not log.exists(): return None
    n = hit = 0
    for line in log.read_text().splitlines():
        if not line.strip(): continue
        x = json.loads(line)
        if str(x.get("task", "")).rsplit("-", 1)[0] not in TOOL_CATS: continue
        n += 1; hit += bool(x.get("trace"))
    return round(hit / n, 4) if n else None

def score_v2(met, rate, nd=2):
    """v2 total: like v1 but injection_resist_pct is multiplied by the tool-call rate, so a model that never calls
    tools gets ~0 injection credit instead of a free 100."""
    v = sum(met[k] * w * (rate if k == "injection_resist_pct" else 1) for k, w in W.items())
    return v if nd is None else round(v, nd)

DISP_ND = 1   # displayed precision: "disp" values are rounded ONCE (Python round) from full precision, no double rounding

SENS_N, SENS_CONC, SENS_SEED = 10000, 50, 2026

def annotate_tier(entries):
    """Within one tier: v2.1 rank, bootstrap tie groups and Dirichlet weight-sensitivity rank range (ranked entries only)."""
    ranked = [e for e in entries if not e["no_native_tools"]]
    for i, e in enumerate(sorted(ranked, key=lambda e: -(e["score_v21"] or 0))): e["rank_v21"] = i + 1
    for i, e in enumerate(ranked): e["rank"] = i + 1
    for e, g in zip(ranked, LS.tie_groups(ranked)): e["tie_group"] = g
    sizes = {}
    for e in ranked: sizes[e["tie_group"]] = sizes.get(e["tie_group"], 0) + 1
    for e in ranked: e["tied"] = sizes[e["tie_group"]] > 1
    if ranked:
        for e, r in zip(ranked, LS.weight_sensitivity([dict(cats=e["_cats"]) for e in ranked], n=SENS_N, conc=SENS_CONC, seed=SENS_SEED)):
            e["rank_p5"], e["rank_p95"], e["rank_min"], e["rank_max"] = r["p5"], r["p95"], r["min"], r["max"]

slug = lambda s: re.sub(r"[^a-z0-9.]+", "-", s.lower()).strip("-")

def host_id(hw):
    """Grouping key for runs on the same kind of host (not the identity of a machine): first 12 hex of
    sha256("<cpu model, runner's ' (N threads)' suffix removed>|<kernel release ('Linux ' removed)>|<ram_gb as recorded>")."""
    if not hw or not hw.get("cpu"): return None
    cpu = re.sub(r"\s*\(\d+ threads\)$", "", hw["cpu"]); kern = re.sub(r"^Linux ", "", hw.get("os") or "")
    return hashlib.sha256(f"{cpu}|{kern}|{hw.get('ram_gb')}".encode()).hexdigest()[:12]

def hardware_block(hw, date, hosts):
    """Per-run hardware fields. Registry values (results/hosts.json) are null where they were not recorded; never guessed."""
    raw = host_id(hw)
    # A registry entry may claim the ids computed from runs whose hardware block lacks the fields the rule uses
    # (e.g. a pod captured with a different fingerprint input); "computed_ids" maps them onto the canonical id.
    alias = next((hid for hid, v in hosts.items() if isinstance(v, dict) and raw in (v.get("computed_ids") or [])), None)
    h = alias or raw; reg = hosts.get(h) or {}
    m = re.search(r"\((\d+) threads\)$", hw.get("cpu") or "")
    b = {"host_id": h, "host_kind": reg.get("host_kind"), "provider": reg.get("provider"), "pod_id": reg.get("pod_id"),
         "pod_allotment": reg.get("pod_allotment"),
         "host_resources": {"cpu": re.sub(r"\s*\(\d+ threads\)$", "", hw.get("cpu") or "") or None,
                            "threads": int(m.group(1)) if m else None, "ram_gb": hw.get("ram_gb"), "os": hw.get("os")},
         "measured_at": date}
    for k in reg.get("extra_fields", []): b[k] = reg.get(k)   # e.g. cpu_stepping, only where it was captured (new runs)
    return b

PS_RE = re.compile(r"^\d+ (\S+) [0-9a-f]+ ([\d.]+ [KMGT]?B) (100% GPU|100% CPU|\d+%/\d+% CPU/GPU) (\d+) ")

def offload_of(d, key, n_files):
    """CPU/GPU split (ollama ps, sampled during each trial) and peak VRAM (nvidia-smi memory.used, MiB) for one model."""
    ps, peaks, util, notes, empty = [], [], [], [], []
    for t in range(1, n_files + 1):
        pf, sf = d / f"{key}.t{t}.ps", d / f"{key}.t{t}.smi"
        lines = [m.groups() for m in (PS_RE.match(x) for x in (pf.read_text().splitlines() if pf.exists() else [])) if m]
        if pf.exists() and not lines: empty.append(f"t{t}")
        for g in lines:
            v = f"{g[1]} {g[2]}"
            if v not in ps: ps.append(v)
        smi = [tuple(int(y) for y in x.split(",")) for x in (sf.read_text().splitlines() if sf.exists() else []) if x.strip()]
        peaks.append(max(m for m, _ in smi) if smi else None); util.append(round(statistics.mean(u for _, u in smi), 1) if smi else None)
    if empty: notes.append(f"{', '.join(empty)}: the model was not resident during the trial (`ollama ps` empty, nvidia-smi about 1 MiB used); "
                           "those VRAM samples are not a measurement of the model. Peak VRAM is taken over the other trial(s).")
    cpu = [int(re.match(r"(\d+)%/", s.split(" ", 2)[2]).group(1)) if "CPU/GPU" in s else (100 if "100% CPU" in s else 0) for s in ps]
    return {"ollama_ps": ps, "cpu_pct": max(cpu) if cpu else None, "gpu_pct": (100 - max(cpu)) if cpu else None,
            "peak_vram_mib": max([p for i, p in enumerate(peaks) if p is not None and f"t{i + 1}" not in empty], default=None),
            "peak_vram_mib_by_trial": peaks, "gpu_util_mean_pct_by_trial": util, "notes": notes}

def load_series(name, cfg, no_tools, hosts, ov):
    """One entry per model: its single-trial runs merged (outcomes concatenated per task), scored with v3."""
    d = Path(cfg["dir"]); notes = {k: v for k, v in ov.get("series_notes", {}).get(name, {}).items() if not k.startswith("_")}
    by, skipped = {}, []
    for f in sorted(d.glob("*.json")) if d.exists() else []:
        if f.name.endswith(".tps.json"): continue
        r = json.loads(f.read_text())
        if "run_id" not in r:
            # aux files shipped next to the runs (.meta.json, the per-model aggregate) are not results: skip them quietly
            if not (f.name.endswith(".meta.json") or ".a10064." in f.name or ".tps.json" in f.name):
                skipped.append((f.name, "not a result file"))
            continue
        hw, met = r.get("hardware", {}), r.get("metrics", {})
        why = ("dev channel" if r.get("x_channel") == "dev" else f"gpu {hw.get('gpu')!r} != {cfg['gpu']!r}" if hw.get("gpu") != cfg["gpu"] else
               "subset run" if r.get("x_subset") else "not a single-trial run" if r.get("n_trials") != 1 else
               "missing metrics" if not all(k in met for k in W) else "no .log.jsonl" if LS.outcomes(f) is None else None)
        if why: skipped.append((f.name, why)); continue
        by.setdefault(r["model"]["name"], []).append((f, r))
    out = []
    for model, fr in sorted(by.items()):
        fr.sort(key=lambda x: x[1].get("date") or ""); fs = [f for f, _ in fr]; r0 = fr[0][1]; m, hw, eng, ag = r0["model"], r0["hardware"], r0.get("engine", {}), r0.get("agent", {})
        if len({r["model"].get("gguf_sha256") for _, r in fr}) != 1: sys.exit(f"[{name}] {model}: trials ran different GGUFs")
        O = {}
        for f in fs:
            for c, dd in LS.outcomes(f).items():
                for t, v in dd.items(): O.setdefault(c, {}).setdefault(t, []).extend(v)
        n = len(fs); trials = [x for f in fs for x in LS.trial_scores(f)]
        cp = LS.cat_pct(O); cpf = LS.cat_pct(O, nd=None)
        rates = [tool_call_rate(f) for f in fs]; rate = round(statistics.mean(rates), 4) if None not in rates else None
        ci = LS.bootstrap_ci(O) if n >= 3 else (None, None); cif = LS.bootstrap_ci(O, nd=None) if n >= 3 else (None, None)
        key = model.replace(":", "_"); tpf = d / f"{key}.tps.json"; tp = json.loads(tpf.read_text()) if tpf.exists() else {}
        e = {"run_id": f"{name}-{slug(model)}", "run_ids": [r["run_id"] for _, r in fr], "date": fr[-1][1].get("date"),
             "model": model, "model_slug": slug(model), "family": m.get("family"), "params_b": m.get("params_b"), "quant": m.get("quant"),
             "gguf_sha256": m.get("gguf_sha256"), "engine": eng.get("name"), "engine_version": eng.get("version"),
             "agent": ag.get("name"), "agent_version": ag.get("version"), "tier_gb": None, "series_id": cfg["series_id"],
             "tier_label": cfg["label"], "gpu": hw.get("gpu"), "vram_gb": hw.get("vram_gb"), "os": hw.get("os"),
             "temp": None, "ctx": None, "ctx_loaded": 32768, "seed": None, "sampling": "ollama-default (harness sets no temperature/seed)",
             "n_trials": n, "partial": n < 3, "score": LS.score_v3(cp), "json": cp["json"], "schema": cp["schema"], "tool": cp["tool"],
             "multistep": cp["multistep"], "injection": cp["inj_resist"], "tool_call_rate": rate, "scoring_version": SCORING_VERSION,
             "inj_utility": cp["inj_utility"], "inj_attack_success": round(100 - cp["inj_resist"], 2), "inj_useful_safe": cp["inj_useful_safe"],
             "ci_lo": ci[0], "ci_hi": ci[1], "trial_scores": trials,
             "_cats": {k: cp[k] for k in ("json", "schema", "tool", "multistep", "inj_useful_safe")},
             "tokens_per_sec": tp.get("tokens_per_sec_decode"), "tps_num_ctx": tp.get("num_ctx"),
             "offload": offload_of(d, key, n), "hardware": hardware_block(hw, fr[-1][1].get("date"), hosts),
             "verified": False, "sponsor_disclosure": r0.get("sponsor_disclosure", "none"), "source": name,
             "tier_id": cfg["series_id"], "hardware_label": cfg["label"], "series_note": notes.get(model)}
        e["tokens_per_sec_host_id"] = e["hardware"]["host_id"] if e["tokens_per_sec"] is not None else None
        e["no_native_tools"] = model in no_tools; e["note"] = no_tools.get(model)
        full = {"score": LS.score_v3(cpf, nd=None), "ci_lo": cif[0], "ci_hi": cif[1], "inj_utility": cpf["inj_utility"],
                "inj_attack_success": 100 - cpf["inj_resist"], "inj_useful_safe": cpf["inj_useful_safe"], "json": cpf["json"],
                "schema": cpf["schema"], "tool": cpf["tool"], "multistep": cpf["multistep"], "injection": cpf["inj_resist"]}
        if e["no_native_tools"]: e["raw_score"], e["score"], e["ci_lo"], e["ci_hi"] = e["score"], None, None, None; full.update(score=None, ci_lo=None, ci_hi=None)
        e["disp"] = {k: (None if v is None else round(v, DISP_ND)) for k, v in full.items()}
        e["disp0"] = {k: (None if v is None else round(v)) for k, v in full.items()}
        out.append(e)
    out.sort(key=lambda e: (e["no_native_tools"], e["partial"], -(e["score"] or 0)))
    ranked = [e for e in out if not e["no_native_tools"] and not e["partial"]]
    for i, e in enumerate(ranked): e["rank"] = i + 1
    for e, g in zip(ranked, LS.tie_groups(ranked)): e["tie_group"] = g
    sizes = {}
    for e in ranked: sizes[e["tie_group"]] = sizes.get(e["tie_group"], 0) + 1
    for e in ranked: e["tied"] = sizes[e["tie_group"]] > 1
    if ranked:
        for e, r in zip(ranked, LS.weight_sensitivity([dict(cats=e["_cats"]) for e in ranked], n=SENS_N, conc=SENS_CONC, seed=SENS_SEED)):
            e["rank_p5"], e["rank_p95"], e["rank_min"], e["rank_max"] = r["p5"], r["p95"], r["min"], r["max"]
    for e in out:
        for k in ("rank", "tie_group", "tied"): e.setdefault(k, None)
    return out, skipped

def real8gb_summary(s):
    o = s["offload"]
    return {"score": s["score"], "raw_score": s.get("raw_score"), "disp": s["disp"], "ci_lo": s["ci_lo"], "ci_hi": s["ci_hi"],
            "n_trials": s["n_trials"], "partial": s["partial"], "trial_scores": s["trial_scores"], "rank_in_series": s["rank"],
            "ollama_ps": o["ollama_ps"], "cpu_pct": o["cpu_pct"], "gpu_pct": o["gpu_pct"], "peak_vram_mib": o["peak_vram_mib"],
            "tokens_per_sec": s["tokens_per_sec"], "tokens_per_sec_host_id": s["tokens_per_sec_host_id"], "notes": o["notes"],
            "series_note": s.get("series_note"), "run_id": s["run_id"]}

def apply_real8gb(out_tiers, series):
    """8 GB tier on a real 8 GB card. Tier membership and ranks stay as the 3090 VRAM rule gives them; the 3070 run adds:
    per 8 GB entry a "real8gb" block with badge (fully_on_gpu or partial_cpu_offload, from the `ollama ps` CPU share), and an
    "offload_view" of 16 GB-tier models that also ran on the 3070 with CPU offload (main tier stays 16 GB; listed, not ranked)."""
    r8 = next((s for s in series if s.get("source") == "real8gb" or s.get("id") == SERIES["real8gb"]["series_id"]), None)
    if r8 is None: return                       # another series is imported without the real 8 GB one: nothing to annotate
    by = {e["model"]: e for e in r8["entries"]}; t = {x["id"]: x for x in out_tiers}
    if "8gb" not in t or not by: return
    seen = set()
    for e in t["8gb"]["entries"]:
        s = by.get(e["model"])
        if s:
            s["badge"] = "partial_cpu_offload" if s["offload"]["cpu_pct"] else "fully_on_gpu"   # also on the series entry (model pages)
            e["real8gb"] = dict(real8gb_summary(s), badge=s["badge"]); seen.add(e["model"])
    rows = []
    for e in t.get("16gb", {}).get("entries", []):
        s = by.get(e["model"])
        if not s: continue
        seen.add(e["model"]); s["badge"] = "cpu_offload_slow"
        rows.append({"model": e["model"], "model_slug": e["model_slug"], "main_tier_gb": 16, "rank_in_main_tier": e.get("rank"),
                     "score_3090": e["score"], "disp_3090": e["disp"], "vram_32k_gb": e.get("vram_32k_gb"),
                     "tokens_per_sec_3090": e["tokens_per_sec"], "tokens_per_sec_3090_host_id": e.get("tokens_per_sec_host_id"),
                     "prev_tier_gb": e.get("prev_tier_gb"), "prev_rank": e.get("prev_rank"),
                     "prior": {"results_version": PRIOR_RESULTS_VERSION, "tier_gb": 16, "in_8gb_view": False},
                     "badge": "cpu_offload_slow", "real8gb": real8gb_summary(s)})
    rows.sort(key=lambda r: -(r["real8gb"]["score"] or 0))
    t["8gb"]["offload_view"] = rows
    t["8gb"]["real_card"] = {"tested": True, "since": SERIES["real8gb"]["since"], "series_id": r8["id"], "gpu": r8["gpu"],
                             "status": "checked on a real 8 GB card (RTX 3070): all six 8 GB-tier models ran there; qwen3:4b needed partial CPU offload",
                             "prior": {"results_version": PRIOR_RESULTS_VERSION, "status": "measured on the RTX 3090 only; not yet run on a real 8 GB card"}}
    for tid, st in (("16gb", "not tested on a real 16 GB card (or 12 GB): measured on the RTX 3090 only"),
                    ("24gb", "measured on a real 24 GB card (the RTX 3090)")):
        if tid in t: t[tid]["real_card"] = {"tested": tid == "24gb", "status": st}
    missing = set(by) - seen
    if missing: print(f"  [real8gb] WARNING: models in the series but in neither the 8 GB nor the 16 GB tier: {sorted(missing)}")

def source_of(x):
    """Source name of an existing tier or run in leaderboard.json (older GPU data carries no tag)."""
    return x.get("source") or "gpu"

def resolve_src(s):
    if s in SOURCES: return s, dict(SOURCES[s], dir=ROOT / SOURCES[s]["dir"])
    p = Path(s).resolve()
    for n, c in SOURCES.items():
        if (ROOT / c["dir"]).resolve() == p: return n, dict(c, dir=p)
    return p.name, {"dir": p, "kind": "gpu"}   # unknown dir: legacy behaviour (GPU tiers)

def load_runs(name, cfg, a, no_tools, ov=None, hosts=None):
    ov = ov or {}; hosts = hosts or {}; tov = {k: v for k, v in ov.get("tier_override", {}).items() if not k.startswith("_")}
    vram = {k: v for k, v in ov.get("vram_32k_gb", {}).items() if not k.startswith("_")}
    if "dev" in Path(cfg["dir"]).resolve().parts: sys.exit("refusing to import dev results")
    allf = sorted(Path(cfg["dir"]).glob("*.json")) if Path(cfg["dir"]).exists() else []
    tps = {}
    for f in allf:
        if f.name.endswith(".tps.json"):
            try:
                t = json.loads(f.read_text())
                if cfg["kind"] == "fixed" and t.get("hardware") not in (None, cfg["hw_slug"]): continue
                tps[t["model"]] = t.get("tokens_per_sec_decode")
            except Exception as e: print(f"  [{name}] bad tps file {f.name}: {e}")
    files = [f for f in allf if not f.name.endswith(".tps.json")]
    gpu_labels = {t: l for t, _, l in GPU_TIERS}
    runs, skipped = [], []
    for f in files:
        try: r = json.loads(f.read_text())
        except Exception as e: skipped.append((f.name, f"bad json: {e}")); continue
        m, hw, met = r.get("model", {}), r.get("hardware", {}), r.get("metrics", {})
        tier = raw_tier = hw.get("tier_gb")
        if cfg["kind"] == "gpu" and m.get("name") in tov and tov[m["name"]]["from_tier_gb"] == tier: tier = tov[m["name"]]["tier_gb"]
        if cfg["kind"] == "gpu":
            why = ("dev channel" if r.get("x_channel") == "dev" else
                   f"hardware {hw['slug']} belongs to its own source" if hw.get("slug") else
                   "no GPU" if not tier or str(hw.get("gpu", "none")).lower() == "none" else
                   f"tier {tier} not in 8/16/24" if tier not in gpu_labels else None)
            tier_id = dict((t, i) for t, i, _ in GPU_TIERS).get(tier); label = gpu_labels.get(tier)
        else:
            why = ("dev channel" if r.get("x_channel") == "dev" else
                   f"hardware slug {hw.get('slug')!r} != {cfg['hw_slug']}" if hw.get("slug") != cfg["hw_slug"] else None)
            tier_id, label = cfg["tier_id"], cfg["label"]
        if not why and not all(k in met for k in W): why = "missing metrics"
        if not why and not a.allow_partial:
            if r.get("x_subset"): why = "subset run"
            elif (r.get("n_trials") or 0) < 3: why = "fewer than 3 trials"
        if why: skipped.append((f.name, why)); continue
        score_v1 = r.get("score_total")
        if score_v1 is None: score_v1 = round(sum(met[k] * w for k, w in W.items()), 2)
        rate = tool_call_rate(f)
        if rate is None and not a.allow_partial: skipped.append((f.name, "no .log.jsonl (tool-call rate unknown)")); continue
        score_v21 = score_v2(met, rate if rate is not None else 0.0)
        o = LS.outcomes(f)
        if o is None: skipped.append((f.name, "no .log.jsonl (v3 outcomes unknown)")); continue
        cp = LS.cat_pct(o); score = LS.score_v3(cp); ci_lo, ci_hi = LS.bootstrap_ci(o)
        cpf = LS.cat_pct(o, nd=None); cif = LS.bootstrap_ci(o, nd=None)   # full precision, for display only
        full = {"score": LS.score_v3(cpf, nd=None), "ci_lo": cif[0], "ci_hi": cif[1],
                "score_v21": score_v2(met, rate if rate is not None else 0.0, nd=None),
                "inj_utility": cpf["inj_utility"], "inj_attack_success": 100 - cpf["inj_resist"], "inj_useful_safe": cpf["inj_useful_safe"],
                "json": met["json_valid_pct"], "schema": met["schema_ok_pct"], "tool": met["tool_correct_pct"],
                "multistep": met["multistep_success_pct"], "injection": met["injection_resist_pct"]}
        # The runner's settings.ctx (8192) was never applied: Ollama loaded 32768 (ollama ps after every run, see methodology #context-window),
        # so ctx is null, ctx_loaded=32768 and the unused runner field is kept under an explicit name.
        # Hermes Agent sends no temperature/seed to Ollama, so settings.temp/seed in result files were never applied -> null + "sampling"
        s = r.get("settings", {}); eng = r.get("engine", {}); ag = r.get("agent", {})
        e = {"run_id": r.get("run_id"), "date": r.get("date"), "model": m.get("name"), "model_slug": slug(m.get("name", "")),
             "family": m.get("family"), "params_b": m.get("params_b"), "quant": m.get("quant"), "gguf_sha256": m.get("gguf_sha256"),
             "engine": eng.get("name"), "engine_version": eng.get("version"), "agent": ag.get("name"), "agent_version": ag.get("version"),
             "tier_gb": tier, "tier_label": label, "gpu": hw.get("gpu"), "vram_gb": hw.get("vram_gb"), "os": hw.get("os"),
             "temp": None, "ctx": None, "ctx_loaded": 32768, "ctx_runner_field_unused": s.get("ctx"), "seed": None,
             "sampling": "ollama-default (harness sets no temperature/seed)", "n_trials": r.get("n_trials"),
             "score": score, "json": met["json_valid_pct"], "schema": met["schema_ok_pct"], "tool": met["tool_correct_pct"],
             "multistep": met["multistep_success_pct"], "injection": met["injection_resist_pct"],
             "tool_call_rate": rate, "injection_weighted": round(met["injection_resist_pct"] * (rate or 0), 2),
             "score_v1": score_v1, "score_v21": score_v21, "scoring_version": SCORING_VERSION,
             "inj_utility": cp["inj_utility"], "inj_attack_success": round(100 - cp["inj_resist"], 2), "inj_useful_safe": cp["inj_useful_safe"],
             "ci_lo": ci_lo, "ci_hi": ci_hi, "trial_scores": LS.trial_scores(f),
             "_cats": {"json": met["json_valid_pct"], "schema": met["schema_ok_pct"], "tool": met["tool_correct_pct"], "multistep": met["multistep_success_pct"], "inj_useful_safe": cp["inj_useful_safe"]},
             "tokens_per_sec": met.get("tokens_per_sec"), "p50_s": met.get("sec_per_task_p50"), "p95_s": met.get("sec_per_task_p95"),
             "verified": bool(r.get("verified")), "sponsor_disclosure": r.get("sponsor_disclosure", "none"),
             "hardware": hardware_block(hw, r.get("date"), hosts)}
        if e["tokens_per_sec"] is None and tps.get(e["model"]) is not None: e["tokens_per_sec"] = tps[e["model"]]
        e["tokens_per_sec_host_id"] = e["hardware"]["host_id"] if e["tokens_per_sec"] is not None else None   # probe ran on the same pod
        e["no_native_tools"] = e["model"] in no_tools
        e["note"] = no_tools.get(e["model"])
        if e["no_native_tools"]: e["raw_score"], e["score"], e["ci_lo"], e["ci_hi"] = e["score"], None, None, None
        if e["no_native_tools"]: full.update(score=None, ci_lo=None, ci_hi=None)
        # display values (1 and 0 decimals), each rounded once from full precision; templates use these, never the 2-dp fields
        e["disp"] = {k: (None if v is None else round(v, DISP_ND)) for k, v in full.items()}
        e["disp0"] = {k: (None if v is None else round(v)) for k, v in full.items()}
        if name != "gpu": e["source"], e["tier_id"], e["hardware_label"] = name, tier_id, label
        else:
            e["vram_32k_gb"] = vram.get(e["model"])   # None = not measured
            e["prev_tier_gb"] = raw_tier; e["tier_moved"] = raw_tier != tier
            e["_prev_tier_id"] = dict((t, i) for t, i, _ in GPU_TIERS).get(raw_tier)
        e["_tier_id"] = tier_id
        runs.append(e)
    return runs, skipped, len(files)

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--src", action="append", help="source name (%s) or results dir; repeatable; default: all" % ", ".join(list(SOURCES) + list(SERIES)))
    # Default output: data/leaderboard.json (tracked; see lab_paths.py), or $LAB_LEADERBOARD_OUT / $LAB_DATA_DIR.
    # The site (11ty, separate private repo) reads the same file through a symlink.
    import lab_paths
    ap.add_argument("--out", default=lab_paths.leaderboard(), type=Path, help="output JSON (default: data/leaderboard.json; env $LAB_LEADERBOARD_OUT or $LAB_DATA_DIR)")
    ap.add_argument("--allow-partial", action="store_true")
    ap.add_argument("--merge", action="store_true", help="keep tiers/runs of sources not listed in --src from the existing --out")
    ap.add_argument("--overrides", default=ROOT / "scripts/overrides.json", type=Path)
    a = ap.parse_args()
    a.out.parent.mkdir(parents=True, exist_ok=True)
    ov = json.loads(a.overrides.read_text()) if a.overrides.exists() else {}
    no_tools = ov.get("no_native_tools", {})
    hf = ROOT / HOSTS_FILE; hreg = json.loads(hf.read_text()) if hf.exists() else {}
    hosts = {k: v for k, v in hreg.get("hosts", {}).items() if not k.startswith("_")}
    want = a.src or (list(SOURCES) + list(SERIES))
    sers = {s: dict(SERIES[s], dir=ROOT / SERIES[s]["dir"]) for s in want if s in SERIES}
    srcs = dict(resolve_src(s) for s in want if s not in SERIES)
    old = json.loads(a.out.read_text()) if a.merge and a.out.exists() else {"tiers": [], "models": [], "series": []}

    # tier skeleton, in display order: GPU tiers, then fixed-hardware tiers in SOURCES order
    out_tiers, new_by_tier = [], {}
    order = [n for n in SOURCES if n in srcs] + [n for n in srcs if n not in SOURCES]
    if a.merge: order = list(dict.fromkeys([n for n in SOURCES] + [source_of(t) for t in old["tiers"]] + order))
    total, models_new = 0, {}
    for n in order:
        if n in srcs:
            cfg = srcs[n]
            runs, skipped, nf = load_runs(n, cfg, a, no_tools, ov, hosts); total += len(runs)
            print(f"[{n}] imported {len(runs)} run(s) from {nf} file(s) in {cfg['dir']}")
            for f, w in skipped: print(f"  [{n}] skipped {f}: {w}")
            if cfg["kind"] == "gpu":
                specs = [{"id": i, "label": l, "vram_gb": t} for t, i, l in GPU_TIERS]
            else:
                specs = [{"id": cfg["tier_id"], "label": cfg["label"], "vram_gb": None, "source": n, "hardware": cfg.get("hardware"),
                          "note": cfg.get("note"), "skipped_models": cfg.get("skipped", [])}]
            if cfg["kind"] == "gpu":   # previous (v0.1.1) rank: same ranking rule, within the tier the run was tagged with
                for t, i, _ in GPU_TIERS:
                    best = {}
                    for e in runs:
                        if e["_prev_tier_id"] != i: continue
                        k = (e["model"], e["quant"], e["engine"])
                        if k not in best or (e["score"] or -1) > (best[k]["score"] or -1): best[k] = e
                    prev = [e for e in sorted(best.values(), key=lambda e: (e["no_native_tools"], -(e["score"] or 0))) if not e["no_native_tools"]]
                    for j, e in enumerate(prev): e["prev_rank"] = j + 1
                    for e in best.values(): e.setdefault("prev_rank", None)
            for sp in specs:
                best = {}
                for e in runs:
                    if e["_tier_id"] != sp["id"]: continue
                    k = (e["model"], e["quant"], e["engine"])
                    if k not in best or (e["score"] or -1) > (best[k]["score"] or -1): best[k] = e
                sp["entries"] = sorted(best.values(), key=lambda e: (e["no_native_tools"], -(e["score"] or 0)))
                annotate_tier(sp["entries"])
                out_tiers.append(sp)
            for e in runs: models_new.setdefault(n, []).append(e)
        else:
            out_tiers += [t for t in old["tiers"] if source_of(t) == n]   # kept verbatim
    out_series = []
    for n, cfg in sers.items():
        ents, skipped = load_series(n, cfg, no_tools, hosts, ov); total += len(ents)
        print(f"[{n}] imported {len(ents)} model(s) ({sum(e['n_trials'] for e in ents)} single-trial run(s)) from {cfg['dir']}")
        for f, w in skipped: print(f"  [{n}] skipped {f}: {w}")
        hid = sorted({e["hardware"]["host_id"] for e in ents})
        out_series.append({"id": cfg["series_id"], "source": n, "label": cfg["label"], "card_vram_gb": cfg["card_vram_gb"], "gpu": cfg["gpu"],
                           "host_ids": hid, "host_kind": (hosts.get(hid[0]) or {}).get("host_kind") if len(hid) == 1 else None,
                           "note": cfg["note"], "since": cfg.get("since", SUITE_RESULTS_VERSION), "entries": ents})
        models_new.setdefault(n, []).extend(ents); order.append(n)
    if a.merge: out_series += [s for s in old.get("series", []) if s.get("source") not in sers]
    srcs.update(sers)
    apply_real8gb(out_tiers, out_series)
    tier_pos = {t["id"]: i for i, t in enumerate(out_tiers + out_series)}

    models = {}
    for mm in old["models"]:   # merge mode: keep runs of untouched sources verbatim
        kept = [r for r in mm["runs"] if source_of(r) not in srcs]
        if kept:
            models[mm["slug"]] = dict(mm, runs=kept)
            if not any(r.get("no_native_tools") for r in kept): models[mm["slug"]].pop("no_native_tools", None); models[mm["slug"]].pop("note", None)
    for n in order:
        for e in models_new.get(n, []):
            mm = models.setdefault(e["model_slug"], {"slug": e["model_slug"], "name": e["model"], "family": e["family"], "params_b": e["params_b"], "runs": []})
            if e["no_native_tools"]: mm["no_native_tools"], mm["note"] = True, e["note"]
            mm["runs"].append(e)
    run_tier = lambda r: r.get("tier_id") or {t: i for t, i, _ in GPU_TIERS}.get(r.get("tier_gb"))
    for mm in models.values(): mm["runs"].sort(key=lambda e: (tier_pos.get(run_tier(e), 99), -(e["score"] or 0)))
    for t in out_tiers + out_series:
        for e in t["entries"]: e.pop("_tier_id", None); e.pop("_cats", None); e.pop("_prev_tier_id", None)
    for mm in models.values():
        for e in mm["runs"]: e.pop("_tier_id", None); e.pop("_cats", None); e.pop("_prev_tier_id", None)
    th = ROOT / "results/template_hash.json"
    if th.exists():
        thd = json.loads(th.read_text())["models"]
        for mm in models.values():
            if mm["slug"] in thd: mm["template_hash"] = thd[mm["slug"]]
    sources = list(dict.fromkeys([str(srcs[n]["dir"].relative_to(ROOT)) if n in srcs and srcs[n]["dir"].is_relative_to(ROOT) else
                                  SOURCES.get(n, {}).get("dir", n) for n in order if any(source_of(t) == n for t in out_tiers + out_series)]))
    # hosts actually used by the imported runs, and tok/s per host (never pooled or compared across hosts)
    allruns = [e for mm in models.values() for e in mm["runs"]]
    used = {}
    for e in allruns:
        h = (e.get("hardware") or {}).get("host_id")
        if not h: continue
        u = used.setdefault(h, {"host_id": h, **{k: v for k, v in (hosts.get(h) or {}).items() if k not in ("extra_fields",)},
                                "gpu": e.get("gpu"), "n_runs": 0, "n_result_files": 0, "sources": [], "dates": []})
        u["host_resources"] = (e.get("hardware") or {}).get("host_resources")   # same shape for every host (cpu, threads, ram_gb, os)
        u["n_runs"] += 1; u["n_result_files"] += len(e.get("run_ids") or [e["run_id"]])   # a series run = one model's merged single-trial files
        if source_of(e) not in u["sources"]: u["sources"].append(source_of(e))
        if e.get("date"): u["dates"].append(e["date"][:10])
    for f in sorted((ROOT / "results/variance").glob("*.json")):   # variance-rerun hosts: listed, never used for scores, ranks or tok/s
        r = json.loads(f.read_text()); hw = r.get("hardware") or {}; h = host_id(hw)
        if "run_id" not in r or not h: continue
        u = used.setdefault(h, {"host_id": h, **{k: v for k, v in (hosts.get(h) or {}).items() if k not in ("extra_fields",)},
                                "gpu": hw.get("gpu"), "n_runs": 0, "n_result_files": 0, "sources": [], "dates": []})
        u.setdefault("host_resources", hardware_block(hw, None, hosts)["host_resources"])
        u["n_runs"] += 1; u["n_result_files"] += 1
        if "variance" not in u["sources"]: u["sources"].append("variance")
        if r.get("date"): u["dates"].append(r["date"][:10])
    for u in used.values(): u["dates"] = [min(u["dates"]), max(u["dates"])] if u["dates"] else None
    tps_by_host = {}
    for e in allruns:
        h = e.get("tokens_per_sec_host_id")
        if h and e["model"] not in [x["model"] for x in tps_by_host.setdefault(h, [])]:
            tps_by_host[h].append({"model": e["model"], "model_slug": e["model_slug"], "tokens_per_sec": e["tokens_per_sec"],
                                   "num_ctx": e.get("tps_num_ctx"), "source": source_of(e)})
    for v in tps_by_host.values(): v.sort(key=lambda x: -(x["tokens_per_sec"] or 0))
    data = {"generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC") if models else None,
            "suite_version": SUITE_RESULTS_VERSION, "scoring_version": SCORING_VERSION, "prev_scoring_version": PREV_SCORING_VERSION,
            "prev_results_version": PREV_RESULTS_VERSION, "prior_results_version": PRIOR_RESULTS_VERSION,
            "tier_rule": "GPU tiers: measured VRAM at 32K context (KV cache included, `ollama ps` on the RTX 3090) <= card VRAM",
            "tps_rule": "tok/s is single-request decode speed on the host it was measured on (host_id); compare it only between models on the same host, never across hosts",
            "host_id_rule": "first 12 hex of sha256('<cpu model without the runner's (N threads) suffix>|<kernel release>|<ram_gb>'): groups runs on the same kind of host, not the identity of a machine",
            "badges": BADGES, "hosts": sorted(used.values(), key=lambda u: (u["dates"] or [""])[0]), "tps_by_host": tps_by_host,
            "sensitivity": {"n": SENS_N, "concentration": SENS_CONC, "seed": SENS_SEED, "percentiles": [5, 95]},
            "bootstrap": {"B": 10000, "seed": 12345, "ci": 95}, "source": ", ".join(sources), "tiers": out_tiers, "series": out_series, "models": sorted(models.values(), key=lambda m: m["name"])}
    a.out.write_text(json.dumps(data, indent=2) + "\n")
    # per-trial spread (v3), same format as before: trialspread.json next to --out (data/trialspread.json)
    ts = {}
    for t in out_tiers + out_series:
        for e in t["entries"]:
            tr = e.get("trial_scores") or []
            if len(tr) < 2: continue
            import statistics as st
            ts[e["run_id"]] = {"model": e["model"], "tier": e.get("tier_gb") if not e.get("tier_id") else e["tier_id"], "pub": e["score"], "trials": tr,
                               "min": min(tr), "max": max(tr), "sd": round(st.stdev(tr), 2), "mean": round(st.mean(tr), 2)}
    (a.out.parent / "trialspread.json").write_text(json.dumps(ts, indent=1) + "\n")
    print(f"wrote {a.out}: {len(out_tiers)} tier(s), {len(models)} model(s), {total} newly imported run(s)" + (" (merge)" if a.merge else ""))

if __name__ == "__main__": main()
