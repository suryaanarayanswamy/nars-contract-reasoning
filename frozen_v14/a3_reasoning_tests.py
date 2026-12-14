"""LIVE ONA reasoning tests (no API key): does each structured operator SUPPORT its intended conclusion in the real engine?
Syntax acceptance alone proves nothing. Each test compiles a statement with the real compiler, adds the documented axioms, asks one question and
checks the truth value ONA actually derives. Expectation kinds: TRUE (f>=0.5 and c>=0.5), FALSE (f<=0.05 and c>=0.5), NONE (no answer), WEAK (answer with c<0.5).
usage: python3 a3_reasoning_tests.py   (ONA_PATH must point to the patched ONA build)"""
import copy, os, sys
import a3_core as K, a2_ona as O
import a3_pattern_tests as T

H = lambda role, verb, obj, *slots: "(*, (*, %s, %s), %s)" % (role, verb, K.nest("*", [obj] + list(slots)) if slots else obj)


def lines_of(s):
    l, _ = T.build(s)
    return l


def ask(lines, query, axioms=True, extra=()):
    kb = (K.AX_LINES and [a for a, _ in K.AX_LINES] if axioms else []) + list(lines) + list(extra)
    return O.run(kb, query, cycles=30)


def verdict(r):
    f, c = r["frequency"], r["confidence"]
    if f is None: return "NONE"
    if c < 0.5: return "WEAK"
    return "TRUE" if f >= 0.5 else ("FALSE" if f <= 0.05 else "UNCERTAIN")


TESTS = []
def test(name, expect):
    def deco(fn): TESTS.append((name, expect, fn)); return fn
    return deco


EMP = "<(*, (*, ReceivingParty, disclose), (*, object_ConfidentialInformation, %s)) --> Permitted>"
CONSENT = "<ReceivingParty_DisclosingPartyConsents --> Holds>"
NEC = T.stmt("x", "permission", "may", "ReceivingParty", "the Receiving Party", "disclose", "the Confidential Information", conds=[{"text": "the Disclosing Party consents", "atom": "DisclosingPartyConsents"}])
NEC["conditions"][0]["type"] = "necessary"
SUF = T.stmt("x", "permission", "may", "ReceivingParty", "the Receiving Party", "disclose", "the Confidential Information", conds=[{"text": "the Disclosing Party consents", "atom": "DisclosingPartyConsents"}])
HEAD = "<(*, ReceivingParty, (*, disclose, object_ConfidentialInformation)) --> Permitted>"


def mk(s, typ=None):
    s = copy.deepcopy(s)
    if typ: s["conditions"][0]["type"] = typ
    return s


def compiled(s):
    import a3_core as K2
    s = copy.deepcopy(s)
    if not all(a["verb_text"] in s["quote"] for a in s["acts"]) or s["quote"] == "x":
      s["quote"] = " ".join([s["agent"]["name"], s["force_text"]] + [x for a in s["acts"] for x in [a["verb_text"], a["object"]["text"]] + [v["text"] for v in a["slots"].values()]] + [c["text"] for c in s["conditions"]])
    v = K2.validate_statement(s)
    st = v[0]
    if s["conditions"]: st["conditions"][0]["type"] = s["conditions"][0].get("type", "sufficient")
    units = [u for u in K2.flatten([st])]
    for u in units: u["relation"], u["why"] = "unrelated", ""
    base, extra = K2.compile_units(units, {"pred": "None", "tuple": "(*, None)", "defs": []})
    return [l for l, _ in base], [l for l, _ in extra]


@test("sufficient 'if C': C established -> permission derived", "TRUE")
def _(): b, e = compiled(mk(SUF, "sufficient")); return ask(b, HEAD + "?", extra=[CONSENT + "."])
@test("sufficient 'if C': C NOT established -> nothing derived", "NONE")
def _(): b, e = compiled(mk(SUF, "sufficient")); return ask(b, HEAD + "?")
@test("necessary 'only if C': permission NOT asserted unconditionally", "NONE")
def _(): b, e = compiled(mk(SUF, "necessary")); return ask(b, HEAD + "?")
@test("necessary 'only if C': not-C -> not permitted (contrapositive)", "FALSE")
def _(): b, e = compiled(mk(SUF, "necessary")); return ask(b, HEAD + "?", extra=["(--, %s)." % CONSENT])
@test("necessary 'only if C': C alone must NOT establish permission (default floor 0.5 removes the weak abduction answer)", "NONE")
def _(): b, e = compiled(mk(SUF, "necessary")); return ask(b, HEAD + "?", extra=[CONSENT + "."])
@test("necessary 'only if C': RAW ONA (floor 0) gives only a WEAK abduction answer for C alone", "WEAK")
def _():
    os.environ["A3_MIN_CONF"] = "0"
    try: b, e = compiled(mk(SUF, "necessary")); return ask(b, HEAD + "?", extra=[CONSENT + "."])
    finally: os.environ.pop("A3_MIN_CONF", None)
