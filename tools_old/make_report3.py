"""usage: make_report3.py CODE_DIR V10.json V11.json V12.json OUT.xlsx   (eval2.py outputs; the CURRENT verifier judges all three translations)
Optional files read if present: pattern.txt reasoning.txt demo_v11.json demo_v12.json replays_v12.out replays_v11.out in the same folder as V12.json."""
import sys, json, re, os, collections, statistics as S
code, f10, f11, f12, out = sys.argv[1:6]
sys.path.insert(0, code)
import a3_backtrans as B
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill, Alignment
from openpyxl.utils import get_column_letter
D = os.path.dirname(f12)
V = {n: {(r["id"], r["stmt"]): r for r in json.load(open(f))} for n, f in (("v10", f10), ("v11", f11), ("v12", f12))}
keys = list(V["v12"].keys())
BAD = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f]"); cl = lambda x: BAD.sub("", x) if isinstance(x, str) else x
OPAQUE = re.compile(r"\b(?:object|recipient|purpose|manner|time|place|source|scope|detail|definition|item)_((?:[A-Z][a-z0-9]+){5,})")
for n, d in V.items():                                   # ONE judge for every version
    for r in d.values():
        if r["translation"]:
            v = B.verify(r["quote"], r["translation"])
            r["j_verdict"] = v["verdict"] if r["status"] != "PARTIAL" else ("PARTIAL" if v["ok"] else "FAIL")
            r["j_issues"] = v["issues"]; r["j_lex"] = v["lexical_coverage"]; r["j_recon"] = v["reconstruction"]
        else:
            r["j_verdict"] = r["status"]; r["j_issues"] = r["issues"]; r["j_lex"] = None; r["j_recon"] = ""
        defined = set(re.findall(r"<(\S+)\s+<->", "\n".join(r["translation"])))
        r["opaque"] = sum(1 for m in OPAQUE.finditer("\n".join(l for l in r["translation"] if "<->" not in l)) if m.group(0) not in defined)
def metrics(d):
    rows = list(d.values()); st = collections.Counter(r["status"] for r in rows); vd = collections.Counter(r["j_verdict"] for r in rows)
    comp = [r for r in rows if r["translation"]]; ona = [r for r in rows if r["ona_ok"] is not None]
    lx = [r["j_lex"] for r in rows if r["j_lex"] is not None]
    rd = [B.readability(r["j_recon"]) for r in comp]
    return dict(n=len(rows), comp=len(comp), st=st, vd=vd, ona=f"{sum(1 for r in ona if r['ona_ok'])}/{len(ona)}",
                unread=sum(any(k == 'unreadable' for k, _ in r["j_issues"]) for r in comp), defs=sum(sum('<->' in l for l in r["translation"]) for r in rows),
                opaque=sum(r["opaque"] for r in rows), lex=S.mean(lx) if lx else 0, brackets=sum("[" in r["j_recon"] for r in comp),
                readable=f"{sum(1 for x in rd if x['readable'])}/{len(rd)}", sent=S.mean([x['mean_sentence_words'] for x in rd]) if rd else 0,
                issues=collections.Counter(k for r in rows for k, _ in r["j_issues"]))
M = {n: metrics(d) for n, d in V.items()}
same = [k for k in keys if V["v12"][k]["translation"] == V["v10"][k]["translation"]]
def rates(ks):
    h = [V["v12"][k] for k in ks if V["v12"][k]["human_old"] in ("yes", "no")]
    acc = [r for r in h if r["j_verdict"] == "PASS"]; rej = [r for r in h if r["j_verdict"] != "PASS"]
    hy = sum(r["human_old"] == "yes" for r in h); hn = len(h) - hy
    return len(h), hy, hn, sum(r["human_old"] == "no" for r in acc), sum(r["human_old"] == "yes" for r in rej)
hn_, hy_, hno, fa, fr = rates(same)
HDR = Font(name="Arial", bold=True, color="FFFFFF"); HF = PatternFill("solid", fgColor="1F3864"); HUM = PatternFill("solid", fgColor="FFF2CC"); BODY = Font(name="Arial", size=10)
def sheet(wb, title, head, rows, widths, human_from=None):
    ws = wb.create_sheet(title); ws.append(head)
    for c in ws[1]: c.font = HDR; c.fill = HF; c.alignment = Alignment(wrap_text=True, vertical="top")
    for r in rows: ws.append([cl(x) for x in r])
    for row in ws.iter_rows(min_row=2):
        for c in row:
            c.font = BODY; c.alignment = Alignment(wrap_text=True, vertical="top")
            if human_from and c.column >= human_from: c.fill = HUM
    for i, w in enumerate(widths, 1): ws.column_dimensions[get_column_letter(i)].width = w
    ws.freeze_panes = "B2"; return ws
wb = Workbook(); wb.remove(wb.active)
def rd(name):
    p = os.path.join(D, name)
    return open(p).read() if os.path.exists(p) else ""
rep = {}
for line in rd("replays_v12.out").splitlines():
    if "|" in line:
        cfg, st_, res = [x.strip() for x in line.split("|", 2)]
        m = re.search(r"new (\d+) / (\d+)", res); rep.setdefault(cfg, {})[st_.split("-")[-1]] = f"{m.group(1)}/{m.group(2)}" if m else "n/a"
