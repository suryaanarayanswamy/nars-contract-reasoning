"""ORACLE EXPERIMENT: what can the compiler + verifier do when the extraction is CORRECT?
Each case is a contract sentence plus the statement form a careful extraction should produce (hand-written, so no LLM is involved).
The form goes through the same code as a live run: validate -> compile -> read back from the Narsese only -> verify -> real ONA syntax check.
 - oracle PASS  = the failure of a live run on that sentence is an EXTRACTION failure (the AI form was wrong or incomplete)
 - oracle FAIL  = the compiler / representation / verifier cannot yet express it  (a code failure, independent of the LLM)
usage: python3 a3_oracle.py [out.json]      (needs ONA_PATH; no API key)"""
import copy, json, sys, os
import a3_core as K, a3_backtrans as B, a2_ona as O
from a3_pattern_tests import stmt, DUMMY

R, D_ = ("ReceivingParty", "the Receiving Party"), ("DisclosingParty", "the Disclosing Party")
def C(text, atom, agent, verb, obj=""):
    return {"text": text, "atom": atom, "frame": {k: v for k, v in (("agent", agent), ("verb", verb), ("object", obj)) if v}}
def S(*a, **k): return stmt(*a, **k)

def _three(s):
    for v in ("reproduce", "distribute"):
        a = copy.deepcopy(s["acts"][0]); a["verb"] = a["verb_text"] = v; s["acts"].append(a)
    return s

CASES = [
 ("u12 'only if ... consents in writing'", S("The Receiving Party may disclose the Confidential Information only if the Disclosing Party consents in writing.", "permission", "may", *R, "disclose", "the Confidential Information",
    conds=[C("only if the Disclosing Party consents in writing", "DisclosingPartyConsent", "the Disclosing Party", "consents", "")]) ),
 ("u16 survival with period", dict(S("The obligations of confidentiality shall survive for a period of five years from the date of disclosure.", "survival", "shall survive", "BothParties", "The obligations of confidentiality", "survive", ""),
    details=[{"slot": "time", "text": "for a period of five years from the date of disclosure", "term": "FiveYears"}])),
 ("u22 'each party ... the other party's'", S("Each party shall use reasonable efforts to keep the other party's Confidential Information secret.", "obligation", "shall", "BothParties", "Each party", "use", "reasonable efforts", {"purpose": {"text": "to keep the other party's Confidential Information secret", "term": "KeepSecret"}})),
 ("u26 'within N days after receiving a request from X'", S("The Receiving Party shall destroy the Confidential Information within ten business days after receiving a written request from the Disclosing Party.", "obligation", "shall", *R, "destroy", "the Confidential Information",
    {"time": {"text": "within ten business days after receiving a written request from the Disclosing Party", "term": "TenBusinessDays"}})),
 ("u29 'provided that each ... at least as protective'", S("The Receiving Party may disclose the Confidential Information to its affiliates, provided that each affiliate is bound by obligations at least as protective as this Agreement.", "permission", "may", *R, "disclose", "the Confidential Information",
    {"recipient": {"text": "to its affiliates", "term": "Affiliates"}}, conds=[C("provided that each affiliate is bound by obligations at least as protective as this Agreement", "AffiliateBound", "each affiliate", "is bound by", "obligations at least as protective as this Agreement")])),
 ("u36 'at the Disclosing Party's request ... within seven days'", S("The Receiving Party shall, at the Disclosing Party's request, return all copies of the Confidential Information within seven days.", "obligation", "shall", *R, "return", "all copies of the Confidential Information",
    {"time": {"text": "within seven days", "term": "SevenDays"}}, conds=[C("at the Disclosing Party's request", "DisclosingPartyRequest", "the Disclosing Party", "requests", "")])),
 ("u21 'to any person other than its Representatives'", S("The Receiving Party shall not disclose the Disclosing Party's Confidential Information to any person other than the Receiving Party's Representatives.", "prohibition", "shall not", *R, "disclose", "the Disclosing Party's Confidential Information",
    {"recipient": {"text": "to any person other than the Receiving Party's Representatives", "term": "OtherThanRepresentatives"}})),
 ("u28 'nothing ... prevent ... to the extent required'", S("Nothing in this Agreement shall prevent the Receiving Party from disclosing Confidential Information to the extent required by court order.", "permission", "may", *R, "disclose", "Confidential Information", vtext="disclosing", slots=None,
    conds=[C("to the extent required by court order", "RequiredByCourtOrder", "court order", "requires", "the disclosure")])),
 ("u33 'not obliged to return ...'", S("The Receiving Party shall not be obliged to return Confidential Information stored in routine backups.", "no_duty", "shall not be obliged to", *R, "return", "Confidential Information stored in routine backups")),
 ("u32 'may require X to return'", S("The Disclosing Party may require the Receiving Party to return the Confidential Information at any time.", "permission", "may", *D_, "require", "the Receiving Party to return the Confidential Information", {"time": {"text": "at any time", "term": "AtAnyTime"}})),
 ("u06 'only as authorised'", _three(S("The Receiving Party shall copy, reproduce and distribute the Confidential Information only as authorised.", "prohibition", "shall", *R, "copy", "the Confidential Information", {"manner": {"text": "only as authorised", "term": "OtherThanAuthorised"}}))),
 ("u34 'neither party ... any third party'", S("Neither party shall disclose the terms of this Agreement to any third party.", "prohibition", "shall not", "BothParties", "Neither party", "disclose", "the terms of this Agreement", {"recipient": {"text": "to any third party", "term": "ThirdParty"}})),
 ("u23 'Recipient shall not remove any proprietary notices'", S("The Recipient shall not remove any proprietary notices from the Confidential Information.", "prohibition", "shall not", *R, "remove", "any proprietary notices", {"source": {"text": "from the Confidential Information", "term": "ConfidentialInformation"}})),
]