@test("necessary 'only if C': permission established -> C follows", "TRUE")
def _(): b, e = compiled(mk(SUF, "necessary")); return ask(b, CONSENT + "?", extra=[HEAD + "."])
@test("'if and only if': C establishes permission", "TRUE")
def _(): b, e = compiled(mk(SUF, "both")); return ask(b, HEAD + "?", extra=[CONSENT + "."])
@test("'if and only if': not-C -> not permitted", "FALSE")
def _(): b, e = compiled(mk(SUF, "both")); return ask(b, HEAD + "?", extra=["(--, %s)." % CONSENT])

OR_OB = T._two(T.stmt("The Receiving Party must return or destroy the Confidential Information.", "obligation", "must", "ReceivingParty", "the Receiving Party", "return", "the Confidential Information"), "destroy")
@test("obligation 'return OR destroy': the group is derivable", "TRUE")
def _(): b, e = compiled(OR_OB); g = [l for l in b if l.endswith("--> Obligated>.") and "acts_" in l][0]; return ask(b, g[:-1] + "?")
@test("obligation 'return OR destroy': 'must return' alone is NOT derived", "NONE")
def _(): b, e = compiled(OR_OB); return ask(b, "<(*, ReceivingParty, (*, return, object_ConfidentialInformation)) --> Obligated>?")
@test("obligation 'return OR destroy': 'must destroy' alone is NOT derived", "NONE")
def _(): b, e = compiled(OR_OB); return ask(b, "<(*, ReceivingParty, (*, destroy, object_ConfidentialInformation)) --> Obligated>?")

PERM_OR = T.stmt("x", "permission", "may", "ReceivingParty", "the Receiving Party", "disclose", "the Confidential Information", {"recipient": {"text": "to its employees or its advisors", "term": "EA"}})
PROH_OR = T.stmt("x", "prohibition", "shall not", "ReceivingParty", "the Receiving Party", "disclose", "the Confidential Information", {"recipient": {"text": "to its employees or its advisors", "term": "EA"}})
OB_OR = T.stmt("x", "obligation", "shall", "ReceivingParty", "the Receiving Party", "notify", "the Confidential Information", {"recipient": {"text": "its employees or its advisors", "term": "EA"}})
Q_EMP = "<(*, (*, ReceivingParty, disclose), (*, object_ConfidentialInformation, recipient_OwnedByEmployeesReceivingParty)) --> %s>?"
@test("permission 'to A or B': 'may disclose to A' is derivable (distribution)", "TRUE")
def _(): b, e = compiled(PERM_OR); return ask(b, Q_EMP % "Permitted")
@test("prohibition 'not to A or B': 'may disclose to A' is FALSE", "FALSE")
def _(): b, e = compiled(PROH_OR); return ask(b, Q_EMP % "Permitted")
@test("prohibition 'not to A or B': 'must not disclose to B' is derivable", "TRUE")
def _(): b, e = compiled(PROH_OR); return ask(b, Q_EMP.replace("Employees", "Advisors") % "Prohibited")
@test("permission 'to A or B': 'must disclose to A' is only WEAK abduction in RAW ONA (A3_MIN_CONF=0, documented NARS behaviour)", "WEAK")
def _():
    os.environ["A3_MIN_CONF"] = "0"
    try: b, e = compiled(PERM_OR); return ask(b, Q_EMP % "Obligated")
    finally: os.environ.pop("A3_MIN_CONF", None)
@test("... and with the DEFAULT confidence floor (0.5) the permission does not count as a duty", "NONE")
def _(): b, e = compiled(PERM_OR); return ask(b, Q_EMP % "Obligated")

S = "(*, OtherThan, (*, Act, (*, evaluating, Transaction)))"
@test("handle <-> structure: a belief about the handle answers a query written with the full structure", "TRUE")
def _(): return ask(["<purpose_OtherThanEvaluating <-> %s>." % S, "<(*, (*, ReceivingParty, use), purpose_OtherThanEvaluating) --> Prohibited>."],
                    "<(*, (*, ReceivingParty, use), %s) --> Prohibited>?" % S, axioms=False)
@test("handle <-> structure: and the other way round", "TRUE")
def _(): return ask(["<purpose_OtherThanEvaluating <-> %s>." % S, "<(*, (*, ReceivingParty, use), %s) --> Prohibited>." % S],
                    "<(*, (*, ReceivingParty, use), purpose_OtherThanEvaluating) --> Prohibited>?", axioms=False)