pat = rd("pattern.txt"); rea = rd("reasoning.txt")
pc = re.search(r"CORRECT FORMS: (\d+/\d+)", pat); pm = re.search(r"detected (\d+/\d+); lexical-only baseline detected (\d+/\d+)", pat); rt = re.search(r"TESTS: (\d+/\d+)", rea)
ws = wb.create_sheet("Summary")
rows = [("v10 = previous-previous code, v11 = last delivery, v12 = this delivery. ONE judge (the current verifier) scores all three translations of the same 90 statements (fresh30).", "", "", ""),
 ("", "v10", "v11", "v12"),
 ("1. SYNTAX VALIDITY", "", "", ""),
 ("Statements with compiled Narsese", *[f"{M[n]['comp']}/{M[n]['n']}" for n in ("v10", "v11", "v12")]),
 ("Lines accepted by the LIVE ONA engine (no error, nothing dropped)", *[M[n]["ona"] for n in ("v10", "v11", "v12")]),
 ("Lines our own parser could not read back", *[M[n]["unread"] for n in ("v10", "v11", "v12")]),
 ("2. SEMANTIC FAITHFULNESS (automatic; a human must still confirm)", "", "", ""),
 ("Verifier PASS", *[M[n]["vd"]["PASS"] for n in ("v10", "v11", "v12")]),
 ("Verifier FAIL", *[M[n]["vd"]["FAIL"] for n in ("v10", "v11", "v12")]),
 ("PARTIAL (flagged: part not decomposed)", *[M[n]["vd"]["PARTIAL"] for n in ("v10", "v11", "v12")]),
 ("Explicit definition lines (structure written out)", *[M[n]["defs"] for n in ("v10", "v11", "v12")]),
 ("Opaque glued labels (5+ words in one atom, not defined)", *[M[n]["opaque"] for n in ("v10", "v11", "v12")]),
 ("Role / ownership / quantifier / group / condition-type errors found", *[sum(M[n]["issues"][k] for k in ("actor_role_error", "recipient_role_error", "source_role_error", "ownership_error", "quantifier_error", "action_group_error", "condition_type_error")) for n in ("v10", "v11", "v12")]),
 ("3. HUMAN READABILITY (automatic PROXY only; humans must rate: see the yellow columns)", "", "", ""),
 ("Read-backs containing '[...]' machine annotations", *[M[n]["brackets"] for n in ("v10", "v11", "v12")]),
 ("Read-backs passing the proxy (no raw tokens, sentences <= 45 words)", *[M[n]["readable"] for n in ("v10", "v11", "v12")]),
 ("Mean words per read-back sentence", *[round(M[n]["sent"], 1) for n in ("v10", "v11", "v12")]),
 ("4. COVERAGE", "", "", ""),
 ("COMPILED with no flag", *[M[n]["st"]["COMPILED"] for n in ("v10", "v11", "v12")]),
 ("PARTIAL (compiled, flagged)", *[M[n]["st"]["PARTIAL"] for n in ("v10", "v11", "v12")]),
 ("UNSUPPORTED (validation error)", *[M[n]["st"]["UNSUPPORTED"] for n in ("v10", "v11", "v12")]),
 ("NOT_TRANSLATED", *[M[n]["st"]["NOT_TRANSLATED"] for n in ("v10", "v11", "v12")]),
 ("Mean lexical coverage (words carried; NOT meaning)", *[round(M[n]["lex"], 3) for n in ("v10", "v11", "v12")]),
 ("5. REASONING ACCURACY: pure ONA vs hybrid (replays through the LIVE ONA engine with saved claim alignments; claims cannot be re-translated offline)", "", "", ""),
 ("Live ONA derivation tests (does each operator support its conclusion?)", "", "", rt.group(1) if rt else "n/a"),
 ("Gold regression (17 dev rows, whole == pieces 17/17)", "14/17", "14/17", "14/17")]
for cfg, per in rep.items():
    rows.append((f"{cfg}   [fresh30 / fresh45 / held45]", "", "", " / ".join(per.get(k, "n/a") for k in ("fresh30", "fresh45", "held45"))))
rows += [("v11 reference (ONA+alignment+assumed facts)", "", "23/30 / 30/45 / 32/45", ""),
 ("Pattern + mutation tests: correct forms verified and ONA-accepted", "", "", pc.group(1) if pc else ""),
 ("Mutations detected: full verifier vs lexical-only baseline", "", "", f"{pm.group(1)} vs {pm.group(2)}" if pm else ""),
 ("6/7. FALSE ACCEPTANCE / REJECTION vs your OLD marks (only rows whose Narsese is unchanged from the version you marked)", "", "", ""),
 ("Rows / human Yes / human No", "", "", f"{hn_} / {hy_} / {hno}"),
 ("False acceptance (verifier PASS but human No)", "", "", f"{fa}/{hno} = {fa/max(hno,1):.1%}"),
 ("False rejection (verifier not PASS but human Yes)", "", "", f"{fr}/{hy_} = {fr/max(hy_,1):.1%}"),
 ("Caveats", "The verifier was developed while looking at your marks and the independent review; tiny Yes sample. fresh30/45/held45 are NOT clean test sets any more. The AI-extraction prompt changes (rules 14-18) are untested live (no API key here): run a3_fresh_eval.py.", "", "")]
