"""Builds translation_v14_evaluation.xlsx (before/after workbook) from the JSON files in results_v14/.  usage: python3 make_report4.py [out.xlsx]
Every number comes from a file in results_v14/ (no typed-in results). Human columns stay empty; the user's earlier marks are shown read-only."""
import json, os, re, sys
from collections import Counter
import openpyxl
from openpyxl.styles import Font, PatternFill, Alignment
D = "results_v14"; L = lambda f: json.load(open(os.path.join(D, f)))
LABELS = ("Entailment", "Contradiction", "NotMentioned")
wb = openpyxl.Workbook(); wb.remove(wb.active)
HF = PatternFill("solid", fgColor="1F3864"); Y = PatternFill("solid", fgColor="FFF2CC"); G = PatternFill("solid", fgColor="E2EFDA"); RD = PatternFill("solid", fgColor="FCE4D6")
def sheet(name, head, rows, widths=(), yellow=(), wrap=True):
    ws = wb.create_sheet(name[:31]); ws.append(head)
    for c in ws[1]: c.font = Font(bold=True, color="FFFFFF", name="Arial"); c.fill = HF; c.alignment = Alignment(wrap_text=True, vertical="top")
    for r in rows: ws.append([re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f]", "", x) if isinstance(x, str) else x for x in r])
    for i, w in enumerate(widths, 1): ws.column_dimensions[openpyxl.utils.get_column_letter(i)].width = w
    for row in ws.iter_rows(min_row=2):
        for c in row:
            c.font = Font(name="Arial", size=10); c.alignment = Alignment(wrap_text=wrap, vertical="top")
            if c.column in yellow: c.fill = Y
    ws.freeze_panes = "A2"; return ws

harness = {k: L(f"harness_{k}.json") for k in ("v10", "v11", "v12", "v14")}
def hstats(rows):
    c = Counter(r["status"] for r in rows); v = Counter(r["verdict"] for r in rows); lines = [l for r in rows for l in r["translation"]]
    return [len(rows), c.get("COMPILED", 0), c.get("PARTIAL", 0), c.get("NOT_TRANSLATED", 0) + c.get("UNSUPPORTED", 0), sum(bool(r.get("ona_ok")) for r in rows), v.get("PASS", 0), v.get("FAIL", 0),
            sum("<->" in l for l in lines), round(sum(map(len, lines)) / max(len(lines), 1)), max(map(len, lines), default=0)]
vc = sheet("Version comparison (90 stmts)", ["version", "statements", "COMPILED (no flag)", "PARTIAL (flagged)", "not translated / unsupported", "ONA accepted all lines", "AUTOMATIC verifier PASS", "AUTOMATIC FAIL", "definition lines", "mean line chars", "max line chars"],
           [[k] + hstats(v) for k, v in harness.items()], [10, 11, 12, 12, 14, 14, 14, 12, 12, 12, 12])
vc.append([]); vc.append(["NOTE: the same 90 saved fresh30 statements are recompiled and judged by the SAME (current) verifier for every version. Automatic PASS is NOT human-verified accuracy; the saved extractions are the OLD AI outputs, so extraction errors remain."])
rows = []
by = {k: {(r["id"], r["stmt"]): r for r in v} for k, v in harness.items()}
for key, r in by["v14"].items():
    rows.append([f"[{key[0]} · S{key[1]}]", r["quote"], r.get("human_old", ""), *[by[k].get(key, {}).get("verdict", "") for k in ("v10", "v11", "v12", "v14")], r["status"], "\n".join(r["translation"]), r["recon"], "; ".join([f"{a}: {b}" for a, b in r["issues"]] + r["flags"]), "", "", ""])
sheet("Statements before-after", ["statement", "contract sentence", "YOUR OLD MARK (v8/v10 era, untouched)", "v10 auto", "v11 auto", "v12 auto", "v14 auto", "v14 status", "v14 Narsese", "v14 read-back (from Narsese only)", "issues / flags", "HUMAN v14: meaning preserved? (Y/N)", "HUMAN: readable Narsese? (Y/N)", "HUMAN notes"],
      rows, [14, 46, 12, 9, 9, 9, 9, 11, 70, 46, 40, 14, 14, 20], yellow=(12, 13, 14))
o = L("oracle.json")
sheet("Oracle experiment", ["case (sentence form)", "result", "issues / partial", "read-back (Narsese only)", "Narsese"],
      [[r["case"], "PASS" if r["ok"] else "FAIL", "; ".join(r.get("issues") or []) + " " + "; ".join(r.get("partial") or []) + str(r.get("why", "")), r.get("readback", ""), "\n".join(r.get("narsese", []))] for r in o["oracle"]], [40, 8, 40, 60, 90])
sheet("Structure mutations", ["case", "mutation", "result"], [list(x) for x in o["mutations"]], [50, 40, 24])
fr = L("fresh36_reverified.json")
rows = []
for a, b in zip(fr["run1"], fr["run2"]):
    rows.append([a["id"], a["sentence"], a["old_verdict"], a["new_verdict"], b["old_verdict"], b["new_verdict"], "; ".join(b["issues"])[:300], b["missed_facets"] or ""])
ws = sheet("Fresh 36 live runs", ["id", "sentence (written by Claude, not ContractNLI)", "run1 verdict then", "run1 re-verified (v14 checker)", "run2 verdict then (prompt a5.1)", "run2 re-verified (v14 checker)", "run2 issues", "run2 facets missed"], rows, [6, 60, 10, 12, 10, 12, 60, 24])
ws.append([]); ws.append(["", "PASS counts", Counter(x["old_verdict"] for x in fr["run1"]).get("PASS"), Counter(x["new_verdict"] for x in fr["run1"]).get("PASS"), Counter(x["old_verdict"] for x in fr["run2"]).get("PASS"), Counter(x["new_verdict"] for x in fr["run2"]).get("PASS")])
ws.append(["", "The saved live runs were compiled by v12/v13 code; they cannot be recompiled (the raw extraction JSON was not saved). v14 compile/readback gains are shown in 'Oracle experiment'; the next live run (reproduce_all.sh) measures them with the extraction prompt a6.0."])
rows, cm_rows = [], []
for tag in ("held45", "fresh30"):
    p = os.path.join(D, f"dev_{tag}.json")
    if not os.path.exists(p): continue
    for R_ in json.load(open(p)):
        for k, m in R_["metrics"].items():
            rows.append([tag + " (development, NOT clean)", k, m["n"], round(m["accuracy"], 3), round(m["macro_f1"], 3)] + [round(m["per_class"][l][x], 3) for l in LABELS for x in ("precision", "recall", "f1")])
            for i, l in enumerate(LABELS): cm_rows.append([tag, k, f"gold {l}"] + m["confusion"][i])
sheet("Dev systems (not clean)", ["dataset", "system", "n", "accuracy", "macro F1"] + [f"{l[:5]} {x}" for l in LABELS for x in ("P", "R", "F1")], rows, [26, 38, 6, 10, 10] + [9] * 9)
sheet("Dev confusion matrices", ["dataset", "system", "gold \\ predicted"] + list(LABELS), cm_rows, [12, 38, 22, 14, 14, 14])
Q = L("dev_quality.json")
sheet("Translation quality (dev)", ["measure", "held45 (113 stmts)", "fresh30 (89 stmts)"], [[a[1], a[2], b[2]] for a, b in zip(Q["held45"], Q["fresh30"])], [90, 20, 20])
g = L("gold_regression.json")
sheet("Gold regression (3 failures)", ["row", "claim", "gold label", "system label", "evidence (excerpt)", "source of the failure", "why"], [[r[k] for k in ("row", "claim", "gold", "system", "evidence", "stage", "why")] for r in g], [8, 40, 12, 12, 60, 24, 70])
fz = L("frozen.json") if os.path.exists(os.path.join(D, "frozen.json")) else {}
sheet("Held-out (frozen, pending)", ["item", "value"], [["status", "FROZEN. The API-dependent evaluation has NOT been run in this session (no key here). Run:  bash reproduce_all.sh   or   python3 a3_holdout_eval.py --model gpt-4o"],
      ["held-out set", "holdout_v14.json (gold-span evidence) and holdout_v14_retrieved.json (top-3 retrieved spans, no gold): 57 claims from 28 test documents never used in any development set"]] + [[k, v] for k, v in fz.items()], [34, 120])
sheet("Failure attribution", ["id", "sentence / case", "stage where it originated", "what went wrong", "fix", "status"], [list(x) for x in L("failure_attribution.json")], [12, 40, 24, 60, 60, 30])
sheet("Remaining limitations", ["limitation", "detail"], [list(x) for x in L("limitations.json")], [40, 120])
out = sys.argv[1] if len(sys.argv) > 1 else "translation_v14_evaluation.xlsx"
wb.save(out); print("saved", out)
