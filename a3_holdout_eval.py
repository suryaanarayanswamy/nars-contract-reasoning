"""FROZEN-PIPELINE EVALUATION on a held-out ContractNLI set (documents never used for development).
ONE command runs everything that needs the API; the rest is offline:
    python3 a3_holdout_eval.py --model gpt-4o               (type OPENAI_API_KEY in YOUR terminal first; ONA_PATH must be set)
Systems compared on exactly the same claims (same rows, same evidence):
  P0  plain LLM                    the same model answers directly from the same evidence (no translation, no NARS)
  P1  native ONA                   LLM-translated contract + FIXED, validated claim translation + ontology-native relation (no LLM alignment), strict (no assumed facts)
  P2  ONA + claim alignment        as P1 but the relation comes from an LLM alignment step, strict
  P3  + assumed facts              P2 plus lenient-mode assumptions about condition atoms (NOT stated by the contract)
  P4  + external scope rule        P2 plus the hand-written a3_scope rule (outside ONA) when ONA says NotMentioned
  P5  complete hybrid              P2 + assumed facts + scope rule
Other modes (no API):  --replay SAVED_a3_results.json  re-runs the SAVED translations + saved alignments of a development set through the current code.
Never tune against the held-out file: the file hashes are recorded in FROZEN.json and printed in the report."""
import argparse, copy, hashlib, json, os, re, sys, time
from collections import Counter
import a3_core as K, a3_backtrans as B, a2_ona as O, a3_run as R, a3_align as AL, a3_scope as SC
LABELS = ("Entailment", "Contradiction", "NotMentioned")
HERE = os.path.dirname(os.path.abspath(__file__))
FROZEN_FILES = ["a2_ona.py", "a2_vocab.py", "a3_core.py", "a3_decompose.py", "a3_backtrans.py", "a3_pieces.py", "a3_run.py", "a3_align.py", "a3_scope.py",
                "a3_translate.py", "a3_hyp_gold.json", "a3_holdout_eval.py"]
REL_TYPES = {"actor_role_error", "recipient_role_error", "source_role_error", "ownership_error", "quantifier_error", "quantifier_lost", "action_group_error", "condition_type_error", "time_relation_error", "scope_error", "list_operator_error", "reversed", "only_lost", "exception_lost", "exception_operand_lost", "added_condition", "added_exception", "role_lost", "whether_or_not_lost"}
DUMMY = {"pred": "None", "tuple": "(*, None)", "defs": []}


def sha(path): return hashlib.sha256(open(path, "rb").read()).hexdigest()[:16]


# ---------------------------------------------------------------------------------------------- translators
class FixedClaimsMixin:
    """claims are NOT translated by the LLM: the 17 ContractNLI hypotheses have ONE fixed translation (a3_hyp_gold.json), checked by the verifier"""
    def hypothesis_frame(self, text):
        import a2_vocab as V
        hit = V.lookup_hypothesis(text)
        frames = json.load(open(os.path.join(HERE, "a3_hyp_gold.json")))
        return frames.get(hit[0]) if hit else None


def make_llm(model):
    from a3_translate import LLMTranslator
    class T(FixedClaimsMixin, LLMTranslator): pass
    return T(model=model, verify_model=None)


class Replay(FixedClaimsMixin):
    """saved translations + saved alignments of an earlier run (no API)"""
    def __init__(self, results):
        self.by = {r["id"]: r for r in results}
    def evidence(self, ex):
        r = self.by[ex["id"]]; return {"statements": copy.deepcopy(r["statements"]), "ignored": r.get("ignored", [])}
    def repair(self, *a, **k): return None
    def align(self, ex, hyp_stmt, hyp, units, stmts):
        rel = {a["text"]: (a["relation"], a.get("why", "")) for a in self.by[ex["id"]].get("alignment", [])}
        return [rel.get(u["desc"], ("unrelated", "no saved alignment")) for u in units]


# ---------------------------------------------------------------------------------------------- metrics
def confusion(gold, pred):
    return [[sum(1 for g, p in zip(gold, pred) if g == a and p == b) for b in LABELS] for a in LABELS]

