"""FRESH end-to-end evaluation on UNSEEN contract sentences (translator -> validation -> compile -> back-translation -> verifier -> live ONA).
Nothing is replayed from saved translations: every sentence goes through the extraction prompt now.
usage:  export OPENAI_API_KEY=...        (typed in your own terminal; never paste it anywhere)
        python3 a3_fresh_eval.py fresh_sentences_v12.json fresh_v12_out.xlsx [--model gpt-4o] [--mock]
  --mock  uses a tiny hand-built stand-in translator for 3 sentences, ONLY to smoke-test this script offline. Its numbers mean nothing.
The sentences in fresh_sentences_v12.json were written by Claude for this check (not taken from ContractNLI), each with an independent
'facets' checklist (modality, who acts / receives, quantifiers, or-group, only-if, duration, time word...). The facet check reads ONLY the English
reconstructed from the Narsese with simple regexes that do not share code with the verifier."""
import copy, json, os, re, sys
import a3_core as K, a3_backtrans as B, a2_ona as O

DUMMY = {"pred": "None", "tuple": "(*, None)", "defs": []}


def facet_check(f, recon):
    r = recon.lower(); ok, bad = [], []
    def chk(name, cond): (ok if cond else bad).append(name)
    if "modal" in f: chk("modal", re.search(r"\b" + re.escape(f["modal"]) + r"\b", r) is not None and (f["modal"] == "must not" or not (f["modal"] == "must" and re.search(r"\bmust not\b", r) and not re.search(r"\bmust\b(?! not)", r))))
    fam = {"receiving": "receiving party", "disclosing": "disclosing party"}
    if "actor" in f:
        pos = B.role_positions(recon); chk("actor", f["actor"] in pos["actor"])
    if "recipient" in f: chk("recipient", f["recipient"] in B.role_positions(recon)["recipient"])
    if "source" in f: chk("source", f["source"] in B.role_positions(recon)["source"])
    if "owner" in f: chk("owner", f["owner"] in B.role_positions(recon)["owner"])
    for q in f.get("quant", []): chk("quant:" + q, re.search(r"\b(" + q + (r"|every" if q == "each" else "") + r")\b", r) is not None)
    if "or_group" in f: chk("or_group", re.search(r"\beither\b", r) is not None and re.search(r"\bor\b", r) is not None and all(x[:5] in r for x in f["or_group"]))
    if "and_group" in f: chk("and_group", all(x[:5] in r for x in f["and_group"]) and not re.search(r"\beither\b", r))
    if "necessity" in f: chk("necessity", (re.search(r"\bonly if\b", r) is not None) == (f["necessity"] == "only if") and re.search(r"\bif\b", r) is not None)
    if "duration" in f: chk("duration", re.search(r"\b%s %ss?\b" % (f["duration"][0], f["duration"][1]), r) is not None)
    if "time_word" in f: chk("time_word", f["time_word"] in r)
    if "other_than" in f: chk("other_than", "other than" in r)
    if "unless" in f: chk("unless", "unless" in r or "other than" in r)
    if "whether" in f: chk("whether", "whether" in r)
    for w in f.get("qualifier_words", []) + f.get("number_words", []): chk("word:" + w, w in r)
    # a list may be written as ONE list term or distributed into separate facts (equivalent for may / includes / must-and): both count
    if "or_list" in f: chk("or_list", re.search(r"\bany one of\b|\bor\b", r) is not None or r.count(" may ") >= f["or_list"])
    if "and_list" in f: chk("and_list", r.count(",") + r.count(" and ") >= f["and_list"] - 1 or "all of" in r or r.count(" includes ") >= f["and_list"])
    if "excludes" in f: chk("excludes", "does not include" in r)
    return ok, bad


def compile_all(stmts):
    out = []
    for i, s in enumerate(stmts):
        if s["force"] == "fact" and not s["acts"]: continue
        units = [u for u in K.flatten(stmts) if u["stmt"] == i]
        for u in units: u["relation"], u["why"] = "unrelated", ""
        try: base, extra = K.compile_units(units, DUMMY)
        except Exception: continue
        seen = set()
        for l, _ in base:
            if l not in seen: seen.add(l); out.append(l)
    return out


class Mock:
    """smoke-test stand-in: returns correct hand-built forms for u03, u05, u09 only"""
    def evidence(self, ex):
        import a3_pattern_tests as T
        t = ex["evidence"]
        if "protect all" in t: return {"statements": [T.stmt(t.rstrip("."), "obligation", "shall", "ReceivingParty", "the Receiving Party", "protect", "all Confidential Information")], "ignored": []}
        if "return or destroy" in t: return {"statements": [T._two(T.stmt(t.rstrip("."), "obligation", "must", "ReceivingParty", "the Receiving Party", "return", "the Confidential Information"), "destroy")], "ignored": []}
        if "promptly" in t: return {"statements": [T.stmt(t.rstrip("."), "obligation", "shall", "ReceivingParty", "the Receiving Party", "notify", "the Disclosing Party", {"time": {"text": "promptly", "term": "Promptly"}})], "ignored": []}
        return {"statements": [], "ignored": []}


