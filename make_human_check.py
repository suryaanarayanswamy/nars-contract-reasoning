"""Build the human-check workbook for a finished run.
usage: python3 make_human_check.py fresh45.json          (reads fresh45_a3_results.json written by a3_short_run.py)
Sheet 'Statements': one row per translated statement  = the contract sentence next to its English read-back. You mark: Right / Partly / Wrong.
Sheet 'Pieces'    : one row per piece that went to ONA = the claim, the readable Narsese card, the label. You mark: Right / Partly / Wrong.
Sheet 'Summary'   : live formulas -> faithfulness % (Right / marked), plus the accuracy of the run.
Fill the yellow columns yourself. Do not let an AI fill them; that would not be a human check."""
import json, sys, os
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill, Alignment
from openpyxl.worksheet.datavalidation import DataValidation

inp = sys.argv[1]; base = os.path.splitext(inp)[0]
rows = {r["id"]: r for r in json.load(open(inp))}
res = json.load(open(base + "_a3_results.json"))
F = Font(name="Arial", size=10); B = Font(name="Arial", size=10, bold=True, color="FFFFFF")
HEAD = PatternFill("solid", fgColor="305496"); YEL = PatternFill("solid", fgColor="FFF2CC")
wrap = Alignment(wrap_text=True, vertical="top")

def sheet(wb, name, cols, widths, first=False):
    ws = wb.active if first else wb.create_sheet()
    ws.title = name; ws.append(cols)
    for c in ws[1]: c.font = B; c.fill = HEAD; c.alignment = wrap
    for i, w in enumerate(widths): ws.column_dimensions[chr(65 + i)].width = w
    ws.freeze_panes = "A2"; return ws

wb = Workbook()
sm = sheet(wb, "Summary", ["Measure", "Value", "How it is counted"], [44, 14, 80], first=True)
st = sheet(wb, "Statements", ["row id", "claim label (gold)", "contract sentence (quote)", "what the translation says (English read-back)",
                              "checker flags", "MEANING KEPT? (Right/Partly/Wrong)", "what is wrong (your words)"], [9, 14, 60, 60, 30, 18, 40])
pc = sheet(wb, "Pieces", ["row id", "claim", "gold label", "label from this piece", "readable Narsese card", "DOES THE CARD SAY WHAT THE CONTRACT SAYS? (Right/Partly/Wrong)", "what is wrong"],
           [9, 40, 14, 14, 90, 22, 40])
no = sheet(wb, "No piece", ["row id", "claim", "gold label", "why no piece reached ONA / what was missed", "SHOULD A PIECE EXIST? (Yes/No)", "note"], [9, 40, 14, 50, 22, 40])

for r in res:
    rid = r["id"]; g = rows.get(rid, {})
    for k, (s, e) in enumerate(zip(r["statements"], r["english"])):
        fl = "; ".join(f["type"] for f in r.get("flags", []) if f.get("level") != "info" and f.get("stmt") == k)
        st.append([rid, r["correct_label"], s["quote"], e, fl, None, None])
    gen = "; ".join(f["type"] for f in r.get("flags", []) if f.get("level") != "info" and "stmt" not in f)
    if gen: st.append([rid, r["correct_label"], "(whole passage)", "", gen, None, None])
    pcs = r.get("pieces", {}).get("pieces", [])
    for p in pcs:
        pc.append([rid, r["hypothesis"], r["correct_label"], p.get("label"), "\n".join(p["card"]), None, None])
    if not pcs:
        no.append([rid, r["hypothesis"], r["correct_label"], "no statement connected to the claim (all unrelated) -> answer NotMentioned", None, None])

for ws, col in ((st, "F"), (pc, "F"), (no, "E")):
    for row in ws.iter_rows(min_row=2):
        for c in row: c.font = F; c.alignment = wrap
        ws[f"{col}{row[0].row}"].fill = YEL; ws[f"{chr(ord(col)+1)}{row[0].row}"].fill = YEL
    dv = DataValidation(type="list", formula1='"Yes,No"' if ws is no else '"Right,Partly,Wrong"', allow_blank=True)
    ws.add_data_validation(dv); dv.add(f"{col}2:{col}{max(ws.max_row, 2)}")

n = lambda ws, col, w: "COUNTIF('%s'!%s2:%s2000,\"%s\")" % (ws, col, col, w)
acc = sum(1 for r in res if r.get("match")); pm = sum(1 for r in res if r.get("pieces_match"))
lines = [
 ("Rows in this run", len(res), "from the results file"),
 ("Accuracy, whole knowledge base", f"{acc}/{len(res)}", "label from ONA equals the dataset label"),
 ("Accuracy, per-piece labels", f"{pm}/{len(res)}", "same, combined from the small pieces"),
 ("Statements marked", f'={n("Statements","F","Right")}+{n("Statements","F","Partly")}+{n("Statements","F","Wrong")}', "rows you have filled in on sheet Statements"),
 ("Statements: meaning kept (Right)", f'=IFERROR({n("Statements","F","Right")}/B5,"")', "Right / marked. This is the TRANSLATION FAITHFULNESS number"),
 ("Statements: Right or Partly", f'=IFERROR(({n("Statements","F","Right")}+{n("Statements","F","Partly")})/B5,"")', "a looser reading"),
 ("Statements: Wrong", f'=IFERROR({n("Statements","F","Wrong")}/B5,"")', "meaning lost or reversed"),
 ("Pieces marked", f'={n("Pieces","F","Right")}+{n("Pieces","F","Partly")}+{n("Pieces","F","Wrong")}', "rows you have filled in on sheet Pieces"),
 ("Pieces: card says what the contract says", f'=IFERROR({n("Pieces","F","Right")}/B9,"")', "Right / marked"),
 ("Claims with no piece where one should exist", f'={n("No piece","E","Yes")}', "missed connections (the main error type of the earlier run)"),
]
for i, (a, b, c) in enumerate(lines, start=2):
    sm.append([a, b, c])
for r_ in (6, 7, 8, 10): sm[f"B{r_}"].number_format = "0.0%"
for row in sm.iter_rows(min_row=2):
    for c in row: c.font = F; c.alignment = wrap
sm["A13"] = "Mark every row yourself and write your name/date here:"; sm["A13"].font = Font(name="Arial", size=10, bold=True); sm["B13"].fill = YEL
out = base + "_human_check.xlsx"; wb.save(out); print("wrote", out, "|", st.max_row - 1, "statements,", pc.max_row - 1, "pieces,", no.max_row - 1, "rows without piece")
