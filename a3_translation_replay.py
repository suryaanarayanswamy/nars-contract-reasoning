"""Offline TRANSLATION-ONLY replay: the saved extraction frames of a live run -> the CURRENT validator + compiler + back-translator -> per-statement results.
No API, no claim, no reasoning. Used to compare code versions on IDENTICAL extractions.
    python3 a3_translation_replay.py SAVED_results.json EVIDENCE.json OUT.json [--only ho_0,ho_5]"""
import copy, json, os, sys, collections
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import a3_holdout_eval as H, a3_core as K

def replay(rows, evid, only=None):
    out, unsupported = [], []
    for r in rows:
        if only and r["id"] not in only: continue
        r = copy.deepcopy(r); ev = evid.get(r["id"], "")
        keep, kept_idx = [], []
        for k, s in enumerate(r["statements"]):
            clean, errs = K.validate_statement(copy.deepcopy(s))
            if clean: keep.append(clean); kept_idx.append(k)
            else: unsupported.append({"id": r["id"], "stmt": k, "quote": s.get("quote", ""), "errors": errs})
        for s, k in zip(keep, kept_idx): s["_orig"] = k                   # remember the position in the saved extraction (statements can be removed below)
        n0 = len(keep)
        keep, _ = K.drop_carveout_echo(keep)
        keep, bad = K.unsupported_inferred(keep)
        unsupported += [dict(b, id=r["id"], errors=[b["reason"]]) for b in bad]
        keep, _ = K.condition_context_check(keep, ev)
        r["statements"] = keep
        res = H.per_statement(r, ev)
        for x in res: x["orig_stmt"] = keep[x["stmt"]].get("_orig", x["stmt"]) if x["stmt"] < len(keep) else x["stmt"]
        out += res
    return out, unsupported

if __name__ == "__main__":
    src, evf, outf = sys.argv[1:4]
    only = set(sys.argv[sys.argv.index("--only") + 1].split(",")) if "--only" in sys.argv else None
    d = json.load(open(src)); d = d[0] if isinstance(d, list) else d
    evid = {x["id"]: x["evidence"] for x in json.load(open(evf))}
    res, uns = replay(d["rows"], evid, only)
    json.dump({"statements": res, "unsupported": uns}, open(outf, "w"), indent=1, default=str)
    print(os.path.basename(HERE), len(res), "statements;", len(uns), "rejected by validator;", dict(collections.Counter(s["verdict"] for s in res)),
          "status", dict(collections.Counter(s["status"] for s in res)), "ona_ok", sum(bool(s.get("ona_ok")) for s in res))
