"""Builds translation_v15_evaluation.xlsx from IDENTICAL saved extractions: previous (frozen v14) vs improved (v15) Narsese, with the reconstructed meaning,
the automatic semantic differences and EMPTY human-evaluation columns.   python3 make_v15_workbook.py held_v14_results.json holdout_v14.json replay_v15.json OUT.xlsx"""
import json, re, sys, collections
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
from openpyxl.utils import get_column_letter
src, evf, v15f, outf = sys.argv[1:5]
old = json.load(open(src))[0]; evid = {x["id"]: x["evidence"] for x in json.load(open(evf))}
new = json.load(open(v15f)); N, UNS = new["statements"], new["unsupported"]
for _s in list(old["statements"]) + N:
    _s.setdefault("recon", ""); _s.setdefault("issues", []); _s.setdefault("lines", []); _s.setdefault("flags", [])
O = {(s["id"], s["stmt"]): s for s in old["statements"]}
Nn = {(s["id"], s.get("orig_stmt", s["stmt"])): s for s in N}
U = {(u["id"], u["stmt"]): u for u in UNS}
REL = {"actor_role_error", "recipient_role_error", "source_role_error", "ownership_error", "quantifier_error", "quantifier_lost", "action_group_error", "condition_type_error", "time_relation_error", "scope_error", "list_operator_error", "reversed", "only_lost", "exception_lost", "exception_operand_lost", "added_condition", "added_exception", "role_lost", "whether_or_not_lost"}

def kind(i): return i.split(":")[0]
def words_kept(lines):
    out = []
    for l in lines or []:
        if "(*, Words," in l: out.append(" ".join(re.findall(r"\b[a-z][a-z0-9]*\b", l.split("(*, Words,", 1)[1])))
    return " | ".join(out)
def final_status(s):
    if s is None: return "UNSUPPORTED (removed: not stated by the sentence)"
    if s["verdict"] == "PASS": return "PASS (automatic check only)"
    if s["verdict"] == "PARTIAL": return "PARTIAL (structure not analysed; exact words kept)"
    if s["verdict"] == "NOT_TRANSLATED": return "UNSUPPORTED (not translated)"
    return "UNSUPPORTED (verifier found semantic loss/error: needs human review)"
def diff_note(a, b):
    if b is None: return "removed from the knowledge base and recorded as unsupported"
    ia, ib = {kind(i) for i in (a or {}).get("issues", [])}, {kind(i) for i in b["issues"]}
    bits = []
    if ia - ib: bits.append("no longer reported: " + ", ".join(sorted(ia - ib)))
    if ib - ia: bits.append("newly reported: " + ", ".join(sorted(ib - ia)))
    wk = words_kept(b["lines"])
    if wk: bits.append("words kept un-analysed (flagged PARTIAL)")
    return "; ".join(bits) or "same findings"

# ---- statistics on identical extractions
def summ(S):
    st = [s["stats"] for s in S if s.get("stats")]
    cnt = collections.Counter(s["verdict"] for s in S)
    und = sum(1 for s in S for i in s["issues"] if kind(i) == "undefined_handle")
    rel = sum(1 for s in S if any(kind(i) in REL for i in s["issues"]))
    return {"statements in the knowledge base": len(S), "automatic PASS (not human-verified)": cnt["PASS"], "PARTIAL accepted by the checker (words kept)": cnt["PARTIAL"],
            "FAIL (semantic loss or error reported)": cnt["FAIL"], "not translated": cnt["NOT_TRANSLATED"],
            "accepted by live ONA (nothing dropped)": sum(bool(s.get("ona_ok")) for s in S), "Narsese lines that do not parse": sum(x["invalid_lines"] for x in st),
            "lines above ONA's 128-slot limit (silently dropped by ONA)": sum(1 for x in st if x["max_slots"] > 128), "largest line (slots)": max(x["max_slots"] for x in st),
            "opaque atoms of 3+ words": sum(x["opaque_atoms_3plus_words"] for x in st), "opaque atoms of 4+ words": sum(x["opaque_atoms_4plus_words"] for x in st),
            "undefined structure handles": und, "definition lines": sum(x["definition_lines"] for x in st),
            "mean line length (characters)": round(sum(x["avg_chars"] for x in st) / len(st), 1), "longest line (characters)": max(x["max_chars"] for x in st),
            "deepest nesting": max(x["max_depth"] for x in st), "statements with a relationship fault reported": rel}
