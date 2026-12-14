"""
Small, human-readable pieces for ONA.

The normal pipeline gives ONA ONE knowledge base for the whole contract evidence.  Here the knowledge base is cut into PIECES,
one per contract statement (statements that are linked by a carve-out stay together).  Every piece is small, has the contract
sentence and an English gloss above each Narsese line (ONA ignores lines that start with //), is run through ONA on its own, and
the piece verdicts are combined by a plain rule.  Nothing here calls an AI: it only re-uses what the pipeline already produced.

    run_pieces(...)  -> {"pieces": [...], "label": ..., "skipped": [...]}
    card_text(r)     -> the readable text of all pieces of one row (what you show your professor)
"""
import re
import a2_ona as O
import a3_core as K
import a3_compact as CP

# ---------------------------------------------------------------- readability: shorter names, a(b * c) instead of (*, b, c)

_KNOWN_PREFIX = ("object_", "source_", "recipient_", "scope_", "item_", "time_", "manner_", "purpose_", "place_", "means_")


_FILL = {"some", "any", "the", "of", "for", "with", "in", "by", "to", "a", "an", "is", "are", "as", "on", "at", "its", "their", "such", "all"}
BODY = 34            # characters kept for a name (a name never loses a negation: not / no / without / other / than / only / except are never dropped)
COMPOUND = 78        # total for a combined atom 'XAndYAndZ'


def _words(b):
    return re.findall(r"[A-Z][a-z0-9]*|[a-z0-9]+", b)


def _pack(words, budget):
    """Fit a list of CamelCase words into `budget` characters, keeping the order: drop filler words first, then keep the first word,
    the LAST words (they usually say what it is) and as many words after the first as still fit."""
    if sum(map(len, words)) <= budget:
        return "".join(words)
    w2 = [w for w in words if w.lower() not in _FILL] or list(words)
    if sum(map(len, w2)) <= budget:
        return "".join(w2)
    head, room, tail = [w2[0][:budget]], budget - len(w2[0]), []
    for w in reversed(w2[1:]):
        if len(w) > room:
            break
        tail.insert(0, w); room -= len(w)
    mid, k = [], 1
    while k < len(w2) - len(tail) and len(w2[k]) <= room:
        mid.append(w2[k]); room -= len(w2[k]); k += 1
    return "".join(head + mid + tail)


def _split_prefix(tok):
    """'object_CopySomeInformation' -> ('object_', 'CopySomeInformation'); 'ReceivingParty_XAndY' -> ('ReceivingParty_', 'XAndY')"""
    if "_" in tok and tok.rsplit("_", 1)[1]:
        pre, body = tok.rsplit("_", 1)
        return pre + "_", body
    return "", tok


