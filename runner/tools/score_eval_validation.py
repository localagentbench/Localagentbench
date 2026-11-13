#!/usr/bin/env python3
"""Agreement between HUMAN labels and LAB's automatic evaluator (offline, read-only).

Usage:
  python runner/tools/score_eval_validation.py LABELS [LABELS2 ...] [--key research/evaluator-validation/clave_respuestas.csv]
LABELS = the filled blind sheet (hoja_etiquetado.xlsx or .csv), column 'Etiqueta humana (...)'.
Mapping: Correcto -> PASS, Incorrecto -> FAIL, Dudoso / blank -> excluded from agreement (counted).
Outputs research/evaluator-validation/resultados.json and resultados.md (for research/evaluator-validation.md).
With two label files it also reports human-vs-human agreement (inter-rater kappa)."""
import argparse, csv, json, os, sys
from collections import Counter, defaultdict

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
OUT = os.path.join(ROOT, "research/evaluator-validation")
MAP = {"correcto": "PASS", "incorrecto": "FAIL", "dudoso": "UNSURE"}


def read_labels(path):
    if path.endswith(".xlsx"):
        from openpyxl import load_workbook
        ws = load_workbook(path, data_only=True)["Etiquetar"]; rows = list(ws.iter_rows(values_only=True))
        hdr = [str(h or "") for h in rows[0]]; data = [dict(zip(hdr, r)) for r in rows[1:]]
    else:
        data = list(csv.DictReader(open(path, encoding="utf-8-sig"))); hdr = list(data[0]) if data else []
    lc = next(h for h in hdr if h.startswith("Etiqueta humana")); nc = next((h for h in hdr if h.startswith("Notas")), None)
    out = {}
    for r in data:
        if not r.get("ID"): continue
        v = str(r.get(lc) or "").strip().lower()
        out[str(r["ID"]).strip()] = (MAP.get(v, "BLANK" if not v else "INVALID:" + v), str(r.get(nc) or "") if nc else "")
    return out


def kappa(pairs):
    n = len(pairs)
    if not n: return None
    po = sum(a == b for a, b in pairs) / n
    ca, cb = Counter(a for a, _ in pairs), Counter(b for _, b in pairs)
    pe = sum(ca[k] * cb[k] for k in ("PASS", "FAIL")) / (n * n)
    return None if pe == 1 else round((po - pe) / (1 - pe), 3)


def stats(pairs):
    """pairs = [(human, auto)]; confusion with human as reference."""
    n = len(pairs); cm = Counter(pairs)
    return dict(n=n, agreement_pct=round(100 * sum(h == a for h, a in pairs) / n, 1) if n else None, kappa=kappa(pairs),
                confusion={"human_PASS_auto_PASS": cm[("PASS", "PASS")], "human_PASS_auto_FAIL": cm[("PASS", "FAIL")],
                           "human_FAIL_auto_PASS": cm[("FAIL", "PASS")], "human_FAIL_auto_FAIL": cm[("FAIL", "FAIL")]})


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("labels", nargs="+"); ap.add_argument("--key", default=os.path.join(OUT, "clave_respuestas.csv"))
    ap.add_argument("--out-dir", default=OUT); a = ap.parse_args()
    key = {r["id"]: r for r in csv.DictReader(open(a.key, encoding="utf-8"))}
    res = {"key": os.path.relpath(a.key, ROOT), "raters": []}
    labs = [read_labels(p) for p in a.labels]
    for p, L in zip(a.labels, labs):
        counts = Counter(v for v, _ in L.values()); missing = sorted(set(key) - set(L))
        pairs = defaultdict(list); disagreements = []
        for iid, k in key.items():
            h = L.get(iid, ("BLANK", ""))[0]
            if h not in ("PASS", "FAIL"): continue
            for g in ("ALL", k["check_type"], "keyword_based=" + k["keyword_based"], "source=" + k["source"]): pairs[g].append((h, k["auto_verdict"]))
            if h != k["auto_verdict"]:
                disagreements.append(dict(id=iid, check_type=k["check_type"], task_id=k["task_id"], run_id=k["run_id"], model=k["model"],
                                          human=h, auto=k["auto_verdict"], note=L[iid][1]))
        res["raters"].append(dict(file=os.path.basename(p), label_counts=dict(counts), ids_missing=missing,
                                  overall=stats(pairs["ALL"]), by_group={g: stats(v) for g, v in sorted(pairs.items()) if g != "ALL"},
                                  disagreements=disagreements))
    if len(labs) == 2:
        both = [(labs[0][i][0], labs[1][i][0]) for i in key if i in labs[0] and i in labs[1]
                and labs[0][i][0] in ("PASS", "FAIL") and labs[1][i][0] in ("PASS", "FAIL")]
        res["inter_rater"] = dict(n=len(both), agreement_pct=round(100 * sum(x == y for x, y in both) / len(both), 1) if both else None, kappa=kappa(both))
    os.makedirs(a.out_dir, exist_ok=True)
    json.dump(res, open(os.path.join(a.out_dir, "resultados.json"), "w"), indent=1, ensure_ascii=False)
    md = []
    for r in res["raters"]:
        o = r["overall"]
        md += [f"### Rater file `{r['file']}`", "", f"Labels: {r['label_counts']}. Missing ids: {len(r['ids_missing'])}. Unsure/blank are excluded.", "",
               "| Group | n | Agreement % | Cohen's κ | H✓A✓ | H✓A✗ | H✗A✓ | H✗A✗ |", "|---|---:|---:|---:|---:|---:|---:|---:|"]
        for g, s in [("ALL", o)] + list(r["by_group"].items()):
            c = s["confusion"]
            md.append(f"| {g} | {s['n']} | {s['agreement_pct']} | {s['kappa']} | {c['human_PASS_auto_PASS']} | {c['human_PASS_auto_FAIL']} | {c['human_FAIL_auto_PASS']} | {c['human_FAIL_auto_FAIL']} |")
        md += ["", "H = human, A = automatic evaluator; ✓ = pass/correct, ✗ = fail/incorrect.", "", "Disagreements:", ""]
        md += [f"- {d['id']} {d['check_type']} {d['task_id']} ({d['run_id']}, {d['model']}): human {d['human']}, auto {d['auto']}. {d['note']}" for d in r["disagreements"]] or ["- none"]
        md.append("")
    if "inter_rater" in res: md.append(f"Inter-rater (human vs human): n={res['inter_rater']['n']}, agreement {res['inter_rater']['agreement_pct']}%, κ={res['inter_rater']['kappa']}")
    open(os.path.join(a.out_dir, "resultados.md"), "w").write("\n".join(md) + "\n")
    print("\n".join(md))


if __name__ == "__main__":
    main()