SA, SB = summ(old["statements"]), summ(N)

wb = Workbook(); thin = Side(style="thin", color="BBBBBB"); B = Border(left=thin, right=thin, top=thin, bottom=thin)
HDR = PatternFill("solid", fgColor="1F3864"); HUM = PatternFill("solid", fgColor="FFF2CC"); F = "Arial"
def sheet(name, header, rows, widths, human_from=None, wrap=True):
    ws = wb.create_sheet(name); ws.append(header)
    from openpyxl.cell.cell import ILLEGAL_CHARACTERS_RE
    clean = lambda v: ILLEGAL_CHARACTERS_RE.sub("", v) if isinstance(v, str) else v
    for r in rows: ws.append([clean(v) for v in r])
    for c in ws[1]: c.font = Font(name=F, bold=True, color="FFFFFF"); c.fill = HDR; c.alignment = Alignment(wrap_text=True, vertical="center"); c.border = B
    for row in ws.iter_rows(min_row=2):
        for c in row: c.font = Font(name=F, size=9); c.alignment = Alignment(wrap_text=wrap, vertical="top"); c.border = B
    for i, w in enumerate(widths, 1): ws.column_dimensions[get_column_letter(i)].width = w
    if human_from:
        for row in ws.iter_rows(min_row=1):
            for c in row[human_from - 1:]:
                if c.row > 1: c.fill = HUM
    ws.freeze_panes = "A2"; return ws

# ---- Read me
ws = wb.active; ws.title = "Read me"
txt = [("v15 translation evaluation: previous (frozen v14) vs improved (v15) Narsese on IDENTICAL saved extractions", True),
 ("What this is. The 157 statements of the frozen v14 held-out run (57 claims, 28 ContractNLI test documents) were NOT re-extracted. Their saved extraction frames were run through the v15 validator, compiler and back-translation checker. So differences come only from the compiler/checker, never from a different LLM answer.", False),
 ("What it is not. (1) No new LLM extraction was run (no API key in this environment), so prompt a6.0 rules and extraction-stage faults are untouched. (2) These 57 claims influenced the v15 fixes, so they are now a DEVELOPMENT set: no accuracy claim is made from them. (3) A new untouched sample must be built and run by you (see the report). (4) 'Automatic PASS' means the checker found no fault, not that a person agrees. (5) The audit sheet is an AI review by Claude, not human annotation.", False),
 ("Final status policy (conservative). PASS = no fault found by the checker. PARTIAL = part of a phrase was not analysed, its exact words are kept in a defined word list and nothing is silently dropped. UNSUPPORTED = the checker reports semantic loss or error, or the statement was not stated by the sentence: do NOT rely on it until a person reviews it.", False),
 ("Human columns (yellow) are empty on purpose. Fill them; the workbook never pre-fills a human judgment.", False),
 ("Frozen v14 code is kept unchanged in releases/frozen_v14.zip and its results in results_v14/.", False)]
for i, (t, b) in enumerate(txt, 1):
    c = ws.cell(row=i, column=1, value=t); c.font = Font(name=F, bold=b, size=12 if b else 10); c.alignment = Alignment(wrap_text=True, vertical="top")
ws.column_dimensions["A"].width = 140
for i in range(2, 7): ws.row_dimensions[i].height = 62

# ---- Summary
sheet("Summary", ["Measure (identical saved extractions)", "Previous (frozen v14)", "Improved (v15)"], [[k, SA[k], SB[k]] for k in SA] +
      [["statements removed as unsupported (recorded, not silently dropped)", 0, len(UNS)]], [70, 22, 22])

# ---- Statements
rows = []
for (i, k), a in sorted(O.items(), key=lambda x: (int(x[0][0].split("_")[1]), x[0][1])):
    b = Nn.get((i, k)); u = U.get((i, k))
    rows.append([i, k, a["quote"], "\n".join(a["lines"] or []), "\n".join(b["lines"]) if b else "(removed)", (b["recon"] if b else "") or "",
                 a["verdict"], b["verdict"] if b else "UNSUPPORTED", final_status(b if b else None), "; ".join(b["issues"]) if b else (u["reason"] if u else ""),
                 diff_note(a, b), words_kept(b["lines"]) if b else "", "", "", ""])