def _short_term(tok, limit=26, shrink=0):
    """Shorten one long CamelCase name without hiding what it is. A combined atom 'AAndBAndC' (consent AND compliance ...) keeps every
    component, each shortened on its own. The caller makes sure two names never collide (it asks again with a larger `shrink`)."""
    pre, body = _split_prefix(tok)
    if len(body) <= BODY - shrink:
        return tok
    words = _words(body)
    comps, cur = [], []
    for w in words:
        if w == "And" and cur:
            comps.append(cur); cur = []
        else:
            cur.append(w)
    comps.append(cur)
    if len(comps) >= 2 and all(comps):
        per = min(BODY, (COMPOUND - 3 * (len(comps) - 1)) // len(comps)) - shrink
        return pre + "And".join(_pack(c, per) for c in comps)
    return pre + _pack(words, BODY - shrink)


def _short_tail(tok, limit=26):
    return None


def make_namer(all_lines, limit=26):
    """One consistent short name per long name across ALL lines of the row (so ONA sees the same atoms as before)."""
    names = sorted({t for l in all_lines for t in re.findall(r"[A-Za-z_][A-Za-z0-9_]*", l) if len(t) > limit + 7})
    mapping, used = {}, set()
    for t in names:
        s = t
        for shrink in (0, 6, 12, 18):
            c = _short_term(t, limit, shrink)
            if c not in used and not (c != t and c in names):
                s = c
                break
        else:
            s = _short_term(t, limit, 0)
        base, k = s, 2
        while s in used or (s != t and s in names):
            s = f"{base}{k}"; k += 1
        used.add(s); mapping[t] = s
    def rename(line):
        return re.sub(r"[A-Za-z_][A-Za-z0-9_]*", lambda m: mapping.get(m.group(0), m.group(0)), line)
    return rename, mapping


def _pretty(t):
    """(*, a, b) with exactly two parts -> (a * b).  Anything else stays as it is (ONA reads both forms the same)."""
    if "(*," not in t:
        return t
    out, i = "", 0
    while i < len(t):
        if t.startswith("(*,", i):
            depth, j = 0, i
            while j < len(t):
                if t[j] == "(": depth += 1
                elif t[j] == ")":
                    depth -= 1
                    if depth == 0: break
                j += 1
            inner = t[i + 3:j]
            parts = CP._split_top(inner)
            parts = [_pretty(p) for p in parts]
            out += f"({parts[0]} * {parts[1]})" if len(parts) == 2 else "(*, " + ", ".join(parts) + ")"
            i = j + 1
        else:
            out += t[i]; i += 1
    return out


# ---------------------------------------------------------------- splitting

def _groups(units, base, extra, links):
    """one group per contract statement; statements joined by a carve-out link share a group"""
    parent = {}
    def find(x):
        parent.setdefault(x, x)
        while parent[x] != x:
            parent[x] = parent[parent[x]]; x = parent[x]
        return x
    for u in units:
        find(u["stmt"])
    for p, q in links:
        parent[find(p)] = find(q)
    g = {}
    for lines, key in ((base, "base"), (extra, "extra")):
        for line, ui in lines:
            root = find(units[ui]["stmt"]) if isinstance(ui, int) and 0 <= ui < len(units) else None
            g.setdefault(root, {"stmts": set(), "base": [], "extra": []})[key].append((line, ui))
    for u in units:
        g.setdefault(find(u["stmt"]), {"stmts": set(), "base": [], "extra": []})["stmts"].add(u["stmt"])
    shared = g.pop(None, None)
    out = [dict(v, root=k) for k, v in sorted(g.items(), key=lambda kv: min(kv[1]["stmts"]) if kv[1]["stmts"] else 99)]
    if shared:
        for v in out:
            v["base"] = shared["base"] + v["base"]; v["extra"] = shared["extra"] + v["extra"]
    return out


def _gloss(line, ui, units, hyp_desc, is_assumption=False, query=None):
    if is_assumption:
        return "ASSUMPTION (lenient mode): a condition the contract names; ONA is told to assume it holds"
    body = line.strip().rstrip(".").strip()
    q = (query or "").strip().rstrip("?").strip()
    if q and body in (q, f"(--, {q})"):
        return ("SHORTCUT: a contract statement in this card was judged the SAME as the claim, so the pipeline also states the claim "
                + ("directly (as true)" if body == q else "directly (as false)"))
    u = units[ui] if isinstance(ui, int) and 0 <= ui < len(units) else None
    if "==>" in line:
        t = body[1:-1] if body.startswith("<") and body.endswith(">") else body
        k = CP._find_top(t, " ==> ")
        rhs = t[k + 5:].strip() if k >= 0 else ""
        if q and rhs == q:
            verdict = "the claim is TRUE"
        elif q and rhs == f"(--, {q})":
            verdict = "the claim is FALSE"
        else:
            verdict = "the statement on the right holds (it reaches the claim through the rules below or the basic permitted/prohibited rules)"
        rel = (u.get("relation") or "").upper() if u is not None else ""
        if rel in ("SAME", "KIND_OF", "BROADER", "OUTSIDE", "CONFLICTS", "NARROWER"):
            return f"RULE (relation to claim: {rel}): if the part on the left holds, {verdict}"
        return f"RULE: if the part on the left holds, {verdict}"
    if u is not None:
        return "CONTRACT FACT: " + re.sub(r"\s+", " ", u["desc"])[:200]
    return "FACT"


def _one_line(s, n=260):
    s = re.sub(r"\s+", " ", s).strip()
    return s if len(s) <= n else s[:n - 3] + "..."


# ---------------------------------------------------------------- run

def _rhs(line):
    t = line.strip().rstrip(".").strip()
    if t.startswith("<") and t.endswith(">"):
        t = t[1:-1]
    k = CP._find_top(t, " ==> ")
    return t[k + 5:].strip() if k >= 0 else None


def _merge_same_shape(groups, extra, query):
    """Statements that only say 'this item is in the definition, so the claim is (not) true' and lead to the SAME conclusion are
    one piece, not many: they are merged (compact() then writes the list items as facts + ONE variable rule).
    Groups with conditions/assumptions, or with anything but plain facts and one-step rules, are never merged."""
    sig = {}
    for i, g in enumerate(groups):
        b2, e2, _ = CP.compact(g["base"], list(extra), query)
        if not b2 or e2:
            continue
        rhs = {_rhs(l) for l, _ in b2 if "==>" in l}
        plain = all(("==>" not in l and "&&" not in l) or (_rhs(l) is not None and "&&" not in l.split("==>")[0]) for l, _ in b2)
        if plain and rhs and None not in rhs and len(rhs) == 1 and all(("&&" not in l) for l, _ in b2):
            sig.setdefault(next(iter(rhs)), []).append(i)
    merged_into, out = {}, []
    for key, idx in sig.items():
        if len(idx) >= 2:
            for j in idx[1:]:
                merged_into[j] = idx[0]
    for i, g in enumerate(groups):
        if i in merged_into:
            continue
        mates = [j for j, t in merged_into.items() if t == i]
        if mates:
            g = {"stmts": set(g["stmts"]), "base": list(g["base"]), "extra": list(g["extra"]), "root": g.get("root")}
            for j in mates:
                g["stmts"] |= groups[j]["stmts"]; g["base"] += groups[j]["base"]; g["extra"] += groups[j]["extra"]
        out.append(g)
    return out


def combine(piece_results):
    """Plain rule, no AI.  Entailment pieces only -> Entailment.  Contradiction pieces only -> Contradiction.
    Both -> the label of the most confident piece.  No piece gives a clear answer -> NotMentioned."""
    votes = [(r["label"], r["confidence"] or 0) for r in piece_results if r["label"] in ("Entailment", "Contradiction")]
    if not votes:
        return "NotMentioned"
    labs = {v[0] for v in votes}
    if len(labs) == 1:
        return labs.pop()
    return max(votes, key=lambda v: v[1])[0]


def run_pieces(stmts, units, links, base, extra, query, hyp, axioms, runner=O.run, pretty=True, claim_text=None):
    """stmts: translated contract statements; units/links/base/extra as made by the pipeline (base/extra = the COMPLETE lines);
    axioms: [(line, None)].  Returns the pieces, the skipped statements and the combined label."""
    base = K.reasoning_lines(base, hyp, query)                        # definition lines ONA does not need for THIS claim (see K.reasoning_lines)
    all_lines = [l for l, _ in base] + [l for l, _ in extra] + [query] + [l for l, _ in axioms]
    rename, mapping = make_namer(all_lines)
    fmt = (lambda l: _pretty(rename(l))) if pretty else rename
    q_run = rename(query)                                            # what ONA is asked (names only; shape unchanged)
    pieces, skipped = [], []
    groups = _merge_same_shape(_groups(units, base, extra, links), extra, query)
    for g in groups:
        stmt_ids = sorted(g["stmts"])
        # an assumption about a condition ("a written request was made") is written once for the whole row, even if several
        # statements use it, so every piece gets all assumptions; compact() then drops the ones this piece does not need
        b2, e2, rep = CP.compact(g["base"], list(extra), query)       # drop facts that cannot reach the claim; group list items
        if not b2:
            skipped.append({"stmts": stmt_ids, "why": "nothing in this statement connects to the claim"})
            continue
        ax = [rename(l) for l, _ in axioms]
        b_run = [rename(l) for l, _ in b2]
        e_run = [rename(l) for l, _ in e2]
        strict = runner(ax + b_run, q_run)
        best = runner(ax + b_run + e_run, q_run)
        label = O.label_from_frequency(best["frequency"])
        card = []
        for s in stmt_ids:
            if s < len(stmts):
                card.append(f'// CONTRACT S{s}: "{_one_line(stmts[s]["quote"])}"')
        card.append(f'// CLAIM: "{_one_line(claim_text or hyp.get("desc", ""))}"')
        shown = []
        for k, ((line, ui), orig) in enumerate(zip(b2 + e2, b_run + e_run)):
            shown.append((_gloss(line, ui, units, hyp.get("desc"), is_assumption=k >= len(b2), query=query), fmt(line)))
        last = None
        body = []
        for gl, ln in shown:
            if gl != last:
                body.append("// " + gl); last = gl
            body.append(ln)
        pieces.append({
            "stmts": stmt_ids, "n_lines": len(b2) + len(e2), "n_lines_before": len(g["base"]) + len(g["extra"]),
            "card": card + body + ["// QUESTION FOR ONA:", fmt(query)],
            "ona_lines": b_run + e_run, "frequency": best["frequency"], "confidence": best["confidence"],
            "strict_frequency": strict["frequency"], "label": label,
            "strict_label": O.label_from_frequency(strict["frequency"]),
            "error": best.get("error"), "dropped": best.get("dropped"),
        })
    return {"pieces": pieces, "skipped": skipped, "label": combine(pieces), "names": mapping}


def card_text(r):
    """All pieces of one result row as one readable text."""
    p = r.get("pieces")
    if not p:
        return ""
    gold = f"gold: {r['correct_label']}   " if r.get("correct_label") else ""
    L = [f"##### {r['id']}   claim: {r['hypothesis']}", f"{gold}pieces say: {p['label']}   "
         f"(whole-knowledge-base run says: {r['predicted_label']})", ""]
    for i, pc in enumerate(p["pieces"], 1):
        ans = "no answer" if pc["frequency"] is None else f"frequency {pc['frequency']:.2f}, confidence {pc['confidence']:.2f}"
        names = ", ".join("S%d" % s for s in pc["stmts"])
        if pc["frequency"] is None:
            L.append(f"=== PIECE {i} ({names}): no verdict on its own ({pc['n_lines']} lines hidden) ===")
            L += [c for c in pc["card"] if c.startswith("// CONTRACT S")]
            L.append("// This statement is a condition or exception, or its rule has nothing to start from: ONA gives no answer for it alone.")
            L.append("")
            continue
        L.append(f"=== PIECE {i} (contract statement{'s' if len(pc['stmts']) > 1 else ''} {names}; "
                 f"{pc['n_lines']} lines, was {pc['n_lines_before']}) ===")
        L += pc["card"]
        L.append(f"// ONA ANSWER: {ans}  ->  {pc['label']}")
        L.append("")
    for s in p["skipped"]:
        L.append(f"(skipped S{', S'.join(map(str, s['stmts']))}: {s['why']})")
    return "\n".join(L) + "\n"
