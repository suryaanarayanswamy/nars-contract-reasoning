"""usage: make_report2.py CODE_DIR OLD.json NEW.json OUT.xlsx   (OLD/NEW = eval2.py outputs)"""
import sys, json, re, collections, statistics as S
code, oldf, newf, out = sys.argv[1:5]
sys.path.insert(0, code)
import a3_backtrans as B
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill, Alignment
from openpyxl.utils import get_column_letter
old = {(r["id"], r["stmt"]): r for r in json.load(open(oldf))}
new = json.load(open(newf))
BAD = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f]")
cl = lambda x: BAD.sub("", x) if isinstance(x, str) else x
for r in list(old.values()) + new:
    v = B.verify(r["quote"], r["translation"]) if r["translation"] else None
    r["lex"] = v["lexical_coverage"] if v else None
    r["rd"] = B.readability(r["recon"]) if r["recon"] else None
def lines(x): return "\n".join(x)
def issues(r): return "\n".join(f"{k}: {d}" for k, d in r["issues"])
HDR = Font(name="Arial", bold=True, color="FFFFFF"); HF = PatternFill("solid", fgColor="1F3864")
HUM = PatternFill("solid", fgColor="FFF2CC"); BODY = Font(name="Arial", size=10)
def sheet(wb, title, head, rows, widths, human_cols=()):
    ws = wb.create_sheet(title); ws.append(head)
    for c in ws[1]:
        c.font = HDR; c.fill = HF; c.alignment = Alignment(wrap_text=True, vertical="top")
    for r in rows: ws.append([cl(x) for x in r])
    for row in ws.iter_rows(min_row=2):
        for c in row:
            c.font = BODY; c.alignment = Alignment(wrap_text=True, vertical="top")
            if c.column in human_cols: c.fill = HUM
    for i, w in enumerate(widths, 1): ws.column_dimensions[get_column_letter(i)].width = w
    ws.freeze_panes = "B2"; return ws
wb = Workbook(); wb.remove(wb.active)
# ---- summary metrics
def m(rows):
    n = len(rows); comp = [r for r in rows if r["translation"]]
    st = collections.Counter(r["status"] for r in rows); vd = collections.Counter(r["verdict"] for r in rows)
    ona = [r for r in rows if r["ona_ok"] is not None]
    lx = [r["lex"] for r in rows if r["lex"] is not None]; rd = [r for r in rows if r["rd"]]
    return dict(n=n, compiled=len(comp), st=st, vd=vd, ona_ok=sum(1 for r in ona if r["ona_ok"]), ona_n=len(ona), lex=S.mean(lx) if lx else 0,
                readable=sum(1 for r in rd if r["rd"]["readable"]), rd_n=len(rd), clean=st["COMPILED"])
O, N = m(list(old.values())), m(new)
same = [r for r in new if r["translation"] == old[(r["id"], r["stmt"])]["translation"]]
def rates(rows):
    h = [r for r in rows if r["human_old"] in ("yes", "no")]
    acc = [r for r in h if r["verdict"] == "PASS"]; rej = [r for r in h if r["verdict"] != "PASS"]
    hy = sum(r["human_old"] == "yes" for r in h); hn = len(h) - hy
    return len(h), hy, hn, sum(r["human_old"] == "no" for r in acc), sum(r["human_old"] == "yes" for r in rej), len(acc), len(rej)
hn_, hy_, hno, fa, fr, na, nr = rates(same)
ws = wb.create_sheet("Summary")
S_ = [("Five metrics, reported independently (90 statements of the fresh30 sample; 'old' = v10 code, 'new' = v11 structured decomposition; same new verifier applied to both)", "", ""),
 ("", "OLD (v10)", "NEW (v11)"),
 ("1. SYNTAX VALIDITY", "", ""),
 ("Statements with any Narsese compiled", f"{O['compiled']}/{O['n']}", f"{N['compiled']}/{N['n']}"),
 ("Statements whose lines the LIVE ONA engine accepted (no error, nothing dropped)", f"{O['ona_ok']}/{O['ona_n']}", f"{N['ona_ok']}/{N['ona_n']}"),
 ("2. SEMANTIC FAITHFULNESS (automatic verifier; NOT a substitute for the human columns)", "", ""),
 ("Verifier PASS", O["vd"]["PASS"], N["vd"]["PASS"]),
 ("Verifier FAIL (issues named per row)", O["vd"]["FAIL"], N["vd"]["FAIL"]),
 ("PARTIAL (verifier OK but some slot not decomposed: flagged, not accepted)", O["vd"]["PARTIAL"], N["vd"]["PARTIAL"]),
 ("UNSUPPORTED (validation error, e.g. verb not in the sentence)", O["vd"]["UNSUPPORTED"], N["vd"]["UNSUPPORTED"]),
 ("NOT_TRANSLATED", O["vd"]["NOT_TRANSLATED"], N["vd"]["NOT_TRANSLATED"]),
 ("3. HUMAN READABILITY (automatic PROXY only: no raw machine tokens, sentences <= 45 words; a person must rate it)", "", ""),
 ("Read-backs passing the proxy", f"{O['readable']}/{O['rd_n']}", f"{N['readable']}/{N['rd_n']}"),
 ("4. COVERAGE", "", ""),
 ("Fully compiled with no flag (COMPILED)", O["clean"], N["clean"]),
 ("Compiled but flagged PARTIAL", O["st"]["PARTIAL"], N["st"]["PARTIAL"]),
 ("Not translated at all", O["st"]["NOT_TRANSLATED"], N["st"]["NOT_TRANSLATED"]),
 ("Mean lexical coverage (share of source content words carried; NOT meaning)", round(O["lex"], 3), round(N["lex"], 3)),
 ("5. REASONING ACCURACY (live ONA, saved alignments/hypotheses reused; claims cannot be re-translated offline)", "", ""),
 ("fresh30 (30 rows)", "23/30", "23/30"), ("fresh45 (45 rows)", "30/45", "30/45"), ("held45 (45 rows)", "32/45", "32/45"),
 ("Gold regression (17 hand-written dev rows; whole == pieces on 17/17)", "14/17", "14/17"),
 ("6/7. FALSE ACCEPTANCE / FALSE REJECTION vs the user's OLD marks (only rows whose Narsese is UNCHANGED, so the old mark still applies)", "", ""),
 ("Rows used / human Yes / human No", f"{hn_} / {hy_} / {hno}", ""),
 ("False acceptance (verifier PASS but human No)", f"{fa}/{hno} = {fa/max(hno,1):.1%}", ""),
 ("False rejection (verifier not-PASS but human Yes)", f"{fr}/{hy_} = {fr/max(hy_,1):.1%}", "(both rejected rows are PARTIAL = deliberately flagged)"),
 ("Caveat", "The verifier rules were developed while looking at these marks, so these rates are optimistic; 5 human-Yes rows is a tiny sample. The 43 changed rows (and the 19 newly translated ones) need NEW human marks (yellow columns).", "")]
