"""CLAIM-INDEPENDENCE CHECK (no API). usage: python3 a3_independence_test.py SAVED_a3_results.json [more.json ...]
1. STATIC: the contract-translation functions of the LLM translator (evidence / repair / implied / verify) have no claim parameter and their prompts never contain
   the word 'hypothesis' or 'claim' as input; the validator/compiler pieces that build the contract KB take only the statements.
2. DYNAMIC: the same translated statements are compiled against N different claims with every relation set to 'unrelated' (= no claim information at all):
   the knowledge base must be byte-identical. Then they are compiled WITH each claim's alignment: the lines that differ are listed. Those lines
   (bridge rules, query, piece selection, scope rule) are the claim-dependent REASONING STAGE, documented and kept separate from the translation."""
import hashlib, inspect, json, os, sys, copy
import a3_core as K
DUMMY = {"pred": "None", "tuple": "(*, None)", "defs": []}

def static():
    import a3_translate as T
    out = []
    for fn in ("evidence", "repair", "implied", "verify"):
        f = getattr(T.LLMTranslator, fn); sig = list(inspect.signature(f).parameters)
        src = inspect.getsource(f)
        out.append((fn, sig, "hypothesis" in src.lower() or "claim" in src.lower()))
    return out

def kb(stmts, rels=None, hyp=None):
    units = K.flatten(copy.deepcopy(stmts))
    for i, u in enumerate(units): u["relation"], u["why"] = (rels[i] if rels and i < len(rels) else "unrelated"), ""
    units, links = K.link_carveouts(units)
    base, extra = K.compile_units(units, hyp or DUMMY)
    return [l for l, _ in base]

def main(paths):
    print("STATIC CHECK of the contract-translation functions")
    ok_static = True
    for fn, sig, mentions in static():
        print(f"  LLMTranslator.{fn}{tuple(sig)}  mentions claim/hypothesis in its body: {mentions}"); ok_static &= not mentions
    rows = []
    for p in paths:
        for r in json.load(open(p)):
            st = []
            for s in r["statements"]:
                v = K.validate_statement(copy.deepcopy(s))
                if v and v[0]: st.append(v[0])
            if st: rows.append((r, st))
    n_ident = n_tot = 0; dep_lines = tot_lines = 0
    for r, st in rows:
        h0 = hashlib.sha1("\n".join(kb(st)).encode()).hexdigest()
        # compile the SAME statements 'against' five different claims, with no alignment: must be identical
        same = all(hashlib.sha1("\n".join(kb(st, hyp=o[0]["hypothesis_logic"])).encode()).hexdigest() == h0 for o in rows[:5])
        n_ident += same; n_tot += 1
        rel = {a["text"]: a["relation"] for a in r.get("alignment", [])}
        units = K.flatten(copy.deepcopy(st)); rels = [rel.get(u["desc"], "unrelated") for u in units]
        core = set(kb(st)); full = kb(st, rels, r["hypothesis_logic"])
        dep = [l for l in full if l not in core]; dep_lines += len(dep); tot_lines += len(full)
    print(f"\nDYNAMIC CHECK on {n_tot} translated rows: contract KB byte-identical across 5 different claims (relations unset): {n_ident}/{n_tot}")
    print(f"Lines that exist only because of a claim alignment (bridge rules + direct rules): {dep_lines} of {tot_lines} lines ({dep_lines / max(tot_lines, 1):.0%})")
    print("Claim-dependent stages (all AFTER translation, all logged): (1) retrieval of evidence spans, (2) alignment (relation label per statement),")
    print("  (3) bridge rules <rich_head ==> claim conclusion> built from that label, (4) piece selection for small-piece runs, (5) the a3_scope rule.")
    print("RESULT:", "PASS" if ok_static and n_ident == n_tot else "FAIL")
    return ok_static and n_ident == n_tot

if __name__ == "__main__":
    sys.exit(0 if main(sys.argv[1:]) else 1)