@test("role swap: a belief about the Receiving Party does NOT answer a question about the Disclosing Party", "NONE")
def _(): return ask(["<(*, (*, ReceivingParty, disclose), object_X) --> Obligated>."], "<(*, (*, DisclosingParty, disclose), object_X) --> Obligated>?", axioms=False)
@test("different owner: 'Confidential Information OF the Disclosing Party' does not answer a question about the Receiving Party's", "NONE")
def _(): return ask(["<(*, ReceivingParty, (*, return, object_OfConfidentialInformationDisclosingParty)) --> Obligated>."], "<(*, ReceivingParty, (*, return, object_OfConfidentialInformationReceivingParty)) --> Obligated>?", axioms=False)
@test("axiom: prohibited -> not permitted", "FALSE")
def _(): return ask(["<(*, ReceivingParty, (*, use, object_X)) --> Prohibited>."], "<(*, ReceivingParty, (*, use, object_X)) --> Permitted>?")
@test("axiom: obligated -> permitted", "TRUE")
def _(): return ask(["<(*, ReceivingParty, (*, use, object_X)) --> Obligated>."], "<(*, ReceivingParty, (*, use, object_X)) --> Permitted>?")


NO = "<(*, ReceivingParty, (*, return, object_X)) --> NotObligated>."
@test("absence of a duty: 'not obliged to return' DENIES a claimed duty to return (AX6)", "FALSE")
def _(): return ask([NO], "<(*, ReceivingParty, (*, return, object_X)) --> Obligated>?")
@test("RAW ONA (floor 0): 'not obliged' + claimed ban gives a weak abduction answer f=1.0 with c<0.5 - the reason the floor is the default", "WEAK")
def _():
    os.environ["A3_MIN_CONF"] = "0"
    try: return ask([NO], "<(*, ReceivingParty, (*, return, object_X)) --> Prohibited>?")
    finally: os.environ.pop("A3_MIN_CONF", None)
@test("absence of a duty is NOT a ban: a claimed ban is not answered (default floor)", "NONE")
def _(): return ask([NO], "<(*, ReceivingParty, (*, return, object_X)) --> Prohibited>?")
@test("absence of a duty is NOT a permission: a claimed permission is not answered (default floor)", "NONE")
def _(): return ask([NO], "<(*, ReceivingParty, (*, return, object_X)) --> Permitted>?")
@test("condition clause: the atom and its Cond structure are interchangeable (atom -> structure)", "TRUE")
def _(): return ask(["<ReceivingParty_AffiliateBound <-> (*, Cond, (*, Each, Affiliate), IsBoundBy)>.", "<ReceivingParty_AffiliateBound --> Holds>."],
                    "<(*, Cond, (*, Each, Affiliate), IsBoundBy) --> Holds>?", axioms=False)
@test("quantifier: a belief about 'each affiliate' does NOT answer a question about 'some affiliate'", "NONE")
def _(): return ask(["<(*, ReceivingParty, (*, disclose, recipient_EachAffiliate)) --> Permitted>."], "<(*, ReceivingParty, (*, disclose, recipient_SomeAffiliate)) --> Permitted>?", axioms=False)
@test("counterparty: a belief about the OTHER party's information does not answer a question about the party's own", "NONE")
def _(): return ask(["<(*, ReceivingParty, (*, keep, (*, OwnedBy, (*, ConfidentialInformation, DisclosingParty)))) --> Obligated>."],
                    "<(*, ReceivingParty, (*, keep, (*, OwnedBy, (*, ConfidentialInformation, ReceivingParty)))) --> Obligated>?", axioms=False)
@test("event anchor: a belief with After(Event receiving a request) does not answer Before(...)", "NONE")
def _(): return ask(["<(*, ReceivingParty, (*, destroy, (*, After, (*, Event, (*, Act, Receiving))))) --> Obligated>."],
                    "<(*, ReceivingParty, (*, destroy, (*, Before, (*, Event, (*, Act, Receiving))))) --> Obligated>?", axioms=False)


def main():
    ok = 0; rows = []
    for name, expect, fn in TESTS:
        try:
            r = fn(); got = verdict(r)
            if r.get("error") or r.get("dropped"): got = "ERROR"
        except Exception as ex:
            got = "ERROR " + str(ex)[:60]; r = {"frequency": None, "confidence": None}
        good = got == expect; ok += good
        rows.append((name, expect, got, r.get("frequency"), r.get("confidence"), good))
        print(("PASS " if good else "FAIL ") + f"{name} | expected {expect}, ONA gave {got} (f={r.get('frequency')}, c={r.get('confidence')})")
    print(f"\nLIVE ONA REASONING TESTS: {ok}/{len(TESTS)} behave as intended")
    return 0 if ok == len(TESTS) else 1


if __name__ == "__main__":
    sys.exit(main())
