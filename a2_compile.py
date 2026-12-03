"""
A2 compiler + mechanical audits. No AI calls in this file.

A translated statement looks like:
  {"pred": "Prohibited", "actor": "ReceivingParty", "action": "ReverseEngineer",
   "negated": false,
   "conditions": [{"atom": "X", "text": "<exact words from the contract>"}],   # only if ...
   "exceptions": [{"atom": "PriorWrittenConsent", "text": "..."}],            # unless ...
   "quote": "<exact words from the contract>"}

  conditions : the statement holds ONLY IF all of these hold
  exceptions : the statement does NOT hold if any of these holds
"""
import re
from a2_vocab import PREDICATES, ITEM_ALIASES, AXIOMS, ITEMS, ACTION_CUES, ACTION_PREDS, ACTION_ANTICUES

IDENT = re.compile(r"^[A-Za-z][A-Za-z0-9]*$")


# ----------------------------------------------------------------- text helpers
def norm(s):
    """Whitespace + quote normalisation so curly quotes don't break exact-match checks."""
    s = (s or "").replace("’", "'").replace("‘", "'").replace("“", '"').replace("”", '"')
    return re.sub(r"\s+", " ", s).strip()


def fold(s):
    """Position-preserving comparison form: normalised, double quotes -> single, lower case."""
    return norm(s).replace('"', "'").lower()


def locate(piece_text, ev_fold):
    """Index of a quote in the (folded) evidence, or -1. A quote written with '...' is accepted when its
    pieces appear in order. Returns (first_index, last_end) or (-1, -1)."""
    pieces = [p.strip() for p in re.split(r"\.\.\.|\u2026", fold(piece_text)) if p.strip()]
    if not pieces:
        return -1, -1
    pos, first = 0, -1
    for p in pieces:
        i = ev_fold.find(p, pos)
        if i < 0:
            return -1, -1
        if first < 0:
            first = i
        pos = i + len(p)
    return first, pos


def words(pascal):
    return re.sub(r"(?<=[a-z0-9])(?=[A-Z])", " ", pascal).lower()


def split_segments(evidence):
    """Split evidence into numbered segments (sentence / clause level).
    Returns list of {"i", "text", "start", "end"} on the NORMALISED text.
    Does not split after list markers ("e.", "II."), abbreviations or numbers, and a '.'
    only splits when the next word is capitalised (so "Information. on a Party's..." stays whole)."""
    text = norm(evidence)
    if not text:
        return []
    skip_before = re.compile(r"(?:\b[A-Za-z]|\b[IVXivx]{2,4}|\b\d+|\b(?:No|Inc|Ltd|Corp|Co|Sec|Art|Cl|Mr|Ms|Dr))\.$")
    parts, start = [], 0
    for m in re.finditer(r"([.;])\s+(?=(\S))", text):
        punct, nxt = m.group(1), m.group(2)
        before = text[start:m.start() + 1]
        if punct == "." and (skip_before.search(before) or not (nxt.isupper() or nxt in "(\"'")):
            continue
        parts.append((start, m.start() + 1))
        start = m.end()
    parts.append((start, len(text)))
    segs = []
    for a, b in parts:
        t = text[a:b].strip()
        if t:
            segs.append({"i": len(segs), "text": t, "start": a, "end": b})
    return segs


# ----------------------------------------------------------------- validation
def canon_item(name):
    return ITEM_ALIASES.get(re.sub(r"[^a-z]", "", name.lower()), name)


def validate_statement(s):
    """Return (clean_statement or None, [errors])."""
    errs = []
    if not isinstance(s, dict):
        return None, ["statement is not an object"]
    pred = s.get("pred")
    if pred not in PREDICATES:
        errs.append(f"pred must be one of {PREDICATES}, got {pred!r}")
    for k in ("actor", "action"):
        if not isinstance(s.get(k), str) or not IDENT.match(s.get(k, "")):
            errs.append(f"{k} must be a PascalCase identifier, got {s.get(k)!r}")
    if errs:
        return None, errs
    action = canon_item(s["action"]) if pred in ("Includes", "OnlyIncludes") else s["action"]
    actor = s["actor"]
    if pred in ("Includes", "OnlyIncludes") and action not in ITEMS:
        return None, [f"{pred} item must be one of {list(ITEMS)}, got {action!r}"]
    if pred == "Survives":                       # the only Survives claim we reason about
        actor, action = "Obligations", "Termination"

    def clean_list(key):
        out = []
        for c in s.get(key) or []:
            if isinstance(c, dict) and IDENT.match(str(c.get("atom", ""))):
                out.append({"atom": c["atom"], "text": str(c.get("text", ""))})
            else:
                errs.append(f"{key} entry must be {{atom, text}} with a PascalCase atom: {c!r}")
        return out

    clean = {
        "pred": pred, "actor": actor, "action": action,
        "negated": bool(s.get("negated", False)),
        "conditions": clean_list("conditions"), "exceptions": clean_list("exceptions"),
        "quote": str(s.get("quote", "")), "segment": s.get("segment"),
    }
    return (None, errs) if errs else (clean, [])