def run(case):
    name, s = case
    s = copy.deepcopy(s)
    if s.get("force") == "survival": s["acts"] = []
    v = K.validate_statement(s)
    if not v or not v[0]:
        return {"case": name, "ok": False, "stage": "validate", "why": str(v[1] if v else "?")[:200]}
    st = v[0]
    units = [u for u in K.flatten([st]) if u["stmt"] == 0]
    for u in units: u["relation"], u["why"] = "unrelated", ""
    base, extra = K.compile_units(units, DUMMY)
    seen, lines = set(), []
    for l, _ in base:
        if l not in seen: seen.add(l); lines.append(l)
    ver = B.verify(s["quote"], lines)
    try: ona_ok = O.check_syntax(lines) if hasattr(O, "check_syntax") else True
    except Exception as e: ona_ok = False
    partial = [n for a in st["acts"] for sl in list(a["slots"].values()) + [a["object"]] for n in sl.get("partial_notes", []) if sl.get("partial")]
    return {"case": name, "ok": ver["verdict"] == "PASS" and not partial, "verdict": ver["verdict"], "issues": [f"{k}: {d}" for k, d in ver["issues"]],
            "partial": partial, "readback": ver["reconstruction"], "narsese": lines, "ona_ok": ona_ok}

if __name__ == "__main__":
    res = [run(c) for c in CASES]
    for r in res:
        print(("PASS " if r["ok"] else "FAIL ") + r["case"]); 
        if not r["ok"]: print("      ", r.get("stage", ""), r.get("issues") or r.get("why"), r.get("partial") or "")
        print("      read-back:", (r.get("readback") or "")[:230])
    print(f"\nORACLE: compiler+verifier handle {sum(r['ok'] for r in res)}/{len(res)} correct extractions")
    if len(sys.argv) > 1: json.dump(res, open(sys.argv[1], "w"), indent=1)


