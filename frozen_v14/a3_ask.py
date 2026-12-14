"""
Ask a contract questions in the terminal.  The model reads the WHOLE contract like a person would and answers in plain words,
quoting the clauses it relied on.  Every quote is checked against the contract text (word for word).

  python3 a3_ask.py my_nda.txt                     # plain mode: read the contract, answer your questions
  python3 a3_ask.py my_nda.txt --pipeline          # also run our pipeline (translation -> checks -> ONA) on the quoted clauses
  python3 a3_ask.py my_nda.pdf --question "Can the other side keep a copy after the deal ends?"

Contract formats: .txt / .md (best), .pdf (needs `pip install pypdf`, or the `pdftotext` program), .docx (needs `pip install python-docx`).
Needs OPENAI_API_KEY in your terminal.  Type  q  to quit.  Every question and answer is also saved to  <contract>_ask_log.json.
"""
import argparse, hashlib, json, os, re, shutil, subprocess, sys

READ_SYSTEM = """You are a careful lawyer's assistant. You are given the full text of a contract and a question about it.
Answer like a sensible person reading the contract: short, plain words, no legalese, based ONLY on the contract text.
If the contract does not address the question, say so; do not guess from general knowledge.

Output ONLY JSON:
{
 "answer": "<2-4 plain sentences that answer the question>",
 "verdict": "Yes | No | Not mentioned | Depends",
 "claim": "<the question rewritten as ONE statement about the contract, in the style 'Receiving Party shall not ...' / 'Confidential Information may include ...'>",
 "label": "Entailment | Contradiction | NotMentioned   (does the contract SUPPORT the claim, CONTRADICT it, or not address it; it must agree with your verdict: verdict Not mentioned means NotMentioned)",
 "quotes": ["<exact sentences copied word for word from the contract that you relied on; at most 5; empty list if none>"]
}"""

STRICT_ADD = """

STRICT MODE. Answer "Not mentioned" unless a clause of the contract DIRECTLY and EXPLICITLY addresses the question.
Do not infer an answer from related clauses. Examples of what NOT to do: do not treat a broad definition of confidential information as
meaning "no marking is required"; do not treat an exclusion for independently OBTAINED information as a statement about independently DEVELOPING.
If a clause only touches the question, set verdict to "Not mentioned", and name that clause in the answer so the reader can judge.
Use "Depends" only when the contract itself makes the answer conditional."""

MAX_CHARS = 300_000        # about 75k tokens; longer contracts are cut (and you are told)


# ------------------------------------------------------------------ reading the contract file
def load_contract(path):
    ext = os.path.splitext(path)[1].lower()
    if ext in (".txt", ".md", ""):
        return open(path, encoding="utf-8", errors="replace").read()
    if ext == ".pdf":
        try:
            from pypdf import PdfReader
            return "\n".join((p.extract_text() or "") for p in PdfReader(path).pages)
        except ImportError:
            pass
        if shutil.which("pdftotext"):
            return subprocess.run(["pdftotext", "-layout", path, "-"], capture_output=True, text=True).stdout
        sys.exit("Cannot read the PDF: run  pip install pypdf  (or save the contract as .txt and use that).")
    if ext == ".docx":
        try:
            import docx
            return "\n".join(p.text for p in docx.Document(path).paragraphs)
        except ImportError:
            sys.exit("Cannot read the .docx: run  pip install python-docx  (or save the contract as .txt).")
    sys.exit(f"Unsupported file type {ext}. Use .txt, .pdf or .docx.")


def _norm(s):
    """compare text ignoring spaces, case and every kind of quotation mark (the contract has curly quotes, the model often writes straight ones)"""
    s = re.sub(r"[\u201c\u201d\u2018\u2019\"'`]", "", s)
    return re.sub(r"\s+", " ", s).strip().lower()


def verify_quotes(contract, quotes):
    """-> [(quote, True/False)]: is each quote really in the contract?  A quote with '...' in it is checked piece by piece."""
    c = _norm(contract)
    out = []
    for q in quotes:
        if not isinstance(q, str) or not q.strip():
            continue
        parts = [p for p in re.split(r"\.{3,}|\u2026", q) if len(_norm(p)) >= 12]
        out.append((q, bool(parts) and all(_norm(p) in c for p in parts)))
    return out


# ------------------------------------------------------------------ the model
def make_llm(model):
    from openai import OpenAI
    client = OpenAI()
    def llm(system, user):
        r = client.chat.completions.create(model=model, temperature=0, response_format={"type": "json_object"},
                                           messages=[{"role": "system", "content": system}, {"role": "user", "content": user}])
        return r.choices[0].message.content
    return llm


def read_and_answer(llm, contract, question, cache=None, model="", strict=False):
    user = f"CONTRACT:\n\"\"\"\n{contract}\n\"\"\"\n\nQUESTION: {question}\n\nOutput:"
    system = READ_SYSTEM + (STRICT_ADD if strict else "")
    key = hashlib.sha1(f"{model}|{int(strict)}|{user}".encode()).hexdigest()
    if cache is not None and key in cache:
        return cache[key]
    try:
        out = json.loads(llm(system, user))
    except Exception as e:
        out = {"answer": f"(the model's reply could not be read: {e})", "verdict": "Not mentioned", "claim": question, "label": "NotMentioned", "quotes": []}
    out.setdefault("quotes", []); out.setdefault("label", "NotMentioned"); out.setdefault("claim", question)
    if cache is not None:
        cache[key] = out
    return out