def metrics(gold, pred):
    cm = confusion(gold, pred); n = len(gold); per = {}
    for i, l in enumerate(LABELS):
        tp = cm[i][i]; fp = sum(cm[j][i] for j in range(3)) - tp; fn = sum(cm[i]) - tp
        p = tp / (tp + fp) if tp + fp else 0.0; r = tp / (tp + fn) if tp + fn else 0.0
        per[l] = {"precision": p, "recall": r, "f1": 2 * p * r / (p + r) if p + r else 0.0, "support": sum(cm[i])}
    return {"n": n, "accuracy": sum(cm[i][i] for i in range(3)) / n if n else 0.0, "macro_f1": sum(v["f1"] for v in per.values()) / 3, "per_class": per, "confusion": cm}


# ---------------------------------------------------------------------------------------------- translation-quality measurements
_ATOM = re.compile(r"[A-Za-z][A-Za-z0-9_]*")
_OPS = {"Cond", "Act", "Which", "ToDo", "Event", "Comparison", "AtLeastAs", "AtMostAs", "EquallyAs"} | set(B.VALUE_OPS)

def depth(line):
    d = m = 0
    for ch in line:
        if ch in "(<": d += 1; m = max(m, d)
        elif ch in ")>": d -= 1
    return m

def words_in(atom): return len([w for w in re.findall(r"[A-Z][a-z0-9]*|[a-z]+[0-9]*", atom.split("_")[-1]) if w])

def _slots(l):
    try: return O.slots_needed(l)
    except Exception: return -1                      # not parseable = invalid Narsese; counted in 'invalid_lines'


def narsese_stats(lines):
    lines = [l for l in lines if not l.startswith("//")]
    defined = {m.group(1) for l in lines for m in [re.match(r"^<([A-Za-z0-9_]+) <-> ", l)] if m}
    atoms = Counter(a for l in lines if "<->" not in l for a in _ATOM.findall(l))
    opaque3 = sorted(a for a in atoms if a not in _OPS and a not in defined and words_in(a) >= 3 and not a.startswith(("object_", "recipient_", "purpose_", "manner_", "time_", "place_", "source_", "item_", "subject_")))
    opaque4 = [a for a in opaque3 if words_in(a) >= 4]
    return {"lines": len(lines), "avg_chars": sum(map(len, lines)) / len(lines) if lines else 0, "max_chars": max(map(len, lines), default=0),
            "avg_depth": sum(map(depth, lines)) / len(lines) if lines else 0, "max_depth": max(map(depth, lines), default=0),
            "definition_lines": sum("<->" in l for l in lines), "opaque_atoms_3plus_words": len(opaque3), "opaque_atoms_4plus_words": len(opaque4), "opaque_examples": opaque3[:6],
            "max_slots": max((_slots(l) for l in lines), default=0), "invalid_lines": sum(_slots(l) < 0 for l in lines)}

def per_statement(r, evidence):
    """recompile every statement of a row ALONE (claim-independent), back-translate from the Narsese only, verify, run through ONA. AUTOMATIC checks only."""
    out = []
    stmts = r["statements"]
    for i, s in enumerate(stmts):
        units = [u for u in K.flatten(stmts) if u["stmt"] == i]
        for u in units: u["relation"], u["why"] = "unrelated", ""
        if not units:
            out.append({"id": r["id"], "stmt": i, "quote": s.get("quote", ""), "status": "NOT_TRANSLATED", "verdict": "NOT_TRANSLATED", "lines": [], "flags": ["no unit"], "issues": []}); continue
        base, extra = K.compile_units(units, DUMMY)
        seen, lines = set(), []
        for l, _ in base:
            if l not in seen: seen.add(l); lines.append(l)
        flags = []
        for a in s["acts"]:
            for k, sl in [("object", a["object"])] + list(a["slots"].items()):
                if sl.get("partial"): flags.append(f"PARTIAL {k}: " + "; ".join(sl.get("partial_notes") or ["not decomposed"]))
        if s.get("act_op_mixed"): flags.append("PARTIAL acts: mixed and/or not grouped")
        v = B.verify(K.verify_source(s, evidence), lines)
        try:
            o = O.run(lines, "<(*, None, None) --> Obligated>?", cycles=5); syn = (not o.get("error")) and (not o.get("dropped"))
        except Exception: syn = False
        status = "PARTIAL" if flags else "COMPILED"
        verdict = v["verdict"] if status != "PARTIAL" else ("PARTIAL" if v["ok"] else "FAIL")
        out.append({"id": r["id"], "stmt": i, "quote": s["quote"], "status": status, "verdict": verdict, "lines": lines, "recon": v["reconstruction"], "lexical": v.get("lexical_coverage"),
                    "issues": [f"{k}: {d}" for k, d in v["issues"]], "flags": flags, "ona_ok": syn, "stats": narsese_stats(lines)})
    return out


