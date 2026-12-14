"""usage: eval2.py CODE_DIR RESULTS.json HUMAN.xlsx OUT.json
Recompile every saved statement with CODE_DIR, split translation from reasoning assumptions, flag partial/unsupported explicitly,
back-translate from the Narsese alone, verify semantically, and run every line through the REAL ONA engine."""
import sys, json, copy, re, os
code, resf, hf, outf = sys.argv[1:5]
sys.path[:0] = [code]; sys.path.append("/mnt/attach/outputs/repo_push")
os.environ.setdefault("ONA_PATH", "/home/claude/w/ONA_big")
import a3_core as K, a3_backtrans as B, a2_ona as O
import openpyxl
DUMMY = {"pred": "None", "tuple": "(*, None)", "defs": []}
import glob
EVID = {}
for f in glob.glob("/mnt/attach/outputs/repo_push/*.json"):
    try:
        for x in json.load(open(f)):
            if isinstance(x, dict) and "evidence" in x and "id" in x: EVID.setdefault(x["id"], x["evidence"])
    except Exception: pass
res = json.load(open(resf)); ws = openpyxl.load_workbook(hf)["Statements"]
human = {}
for r in ws.iter_rows(min_row=2, values_only=True):
    m = re.match(r"\[(\w+) · S(\d+)\]", str(r[0] or ""))
    if m: human[(m.group(1), int(m.group(2)))] = str(r[4] or "").strip().lower()

def compile_one(stmts, i):
    s = stmts[i]
    if s["force"] == "fact" and not s["acts"]: return [], []
    units = [u for u in K.flatten(stmts) if u["stmt"] == i]
    for u in units: u["relation"], u["why"] = "unrelated", ""
    if not units: return [], []
    try: base, extra = K.compile_units(units, DUMMY)
    except Exception: return [], []
    def dd(xs):
        seen, out = set(), []
        for l, _ in xs:
            if l not in seen: seen.add(l); out.append(l)
        return out
    return dd(base), dd(extra)

rows = []
for r in res:
    raw = r["statements"]; stmts, status_of = [], {}
    for i, s in enumerate(raw):
        v = K.validate_statement(copy.deepcopy(s))
        if v and v[0]:
            stmts.append(v[0]); status_of[len(stmts) - 1] = (i, None)
        else:
            status_of[("bad", i)] = (i, "; ".join(v[1]) if v else "invalid")
    if hasattr(K, "condition_context_check") and r["id"] in EVID:
        stmts, _cf = K.condition_context_check(stmts, EVID[r["id"]])
    new_i = {orig: n for n, (orig, _) in [(k, x) for k, x in status_of.items() if not isinstance(k, tuple)]}
    for i, s in enumerate(raw):
        key = (r["id"], i)
        if key not in human: continue
        if i not in new_i:
            reason = status_of[("bad", i)][1]
            rows.append({"id": r["id"], "stmt": i, "quote": s["quote"], "translation": [], "assumptions": [], "recon": "", "status": "UNSUPPORTED", "verdict": "UNSUPPORTED",
                         "issues": [("unsupported", reason)], "flags": [reason], "ona_ok": None, "readable": None, "human_old": human[key], "lex": None}); continue
        j = new_i[i]; st = stmts[j]
        base, extra = compile_one(stmts, j)
        flags = []
        for a in st["acts"]:
            for k, sl in [("object", a["object"])] + list(a["slots"].items()):
                if sl.get("partial"): flags.append(f"PARTIAL {k}: " + "; ".join(sl.get("partial_notes") or ["not decomposed"]))
        if st.get("act_op_mixed"): flags.append("PARTIAL acts: mixed 'and'/'or' between the acts; grouping not guessed")
        for c in st.get("context") or []: flags.append(f"CONTEXT-ONLY {c['kind'][:-1]} not compiled (not in this sentence): {c['text'][:80]}")
        v = B.verify(st["quote"], base)
        syn = None
        if base:
            try:
                o = O.run(base + extra, "<(*, None, None) --> Obligated>?", cycles=5)
                syn = (not o.get("error")) and (not o.get("dropped"))
            except Exception: syn = False
        status = "NOT_TRANSLATED" if not base else ("PARTIAL" if flags else "COMPILED")
        verdict = v["verdict"] if status != "PARTIAL" else ("PARTIAL" if v["ok"] else "FAIL")
        rd = B.readability(v["reconstruction"]) if v["reconstruction"] else None
        rows.append({"id": r["id"], "stmt": i, "quote": s["quote"], "translation": base, "assumptions": extra, "recon": v["reconstruction"], "status": status,
                     "verdict": verdict, "issues": v["issues"], "flags": flags, "ona_ok": syn, "readable": rd, "human_old": human[key], "lex": v.get("lexical_coverage")})
json.dump(rows, open(outf, "w"), indent=1, ensure_ascii=False); print(len(rows), "rows ->", outf)
