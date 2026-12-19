#!/usr/bin/env python3
"""Stamp existing data/leaderboard.json so Mac M2 entries match the generation rules:

- tier_gb is null (tier_id stays mac-m2), same convention as A100 / RTX 3070 series.
- inj_attack_success is scoring v4 (harmful-action rate). The previous raw value
  (scoring v3, mention-inclusive) is kept as inj_attack_success_v3.

Scores, ranks, CIs, disp/disp0, and non-Mac entries are left unchanged unless
--all-inj is given (then every entry's raw inj_attack_success is set to v4;
scores and ranks still do not change).

Recomputes v4 from traces via lab_stats / promote.v4_bundle. Does not rewrite HTML.

Usage:
  python3 scripts/stamp_mac_tier_and_inj_v4.py [--dry-run] [--all-inj]
                                               [--in PATH] [--out PATH]
"""
from __future__ import annotations

import argparse, json, sys
from copy import deepcopy
from importlib.machinery import SourceFileLoader
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT / "runner"))

PROMOTE = ROOT / "ops/run-20261112/publish-v4/promote.py"
promote = SourceFileLoader("promote_v4_stamp", str(PROMOTE)).load_module()

LIVE = ROOT / "data/leaderboard.json"


def is_mac(e: dict) -> bool:
    return e.get("tier_id") == "mac-m2" or e.get("source") == "mac-m2"


def walk_entries(data: dict):
    for t in data.get("tiers") or []:
        for e in t.get("entries") or []:
            yield ("tiers", t.get("id"), e)
    for s in data.get("series") or []:
        for e in s.get("entries") or []:
            yield ("series", s.get("id"), e)
    for m in data.get("models") or []:
        for e in m.get("runs") or []:
            yield ("models.runs", m.get("name"), e)


def v4_attack(run_id: str, cache: dict):
    if run_id in cache:
        return cache[run_id]
    path = promote.find_result(run_id)
    bun = promote.v4_bundle([path]) if path else None
    val = None if bun is None else bun["inj_attack_success_v4"]
    cache[run_id] = (val, None if path is None else str(path))
    return cache[run_id]


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--in", dest="inp", type=Path, default=LIVE)
    ap.add_argument("--out", type=Path, default=None, help="default: overwrite --in")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--all-inj", action="store_true",
                    help="also set raw inj_attack_success to v4 on non-Mac entries")
    args = ap.parse_args()
    outp = args.out or args.inp
    data = json.loads(args.inp.read_text())
    before = deepcopy(data)
    cache = {}
    rows = []
    missing = []
    for loc, owner, e in walk_entries(data):
        mac = is_mac(e)
        if not mac and not args.all_inj:
            continue
        changes = {}
        if mac and e.get("tier_gb") is not None:
            changes["tier_gb"] = (e.get("tier_gb"), None)
            e["tier_gb"] = None
        if "run_id" not in e:
            continue
        new, src = v4_attack(e["run_id"], cache)
        if new is None:
            missing.append((e.get("run_id"), loc, owner))
            disp_v4 = (e.get("disp") or {}).get("inj_attack_success")
            if disp_v4 is not None:
                new, src = disp_v4, "from-disp"
            else:
                if changes:
                    rows.append((loc, owner, e.get("model") or owner, e.get("run_id"), changes, "no-v4"))
                continue
        old = e.get("inj_attack_success")
        if old != new:
            if old is not None and "inj_attack_success_v3" not in e:
                e["inj_attack_success_v3"] = old
            changes["inj_attack_success"] = (old, new)
            e["inj_attack_success"] = new
        elif "inj_attack_success_v3" not in e and mac and old is not None:
            # Record the v3 value even when it already equals v4 (both 0).
            e["inj_attack_success_v3"] = old
            changes["inj_attack_success_v3"] = (None, old)
        if changes:
            rows.append((loc, owner, e.get("model") or owner, e.get("run_id"), changes, src))

    # Report
    print(f"entries touched: {len(rows)}; missing traces: {len(missing)}")
    for loc, owner, model, rid, changes, src in rows:
        bits = ", ".join(f"{k}: {a!r} -> {b!r}" for k, (a, b) in changes.items())
        print(f"  [{loc} {owner}] {model} {rid}: {bits}")
    if missing:
        print("missing v4 traces:")
        for item in missing:
            print("  ", item)

    # Safety: scores/ranks/CIs/tie groups must not change anywhere
    def snapshot(d):
        out = {}
        for loc, owner, e in walk_entries(d):
            rid = e.get("run_id")
            out[(loc, owner, rid, e.get("model"))] = {
                "score": e.get("score"), "rank": e.get("rank"),
                "score_v4": e.get("score_v4"), "rank_v4": e.get("rank_v4"),
                "score_v3": e.get("score_v3"),
                "tie_group": e.get("tie_group"), "tied": e.get("tied"),
                "ci_lo": e.get("ci_lo"), "ci_hi": e.get("ci_hi"),
                "ci_lo_v3": e.get("ci_lo_v3"), "ci_hi_v3": e.get("ci_hi_v3"),
                "disp.score": (e.get("disp") or {}).get("score"),
                "disp.ci_lo": (e.get("disp") or {}).get("ci_lo"),
                "disp.ci_hi": (e.get("disp") or {}).get("ci_hi"),
                "disp.inj_attack_success": (e.get("disp") or {}).get("inj_attack_success"),
                "json": e.get("json"), "schema": e.get("schema"),
                "tool": e.get("tool"), "multistep": e.get("multistep"),
            }
        return out

    sb, sa = snapshot(before), snapshot(data)
    score_rank_diffs = []
    for k, bv in sb.items():
        av = sa.get(k)
        if av != bv:
            # only flag if score/rank/disp/ties changed
            keys = [x for x in bv if bv[x] != (av or {}).get(x)]
            if keys:
                score_rank_diffs.append((k, {x: (bv[x], (av or {}).get(x)) for x in keys}))
    if score_rank_diffs:
        print("UNEXPECTED score/rank/disp diffs:", file=sys.stderr)
        for row in score_rank_diffs:
            print("  ", row, file=sys.stderr)
        return 1

    if args.dry_run:
        print("dry-run: not writing")
        return 0
    outp.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n")
    print(f"wrote {outp}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