# ---------------------------------------------------------------------------------------------- one dataset, all systems
def labels_for(r_llm, r_nat):
    """-> {system: label} from the two processed rows (LLM-aligned and ontology-native)."""
    ex_h = r_llm["hypothesis"]; quotes = [s.get("quote") for s in r_llm["statements"]]
    sc = SC.marking_label(quotes, ex_h); scl = sc[0] if sc else None
    strict = O.label_from_frequency(r_llm["strict"]["frequency"]); lenient = O.label_from_frequency(r_llm["lenient"]["frequency"])
    nat = O.label_from_frequency(r_nat["strict"]["frequency"])
    return {"P1 native ONA": nat, "P2 ONA + claim alignment": strict, "P3 + assumed facts": lenient,
            "P4 + external scope rule": (scl if strict == "NotMentioned" and scl else strict),
            "P5 complete hybrid": (scl if lenient == "NotMentioned" and scl else lenient)}


def evaluate(data, tr, aligner_llm, baseline, tag):
    nat = AL.NativeAligner(); rows, rn, sts = [], [], []
    for ex in data:
        t0 = time.time()
        a = R.process(ex, tr, aligner_llm, repair=hasattr(tr, "model"), compact=True, pieces=True)
        b = R.process(ex, tr, nat, repair=False, compact=True, pieces=False)
        rows.append(a); rn.append(b)
        sts += per_statement(a, ex.get("evidence", ""))
        lab = labels_for(a, b)
        print(f"[{tag}:{ex['id']}] gold {ex['correct_label']:13s} plain {baseline.get(ex['id'], '?'):13s} native {lab['P1 native ONA']:13s} aligned {lab['P2 ONA + claim alignment']:13s} "
              f"hybrid {lab['P5 complete hybrid']:13s} ({time.time() - t0:.0f}s)", flush=True)
    gold = [ex["correct_label"] for ex in data]
    systems = {"P0 plain LLM": [baseline.get(ex["id"], "NotMentioned") for ex in data]}
    per = [labels_for(a, b) for a, b in zip(rows, rn)]
    for k in per[0]: systems[k] = [p[k] for p in per]
    systems["pieces (small pieces, hybrid config)"] = [a["pieces_label"] for a in rows]
    return {"tag": tag, "ids": [ex["id"] for ex in data], "gold": gold, "systems": systems, "metrics": {k: metrics(gold, v) for k, v in systems.items()},
            "rows": rows, "statements": sts}


# ---------------------------------------------------------------------------------------------- baseline (API)
def run_baseline(data, model):
    import a3_baseline as BL
    from openai import OpenAI
    client = OpenAI(); cf = os.environ.get("BASELINE_CACHE", "a3_baseline_cache.json")
    cache = json.load(open(cf)) if os.path.exists(cf) else {}; out = {}
    for ex in data:
        user = f"Passage:\n{ex.get('evidence', '').strip() or '(no passage)'}\n\nClaim: {ex['hypothesis']}\n\nOutput:"
        k = hashlib.sha1(f"{model}|{user}".encode()).hexdigest()
        if k not in cache:
            r = client.chat.completions.create(model=model, temperature=0, response_format={"type": "json_object"},
                                               messages=[{"role": "system", "content": BL.SYSTEM}, {"role": "user", "content": user}])
            try: cache[k] = json.loads(r.choices[0].message.content)
            except Exception: cache[k] = {"label": "NotMentioned"}
            json.dump(cache, open(cf, "w"))
        lab = cache[k].get("label"); out[ex["id"]] = lab if lab in LABELS else "NotMentioned"
    return out


