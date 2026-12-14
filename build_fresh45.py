"""Build a CLEAN evaluation set: 45 rows (15 Entailment / 15 Contradiction / 15 NotMentioned) from ContractNLI test documents that
were never used for development or earlier evaluation.   usage: python3 build_fresh45.py test.json dev.json [out.json] [rows_per_label] [id_prefix]
Evidence: Entailment/Contradiction = the gold evidence spans of the document; NotMentioned = the 2 spans of the same document with the
largest word overlap with the claim (hard negatives), the same recipe as eval_fresh60.json."""
import json, re, sys, random, glob, os
here = os.path.dirname(os.path.abspath(__file__))
test = json.load(open(sys.argv[1])); dev = json.load(open(sys.argv[2])) if len(sys.argv) > 2 else {"documents": []}
out = sys.argv[3] if len(sys.argv) > 3 else os.path.join(here, "fresh45.json")
PER = int(sys.argv[4]) if len(sys.argv) > 4 else 15
PREFIX = sys.argv[5] if len(sys.argv) > 5 else "clean"
docs = {("test", int(d["id"])): d for d in test["documents"]}
docs.update({("dev", int(d["id"])): d for d in dev["documents"]})
H = {k: v["hypothesis"] for k, v in test["labels"].items()}
STOP = set("the a an of to and or in for any with by is are be shall may not that this such as on at from its their".split())
words = lambda s: {w for w in re.findall(r"[a-z]+", s.lower()) if w not in STOP}

# ---- every document already used anywhere (by id where the set has one, by evidence text where it does not)
used, texts = set(), []
for f in glob.glob(os.path.join(here, "*.json")):
    if os.path.basename(f).startswith("holdout_") and not os.environ.get("EXCLUDE_HELDOUT"): continue          # the v14 held-out files are excluded only when asked (EXCLUDE_HELDOUT=1): a NEW untouched sample must not reuse them
    if os.path.abspath(f) == os.path.abspath(out) or os.path.splitext(os.path.abspath(f))[0] == os.path.splitext(os.path.abspath(out))[0] + "_retrieved": continue
    try: d = json.load(open(f))
    except Exception: continue
    if not isinstance(d, list): continue
    for r in d:
        if isinstance(r, dict) and r.get("doc") is not None and r.get("split"):
            used.add((r["split"], int(r["doc"])))
        if isinstance(r, dict) and isinstance(r.get("evidence"), str):
            texts += [t.strip() for t in re.split(r"\n+", r["evidence"]) if len(t.strip()) > 60]
for key, d in docs.items():
    if key in used: continue
    flat = d["text"]
    pass   # documents are excluded by id only; individual rows whose evidence sentence was already used are dropped below (row-level dedup)

def spans_of(d):
    return [d["text"][a:b] for a, b in json.loads(d["spans"]) if isinstance(d["spans"], str)] if isinstance(d["spans"], str) \
        else [d["text"][a:b] for a, b in d["spans"]]

rows = []
for (split, did), d in docs.items():
    if split != "test" or (split, did) in used: continue
    sp = spans_of(d)
    ann = d["annotation_sets"]; ann = json.loads(ann) if isinstance(ann, str) else ann
    for hid, a in ann[0]["annotations"].items():
        if hid not in H: continue
        lab = a["choice"]
        if lab in ("Entailment", "Contradiction"):
            ev = "\n".join(sp[i] for i in a["spans"] if i < len(sp))
        else:
            hw = words(H[hid]); sc = sorted(range(len(sp)), key=lambda i: -len(hw & words(sp[i])))[:2]
            ev = "\n".join(sp[i] for i in sorted(sc))
        if len(ev) < 30 or len(ev) > 2500: continue
        if any(len(t) >= 100 and t[:100] in ev for t in texts): continue      # identical template sentence already seen in a development set
        rows.append({"doc": did, "split": split, "hid": hid, "hypothesis": H[hid], "evidence": ev, "correct_label": lab})

random.seed(2026)
random.shuffle(rows)
pick, per_doc, per_h = [], {}, {}
for lab in ("Entailment", "Contradiction", "NotMentioned"):
    n = 0; per_doc = {}; per_h = {}
    for r in rows:
        if r["correct_label"] != lab or per_doc.get(r["doc"], 0) >= 2 or per_h.get(r["hid"], 0) >= 3: continue
        pick.append(r); per_doc[r["doc"]] = per_doc.get(r["doc"], 0) + 1; per_h[r["hid"]] = per_h.get(r["hid"], 0) + 1; n += 1
        if n == PER: break
for i, r in enumerate(pick): r["id"] = f"{PREFIX}_{i}"; r["evidence_source"] = "gold evidence spans (E/C) / top-2 lexical spans (NotMentioned)  [oracle-style evidence]"
json.dump(pick, open(out, "w"), indent=1)
# SECOND file: the same claims, but evidence = the top-K spans of the SAME document ranked by word overlap with the claim, for EVERY row (no gold spans).
# This is claim-dependent RETRIEVAL, a separate documented reasoning-stage step: the translation of each span stays claim-independent.
K_RET = int(os.environ.get("RETRIEVE_K", "3"))
ret = []
for r in pick:
    d = docs[(r["split"], r["doc"])]; sp = spans_of(d); hw = words(r["hypothesis"])
    top = sorted(sorted(range(len(sp)), key=lambda i: -len(hw & words(sp[i])))[:K_RET])
    ret.append(dict(r, evidence="\n".join(sp[i] for i in top)[:3000], evidence_source=f"top-{K_RET} lexical spans of the whole document (retrieval, no gold spans)", id=r["id"] + "r"))
json.dump(ret, open(os.path.splitext(out)[0] + "_retrieved.json", "w"), indent=1)
print("unused test documents:", len({r['doc'] for r in rows}), "| used documents excluded:", len(used))
print("rows:", len(pick), "| per label:", {l: sum(r['correct_label'] == l for r in pick) for l in ('Entailment', 'Contradiction', 'NotMentioned')})
print("documents:", len({r['doc'] for r in pick}), "| claim types:", len({r['hid'] for r in pick}))