# ---------------------------------------------------------------- mutation tests on the NEW structures (conditions, events, comparatives, survival, counterparty)
import re
def _sub(pat, rep): return lambda ls: [re.sub(pat, rep, l) for l in ls]
def _drop(pat): return lambda ls: [l for l in ls if not re.search(pat, l)]
MUTS = {
 "u12 'in writing'": [("manner 'In Writing' removed", _sub(r"\(\*, In, Writing\)", "Unspecified")), ("necessary -> sufficient", lambda ls: [re.sub(r"^<(<.*? --> Permitted>) ==> (<.*? --> Holds>)>\.$", r"<\2 ==> \1>.", l) for l in ls if "(--," not in l])],
 "u16 survival with period": [("period 5 -> 10", _sub(r"\(\*, 5, Year\)", "(*, 10, Year)")), ("'From' anchor -> 'Before'", _sub(r"\(\*, From,", "(*, Before,")), ("period definition deleted", _drop(r"time_Period"))],
 "u22 'each party ... the other party's'": [("other party -> own party", _sub(r"OtherParty|DisclosingParty", "ReceivingParty")), ("secret complement removed", _sub(r"\(\*, Qualified, \(\*, Secret, ", "(*, Qualified, (*, Open, "))],
 "u26 'within N days after receiving a request from X'": [("After -> Before", _sub(r"\(\*, After,", "(*, Before,")), ("source party swapped", _sub(r"\(\*, From, DisclosingParty\)", "(*, From, ReceivingParty)")), ("duration 10 -> 20", _sub(r"\(\*, 10, ", "(*, 20, ")), ("event verb changed", _sub(r"\(\*, Receiving,", "(*, Sending,"))],
 "u29 'provided that each ... at least as protective'": [("Each -> Some in the condition", _sub(r"\(\*, Each, ", "(*, Some, ")), ("AtLeastAs -> AtMostAs", _sub("AtLeastAs", "AtMostAs")), ("quantifier deleted", _sub(r"\(\*, Each, ([A-Za-z]+)\)", r"\1")), ("condition dropped", lambda ls: [re.sub(r"^<<[^<>]*? --> Holds> ==> (<.*>)>\.$", r"\1.", l) for l in ls if "<->" not in l or "Cond" not in l])],
 "u36 'at the Disclosing Party's request ... within seven days'": [("requester swapped", _sub(r"DisclosingParty", "ReceivingParty")), ("duration 7 -> 70", _sub(r"\(\*, 7, ", "(*, 70, "))],
 "u21 'to any person other than its Representatives'": [("OtherThan -> Except-less (any person)", _sub(r"\(\*, Except, ", "(*, Qualified, ")), ("Any -> Some", _sub(r"\(\*, Any, ", "(*, Some, "))],
 "u32 'may require X to return'": [("ToDo target swapped", _sub(r"ReceivingParty", "DisclosingParty"))],
 "u06 'only as authorised'": [("OtherThan removed", _sub(r"\(\*, OtherThan, ", "(*, Qualified, "))],
}
def mutation_run(res):
    tot = det = 0; rows = []
    by = {r["case"][:3]: r for r in res}
    for name, ms in MUTS.items():
        r = by.get(name[:3])
        if not r or not r.get("narsese"): continue
        src = [c for c in CASES if c[0][:3] == name[:3]][0][1]["quote"]
        for lab, fn in ms:
            new = fn(list(r["narsese"]))
            if new == r["narsese"]: rows.append((name, lab, "NO-OP (mutation did not apply)")); continue
            tot += 1; v = B.verify(src, new); bad = v["verdict"] != "PASS"; det += bad
            rows.append((name, lab, "detected" if bad else "MISSED"))
    return det, tot, rows

if __name__ == "__main__":
    det, tot, rows = mutation_run(res)
    for n, l, s in rows: print(f"  mutation[{n[:3]}] {l}: {s}")
    print(f"STRUCTURE MUTATIONS: verifier detected {det}/{tot}")
    if len(sys.argv) > 1: json.dump({"oracle": res, "mutations": rows, "detected": det, "total": tot}, open(sys.argv[1], "w"), indent=1)