for r in S_: ws.append(list(r))
for row in ws.iter_rows():
    for c in row: c.font = BODY; c.alignment = Alignment(wrap_text=True, vertical="top")
for r in (1, 3, 6, 12, 14, 19, 25):
    for c in ws[r]: c.font = Font(name="Arial", bold=True)
ws.column_dimensions["A"].width = 95; ws.column_dimensions["B"].width = 26; ws.column_dimensions["C"].width = 34
# ---- statements
rows = []
for r in new:
    o = old[(r["id"], r["stmt"])]; ch = "unchanged" if o["translation"] == r["translation"] else "CHANGED"
    asm = [a for a in r["assumptions"]]
    rows.append([f"{r['id']} S{r['stmt']}", r["quote"], lines(o["translation"]), lines(r["translation"]), lines(asm), r["recon"], r["status"], r["verdict"], issues(r), "\n".join(r["flags"]), ch,
                 o["human_old"] + (" (applies to OLD translation)" if ch == "CHANGED" else ""), "", "", ""])
sheet(wb, "Statements", ["ID", "Original English", "Old Narsese (v10)", "New compiled Narsese (translation + definition lines)", "Assumptions added for the ONA test (NOT part of the translation)", "Reconstructed English (from the new Narsese only)",
      "Status", "Automated validation", "Identified errors", "Flags (partial / context-only)", "Translation changed?", "Old human mark (never edited)", "NEW human: meaning preserved? (Y/N)", "NEW human: readable? (Y/N)", "NEW human: notes"],
      rows, [14, 50, 50, 60, 40, 55, 14, 14, 50, 45, 12, 18, 16, 14, 30], human_cols=(13, 14, 15))
# ---- modified
rows = []
for r in new:
    o = old[(r["id"], r["stmt"])]
    if o["translation"] != r["translation"]:
        rows.append([f"{r['id']} S{r['stmt']}", r["quote"], lines(o["translation"]), o["recon"], o["verdict"], lines(r["translation"]), r["recon"], r["verdict"], issues(r), "", "", ""])
sheet(wb, "Modified translations", ["ID", "Original English", "Old Narsese", "Old reconstructed English", "Old validation", "New Narsese", "New reconstructed English", "New validation", "New errors", "Human: meaning preserved? (Y/N)", "Human: readable? (Y/N)", "Human notes"],
      rows, [14, 50, 50, 45, 12, 60, 55, 12, 50, 16, 14, 30], human_cols=(10, 11, 12))
# ---- remaining
cnt = collections.Counter(k for r in new for k, _ in r["issues"])
EXPL = {"missing": "words of the sentence not carried (long clauses not decomposable yet)", "added": "Narsese says words the sentence does not", "role_lost": "a named party is not in the Narsese",
        "exception_lost": "exception/other-than not shown", "number_time_lost": "number/duration not shown", "time_anchor_lost": "the 'from/after X' anchor lost", "scope_error": "a clause sits outside the operator that should contain it",
        "added_condition": "a condition attached that the sentence lacks", "quantifier_error": "some/any/all wrong", "undefined_handle": "label claims a structure but nothing defines it", "reversed": "modality reversed",
        "only_lost": "'only' not reflected", "whether_or_not_lost": "whether-or-not not reflected", "unsupported": "invented verb / not grounded in the sentence", "unmapped_actor": "actor not an ontology role"}
rows = [[k, v, EXPL.get(k, "")] for k, v in cnt.most_common()]
rows += [["PARTIAL flags (slot not decomposed)", sum(1 for r in new if r["status"] == "PARTIAL"), "slot text too long/complex for the deterministic decomposer; the old short label is kept and FLAGGED"]]
sheet(wb, "Remaining errors", ["Error class", "Count (statements x issues)", "Meaning / next step"], rows, [34, 18, 90])
wb.save(out); print("saved", out, "rows", len(new), "modified", sum(1 for r in new if old[(r['id'], r['stmt'])]['translation'] != r['translation']))