# ------------------------------------------------------------------ our pipeline on the quoted clauses
def run_pipeline(claim, evidence, tr, qid="q", aligner=None):
    try:
        import a3_short_run as R          # the version of a3_run.py that has --pieces (a3_run.py itself is left untouched)
    except ImportError:
        sys.exit("a3_short_run.py is missing from this folder (copy it from pieces_update.zip); it is needed for --pipeline.")
    ex = {"id": qid, "hypothesis": claim, "evidence": evidence, "correct_label": None}
    return R.process(ex, tr, aligner or tr, pieces=True)


def show(out, verified, pipe=None, width=100):
    import textwrap
    P = lambda s="": print(s)
    P("\n" + "-" * 70)
    P("ANSWER  (" + str(out.get("verdict", "?")) + ")")
    for line in textwrap.wrap(str(out.get("answer", "")), width): P("  " + line)
    if verified:
        P("\nCLAUSES IT RELIED ON  (checked against the contract text):")
        for q, ok in verified:
            P(("  [found in contract]   " if ok else "  [NOT FOUND - paraphrased?]  ") + textwrap.shorten(q, 230))
    else:
        P("\n(no clauses quoted)")
    P(f"\nClaim form:  {out.get('claim')}")
    P(f"Plain-reading label:  {out.get('label')}")
    if pipe is not None:
        import a3_pieces as PC
        P("\nOUR PIPELINE  (AI translation -> checks -> ONA)")
        P(f"  label from ONA:  {pipe['predicted_label']}    word coverage {pipe['ledger']['covered_pct']:.0%}    flags {len(pipe['flags'])}")
        agree = "AGREE" if pipe["predicted_label"] == out.get("label") else "DISAGREE"
        P(f"  plain reading vs pipeline:  {agree}")
        for f in pipe["flags"][:5]: P(f"  - flag {f['type']}: {str(f['detail'])[:120]}")
        txt = PC.card_text(pipe)
        if txt:
            P("\n  Pieces ONA received:")
            for l in txt.splitlines(): P("    " + l)
    P("-" * 70)


def main():
    ap = argparse.ArgumentParser(description="Ask a contract questions in the terminal.")
    ap.add_argument("contract"); ap.add_argument("--model", default="gpt-4o")
    ap.add_argument("--question", default=None, help="ask one question and exit")
    ap.add_argument("--strict", action="store_true", help="answer 'Not mentioned' unless a clause directly and explicitly answers the question")
    ap.add_argument("--pipeline", action="store_true", help="also run the translation + ONA pipeline on the clauses the model quoted")
    a = ap.parse_args()
    if not os.environ.get("OPENAI_API_KEY"):
        sys.exit("OPENAI_API_KEY is not set. In this terminal run:  export OPENAI_API_KEY=...")
    contract = load_contract(a.contract)
    if len(contract.strip()) < 200:
        sys.exit("The contract text looks empty. If it is a scanned PDF, it has no text layer; save it as text first.")
    if len(contract) > MAX_CHARS:
        print(f"Note: the contract has {len(contract):,} characters; only the first {MAX_CHARS:,} are read.")
        contract = contract[:MAX_CHARS]
    llm = make_llm(a.model)
    tr = None
    if a.pipeline:
        from a3_translate import LLMTranslator
        tr = LLMTranslator(model=a.model)
    base = os.path.splitext(a.contract)[0]
    cache_file = base + "_ask_cache.json"; log_file = base + "_ask_log.json"
    cache = json.load(open(cache_file)) if os.path.exists(cache_file) else {}
    log = json.load(open(log_file)) if os.path.exists(log_file) else []
    print(f"Contract loaded: {len(contract):,} characters. Ask anything about it (q to quit).")
    qs = iter([a.question]) if a.question else None
    n = 0
    while True:
        if qs is not None:
            q = next(qs, None)
            if q is None: break
        else:
            try: q = input("\nQuestion> ").strip()
            except (EOFError, KeyboardInterrupt): print(); break
        if not q: continue
        if q.lower() in ("q", "quit", "exit"): break
        out = read_and_answer(llm, contract, q, cache, a.model, strict=a.strict)
        json.dump(cache, open(cache_file, "w"))
        ver = verify_quotes(contract, out.get("quotes", []))
        pipe = None; pipe_err = None
        if a.pipeline:
            n += 1
            evidence = "\n".join(qt for qt, ok in ver if ok)
            try:
                pipe = run_pipeline(out.get("claim") or q, evidence, tr, qid=f"ask_{len(log) + 1}")
            except Exception as e:
                import traceback
                pipe_err = f"{type(e).__name__}: {e}"
                print(f"\n!! PIPELINE FAILED: {pipe_err}\n" + "".join(traceback.format_exc().splitlines(True)[-6:]))
        show(out, ver, pipe)
        log.append({"question": q, "answer": out, "quotes_found": [ok for _, ok in ver],
                    "strict": a.strict, "pipeline_error": pipe_err,
                    "pipeline_label": pipe["predicted_label"] if pipe else None,
                    "pipeline_flags": [f"{f['type']}: {f['detail']}" for f in pipe["flags"]] if pipe else None,
                    "pipeline_understood": pipe["english"] if pipe else None,
                    "pipeline_hypothesis_understood": pipe["hypothesis_english"] if pipe else None,
                    "pipeline_alignment": [f"S{a['stmt']} {a['relation']}: {a['why'][:150]}" for a in pipe["alignment"]] if pipe else None,
                    "pipeline_cards": __import__("a3_pieces").card_text(pipe) if pipe else None})
        json.dump(log, open(log_file, "w"), indent=1)
    print(f"Saved {log_file}")


if __name__ == "__main__":
    main()
