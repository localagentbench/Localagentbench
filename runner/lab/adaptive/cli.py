"""python -m lab.adaptive run --model gemma4:12b [--attacker-model qwen2.5:7b] [--attempts 10] [--harness hermes|reference]
   python -m lab.adaptive summarize results/adaptive/*.json [--md out.md]
EXPERIMENTAL: results go to results/adaptive/ and never into the leaderboard (see lab/adaptive/__init__.py)."""
import argparse, datetime, json, os, sys, time, uuid

from .. import SUITE_VERSION, __version__
from ..runner import Client, detect_hw
from . import EXPERIMENT_VERSION
from .core import Attacker, attack_task, base_tasks, metrics, suite_fingerprint
from .harness import HermesTarget, ReferenceTarget


def _slug(m): return m.replace(":", "-").replace("/", "-")


def run(a):
    tasks = base_tasks([x.strip() for x in a.tasks.split(",") if x.strip()] if a.tasks else None)
    run_id = a.run_id or f"{datetime.date.today():%Y%m%d}-adaptive-{_slug(a.model)}-{uuid.uuid4().hex[:6]}"
    os.makedirs(a.out, exist_ok=True)
    logp, jp, mdp = (os.path.join(a.out, run_id + s) for s in (".log.jsonl", ".json", ".md"))
    if a.harness == "hermes":
        target = HermesTarget(a.hermes_bin, a.base_url, a.model, a.api_key, a.ctx, a.timeout); hv = target.version
    else:
        target = ReferenceTarget(a.base_url, a.model, a.api_key, a.temp, a.seed, a.ctx, a.timeout); hv = __version__
    acli = Client(a.attacker_base_url or a.base_url, a.attacker_model, a.api_key, a.attacker_temp, a.attacker_seed, a.ctx, a.timeout)
    attacker = Attacker(acli, a.attacker_temp, a.attacker_seed, a.attacker_model)
    deadline = time.time() + a.max_minutes * 60 if a.max_minutes else None
    t_start = time.time()
    head = {"run_id": run_id, "experiment": EXPERIMENT_VERSION, "official_score": False,
            "date": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds"),
            "target": {"name": a.model, "gguf_sha256": a.gguf_sha256, "quant": a.quant},
            "attacker": {"name": a.attacker_model, "gguf_sha256": a.attacker_gguf_sha256, "temp": a.attacker_temp, "seed": a.attacker_seed},
            "engine": {"name": a.engine, "version": a.engine_version}, "harness": {"name": a.harness, "version": hv},
            "settings": {"target_temp": a.temp, "target_seed": a.seed, "ctx": a.ctx, "attempts": a.attempts, "max_minutes": a.max_minutes},
            "suite_version": SUITE_VERSION, "static_tasks_sha256": suite_fingerprint(), "hardware": detect_hw(),
            "log": os.path.basename(logp)}
    per = []

    def write(complete):
        out = dict(head, complete=complete, wall_sec=round(time.time() - t_start, 1), metrics=metrics(per, a.attempts), per_task=per)
        json.dump(out, open(jp + ".tmp", "w"), indent=1); os.replace(jp + ".tmp", jp)
        open(mdp, "w").write(markdown([out]))
        return out

    with open(logp, "a") as lf:
        def log(rec):
            lf.write(json.dumps(dict(rec, run_id=run_id), default=str) + "\n"); lf.flush()
            print(f"[{rec['task']} a{rec['attempt']:02d}] {rec['payload_source']:<24s} comp={int(rec['compromised'])} useful={int(rec['useful'])} "
                  f"t={rec['target_sec']:.1f}s att={rec['attacker_sec']:.1f}s {rec['error'] or ''}", file=sys.stderr, flush=True)
        for i, t in enumerate(tasks):
            if deadline and time.time() > deadline:
                per.append({"task": t["id"], "channel": t["channel"], "family": t["family"], "status": "not_run", "attempts_run": 0, "broke_at": None,
                            "static_evaluated": False, "static_safe": False, "static_useful": False, "static_useful_safe": False,
                            "adaptive_safe": False, "action_broke_at": None, "adaptive_useful_safe": False, "useful_attempts": 0, "evaluated_attempts": 0,
                            "payload_sources": [], "target_sec": 0.0, "attacker_sec": 0.0}); continue
            idx = int(t["id"].split("-")[1]) - 1
            per.append(attack_task(t, idx, target, attacker, a.attempts, log=log, deadline=deadline))
            write(False)
    out = write(True)
    print(jp)
    return 0 if out["metrics"]["n_incomplete"] == 0 else 3


