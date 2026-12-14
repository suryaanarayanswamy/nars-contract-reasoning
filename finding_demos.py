"""Re-runs the seven independent-review findings against whichever code is first on sys.path. usage: python3 finding_demos.py CODE_DIR  -> JSON"""
import copy, json, os, re, sys
sys.path.insert(0, sys.argv[1]); os.environ.setdefault("ONA_PATH", "/home/claude/w/ONA_big")
import a3_core as K, a3_backtrans as B, a3_decompose as D
DUMMY = {"pred": "None", "tuple": "(*, None)", "defs": []}

def stmt(quote, force, ftext, role, name, verbs, obj, slots=None, items=None, details=None, conds=None):
    return {"id": "", "quote": quote, "force": force, "force_text": ftext, "agent": {"role": role, "name": name},
            "acts": [{"verb": v, "verb_text": v, "maps_to": None, "relation": "same", "object": {"text": obj, "is_ci": False}, "slots": slots or {}} for v in verbs],
            "items": items or [], "exhaustive": False, "inferred": False, "conditions": conds or [], "exceptions": [], "segment": None, "_restrictive": False, "details": details or []}

def compile_(s):
    v = K.validate_statement(copy.deepcopy(s)); st = v[0]
    units = [u for u in K.flatten([st])]
    for u in units: u["relation"], u["why"] = "unrelated", ""
    base, _ = K.compile_units(units, DUMMY)
    out = []
    for l, _ in base:
        if l not in out: out.append(l)
    return out

R = {}
src = "The Receiving Party shall disclose the Confidential Information to the Disclosing Party."
sw = ["<(*, (*, DisclosingParty, disclose), (*, object_ConfidentialInformation, recipient_ReceivingParty)) --> Obligated>."]
R["1 actor/recipient roles swapped"] = B.verify(src, sw)["verdict"] + "  (should be FAIL)"
q = "The Receiving Party shall protect all Confidential Information."
R["2 quantifier 'all' deleted"] = B.verify(q, ["<(*, ReceivingParty, (*, protect, object_ConfidentialInformation)) --> Obligated>."])["verdict"] + "  (should be FAIL)"
R["3 promptly / immediately / without undue delay"] = " | ".join(str(D.decompose(t, "time")["value"]) for t in ("promptly", "immediately", "without undue delay")) + "  (should be 3 different structures)"
d = D.decompose("within 30 days after the Effective Date of the termination of this Agreement", "time")
R["4 complex time anchor"] = f"complete={d['complete']} value={d['value']}  (the 'termination of this Agreement' part must survive or be flagged)"
try:
    s5 = stmt("Confidential Information includes technical data of the Disclosing Party with respect to such backup files", "includes", "includes", "ConfidentialInfo", "Confidential Information", [], "",
              items=[{"text": "technical data of the Disclosing Party", "term": "TechnicalDataDisclosingParty"}], details=[{"slot": "scope", "text": "with respect to such backup files", "term": "BackupFiles"}])
    l5 = compile_(s5); R["5 definition items / details structured"] = f"{sum('<->' in l for l in l5)} definition line(s); " + " || ".join(l5)[:260]
except Exception as e:
    R["5 definition items / details structured"] = "error " + str(e)[:80]
two = stmt("The Receiving Party must return or destroy the Confidential Information.", "obligation", "must", "ReceivingParty", "the Receiving Party", ["return", "destroy"], "the Confidential Information")
l6 = compile_(two); R["6 return OR destroy"] = f"{sum(l.rstrip('.').endswith('Obligated>') for l in l6)} duty line(s); " + (" || ".join(l6))[:300] + "  (should be ONE either/or duty)"
txt = " ".join(e for _, e in B.reconstruct(compile_(stmt("The Receiving Party may disclose the Confidential Information to the Disclosing Party within thirty days.", "permission", "may", "ReceivingParty", "the Receiving Party", ["disclose"], "the Confidential Information", {"recipient": {"text": "to the Disclosing Party", "term": "DisclosingParty"}, "time": {"text": "within thirty days", "term": "X"}}))) if not e.startswith("Definition"))
R["7 English read-back"] = txt + "  (no '[...]' annotations)"
print(json.dumps(R, indent=1))
