"""
Shorter Narsese for ONA, with the same meaning.

compile_units() writes the COMPLETE translation (kept in the results file as 'narsese').  compact() makes the smaller list that is
actually fed to ONA.  Two steps, both keep the verdict the same:

 1. PRUNE   a plain fact "<S --> P>." can only matter for the question if something links its subject S to the question's subject
            (a rule leading to it, or the question itself).  Facts about other subjects are dead weight and are not sent.
 2. GROUP   many rules of the form "<<S_i --> P>  ==>  C>." (one per item of a list) all say the same thing.  They become the facts
            "<S_i --> P_gK>." plus ONE rule with a variable "<<$x --> P_gK> ==> C>." (ONA's own axioms use the same variable form).

Lines carry a tag (the unit they came from); tags are kept so the 'used_statements' report still works.
"""
import re


def _split_top(s):
    """split 'a, b, (c, d)' at top-level commas"""
    out, depth, cur = [], 0, ""
    for i, ch in enumerate(s):
        if ch in "(<": depth += 1
        elif ch == ")" or (ch == ">" and s[i - 1:i] not in ("-", "=")): depth -= 1   # the '>' of '-->' and '==>' is not a bracket
        if ch == "," and depth == 0:
            out.append(cur.strip()); cur = ""
        else:
            cur += ch
    if cur.strip(): out.append(cur.strip())
    return out


def _find_top(s, op):
    """index of op at depth 0 (inside the outer <...>)"""
    depth = 0
    for i in range(len(s)):
        ch = s[i]
        if depth == 0 and s.startswith(op, i):
            return i
        if ch in "(<": depth += 1
        elif ch == ")" or (ch == ">" and s[i - 1:i] not in ("-", "=")): depth -= 1
    return -1


def parse(line):
    """-> ('fact', S, P) | ('rule', [antecedent atoms], consequent atoms) | ('neg', S, P) | None.  atom = (S, P)"""
    t = line.strip().rstrip(".").strip()
    return _stmt(t)


def _atom(t):
    t = t.strip()
    if t.startswith("<") and t.endswith(">"):
        body = t[1:-1]
        i = _find_top(body, " --> ")
        if i >= 0 and _find_top(body, " ==> ") < 0:
            return (body[:i].strip(), body[i + 5:].strip())
    return None


def _atoms_in(t):
    """all (S,P) atoms found at any depth in a term (for conjunctions / negations)"""
    t = t.strip()
    a = _atom(t)
    if a: return [a]
    if t.startswith("(") and t.endswith(")"):
        parts = _split_top(t[1:-1])
        if parts and parts[0] in ("&&", "||", "--", "&/", "&|"):
            out = []
            for p in parts[1:]: out += _atoms_in(p)
            return out
    return []


def _stmt(t):
    a = _atom(t)
    if a: return ("fact", a[0], a[1])
    if t.startswith("<") and t.endswith(">"):
        body = t[1:-1]
        i = _find_top(body, " ==> ")
        if i >= 0:
            ant, con = body[:i].strip(), body[i + 5:].strip()
            return ("rule", _atoms_in(ant), _atoms_in(con), ant, con)
    if t.startswith("(--,"):
        at = _atoms_in(t)
        if at: return ("neg", at[0][0], at[0][1])
    return None


def compact(base, extra, query, axioms=()):
    """base, extra: lists of (line, tag).  query: '<S --> P>?'.  Returns (base2, extra2, report)."""
    qa = _atom(query.strip().rstrip("?").strip())
    report = {"before": len(base) + len(extra), "chars_before": sum(len(l) for l, _ in base + extra)}
    allp = [(l, t, parse(l)) for l, t in base + extra]
    if qa is None or any(p is None for _, _, p in allp):          # something we do not understand: send everything unchanged
        report.update(after=report["before"], chars_after=report["chars_before"], note="not compacted (unparsed line)")
        return base, extra, report

    # ---- 1. PRUNE: which subjects can reach the question's subject through rules?
    rel = {qa[0]}
    changed = True
    while changed:
        changed = False
        for _, _, p in allp:
            if p[0] == "rule" and any(c[0] in rel for c in p[2]):
                for a in p[1]:
                    if a[0] not in rel: rel.add(a[0]); changed = True
    # axiom-style rules with a variable subject apply to every subject, so they never hide anything; ground axioms are not in base
    keep = []
    for l, t, p in allp:
        if p[0] in ("fact", "neg"):
            ok = p[1] in rel
        else:
            ok = any(c[0] in rel for c in p[2])
        keep.append(ok)
    pruned = [(l, t, p) for (l, t, p), k in zip(allp, keep) if k]

    # ---- 2. GROUP: rules  <<S --> P> ==> C>  sharing the same (P, C) and a single ground atom antecedent
    base_set = {l for l, _ in base}
    used_in = {}                                   # fact line -> how many rule antecedents / conclusions mention its atom
    for l, t, p in pruned:
        if p[0] == "rule":
            for a in p[1] + p[2]:
                used_in[a] = used_in.get(a, 0) + 1
    groups = {}
    for idx, (l, t, p) in enumerate(pruned):
        if p[0] == "rule" and len(p[1]) == 1 and p[3].startswith("<") and "$" not in l:
            a = p[1][0]
            if a != qa and used_in.get(a, 0) == 1:
                groups.setdefault((a[1], p[4]), []).append((idx, a, t))
    drop, add_base, gi = set(), [], 0
    for (P, C), items in groups.items():
        if len(items) < 3: continue
        gi += 1
        Pg = f"{P}_g{gi}"[:30]
        for idx, a, t in items:
            drop.add(idx)
            # the plain fact of this antecedent (if present) is replaced by the grouped-predicate fact
            for j, (l2, t2, p2) in enumerate(pruned):
                if p2[0] == "fact" and (p2[1], p2[2]) == a: drop.add(j); break
            add_base.append((f"<{a[0]} --> {Pg}>.", t))
        add_base.append((f"<<$x --> {Pg}> ==> {C}>.", items[0][2]))
    out = []
    seen = set()
    for j, (l, t, p) in enumerate(pruned):
        if j in drop or l in seen: continue
        seen.add(l); out.append((l, t, l in base_set))
    for l, t in add_base:
        if l not in seen: seen.add(l); out.append((l, t, True))
    b2 = [(l, t) for l, t, isb in out if isb]
    e2 = [(l, t) for l, t, isb in out if not isb]
    report.update(after=len(b2) + len(e2), chars_after=sum(len(l) for l, _ in b2 + e2), groups=gi)
    return b2, e2, report