ws = sheet("Statements", ["Claim row", "Stmt", "Original sentence (source span)", "Previous Narsese (v14)", "Improved Narsese (v15)", "Reconstructed meaning (v15, from the Narsese only)",
           "Previous verdict", "Improved verdict", "Final status", "Identified semantic differences / checker findings (v15, automatic)", "Change from v14",
           "Words kept un-analysed", "HUMAN: meaning fully preserved? (Y/N)", "HUMAN: Narsese readable? (Y/N)", "HUMAN notes"], rows,
           [9, 6, 48, 60, 60, 48, 11, 11, 26, 50, 36, 36, 16, 14, 30], human_from=13)
ws.auto_filter.ref = ws.dimensions

# ---- Audit by Claude of the v14 sample, then of every v15 PASS
AUD = [
 ("ho_0", 0, "FAIL", "MIXED", "extraction + compiler", "Exception 'except for references or summaries in minutes' is in the contract (clause continues past the quote): verifier false alarm. Genuine: 'all' and 'based on the information...' were glued into an opaque label."),
 ("ho_0", 1, "FAIL", "GENUINE (invented)", "extraction", "The participle 'prepared by' was turned into a permission 'receiving party may prepare ...': an invented right."),
 ("ho_19", 1, "PASS", "OK (minor)", "-", "'Upon receipt' is written as a condition rather than a time anchor; meaning kept."),
 ("ho_23", 4, "PASS", "FALSE PASS", "compiler", "'their benefit' was resolved to the Receiving Party's benefit and 'others' was lost. Fixed in v15: 'their' is never guessed."),
 ("ho_40", 0, "PASS", "OK", "-", ""),
 ("ho_33", 0, "FAIL", "GENUINE", "extraction + representation", "A definition ('means all nonpublic information ... disclosed by ...') was compiled as 'Agreement includes definition term': the definition content is lost. Not fixed: no definition operator."),
 ("ho_14", 1, "FAIL", "GENUINE + false alarm", "compiler", "'until terminated by written notice from either party' left an undefined handle (silent loss). Fixed: exact words kept. 'continue' was a verifier false alarm (fixed)."),
 ("ho_38", 1, "FAIL", "GENUINE", "extraction", "Noun phrase 'failure to return or destroy' was read as a prohibition on returning/destroying: reversed meaning. Not fixed (extraction)."),
 ("ho_4", 3, "FAIL", "MIXED", "extraction + verifier", "'however', 'entitled' are false alarms (fixed). Genuine: 'in connection with legal or statutory requirements' lost (v15 keeps the words)."),
 ("ho_6", 2, "FAIL", "GENUINE", "extraction", "Carve-out 'does not include information which Investor can demonstrate has been independently developed' was read as a PERMISSION to develop information. Not fixed (extraction)."),
 ("ho_53", 3, "FAIL", "GENUINE", "compiler", "Long label truncated 'PCII Program Manager's designee'; 'any' dropped. Fixed in v15: all words kept."),
 ("ho_8", 2, "FAIL", "MIXED", "verifier + extraction", "The 'unless ... required by law' exception belongs to the same sentence but lies after the quote (false 'added'); fixed by comparing with the carried spans. Genuine: partial list scope."),
 ("ho_36", 3, "FAIL", "GENUINE", "extraction + compiler", "'shall not be deemed to grant' (effect of the agreement) became a prohibition on both parties; \"other party's\" owner lost. v15 keeps the words of the owner phrase; modality error remains (extraction)."),
 ("ho_5", 0, "FAIL", "MIXED", "verifier + compiler", "Exception 'except to the extent ... required by law' is in the sentence (false alarm, fixed). Genuine: undefined handle 'manner_InConfidence' and lost 'any'."),
 ("ho_51", 3, "FAIL", "GENUINE", "compiler", "A dictionary {'role','name'} was stringified into the atom 'RoleDisclosingpartyName'. Fixed in v15."),
 ("ho_20", 0, "FAIL", "MIXED", "verifier", "The 'except to ... employees who need to know' exception is in the same sentence after the quote (false alarm, fixed). 'any third parties' scope partial."),
 ("ho_4", 0, "FAIL", "GENUINE", "compiler", "'at any time up to six (6) months after the termination or expiry' was garbled ('time up six months') because '(6)' blocked the time parser and 'or' was glued. Fixed in v15 for the parenthetical; 'termination or expiry' is kept as words."),
 ("ho_8", 0, "FAIL", "GENUINE", "compiler", "'among its Representatives' was lost."),
 ("ho_7", 0, "PASS", "QUESTIONABLE (v15 PASS)", "extraction", "'this Agreement grants only limited rights' became 'may grant limited rights': a statement of fact read as a permission. The checker passes it. Needs a human."),
 ("ho_42", 0, "PASS", "QUESTIONABLE (v15 PASS)", "extraction", "A definition is read back as 'includes any information regarding the definition ...': relations garbled although the words are present."),
]
vs = {(r[0], r[1]): r for r in AUD}
arows = []
for i, k, v14v, cls, stage, note in AUD:
    b = Nn.get((i, k)); a = O.get((i, k))
    arows.append([i, k, (a or b)["quote"][:300] if (a or b) else "", a["verdict"] if a else "", b["verdict"] if b else "UNSUPPORTED", cls, stage, note, "", ""])