# ----------------------------------------------------------------- English back-rendering
def render(s):
    """Deterministic plain-English reading of a statement (no AI)."""
    a, x = words(s["actor"]), words(s["action"])
    core = {
        "Obligated": f"{a} MUST {x}",
        "Prohibited": f"{a} MUST NOT {x}",
        "Permitted": f"{a} MAY {x}",
        "Includes": f"{a} INCLUDES {x}",
        "OnlyIncludes": f"{a} ONLY includes {x}",
        "Survives": f"{a} SURVIVE {x}",
    }[s["pred"]]
    if s["negated"]:
        core = f"NOT TRUE THAT: {core}"
    if s["conditions"]:
        core += " -- ONLY IF " + " AND ".join(f"[{c['text'] or words(c['atom'])}]" for c in s["conditions"])
    if s["exceptions"]:
        core += " -- UNLESS " + " OR ".join(f"[{c['text'] or words(c['atom'])}]" for c in s["exceptions"])
    return core


# ----------------------------------------------------------------- Narsese
def term(a, x, p):
    return f"<(*, {a}, {x}) --> {p}>"


def atom_truth(stmts):
    """Lenient-mode truth of each condition/exception atom.
    An atom the contract itself lists as ENABLING something (it appears as a condition
    anywhere) is assumed to hold; an atom that appears only as an exception is assumed
    NOT to have happened. Returned as {(actor, atom): bool}."""
    conds, excs = set(), set()
    for s in stmts:
        for c in s["conditions"]:
            conds.add((s["actor"], c["atom"]))
        for c in s["exceptions"]:
            excs.add((s["actor"], c["atom"]))
    # the same atom may be used by different actors; treat atom name as shared across actors
    cond_names = {a for _, a in conds}
    return {k: (k[1] in cond_names or k[1].startswith("CarveOut")) for k in conds | excs}


def link_carveouts(stmts):
    """A specific permission carves out of a general prohibition on the SAME action ("shall not retain copies" /
    "may retain one copy if X"). Without this link ONA sees two conflicting rules and is only ~60% sure.
    Adds the permission's conditions (or a synthetic CarveOut atom) to the prohibition's exceptions.
    Returns (new_statements, links) with links = [(prohibition_index, permission_index)]."""
    import copy
    out, links = copy.deepcopy(stmts), []
    for pi, p in enumerate(out):
        if p["pred"] != "Prohibited" or p["negated"]:
            continue
        for qi, q in enumerate(stmts):
            if qi == pi or q["pred"] != "Permitted" or q["negated"]:
                continue
            if (q["actor"], q["action"]) != (p["actor"], p["action"]):
                continue
            atoms = q["conditions"] or [{"atom": f"CarveOut{qi}", "text": q["quote"]}]
            have = {e["atom"] for e in p["exceptions"]}
            for a in atoms:
                if a["atom"] not in have:
                    p["exceptions"].append({"atom": a["atom"], "text": a["text"], "linked": True})
                    have.add(a["atom"])
            links.append((pi, qi))
    return out, links


def compile_statements(stmts):
    """-> (base, lenient_extra). Each is a list of (narsese_line, statement_index or None)."""
    base, extra, seen = [], [], set()
    truth = atom_truth(stmts)
    for idx, s in enumerate(stmts):
        head = term(s["actor"], s["action"], s["pred"])
        concl = f"(--, {head})" if s["negated"] else head
        ants = [term(s["actor"], c["atom"], "Holds") for c in s["conditions"]]
        ants += [f"(--, {term(s['actor'], c['atom'], 'Holds')})" for c in s["exceptions"]]
        if not ants:
            line = f"{head}. %0.00;0.90%" if s["negated"] else f"{head}."
        else:
            ant = ants[0] if len(ants) == 1 else "(&&, " + ", ".join(ants) + ")"
            line = f"<{ant} ==> {concl}>."
            for c in s["conditions"] + s["exceptions"]:
                key = (s["actor"], c["atom"])
                t = term(s["actor"], c["atom"], "Holds")
                l2 = f"{t}." if truth[key] else f"(--, {t})."
                if l2 not in seen:
                    seen.add(l2)
                    extra.append((l2, idx))
        if line in seen:            # a list shredded into many identical statements counts once
            continue
        seen.add(line)
        base.append((line, idx))
    return base, extra


