"""Pattern unit tests + mutation tests (no API key needed). usage: python3 a3_pattern_tests.py
1. Each correct statement form is compiled, read back from the Narsese alone, verified (expected PASS) and run through the REAL ONA.
2. Each is then MUTATED in its Narsese (modality flip, OtherThan removed, AnyOf<->AllOf, duration changed, From<->Before, All<->Some,
   negation dropped, definition line deleted). The verifier must FAIL every mutation. Detection is compared with a lexical-only baseline
   (only the 'missing'/'added' word checks) to show that word overlap alone cannot see these errors."""
import copy, os, re, sys
import a3_core as K, a3_backtrans as B, a2_ona as O
DUMMY = {"pred": "None", "tuple": "(*, None)", "defs": []}

def stmt(quote, force, ftext, role, name, verb, obj, slots=None, conds=None, excs=None, vtext=None):
    return {"id": "", "quote": quote, "force": force, "force_text": ftext, "agent": {"role": role, "name": name},
            "acts": [{"verb": verb, "verb_text": vtext or verb, "maps_to": None, "relation": "same", "object": {"text": obj, "is_ci": False},
                      "slots": slots or {}}],
            "items": [], "exhaustive": False, "inferred": False, "conditions": conds or [], "exceptions": excs or [], "segment": None,
            "_restrictive": False, "details": []}

def _two(s, verb2):
    s['acts'].append(copy.deepcopy(s['acts'][0])); s['acts'][1]['verb'] = s['acts'][1]['verb_text'] = verb2
    return s


CASES = [  # name, statement, mutations [(label, fn(lines)->lines)]
 ("obligation", stmt("The Receiving Party shall protect the Confidential Information.", "obligation", "shall", "ReceivingParty", "the Receiving Party", "protect", "the Confidential Information"), ["modal"]),
 ("permission", stmt("The Receiving Party may disclose the Confidential Information to its employees.", "permission", "may", "ReceivingParty", "the Receiving Party", "disclose", "the Confidential Information", {"recipient": {"text": "to its employees", "term": "Employees"}}), ["modal"]),
 ("prohibition", stmt("The Receiving Party shall not disclose the Confidential Information to any third party.", "prohibition", "shall not", "ReceivingParty", "the Receiving Party", "disclose", "the Confidential Information", {"recipient": {"text": "to any third party", "term": "ThirdParty"}}), ["modal"]),
 ("other-than", stmt("The Receiving Party shall use the Confidential Information for no purpose other than evaluating the Transaction.", "prohibition", "shall", "ReceivingParty", "the Receiving Party", "use", "the Confidential Information", {"purpose": {"text": "for no purpose other than evaluating the Transaction", "term": "OtherThanEvaluatingTransaction"}}), ["otherthan"]),
 ("exception", stmt("The Receiving Party shall not disclose the Confidential Information except as required by law.", "prohibition", "shall not", "ReceivingParty", "the Receiving Party", "disclose", "the Confidential Information", {"purpose": {"text": "except as required by law", "term": "ExceptRequiredLaw"}}), ["otherthan"]),
 ("or-recipients", stmt("The Receiving Party may disclose the Confidential Information to its employees or its advisors.", "permission", "may", "ReceivingParty", "the Receiving Party", "disclose", "the Confidential Information", {"recipient": {"text": "to its employees or its advisors", "term": "EmployeesAdvisors"}}), ["anyall"]),
 ("and-recipients", stmt("The Receiving Party shall notify the Disclosing Party and the Company.", "obligation", "shall", "ReceivingParty", "the Receiving Party", "notify", "the Disclosing Party and the Company"), ["anyall"]),
 ("duration", stmt("The Receiving Party shall return the Confidential Information within thirty days after the Effective Date.", "obligation", "shall", "ReceivingParty", "the Receiving Party", "return", "the Confidential Information", {"time": {"text": "within thirty days after the Effective Date", "term": "WithinThirtyDaysAfter"}}), ["duration", "fromBefore"]),
 ("period", stmt("The Receiving Party shall keep the Confidential Information secret for five years.", "obligation", "shall", "ReceivingParty", "the Receiving Party", "keep", "the Confidential Information secret", {"time": {"text": "for five years", "term": "FiveYears"}}), ["duration"]),
 ("quantifier", stmt("The Receiving Party shall protect all Confidential Information.", "obligation", "shall", "ReceivingParty", "the Receiving Party", "protect", "all Confidential Information"), ["quant"]),
 ("group-or", _two(stmt("The Receiving Party must return or destroy the Confidential Information.", "obligation", "must", "ReceivingParty", "the Receiving Party", "return", "the Confidential Information"), "destroy"), ["group"]),
 ("actor-recipient", stmt("The Receiving Party shall disclose the Confidential Information to the Disclosing Party.", "obligation", "shall", "ReceivingParty", "the Receiving Party", "disclose", "the Confidential Information", {"recipient": {"text": "to the Disclosing Party", "term": "DisclosingParty"}}), ["swap", "swapactor"]),
 ("ownership", stmt("The Receiving Party shall return the Confidential Information of the Disclosing Party.", "obligation", "shall", "ReceivingParty", "the Receiving Party", "return", "the Confidential Information of the Disclosing Party"), ["owner"]),
 ("owned-recipient", stmt("The Receiving Party may disclose the Confidential Information to the Disclosing Party's employees.", "permission", "may", "ReceivingParty", "the Receiving Party", "disclose", "the Confidential Information", {"recipient": {"text": "to the Disclosing Party's employees", "term": "Employees"}}), ["owner"]),
 ("time-anchor", stmt("The Receiving Party shall return the Confidential Information within thirty days after the date of the termination of this Agreement.", "obligation", "shall", "ReceivingParty", "the Receiving Party", "return", "the Confidential Information", {"time": {"text": "within thirty days after the date of the termination of this Agreement", "term": "X"}}), ["anchor", "duration"]),
 ("qualifier", stmt("The Receiving Party may use the Confidential Information for the sole purpose of evaluating the Transaction.", "permission", "may", "ReceivingParty", "the Receiving Party", "use", "the Confidential Information", {"purpose": {"text": "for the sole purpose of evaluating the Transaction", "term": "X"}}), ["qualifier"]),
 ("promptly", stmt("The Receiving Party shall notify the Disclosing Party promptly.", "obligation", "shall", "ReceivingParty", "the Receiving Party", "notify", "the Disclosing Party", {"time": {"text": "promptly", "term": "Promptly"}}), ["immediacy"]),
 ("necessary", stmt("The Receiving Party may disclose the Confidential Information only if the Disclosing Party consents.", "permission", "may", "ReceivingParty", "the Receiving Party", "disclose", "the Confidential Information", conds=[{"text": "the Disclosing Party consents", "atom": "DisclosingPartyConsents"}]), ["necsuff"]),
 ("conditional", stmt("If the Disclosing Party requests, the Receiving Party shall return the Confidential Information.", "obligation", "shall", "ReceivingParty", "the Receiving Party", "return", "the Confidential Information",
        conds=[{"text": "If the Disclosing Party requests", "atom": "DisclosingPartyRequests", "frame": {"agent": "the Disclosing Party", "verb": "requests"}}]), ["negcond", "suffnec"]),
]