def main():
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    src, outx = args[0], args[1]
    model = sys.argv[sys.argv.index("--model") + 1] if "--model" in sys.argv else "gpt-4o"
    if "--mock" in sys.argv: tr = Mock()
    else:
        from a3_translate import LLMTranslator
        tr = LLMTranslator(model=model)
    rows = []
    for ex in json.load(open(src)):
        raw = tr.evidence({"evidence": ex["text"], "id": ex["id"]})
        stmts, errs = [], []
        for s in raw.get("statements", []):
            v = K.validate_statement(s)
            if v and v[0]: stmts.append(v[0])
            else: errs.append("; ".join(v[1]) if v else "invalid")
        stmts, _ = K.drop_carveout_echo(stmts)
        stmts, cflags = K.condition_context_check(stmts, ex["text"])
        flags = [f"UNSUPPORTED statement: {e}" for e in errs] + [f["detail"] for f in cflags]
        for st in stmts:
            for a in st["acts"]:
                for k, sl in [("object", a["object"])] + list(a["slots"].items()):
                    if sl.get("partial"): flags.append(f"PARTIAL {k}: " + "; ".join(sl.get("partial_notes") or ["not decomposed"]))
            if st.get("act_op_mixed"): flags.append("PARTIAL acts: mixed and/or, grouping not guessed")
        base = compile_all(stmts)
        v = B.verify(ex["text"], base) if base else {"verdict": "NOT_TRANSLATED", "ok": False, "reconstruction": "", "issues": [("not_translated", "nothing compiled")], "lexical_coverage": 0}
        ona = None
        if base:
            try:
                o = O.run(base, "<(*, None, None) --> Obligated>?", cycles=5); ona = (not o.get("error")) and (not o.get("dropped"))
            except Exception: ona = False
        status = "UNSUPPORTED" if (errs and not base) else "NOT_TRANSLATED" if not base else ("PARTIAL" if flags else "COMPILED")
        verdict = v["verdict"] if status != "PARTIAL" else ("PARTIAL" if v["ok"] else "FAIL")
        fo, fb = facet_check(ex.get("facets", {}), v["reconstruction"]) if base else ([], list(ex.get("facets", {}).keys()))
        rows.append({"id": ex["id"], "text": ex["text"], "narsese": base, "recon": v["reconstruction"], "status": status, "verdict": verdict,
                     "issues": [f"{k}: {d}" for k, d in v["issues"]], "flags": flags, "ona_ok": ona, "facets_ok": fo, "facets_bad": fb, "lex": v.get("lexical_coverage")})
        print(ex["id"], status, verdict, "ONA" if ona else ("-" if ona is None else "REJECTED"), "facets missed:", fb)
    json.dump(rows, open(outx.replace(".xlsx", ".json"), "w"), indent=1)
    from openpyxl import Workbook
    from openpyxl.styles import Font, PatternFill, Alignment
    clean = lambda x: re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f]", "", x) if isinstance(x, str) else x
    wb = Workbook(); ws = wb.active; ws.title = "Fresh evaluation"
    head = ["ID", "Original English", "Compiled Narsese", "Reconstructed English (from Narsese only)", "Status", "Automated validation", "Identified errors", "Flags", "Live ONA accepted", "Facet oracle: met", "Facet oracle: missed",
            "HUMAN: meaning preserved? (Y/N)", "HUMAN: readable Narsese? (Y/N)", "HUMAN: natural English? (Y/N)", "HUMAN notes"]
    ws.append(head)
    for r in rows:
        ws.append([clean(x) for x in [r["id"], r["text"], "\n".join(r["narsese"]), r["recon"], r["status"], r["verdict"], "\n".join(r["issues"]), "\n".join(r["flags"]), str(r["ona_ok"]),
                                     ", ".join(r["facets_ok"]), ", ".join(r["facets_bad"]), "", "", "", ""]])
    for c in ws[1]: c.font = Font(name="Arial", bold=True, color="FFFFFF"); c.fill = PatternFill("solid", fgColor="1F3864")
    for row in ws.iter_rows(min_row=2):
        for c in row:
            c.font = Font(name="Arial", size=10); c.alignment = Alignment(wrap_text=True, vertical="top")
            if c.column >= 12: c.fill = PatternFill("solid", fgColor="FFF2CC")
    for i, w in enumerate([8, 45, 60, 50, 14, 14, 45, 40, 10, 24, 24, 14, 14, 14, 30], 1): ws.column_dimensions[chr(64 + i)].width = w
    ws.freeze_panes = "C2"; wb.save(outx)
    n = len(rows); c = lambda f: sum(1 for r in rows if f(r))
    print(f"\n{n} sentences | COMPILED {c(lambda r: r['status']=='COMPILED')} PARTIAL {c(lambda r: r['status']=='PARTIAL')} UNSUPPORTED {c(lambda r: r['status']=='UNSUPPORTED')} NOT_TRANSLATED {c(lambda r: r['status']=='NOT_TRANSLATED')}"
          f" | verifier PASS {c(lambda r: r['verdict']=='PASS')} | live ONA accepted {c(lambda r: r['ona_ok'])}/{c(lambda r: r['ona_ok'] is not None)}"
          f" | all facets met {c(lambda r: r['narsese'] and not r['facets_bad'])}")


if __name__ == "__main__":
    main()