def axiom_lines():
    return [(a[2], None) for a in AXIOMS]


# ----------------------------------------------------------------- audits
NEG_CUE = re.compile(
    r"\b(shall|will|may|must|can|agrees?|undertakes?)\s+not\b|\bagrees?\s+not\s+to\b|\bnot\s+(be\s+)?(permitted|allowed)\b|"
    r"\bprohibit\w*|\bneither\b|\bno\s+(other\s+)?(right|license|licence)\b|\bnot\s+for\s+any\b", re.I)
OBL_CUE = re.compile(r"\b(shall|must|will|agrees?\s+to|required\s+to|undertakes?)\b", re.I)
PERM_CUE = re.compile(r"\b(may|permitted|allowed|entitled|free\s+to|can|not\s+apply)\b", re.I)
RESTRICT_CUE = re.compile(r"\b(limit\w*|restrict\w*|protect\w*|solely|only|sole|misuse|no\s+event|except)\b", re.I)
TRIGGER = re.compile(
    r"\b(unless|except|provided\s+(that|however)|subject\s+to|only\s+if|if|without|"
    r"solely|other\s+than|to\s+the\s+extent|upon|within|as\s+needed|in\s+connection\s+with)\b", re.I)


DENIAL_CUE = re.compile(r"\b(need|needs)\s+not\b|\bnot\s+(required|necessary)\b|\bno\s+(obligation|requirement|duty)\b|"
                        r"\bwhether\s+or\s+not\b|\bhowever\s+disclosed\b|\bregardless\b|\bnot\s+restricted\b|\bno\s+restriction", re.I)
CARVEOUT_CUE = re.compile(r"\b(shall|will|does|do|is|are)\s+not\s+apply\b|\bnot\s+apply\b|\bexclud\w*\s+(from|any|all)|\bexempt\w*", re.I)
EXC_START = re.compile(r"^\s*(except|unless|other than)\b", re.I)
COND_START = re.compile(r"^\s*(provided|if|only if|upon|within|to the extent|as needed|who have|having)\b", re.I)