# ---------------------------------------------------------------------------------------------- workbook
def write_xlsx(res_list, path, frozen):
    import openpyxl
    from openpyxl.styles import Font, PatternFill, Alignment
    wb = openpyxl.Workbook(); H = Font(bold=True, color="FFFFFF", name="Arial"); HF = PatternFill("solid", fgColor="1F3864"); Y = PatternFill("solid", fgColor="FFF2CC")
    def sheet(name, head, rows, widths=None, yellow=()):
        ws = wb.create_sheet(name); ws.append(head)
        for c in ws[1]: c.font, c.fill = H, HF
        for r in rows: ws.append([re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f]", "", str(x)) if isinstance(x, str) else x for x in r])
        for i, w in enumerate(widths or [], 1): ws.column_dimensions[openpyxl.utils.get_column_letter(i)].width = w
        for row in ws.iter_rows(min_row=2):
            for c in row:
                c.alignment = Alignment(wrap_text=True, vertical="top")
                if c.column in yellow: c.fill = Y
        ws.freeze_panes = "A2"; return ws
    wb.remove(wb.active)
    sheet("Frozen", ["file", "sha256 (first 16)"], [[k, v] for k, v in frozen.items()], [40, 30])
    rows = []
    for R_ in res_list:
        for k, m in R_["metrics"].items():
            rows.append([R_["tag"], k, m["n"], round(m["accuracy"], 3), round(m["macro_f1"], 3)] + [round(m["per_class"][l][x], 3) for l in LABELS for x in ("precision", "recall", "f1")])
    sheet("Systems", ["dataset", "system", "n", "accuracy", "macro F1"] + [f"{l[:5]} {x}" for l in LABELS for x in ("P", "R", "F1")], rows, [18, 34, 6, 10, 10] + [9] * 9)
    rows = []
    for R_ in res_list:
        for k, m in R_["metrics"].items():
            for i, l in enumerate(LABELS): rows.append([R_["tag"], k, f"gold {l}"] + m["confusion"][i])
    sheet("Confusion matrices", ["dataset", "system", "gold \\ predicted"] + list(LABELS), rows, [18, 34, 22, 14, 14, 14])
    rows = []
    for R_ in res_list:
        for i, rid in enumerate(R_["ids"]):
            rows.append([R_["tag"], rid, R_["rows"][i]["hypothesis"], R_["gold"][i]] + [R_["systems"][k][i] for k in R_["systems"]])
    sheet("Per row", ["dataset", "id", "claim", "gold"] + list(res_list[0]["systems"]), rows, [14, 10, 50, 14] + [16] * 7)
    rows = []
    for R_ in res_list:
        st = R_["statements"]; n = len(st) or 1
        ss = [s["stats"] for s in st if s.get("stats")]
        rows += [[R_["tag"], "statements", len(st)], [R_["tag"], "AUTOMATIC verifier PASS (not human-verified)", f"{sum(s['verdict'] == 'PASS' for s in st)}/{len(st)}"],
                 [R_["tag"], "PARTIAL (honestly flagged)", sum(s["status"] == "PARTIAL" for s in st)], [R_["tag"], "NOT_TRANSLATED / unsupported", sum(s["status"] == "NOT_TRANSLATED" for s in st)],
                 [R_["tag"], "Narsese syntax valid (live ONA accepted, nothing dropped)", f"{sum(bool(s.get('ona_ok')) for s in st)}/{len(st)}"],
                 [R_["tag"], "mean lexical coverage (words of the contract sentence found in the read-back)", round(sum((s.get('lexical') or 0) for s in st) / n, 3)],
                 [R_["tag"], "mean line length (chars)", round(sum(s["avg_chars"] for s in ss) / (len(ss) or 1), 1)], [R_["tag"], "max line length (chars)", max((s["max_chars"] for s in ss), default=0)],
                 [R_["tag"], "mean nesting depth", round(sum(s["avg_depth"] for s in ss) / (len(ss) or 1), 2)], [R_["tag"], "max nesting depth", max((s["max_depth"] for s in ss), default=0)],
                 [R_["tag"], "max ONA slots of one line (limit 128)", max((s["max_slots"] for s in ss), default=0)],
                 [R_["tag"], "Narsese lines that do not parse (invalid syntax)", sum(s.get("invalid_lines", 0) for s in ss)],
                 [R_["tag"], "definition lines (relations kept outside atoms)", sum(s["definition_lines"] for s in ss)],
                 [R_["tag"], "opaque undefined atoms with 3+ words", sum(s["opaque_atoms_3plus_words"] for s in ss)], [R_["tag"], "opaque undefined atoms with 4+ words", sum(s["opaque_atoms_4plus_words"] for s in ss)],
                 [R_["tag"], "statements with a logical-relationship error flagged by the verifier (role/quantifier/condition/group/time/ownership/modality)", sum(any(x.split(":")[0] in REL_TYPES for x in s["issues"]) for s in st)]]
    sheet("Translation quality (automatic)", ["dataset", "measure", "value"], rows, [18, 80, 16])
    rows = []
    for R_ in res_list:
        for s in R_["statements"]:
            rows.append([R_["tag"], s["id"], s["stmt"], s["quote"], "\n".join(s["lines"]), s.get("recon", ""), s["status"], s["verdict"], "; ".join(s["issues"] + s["flags"]), "", "", "", ""])
    sheet("Statements (human check)", ["dataset", "row", "stmt", "contract sentence", "Narsese", "read-back (from Narsese only)", "status", "AUTOMATIC verdict", "issues / flags",
                                       "HUMAN: meaning preserved? (Y/N)", "HUMAN: readable Narsese? (Y/N)", "HUMAN: natural English? (Y/N)", "HUMAN notes"], rows, [10, 9, 6, 50, 60, 50, 12, 14, 40, 14, 14, 14, 24], yellow=(10, 11, 12, 13))
    wb.save(path)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", default="gpt-4o"); ap.add_argument("--data", nargs="*", default=["holdout_v14.json", "holdout_v14_retrieved.json"])
    ap.add_argument("--replay", default=None, help="saved a3 results.json of a DEVELOPMENT set (no API); --data then names that set's input file")
    ap.add_argument("--baseline", default=None, help="saved plain-LLM results.json (with --replay)")
    ap.add_argument("--out", default="holdout_v14_results")
    ap.add_argument("--smoke", action="store_true", help="plumbing test only: a stub translator that extracts nothing and a stub baseline (numbers are meaningless)")
    a = ap.parse_args()
    if not O.check_build(): print("WARNING: ONA build too small; run patch_ona.sh", flush=True)
    frozen = {f: sha(os.path.join(HERE, f)) for f in FROZEN_FILES if os.path.exists(os.path.join(HERE, f))}
    for d in a.data: frozen[d] = sha(os.path.join(HERE, d)) if os.path.exists(os.path.join(HERE, d)) else "missing"
    json.dump(frozen, open("FROZEN.json", "w"), indent=1)
    out = []
    for d in a.data:
        data = json.load(open(d)); tag = os.path.splitext(os.path.basename(d))[0]
        if a.replay:
            res = json.load(open(a.replay)); tr = Replay(res); al = tr
            base = {r["id"]: r["predicted_label"] for r in json.load(open(a.baseline))} if a.baseline else {}
            data = [x for x in data if x["id"] in tr.by]
        elif a.smoke:
            class Stub(FixedClaimsMixin):
                def evidence(self, ex): return {"statements": [], "ignored": []}
                def repair(self, *x, **k): return None
                def align(self, *x, **k): return []
            tr = Stub(); al = tr; base = {}
        else:
            tr = make_llm(a.model); al = tr; base = run_baseline(data, a.model)
        out.append(evaluate(data, tr, al, base, tag))
    json.dump([{k: v for k, v in r.items() if k != "rows"} | {"rows": [{kk: vv for kk, vv in x.items() if kk in ("id", "hypothesis", "predicted_label", "flags", "english", "narsese", "strict", "lenient", "alignment", "statements")} for x in r["rows"]]} for r in out],
              open(a.out + ".json", "w"), indent=1, default=str)
    write_xlsx(out, a.out + ".xlsx", frozen)
    for r in out:
        print(f"\n=== {r['tag']}  (n={len(r['gold'])}) ===")
        for k, m in r["metrics"].items(): print(f"  {k:36s} acc {m['accuracy']:.0%}  macro-F1 {m['macro_f1']:.2f}")
    print(f"\nSaved {a.out}.json and {a.out}.xlsx   (frozen file hashes: FROZEN.json)")

if __name__ == "__main__":
    main()