def _match(line, start):
    """index just after the parenthesis that closes the '(' at `start`"""
    d = 0
    for i in range(start, len(line)):
        d += line[i] == "("; d -= line[i] == ")"
        if d == 0: return i + 1
    return -1


def replace_node(line, prefix, new):
    i = line.find(prefix)
    if i < 0: return line
    j = _match(line, i)
    return line[:i] + new + line[j:]


def unwrap_qualified(line):
    i = line.find("(*, Qualified, (*, ")
    if i < 0: return line
    j = _match(line, i); inner = line[i:j]
    k = inner.find(", ", len("(*, Qualified, (*, ")) + 2
    return line[:i] + inner[k:-2] + line[j:]


def build(s, force_act_op=None):
    v = K.validate_statement(copy.deepcopy(s))
    if not v or not v[0]: return None, v
    st = v[0]
    if force_act_op: st['act_op'] = force_act_op
    units = [u for u in K.flatten([st]) if u["stmt"] == 0]
    for u in units: u["relation"], u["why"] = "unrelated", ""
    base, extra = K.compile_units(units, DUMMY)
    seen, out = set(), []
    for l, _ in base:
        if l not in seen: seen.add(l); out.append(l)
    return out, v

def mutate(kind, lines):
    j = "\n".join(lines); outs = []
    def add(label, new):
        if new != j: outs.append((label, new.split("\n")))
    if kind == "modal":
        for a, b in [("Obligated", "Permitted"), ("Permitted", "Obligated"), ("Prohibited", "Permitted")]:
            if a in j: add(f"modality {a}->{b}", j.replace(a, b)); break
    if kind == "otherthan":
        add("OtherThan removed", j.replace("(*, OtherThan, ", "(*, Qualified, ").replace("(*, Except, ", "(*, Qualified, ")); add("definition line deleted", "\n".join(l for l in lines if "<->" not in l))
    if kind == "anyall":
        add("AnyOf<->AllOf", j.replace("AnyOf", "@@").replace("AllOf", "AnyOf").replace("@@", "AllOf"))
    if kind == "duration":
        add("duration number", re.sub(r"\(\*, (\d+), (\w+)\)", lambda m: f"(*, {int(m.group(1)) * 2}, {m.group(2)})", j)); add("duration unit", j.replace(", Day)", ", Year)").replace(", Year)", ", Month)") if ", Day)" in j else re.sub(r", (Year|Month)\)", ", Day)", j))
    if kind == "fromBefore":
        add("After->Before", j.replace("After", "Before"))
    if kind == "quant":
        add("All->Some", j.replace("(*, All,", "(*, Some,"))
        add("quantifier All deleted", re.sub(r"\(\*, (All|Any|Each), ([A-Za-z0-9_]+)\)", r"\2", j))
    if kind == "group":
        add("action group AnyOf->AllOf", re.sub(r"(<acts_\w+ <-> \(\*, )AnyOf,", r"\1AllOf,", j.replace("(*, AnyOf, (*, (*, Act", "(*, AllOf, (*, (*, Act"))); add("group definition deleted", "\n".join(l for l in lines if "<->" not in l))
    if kind == "swap":
        add("actor AND recipient roles swapped", j.replace("ReceivingParty", "@@").replace("DisclosingParty", "ReceivingParty").replace("@@", "DisclosingParty"))
    if kind == "swapactor":
        add("actor role only swapped", re.sub(r"\(\*, (ReceivingParty|DisclosingParty), ", lambda m: "(*, " + ("DisclosingParty" if m.group(1) == "ReceivingParty" else "ReceivingParty") + ", ", j))
    if kind == "owner":
        add("ownership/source party changed", j.replace("DisclosingParty", "@@").replace("ReceivingParty", "DisclosingParty").replace("@@", "ReceivingParty") if "OwnedBy" in j else re.sub(r"\(\*, ConfidentialInformation, DisclosingParty\)", "(*, ConfidentialInformation, ReceivingParty)", j))
    if kind == "anchor":
        add("time anchor cut to AgreementDate", "\n".join(replace_node(l, "(*, After, ", "(*, After, AgreementDate)") for l in lines))
    if kind == "qualifier":
        add("qualifier 'sole' removed", "\n".join(unwrap_qualified(l) for l in lines))
    if kind == "immediacy":
        add("Promptly->Immediately", j.replace("Promptly", "Immediately"))
        add("Promptly->WithoutUndueDelay", j.replace("Promptly", "WithoutUndueDelay"))
    if kind == "necsuff":
        add("necessary reversed to sufficient", "\n".join(re.sub(r"^<(<.*? --> (?:Obligated|Permitted|Prohibited)>) ==> (<[^<>]*? --> Holds>)>\.$", r"<\2 ==> \1>.", l) for l in lines if "(--," not in l))
    if kind == "suffnec":
        add("sufficient reversed to necessary", "\n".join(re.sub(r"^<(<[^<>]*? --> Holds>) ==> (<.*? --> (?:Obligated|Permitted|Prohibited)>)>\.$", r"<\2 ==> \1>.", l) for l in lines))
    if kind == "negcond":
        add("condition made negative", re.sub(r"<(\w+) ==>", r"<(--, \1) ==>", j, count=1)); add("condition dropped", "\n".join(re.sub(r"^<<[^<>]*? --> Holds> ==> (<.*>)>\.$", r"\1.", l) for l in lines if "<->" not in l))
    return outs