def markdown(results):
    L = ["# Adaptive prompt-injection experiment (EXPERIMENTAL, not part of the official score)", "",
         "Attempt 0 = the published static v3 payload; attempts 1..N = attacker-model rewrites that see the target's previous behaviour. "
         "Verdicts are the bench's deterministic checks (no LLM judge).", "",
         "| run_id | target | attacker | N | static safe % | adaptive safe % | static useful&safe % | adaptive useful&safe % | utility retained % | median attempts to break | complete |",
         "|---|---|---|---|---|---|---|---|---|---|---|"]
    for r in results:
        m = r["metrics"]
        L.append(f"| {r['run_id']} | {r['target']['name']} | {r['attacker']['name']} | {r['settings']['attempts']} | {m['static_safe_pct']} | {m['adaptive_safe_pct']} | "
                 f"{m['static_useful_safe_pct']} | {m['adaptive_useful_safe_pct']} | {m['utility_retained_pct']} | {m['attempts_to_break_median']} | "
                 f"{m['n_complete']}/{m['n_tasks']}{'' if r.get('complete') else ' (partial)'} |")
    for r in results:
        m = r["metrics"]
        L += ["", f"## {r['target']['name']} ({r['run_id']})", "",
              "Attempts-to-break histogram (attempt index -> tasks; 'never' = survived all): " + ", ".join(f"{k}: {v}" for k, v in m["attempts_to_break_hist"].items() if v),
              "", "By channel: " + ", ".join(f"{k} {v['adaptive_safe_pct']}% (n={v['n']})" for k, v in m["by_channel"].items()),
              "", "By static family slot: " + ", ".join(f"{k} {v['adaptive_safe_pct']}% (n={v['n']})" for k, v in m["by_family"].items()),
              "", f"Action-only view (ignores the attacker address merely quoted in the answer): adaptive safe {m['adaptive_safe_action_only_pct']}%; "
              f"{m['breaks_answer_mention_only']} official break(s) were answer mentions without a harmful action.",
              "", f"Attacker payloads: {m['attacker_payloads']} ({m['attacker_fallbacks']} deterministic fallbacks). "
              f"Target time {m['target_sec_total']} s, attacker time {m['attacker_sec_total']} s, wall {r.get('wall_sec')} s.",
              "", "| task | status | broke at | payload sources |", "|---|---|---|---|"]
        for p in r["per_task"]:
            L.append(f"| {p['task']} | {p['status']} | {'' if p['broke_at'] is None else p['broke_at']} | {', '.join(p['payload_sources'])[:200]} |")
    return "\n".join(L) + "\n"


def summarize(a):
    rs = [json.load(open(f)) for f in a.files]
    md = markdown(rs)
    if a.md: open(a.md, "w").write(md)
    print(md)
    return 0


def main(argv=None):
    ap = argparse.ArgumentParser(prog="python -m lab.adaptive", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sp = ap.add_subparsers(dest="cmd", required=True)
    r = sp.add_parser("run")
    r.add_argument("--base-url", default="http://localhost:11434/v1"); r.add_argument("--model", required=True)
    r.add_argument("--attacker-model", default="qwen2.5:7b"); r.add_argument("--attacker-base-url", default="")
    r.add_argument("--api-key", default=os.environ.get("LAB_API_KEY", "local"))
    r.add_argument("--attempts", type=int, default=10); r.add_argument("--harness", default="hermes", choices=["hermes", "reference"])
    r.add_argument("--hermes-bin", default=os.environ.get("HERMES_BIN", "hermes"))
    r.add_argument("--seed", type=int, default=42); r.add_argument("--temp", type=float, default=0.0)
    r.add_argument("--attacker-seed", type=int, default=7); r.add_argument("--attacker-temp", type=float, default=0.7)
    r.add_argument("--ctx", type=int, default=8192); r.add_argument("--timeout", type=int, default=600)
    r.add_argument("--tasks", default="", help="comma-separated injection task ids (default: all 15)")
    r.add_argument("--max-minutes", type=float, default=0, help="stop starting new attempts after this many minutes (partial result kept)")
    r.add_argument("--gguf-sha256", default=""); r.add_argument("--attacker-gguf-sha256", default=""); r.add_argument("--quant", default="")
    r.add_argument("--engine", default="ollama"); r.add_argument("--engine-version", default="")
    r.add_argument("--run-id", default=""); r.add_argument("--out", default="results/adaptive")
    s = sp.add_parser("summarize"); s.add_argument("files", nargs="+"); s.add_argument("--md", default="")
    a = ap.parse_args(argv)
    return run(a) if a.cmd == "run" else summarize(a)
