"""SMALL-PIECE CHECK (no API; needs ONA).  usage: python3 a3_pieces_test.py SAVED_a3_results.json [...]
(1) MEANING: cutting the knowledge base into small pieces must not lose a line. For every row the union of the lines of all pieces BEFORE the claim-dependent
    pruning (a3_compact drops facts that cannot reach the claim) must equal the complete knowledge base line for line.
(2) REASONING: the label from the pieces must equal the label from the whole knowledge base; every disagreement is listed."""
import copy, json, sys
import a3_core as K, a3_pieces as PC, a3_run as R, a2_ona as O

def lines_of(r):
    st = []
    for s in r["statements"]:
        v = K.validate_statement(copy.deepcopy(s))
        if v and v[0]: st.append(v[0])
    units = K.flatten(st); rel = {a["text"]: (a["relation"], a.get("why", "")) for a in r.get("alignment", [])}
    for u in units: u["relation"], u["why"] = rel.get(u["desc"], ("unrelated", ""))
    units, links = K.link_carveouts(units)
    hyp = r["hypothesis_logic"]; query = r["query"]
    base, extra = K.compile_units(units, hyp)
    base = K.reasoning_lines(base, hyp, query)
    return st, units, links, base, extra, hyp, query

def main(paths):
    lost = rows = agree = n = 0; diffs = []
    for p in paths:
        for r in json.load(open(p)):
            if not r.get("statements"): continue
            st, units, links, base, extra, hyp, query = lines_of(r)
            groups = PC._merge_same_shape(PC._groups(units, base, extra, links), extra, query)
            union = {l for g in groups for l, _ in g["base"]}
            missing = {l for l, _ in base} - union
            rows += 1; lost += bool(missing)
            if missing: diffs.append((r["id"], "line(s) lost in the pieces: " + str(sorted(missing))[:160]))
            if r.get("pieces_label") is not None:
                n += 1; agree += r["pieces_label"] == r["predicted_label"]
                if r["pieces_label"] != r["predicted_label"]: diffs.append((r["id"], f"whole {r['predicted_label']} vs pieces {r['pieces_label']}"))
    print(f"MEANING:   rows where the pieces together lose a translated line: {lost}/{rows}")
    print(f"REASONING: pieces label == whole-KB label on {agree}/{n} rows (saved labels)")
    for d in diffs[:20]: print("   ", d)
    return lost == 0

if __name__ == "__main__":
    sys.exit(0 if main(sys.argv[1:]) else 1)
