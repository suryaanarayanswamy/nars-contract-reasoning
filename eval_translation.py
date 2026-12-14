"""usage: eval_translation.py CODE_DIR RESULTS.json HUMAN.xlsx OUT.json [--revalidate]
Recompile every saved statement with the code in CODE_DIR, back-translate from the Narsese alone, verify both ways, attach the human mark."""
import sys, json, copy, re, os
code, resf, hf, outf = sys.argv[1:5]; reval = "--revalidate" in sys.argv
sys.path[:0] = [code]; sys.path.append("/mnt/attach/outputs/repo_push")
os.environ.setdefault("ONA_PATH", "/home/claude/w/ONA_big")
import a3_core as K, a3_backtrans as B, a2_ona as O
import openpyxl
DUMMY = {"pred": "None", "tuple": "(*, None)", "defs": []}

def narsese_for(stmts, i):
    s = stmts[i]
    if s["force"] in ("fact",) and not s["acts"]: return []
    units = [u for u in K.flatten(stmts) if u["stmt"] == i]
    for u in units: u["relation"], u["why"] = "unrelated", ""
    if not units: return []
    try: base, extra = K.compile_units(units, DUMMY)
    except Exception as e: return []
    out, seen = [], set()
    for l, _ in list(base) + list(extra):
        if l not in seen: seen.add(l); out.append(l)
    return out

res = json.load(open(resf))
wb = openpyxl.load_workbook(hf); ws = wb["Statements"]
human = {}
for r in ws.iter_rows(min_row=2, values_only=True):
    m = re.match(r"\[(\w+) · S(\d+)\]", str(r[0] or ""))
    if m: human[(m.group(1), int(m.group(2)))] = (str(r[4] or "").strip().lower(), str(r[2] or ""))
rows = []
for r in res:
    stmts = r["statements"]
    if reval:
        new = []
        for s in stmts:
            v = K.validate_statement(copy.deepcopy(s)); new.append(v[0] if v and v[0] else s)
        stmts, _ = K.drop_carveout_echo(new)
    for i, s in enumerate(stmts):
        key = (r["id"], i)
        if key not in human: continue
        lines = narsese_for(stmts, i)
        v = B.verify(s["quote"], lines)
        # ONA syntax: feed the lines to the real engine; it must accept them (no error, none dropped)
        syn = None
        if lines:
            try:
                o = O.run(lines, "<(*, None, None) --> Obligated>?", cycles=5)
                syn = not o.get("error") and not o.get("dropped")
            except Exception as e:
                syn = False
        rd = B.readability(v["reconstruction"]) if v["reconstruction"] else None
        rows.append({"id": r["id"], "stmt": i, "quote": s["quote"], "narsese": lines, "recon": v["reconstruction"], "verdict": v["verdict"],
                     "issues": v["issues"], "ona_ok": syn, "readable": rd, "human": human[key][0], "old_narsese_sheet": human[key][1]})
json.dump(rows, open(outf, "w"), indent=1, ensure_ascii=False)
print(len(rows), "rows ->", outf)