for r in rows: ws.append(list(r))
for row in ws.iter_rows():
    for c in row: c.font = BODY; c.alignment = Alignment(wrap_text=True, vertical="top")
for i, r in enumerate(rows, 1):
    if r[0][:2] in ("1.", "2.", "3.", "4.", "5.", "6/") or i == 2: 
        for c in ws[i]: c.font = Font(name="Arial", bold=True)
ws.column_dimensions["A"].width = 100
for c in "BCD": ws.column_dimensions[c].width = 30
# statements
rows = []
for k in keys:
    a, b, c = V["v10"][k], V["v11"][k], V["v12"][k]
    rows.append([f"{k[0]} S{k[1]}", c["quote"], "\n".join(a["translation"]), "\n".join(b["translation"]), "\n".join(c["translation"]), c["j_recon"], "\n".join(c["assumptions"]), c["status"], c["j_verdict"],
                 "\n".join(f"{x}: {y}" for x, y in c["j_issues"]), "\n".join(c["flags"]), "unchanged" if c["translation"] == b["translation"] else "CHANGED vs v11",
                 c["human_old"] + (" (marks the v10-era translation)" if c["translation"] != a["translation"] else " (translation unchanged: mark still applies)"), "", "", "", ""])
sheet(wb, "Statements", ["ID", "Original English", "v10 Narsese", "v11 Narsese", "v12 compiled Narsese (translation + definition lines)", "Reconstructed English (from v12 Narsese only)", "Assumptions for the ONA test (NOT part of the translation)",
    "Status", "Automated validation", "Identified errors", "Flags", "Changed vs v11?", "Old human mark (never edited)", "HUMAN: meaning preserved? (Y/N)", "HUMAN: Narsese readable? (Y/N)", "HUMAN: English natural? (Y/N)", "HUMAN notes"],
    rows, [12, 48, 45, 45, 60, 52, 38, 13, 13, 46, 42, 14, 24, 16, 16, 16, 28], human_from=14)
rows = []
for k in keys:
    b, c = V["v11"][k], V["v12"][k]
    if b["translation"] != c["translation"]:
        rows.append([f"{k[0]} S{k[1]}", c["quote"], "\n".join(b["translation"]), b["j_recon"], b["j_verdict"], "\n".join(c["translation"]), c["j_recon"], c["j_verdict"], "\n".join(f"{x}: {y}" for x, y in c["j_issues"]), "", "", ""])
sheet(wb, "Modified vs v11", ["ID", "Original English", "v11 Narsese", "v11 reconstructed English", "v11 validation (v12 judge)", "v12 Narsese", "v12 reconstructed English", "v12 validation", "v12 errors", "HUMAN: meaning preserved? (Y/N)", "HUMAN: readable? (Y/N)", "HUMAN notes"],
      rows, [12, 48, 50, 45, 12, 60, 52, 12, 45, 16, 14, 28], human_from=10)
# findings
d11, d12 = (json.loads(rd("demo_v11.json") or "{}"), json.loads(rd("demo_v12.json") or "{}"))
sheet(wb, "Review findings", ["Finding", "v11 behaviour", "v12 behaviour"], [[k, d11.get(k, ""), d12.get(k, "")] for k in d12], [42, 80, 80])
# remaining
EXPL = {"missing": "source words not carried (long clauses not decomposable)", "added": "Narsese says words the sentence lacks", "role_lost": "a named party is missing", "quantifier_error": "quantifier (all/any/each/some/no) missing or changed",
        "ownership_error": "owner of an item changed/missing", "recipient_role_error": "recipient role wrong", "actor_role_error": "actor role wrong", "exception_lost": "exception not shown", "number_time_lost": "number/duration not shown",
        "time_anchor_lost": "anchor lost", "scope_error": "clause outside its operator", "added_condition": "condition the sentence lacks", "undefined_handle": "structure-named label with no definition", "reversed": "modality reversed",
        "only_lost": "'only' not reflected", "whether_or_not_lost": "whether-or-not lost", "unsupported": "invented verb", "unmapped_actor": "actor not an ontology role", "time_relation_error": "from/after/before anchor wrong"}
sheet(wb, "Remaining errors", ["Error class", "v12 count (statement-issues)", "v11 count", "Meaning"], [[k, v, M["v11"]["issues"][k], EXPL.get(k, "")] for k, v in M["v12"]["issues"].most_common()], [28, 18, 12, 70])
# tests
tr = [[l] for l in pat.splitlines() if l.strip()] + [[""]] + [[l] for l in rea.splitlines() if l.strip()]
sheet(wb, "Tests (live)", ["Pattern / mutation tests, then live ONA reasoning tests (raw output)"], tr, [220])
wb.save(out); print("saved", out, len(keys), "rows")