sheet("Audit (AI review)", ["Claim row", "Stmt", "Source span", "v14 verdict", "v15 verdict", "AI classification", "Stage of the fault", "Reasoning", "HUMAN agrees? (Y/N)", "HUMAN notes"],
      arows, [9, 6, 50, 11, 11, 24, 24, 80, 14, 30], human_from=9)

# ---- Causes
mk = lambda k: (SA[k], SB[k])
causes = [
 ["Phrase not analysed was glued into an opaque label that dropped words (truncated at 4 content words, 'or'/'and' lost)", "compiler", f"opaque atoms of 3+ words {SA['opaque atoms of 3+ words']} -> {SB['opaque atoms of 3+ words']}", "FIXED generically: Words/Seq defined word list; nothing dropped; still flagged PARTIAL"],
 ["Lines longer than ONA's 128-slot limit were silently dropped by ONA (action-group definitions)", "compiler", f"lines over the limit {SA['lines above ONA' + chr(39) + 's 128-slot limit (silently dropped by ONA)']} -> {SB['lines above ONA' + chr(39) + 's 128-slot limit (silently dropped by ONA)']}", "FIXED: group definitions are split into short lines"],
 ["Handles named a structure but no line defined them", "compiler", f"undefined handles {SA['undefined structure handles']} -> {SB['undefined structure handles']}", "FIXED for phrases and clauses; a few op-like prefixes remain (verifier naming false alarm)"],
 ["'six (6) months' blocked the time parser; 'up to N months after X' unsupported", "compiler", "durations written with a repeated numeral", "FIXED generically"],
 ["'their' resolved to the Receiving Party (wrong owner)", "compiler", "false PASS found in audit", "FIXED: never guessed"],
 ["Dictionary roles stringified into atoms", "compiler", "1 clause in the sample", "FIXED"],
 ["Exception clause of the same sentence lies after the quote: reported as 'added'", "verifier", f"'added' findings", "FIXED: compare with the quote plus the carried spans found verbatim in the passage"],
 ["Modal/discourse words (entitled, however, continue, deemed, attest) reported as missing", "verifier", "'missing' findings", "FIXED: lexicon"],
 ["Inferred statements whose modal is not a modal ('prepared by', 'means', 'obtained')", "extraction", f"{len(UNS)} statements", "FIXED: removed and RECORDED as unsupported"],
 ["Definition sentences ('X means ...') compiled as 'Agreement includes definition'", "representation", "ho_33, ho_16, ho_26, ho_42", "OPEN: needs a definition operator; reported as UNSUPPORTED"],
 ["Carve-outs ('does not include information which ...') read as permissions; nominal 'failure to' read as prohibition; 'not deemed to grant' as prohibition", "extraction", "audit: ho_6, ho_38, ho_36", "OPEN: prompt rules only; not testable without the API"],
 ["A statement of fact read as a permission and passed by the checker", "verifier", "ho_7#0 (audit)", "OPEN"],
]
sheet("Causes of meaning loss", ["Cause", "Stage", "Evidence", "Status in v15"], causes, [70, 18, 48, 60])

# ---- Unsupported (removed)
sheet("Unsupported (removed)", ["Claim row", "Stmt", "Modal words", "Source span", "Reason"], [[u["id"], u["stmt"], u["force_text"], u["quote"][:300], u["reason"]] for u in UNS], [9, 6, 22, 70, 70])
wb.save(outf); print("saved", outf, "| statements", len(rows), "| removed", len(UNS)); print(json.dumps({"previous": SA, "improved": SB}, indent=1))