def audit(evidence, stmts, irrelevant=()):
    """Mechanical completeness / consistency checks (no AI). Returns
       {"segments", "flags", "coverage", "n_segments"}."""
    ev = norm(evidence)
    evf = fold(evidence)
    segs = split_segments(evidence)
    flags = []

    # 1. grounding: every quote (and condition text) must be a real excerpt (case/quote-mark insensitive, '...' allowed)
    for i, s in enumerate(stmts):
        if not s["quote"] or locate(s["quote"], evf)[0] < 0:
            flags.append({"type": "ungrounded_quote", "stmt": i, "detail": s["quote"][:90]})
        for c in s["conditions"] + s["exceptions"]:
            if c["text"] and locate(c["text"], evf)[0] < 0:
                flags.append({"type": "ungrounded_condition_text", "stmt": i, "detail": c["text"][:90]})

    # 2. coverage: a segment is covered if any statement's quote or condition/exception text overlaps it
    cover = {sg["i"]: [] for sg in segs}
    for i, s in enumerate(stmts):
        for p in [s["quote"]] + [c["text"] for c in s["conditions"] + s["exceptions"]]:
            pos, end = locate(p, evf) if p else (-1, -1)
            if pos < 0:
                continue
            for sg in segs:
                if sg["start"] < end and pos < sg["end"] and i not in cover[sg["i"]]:
                    cover[sg["i"]].append(i)
    irr = {int(x["segment"]) for x in irrelevant if str(x.get("segment", "")).isdigit()}
    for sg in segs:
        sg["statements"] = cover[sg["i"]]
        sg["declared_irrelevant"] = sg["i"] in irr or len(sg["text"].split()) < 4  # fragments like "or"
        if not cover[sg["i"]] and not sg["declared_irrelevant"]:
            flags.append({"type": "untranslated_segment", "segment": sg["i"], "detail": sg["text"][:90]})

    # 3. dropped conditions / exceptions: trigger words in a segment but nothing captured
    for sg in segs:
        sts = cover[sg["i"]]
        if sts and TRIGGER.search(sg["text"]):
            if not any(stmts[i]["conditions"] or stmts[i]["exceptions"] for i in sts):
                m = TRIGGER.search(sg["text"])
                flags.append({"type": "possible_dropped_condition", "segment": sg["i"],
                              "detail": f"'{m.group(0)}' appears but no condition/exception recorded"})

    for i, s in enumerate(stmts):
        q = s["quote"]
        neg, obl, perm = NEG_CUE.search(q), OBL_CUE.search(q), PERM_CUE.search(q)
        if CARVEOUT_CUE.search(q):      # "shall not apply" is an exemption: its "not" is not a prohibition
            neg = None
            perm = perm or CARVEOUT_CUE.search(q)
        # 4. modality cue vs predicate
        if s["pred"] in ("Permitted", "Obligated") and neg and not s["negated"]:
            flags.append({"type": "modality_mismatch", "stmt": i,
                          "detail": f"quote has a negative cue ('{neg.group(0)}') but statement is {s['pred']} (not negated)"})
        if s["pred"] == "Prohibited" and not neg and not RESTRICT_CUE.search(q) and not s["negated"]:
            flags.append({"type": "modality_mismatch", "stmt": i, "detail": "Prohibited, but quote has no negative or restrictive cue"})
        if s["pred"] == "Obligated" and perm and not obl and not s["negated"]:
            flags.append({"type": "modality_mismatch", "stmt": i, "detail": "Obligated, but quote only says 'may'"})
        if s["pred"] == "Permitted" and obl and not perm and not neg and not s["negated"]:
            flags.append({"type": "modality_mismatch", "stmt": i, "detail": "Permitted, but quote says 'shall'"})
        # 5. negation: a double negative, or a denial the quote does not visibly make
        if s["negated"]:
            if s["pred"] == "Prohibited" and neg:
                flags.append({"type": "double_negation", "stmt": i,
                              "detail": "Prohibited + negated, but the quote itself is a prohibition (reads as 'NOT prohibited')"})
            elif not DENIAL_CUE.search(q + " " + " ".join(c["text"] for c in s["conditions"])):
                flags.append({"type": "negation_needs_review", "stmt": i,
                              "detail": "negated=true but the quote contains no denial wording (need not / whether or not / no obligation)"})
        # 5b. "shall not apply to X" is a carve-out (a permission), not a prohibition
        if CARVEOUT_CUE.search(q) and s["pred"] in ("Prohibited", "Obligated") and not s["negated"]:
            flags.append({"type": "carveout_read_as_restriction", "stmt": i,
                          "detail": f"quote says '{CARVEOUT_CUE.search(q).group(0)}' (an exemption) but statement is {s['pred']}"})
        # 5c. one condition that swallows a whole list of alternatives
        for c in s["conditions"] + s["exceptions"]:
            alts = len(re.findall(r"\bor\b", c["text"]))
            if len(c["text"]) > 120 and alts >= 3:
                flags.append({"type": "compressed_condition", "stmt": i,
                              "detail": f"one atom ({c['atom']}) stands for {alts + 1}+ alternatives; split into one statement each"})
        # 6. an exception placed in conditions, or a condition placed in exceptions
        for c in s["conditions"]:
            if EXC_START.match(c["text"]):
                flags.append({"type": "exception_as_condition", "stmt": i, "detail": f"condition text starts like an exception: '{c['text'][:60]}'"})
        for c in s["exceptions"]:
            if COND_START.match(c["text"]):
                flags.append({"type": "condition_as_exception", "stmt": i, "detail": f"exception text starts like a condition: '{c['text'][:60]}'"})
        # 7. canonical action claimed without any supporting word in the quote; or an implausible predicate for it
        cue = ACTION_CUES.get(s["action"])
        support = (q + " " + " ".join(c["text"] for c in s["conditions"] + s["exceptions"])).lower()
        if cue and not re.search(cue, support):
            flags.append({"type": "action_unsupported", "stmt": i, "detail": f"{s['action']} claimed but quote has none of: {cue}"})
        anti = ACTION_ANTICUES.get(s["action"])
        if anti and re.search(anti, support):
            flags.append({"type": "action_contradicted", "stmt": i, "detail": f"{s['action']} claimed but the text points elsewhere ({re.search(anti, support).group(0)!r})"})
        allowed = ACTION_PREDS.get(s["action"])
        if allowed and s["pred"] not in allowed:
            flags.append({"type": "implausible_modality", "stmt": i, "detail": f"{s['pred']} is unusual for {s['action']} (expected {sorted(allowed)})"})

    n = len(segs)
    accounted = sum(1 for sg in segs if sg["statements"] or sg["declared_irrelevant"])
    return {"segments": segs, "flags": flags,
            "coverage": (accounted / n) if n else 1.0, "n_segments": n}