def main():
    ok_pass = fail_pass = 0; det = base_det = tot = 0; rows = []
    for name, s, muts in CASES:
        lines, v = build(s)
        if not lines: rows.append((name, "COMPILE-FAIL", "")); fail_pass += 1; continue
        r = B.verify(s["quote"], lines)
        try: o = O.run(lines, "<(*, None, None) --> Obligated>?", cycles=5); ons = not o.get("error") and not o.get("dropped")
        except Exception: ons = False
        good = r["verdict"] == "PASS" and ons
        ok_pass += good; fail_pass += (not good)
        rows.append((name, ("PASS" if good else f"FAIL {r['verdict']} ons={ons} {r['issues'][:2]}"), " ".join(lines)[:140]))
        for kind in muts:
            for label, ml in mutate(kind, lines):
                m = B.verify(s["quote"], ml); tot += 1
                full = m["verdict"] != "PASS"
                lex = any(i[0] in ("missing", "added") for i in m["issues"])
                det += full; base_det += lex
                rows.append((f"  mutation[{name}] {label}", "detected" if full else "MISSED", "lexical-only: " + ("detected" if lex else "missed")))
    # action-level AND/OR: the SAME acts compiled as independent duties (what the old flattening did) must be rejected against an 'or' sentence
    for name, s, _m in CASES:
        if name == "group-or":
            l2, _ = build(s, force_act_op="and"); m = B.verify(s["quote"], l2); tot += 1
            full = m["verdict"] != "PASS"; det += full; base_det += any(i[0] in ("missing", "added") for i in m["issues"])
            rows.append(("  mutation[group-or] 'or' acts compiled as independent duties", "detected" if full else "MISSED", "lexical-only: missed (same words)"))
    for r in rows: print(" | ".join(map(str, r)))
    n = len(CASES)
    print(f"\nCORRECT FORMS: {ok_pass}/{n} verified PASS and accepted by live ONA")
    print(f"MUTATIONS: full verifier detected {det}/{tot}; lexical-only baseline detected {base_det}/{tot}")
    return 0 if ok_pass == n and det == tot else 1

if __name__ == "__main__":
    sys.exit(main())
