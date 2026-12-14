"""Back-translation: Narsese -> English, using ONLY the Narsese lines and the documented ontology below.
It never sees the contract sentence or the AI's intermediate form, so it cannot quietly restore meaning the Narsese lost.

verify(source, lines) then compares the contract sentence with that reconstruction in BOTH directions:
  forward  (does the contract support everything the Narsese says?)      -> added meaning, unsupported assumed facts
  backward (does the Narsese carry everything material in the contract?) -> missing meaning
  plus cue checks for REVERSED meaning (modality, exception, only, condition, numbers/time).
Everything here is plain deterministic code: no AI, no per-sentence rules."""
import re
import unicodedata

# ------------------------------------------------------------------ documented ontology (the ONLY vocabulary the back-translator knows)
MODALITY = {"Obligated": "must", "Prohibited": "must not", "Permitted": "may", "NotObligated": "is not obliged to"}                 # predicate -> English
RELATION = {"Includes": "includes", "Excludes": "does not include", "Survives": "survives"}
MODALITY_FACT = "is stated to"
ROLE_EN = {"ReceivingParty": "the receiving party", "DisclosingParty": "the disclosing party", "BothParties": "both parties",
           "Agreement": "the agreement", "ConfidentialInfo": "the confidential information", "Obligations": "the obligations",
           "ThirdParty": "a third party", "Other": "another party"}
SLOT_EN = {"place": "place", "purpose": "purpose", "recipient": "to", "manner": "manner", "time": "time", "source": "from", "scope": "scope",
           "detail": "detail", "definition": "defined by", "condition": "condition", "location": "place", "reason": "reason",
           "amount": "amount", "object": None, "item": None}
SCAFFOLD = set("""seq words respect regarding either purposes manner place without only stated period other than act all any one something unspecified true test the a an and or of to is are not must may may includes include does survives survive holds hold if then unless
    receiving disclosing party parties both agreement confidential information obligations third another it case assumed
    purpose manner time scope detail defined by from place reason amount condition object item any one alternatives""".split())

TOK = re.compile(r"<->|<=>|==>|-->|[<>(),]|[^\s<>(),]+")


def parse(line):
    line = line.split("//")[0].strip()
    line = re.sub(r"[.?!]\s*(\{[^}]*\})?\s*$", "", line)
    toks = TOK.findall(line)
    pos = [0]

    def peek(): return toks[pos[0]] if pos[0] < len(toks) else None
    def eat(x=None):
        t = peek()
        if x is not None and t != x: raise ValueError(f"expected {x!r} got {t!r}")
        pos[0] += 1
        return t

    def term():
        t = peek()
        if t == "<":
            eat("<"); a = term(); op = eat(); b = term(); eat(">")
            return (op, a, b)
        if t == "(":
            eat("("); op = eat(); args = []
            while peek() == ",":
                eat(","); args.append(term())
            eat(")")
            return (op, *args)
        return eat()
    t = term()
    if pos[0] != len(toks): raise ValueError("trailing text")
    return t


def _flat(t, op):
    if isinstance(t, tuple) and t[0] == op:
        out = []
        for a in t[1:]: out += _flat(a, op)
        return out
    return [t]


def words(atom):
    """CamelCase / underscore atom -> lower-case English words."""
    atom = re.sub(r"^\$", "", atom)
    parts = re.split(r"_", atom)
    out = []
    for p in parts:
        out += re.findall(r"[A-Z]{2,}(?![a-z])|[A-Z]?[a-z']+|\d+|[A-Z]", p)
    return " ".join(w.lower() for w in out)


def atom_en(a):
    if a in ROLE_EN: return ROLE_EN[a]
    m = re.match(r"^([a-z]+)_(.+)$", a)
    if m and m.group(1) in SLOT_EN:
        return words(m.group(2))
    return words(a)


def _cond_leaf(t, neg=False):
    """<Role_Atom --> Holds> -> 'atom words'"""
    if isinstance(t, tuple) and t[0] == "--" and len(t) == 2:
        return _cond_leaf(t[1], not neg)
    if isinstance(t, tuple) and t[0] == "-->" and t[2] == "Holds":
        s = t[1]
        s = s if isinstance(s, str) else "?"
        if s in _DEFS and isinstance(_DEFS[s], tuple) and len(_DEFS[s]) == 3 and _DEFS[s][1] == "Cond":
            return (render_value(_DEFS[s]), neg)             # the condition is a STRUCTURED clause: read what it is defined as
        s = re.sub(r"^(ReceivingParty|DisclosingParty|BothParties|Agreement|ConfidentialInfo|ThirdParty|Other|Obligations)_", "", s)
        w = words(s)
        if w.startswith("any of "): w = "any one of: " + w[7:]
        return (w, neg)
    return (render_term(t), neg)


SLOT_ORDER = ["recipient", "source", "purpose", "manner", "time", "place", "scope"]
_NATURAL = {"confidential information": "the confidential information", "agreement": "the agreement", "other party": "the other party"}


def _np_en(w):
    return _NATURAL.get(w, w)


def _slot_phrase(key, struct_t, plain):
    """one slot of an act -> a natural English phrase (no brackets): recipient 'to X', source 'from X', purpose 'for X' ..."""
    v = render_value(struct_t) if struct_t is not None else plain
    if key == "purpose":
        pm = re.match(r"^the (?:([a-z ]+?) )?act of (.+)$", v)
        if pm: return "for the " + (pm.group(1) + " " if pm.group(1) else "") + "purpose of " + pm.group(2)
    v = re.sub(r"\bthe act of ", "", v)
    if key == "recipient": return "to " + v
    if key == "source": return "from " + v
    if key == "purpose":
        if v.startswith("to "): return v
        if v.startswith("other than"): return "for any purpose " + v
        if v.startswith(("any one of", "all of")): return "for " + v
        return "for " + v
    if key == "manner" and v.startswith("other than"): return "in any manner " + v
    if key == "manner": return v if re.match(r"^(in|by|with|under|without|on|at|expressly|orally|only)\b", v) or v.endswith("ly") else "in the manner of " + v
    if key == "time":
        return v if re.match(r"^(within|for|after|before|until|upon|during|at|immediately|promptly|without|as soon|from|in|on)\b", v) else "at the time of " + v
    if key == "place": return "at " + v
    if key == "scope": return "with respect to " + v
    return f"regarding the {key} {v}"


def _expand_ctx(leaves):
    """a context handle stands for the statement-level details it was defined as: put those back in"""
    out = []
    for r in leaves:
        d = _DEFS.get(r) if isinstance(r, str) and r.startswith("context_") else None
        if isinstance(d, tuple) and len(d) == 3 and d[1] == "Context":
            out += [m for m in _members(d[2])]
        else:
            out.append(r)
    return out


def render_act(leaves):
    """leaves = [role, verb, object_.., slot_..] -> (role, verb, object english, [slot phrases in natural order])"""
    leaves = _expand_ctx(leaves)
    role = atom_en(leaves[0]) if isinstance(leaves[0], str) else render_term(leaves[0])
    rest = leaves[1:]
    verb = words(rest[0]) if rest and isinstance(rest[0], str) and "_" not in rest[0] else None
    if verb: rest = rest[1:]
    obj, slots, other = [], {}, []
    for r in rest:
        if not isinstance(r, str): other.append(render_term(r)); continue
        m = re.match(r"^([a-z]+)_(.+)$", r)
        d = _DEFS.get(r)
        if m and m.group(1) == "object":
            obj.append(_np_en(render_value(d)) if d is not None else ("something unspecified" if m.group(2) == "Unspecified" else _np_en(words(m.group(2)))))
        elif m and m.group(1) == "item":
            obj.append(render_value(d) if d is not None else words(m.group(2)))
        elif m and m.group(1) in SLOT_EN and SLOT_EN[m.group(1)] is not None:
            slots.setdefault(m.group(1), []).append(_slot_phrase(m.group(1), d, ROLE_EN.get(m.group(2)) or words(m.group(2))))
        elif m and d is not None:
            slots.setdefault(m.group(1), []).append(_slot_phrase(m.group(1), d, ""))
        elif m:
            slots.setdefault(m.group(1), []).append(_slot_phrase(m.group(1), None, ROLE_EN.get(m.group(2)) or words(m.group(2))))
        else:
            other.append(words(r))
    ordered = [p for k in SLOT_ORDER for p in slots.get(k, [])] + [p for k, ps in slots.items() if k not in SLOT_ORDER for p in ps] + other
    return role, verb, " ".join(obj), ordered


def render_term(t):
    if isinstance(t, str): return atom_en(t)
    op = t[0]
    if op == "*": return ", ".join(render_term(a) for a in _flat(t, "*"))
    if op == "--": return "not " + render_term(t[1])
    if op in ("&&", "||"): return (" and " if op == "&&" else " or ").join(render_term(a) for a in t[1:])
    if op == "-->": return render_sentence(t)
    return render_sentence(t)


def _group_en(handle):
    """acts_AnyOf... -> 'either return X or destroy X' (the definition says the alternatives)"""
    d = _DEFS.get(handle)
    if d is None or not (isinstance(d, tuple) and d[0] == "*" and len(d) == 3 and d[1] in ("AnyOf", "AllOf")):
        return None
    ph = []
    for m in _members(d[2]):
        inner = m[2] if isinstance(m, tuple) and len(m) == 3 and m[1] == "Act" else m
        role, verb, obj, slots = render_act(["_"] + _flat(inner, "*"))
        ph.append(" ".join(x for x in [verb or "", obj] + slots if x))
    return ("either " if d[1] == "AnyOf" else "all of: ") + _join(ph, "or" if d[1] == "AnyOf" else "and")


def _modal_en(role, modal, leaves):
    if len(leaves) == 1 and isinstance(leaves[0], str) and leaves[0] in _DEFS:
        g = _group_en(leaves[0])
        if g: return f"{role} {modal} {g}"
    r, verb, obj, slots = render_act([role] + leaves) if False else render_act(["__"] + leaves)
    return " ".join(x for x in [role, modal, verb or "", obj] + slots if x)


def _is_modal(t):
    return isinstance(t, tuple) and t[0] == "-->" and t[2] in MODALITY


def render_sentence(t):
    if isinstance(t, tuple) and t[0] == "-->":
        subj, pred = t[1], t[2]
        if pred == "Fact" or pred in MODALITY:
            modal = MODALITY_FACT if pred == "Fact" else MODALITY[pred]
            leaves = _flat(subj, "*")
            role = atom_en(leaves[0]) if isinstance(leaves[0], str) else render_term(leaves[0])
            return _modal_en(role, modal, leaves[1:])
        if pred in RELATION:
            leaves = _expand_ctx(_flat(subj, "*"))
            role = atom_en(leaves[0]) if isinstance(leaves[0], str) else render_term(leaves[0])
            things = []
            if pred == "Survives":
                subj_leaf = next((r for r in leaves[1:] if isinstance(r, str) and r.startswith("subject_")), None)
                if subj_leaf:                                   # what survives is the named obligations, not a party
                    sub = render_value(_DEFS[subj_leaf]) if subj_leaf in _DEFS else words(subj_leaf[8:])
                    rest = [r for r in leaves[1:] if r != subj_leaf and r != "survive"]
                    ph = []
                    for r in rest:
                        m = re.match(r"^([a-z]+)_(.+)$", r) if isinstance(r, str) else None
                        ph.append(_slot_phrase(m.group(1), _DEFS.get(r), words(m.group(2))) if m and m.group(1) in SLOT_EN and SLOT_EN[m.group(1)] else render_term(r))
                    return f"{sub} survive " + " ".join(ph)
            for r in leaves[1:]:
                m = re.match(r"^([a-z]+)_(.+)$", r) if isinstance(r, str) else None
                if m and m.group(1) == "item": things.append(render_value(_DEFS[r]) if r in _DEFS else words(m.group(2)))
                elif m and m.group(1) in SLOT_EN and SLOT_EN[m.group(1)]: things.append(_slot_phrase(m.group(1), _DEFS.get(r), words(m.group(2))))
                else: things.append(render_term(r))
            return f"{role} {RELATION[pred]} " + " ".join(things)
        if pred == "Holds":
            w, neg = _cond_leaf(t)
            return f"{w} holds"
        return f"{render_term(subj)} is {atom_en(pred) if isinstance(pred, str) else render_term(pred)}"
    if isinstance(t, tuple) and t[0] == "==>":
        ant, con = t[1], t[2]
        if _is_modal(ant) and isinstance(con, tuple) and con[0] == "-->" and con[2] == "Holds":       # NECESSARY condition: 'S only if C'
            return f"{render_sentence(ant)} only if {_cond_leaf(con)[0]}"
        if isinstance(ant, tuple) and ant[0] == "--" and isinstance(con, tuple) and con[0] == "--" and _is_modal(con[1]):   # its contrapositive
            return f"if {_cond_leaf(ant[1])[0]} does not hold, it is not the case that {render_sentence(con[1])}"
        ants = _flat(ant, "&&")
        pos, neg = [], []
        for a in ants:
            w, n = _cond_leaf(a)
            (neg if n else pos).append(w)
        s = render_sentence(con) if isinstance(con, tuple) else render_term(con)
        tail = []
        if pos: tail.append("if " + " and ".join(pos))
        if neg: tail.append(("unless " if not pos else ", unless ") + " or ".join(neg))
        return f"{s} " + "".join(tail).replace(" , unless", ", unless")
    if isinstance(t, tuple) and t[0] == "--":
        w, n = _cond_leaf(t)
        return f"{w} {'does not hold' if n else 'holds'}"
    return render_term(t)


VALUE_OPS = {"Context", "Which", "ToDo", "Cond", "Comparison", "AtLeastAs", "AtMostAs", "EquallyAs", "Event", "OtherThan", "Except", "AnyOf", "AllOf", "Not", "WhetherOrNot", "Some", "Any", "All", "Each", "No", "Qualified", "Act",
             "Duration", "Period", "Within", "From", "After", "Before", "Until", "Upon", "During", "Immediately", "AtAnyTime",
             "Promptly", "WithoutUndueDelay", "NonExhaustive", "AsSoonAsPracticable", "Words", "Seq", "Of", "To", "By", "For", "With", "In", "On", "Under", "About", "OwnedBy"}


def _members(t):
    """members of a balanced pair-tree (a, (b, c)) -> [a, b, c]"""
    if isinstance(t, tuple) and t[0] == "*" and len(t) == 3 and not (isinstance(t[1], str) and t[1] in VALUE_OPS):
        return _members(t[1]) + _members(t[2])
    return [t]


def _join(items, word):
    return items[0] if len(items) == 1 else ", ".join(items[:-1]) + f" {word} " + items[-1]


def render_value(t):
    """a structured value (*, OP, X) -> English"""
    if isinstance(t, str):
        if t in _DEFS and t not in ROLE_EN and _DEPTH[0] < 6:                       # a sub-structure handle: read what it is defined as
            _DEPTH[0] += 1
            try: return render_value(_DEFS[t])
            finally: _DEPTH[0] -= 1
        return ROLE_EN.get(t) or _np_en(words(t))
    if t[0] != "*" or len(t) != 3 or not isinstance(t[1], str) or t[1] not in VALUE_OPS:
        return ", ".join(render_value(m) for m in _members(t))
    op, x = t[1], t[2]
    if op == "Words":
        ws = [w for m in _members(x) for w in ([m] if isinstance(m, str) else [str(m)])]
        return '"' + re.sub(r" poss\b", "'s", " ".join(ws)) + '"'
    if op == "Seq":
        return " ".join(render_value(m) for m in _members(x))
    if op == "OtherThan": return "other than " + render_value(x)
    if op == "Except":
        m = _members(x); return render_value(m[0]) + " other than " + render_value(m[1]) if len(m) >= 2 else render_value(x)
    if op == "AnyOf": return "any one of " + _join([render_value(m) for m in _members(x)], "or")
    if op == "AllOf": return "all of " + _join([render_value(m) for m in _members(x)], "and")
    if op == "Not": return "not " + render_value(x)
    if op == "WhetherOrNot": return "whether or not " + render_value(x)
    if op in ("Some", "Any", "All", "Each", "No"): return op.lower() + " " + re.sub(r"^(a|an|the) ", "", render_value(x))
    if op == "Qualified":
        m = _members(x)
        if len(m) < 2: return render_value(x)
        v = render_value(m[1])
        return v.replace("the act of", f"the {words(m[0])} act of", 1) if v.startswith("the act of") else words(m[0]) + " " + v
    if op == "Cond":
        m = _members(x)
        if len(m) >= 2:
            return " ".join([render_value(m[0]), words(m[1]) if isinstance(m[1], str) else render_value(m[1])] + [render_value(p) for p in m[2:]])
    if op == "Comparison":
        m = _members(x); return render_value(m[0]) + " " + " ".join(render_value(p) for p in m[1:]) if len(m) >= 2 else render_value(x)
    if op in ("AtLeastAs", "AtMostAs", "EquallyAs"):
        m = _members(x)
        deg = {"AtLeastAs": "at least as", "AtMostAs": "at most as", "EquallyAs": "equally"}[op]
        return f"{deg} {words(m[0]) if isinstance(m[0], str) else render_value(m[0])} as {render_value(m[1])}" if len(m) >= 2 else render_value(x)
    if op == "Event":
        res = lambda y: _DEFS[y] if isinstance(y, str) and y in _DEFS else y
        node = res(x)
        node = res(node[2]) if isinstance(node, tuple) and len(node) == 3 and node[1] == "Act" else node
        m = [res(p) for p in _members(node)]
        return " ".join([words(m[0])] + [render_value(p) for p in m[1:]]) if m else ""
    if op == "Which":
        m = _members(x); act = m[1] if len(m) > 1 else None
        if isinstance(act, str) and act in _DEFS: act = _DEFS[act]
        if isinstance(act, tuple) and len(act) == 3 and act[1] == "Act":
            am = _members(act[2])
            return render_value(m[0]) + " " + words(am[0]) + " " + " ".join(render_value(p) for p in am[1:])
        return render_value(x)
    if op == "ToDo":
        m = _members(x)
        return (render_value(m[0]) + " " + re.sub(r"^(the act of |to )", "to ", render_value(m[1]), count=1)) if len(m) >= 2 else render_value(x)
    if op == "Act":
        m = _members(x)
        verb = words(m[0]) if isinstance(m[0], str) else render_value(m[0])
        rest = ""
        if len(m) > 1:
            o = m[1]
            if isinstance(o, str) and o in _DEFS: o = _DEFS[o]
            if isinstance(o, tuple) and len(o) == 3 and o[1] == "Qualified" and len(_members(o[2])) >= 2 and _members(o[2])[0] in ("Secret", "Confidential", "Private", "Safe", "Secure", "StrictlyConfidential"):
                q = _members(o[2]); rest = " " + render_value(q[1]) + " " + words(q[0])        # 'keep X secret': the complement follows the object
            else:
                rest = " " + render_value(m[1])
        return ("to " if not verb.endswith("ing") and not verb.startswith("the ") else "the act of ") + verb + rest
    if op == "Duration":
        m = _members(x); n, u = (m + ["", ""])[:2]; n = str(n); u = words(u) if isinstance(u, str) else ""
        u = {"businessday": "business day"}.get(u.replace(" ", ""), u)
        return f"{n} {u}{'s' if n != '1' else ''}"
    if op in ("Period", "Within"):
        m = _members(x)
        # m = [Duration-node, REL-node?] : the pair tree flattens (*, (*, Duration, ..), (*, From, ..)) into two members
        parts = [render_value(p) for p in (x[1:] if isinstance(x, tuple) and x[0] == "*" and len(x) == 3 and isinstance(x[1], tuple) else [x])]
        return ("for a period of " if op == "Period" else "within ") + " ".join(parts)
    if op in ("From", "After", "Before", "Until", "Upon", "During"): return op.lower() + " " + render_value(x)
    if op == "Immediately": return "immediately"
    if op == "Promptly": return "promptly"
    if op == "NonExhaustive": return "including but not limited to the listed items" if x == "Including" else "without limitation, " + render_value(x)
    if op == "WithoutUndueDelay": return "without undue delay"
    if op == "AsSoonAsPracticable": return "as soon as practicable"
    if op in ("Of", "To", "By", "For", "With", "In", "On", "Under", "About"):
        m = _members(x)
        return (render_value(m[0]) + " " + {"About": "about", "Under": "under"}.get(op, op.lower()) + " " + render_value(m[1])) if len(m) >= 2 else op.lower() + " " + render_value(x)
    if op == "OwnedBy":
        m = _members(x)
        if len(m) >= 2:
            owner = render_value(m[1]); owner = _NATURAL.get(owner, owner)
            return f"{owner}{chr(39) if owner.endswith('s') else chr(39) + 's'} {re.sub(r'^(a|an|the) ', '', render_value(m[0]))}"
    if op == "AtAnyTime": return "at any time"
    if op == "AtAnyTime": return "at any time"
    return words(op) + " " + render_value(x)


_DEFS = {}
_DEPTH = [0]


def reconstruct(lines):
    """-> list of (narsese_line, english). Raises nothing: a line that does not parse is reported as such."""
    out = []
    defs = {}
    for l in lines:                                    # handle definitions first: <purpose_X <-> (*, OtherThan, ...)>
        try:
            t = parse(l.strip())
            if isinstance(t, tuple) and t[0] == "<->" and isinstance(t[1], str):
                defs[t[1]] = t[2]
        except Exception:
            pass
    _DEFS.clear(); _DEFS.update(defs)
    for l in lines:
        l = l.strip()
        if not l or l.startswith(("(not", "(nothing", "(could")):
            continue
        try:
            t = parse(l)
            if isinstance(t, tuple) and t[0] == "<->" and isinstance(t[1], str):
                out.append((l, "Definition: " + words(t[1].split("_", 1)[-1]) + " means " + render_value(t[2]) + "."))
                continue
            e = render_sentence(t)
            assumed = False
            if isinstance(t, tuple) and (t[0] == "-->" and t[2] == "Holds" or t[0] == "--"):
                assumed = True                      # a bare Holds fact: asserted, not derived
            e = e[0].upper() + e[1:]
            if assumed: e = "Assumed true for the test: " + e[0].lower() + e[1:]
            out.append((l, e + "."))
        except Exception as ex:
            out.append((l, f"(cannot be read back: {ex})"))
    return out


# ------------------------------------------------------------------ bidirectional verifier
WEAK = set("otherwise thereof herein hereof hereby thereto therein such said also hereunder aforesaid whatsoever".split())
QUANT = set("any all each every".split())
FN = set("a an the of to in on at by for with from as that which who whom whose and or but be been being is are was were it its this these those their his her they them there so then than into onto within upon etc ie eg per".split())
MODAL_WORDS = set("shall will must may can could should would agree agrees agreed undertake undertakes not no never nor neither cannot entitled continue continues however provided deemed notwithstanding foregoing hereunder attest acknowledge acknowledges".split())
ROLE_WORDS = set("party parties employee employees you we i us our your company companies both either each".split())
ROLE_FAMILY = {"receiving": re.compile(r"\b(receiving\s+part(?:y|ies)|recipients?|receivers?)\b", re.I), "disclosing": re.compile(r"\b(disclosing\s+part(?:y|ies)|disclosers?)\b", re.I)}


def stem(w):
    w = w.lower().strip("'’")
    for suf, rep, mn in (("ies", "y", 2), ("ied", "y", 2), ("ing", "", 4), ("ed", "", 4), ("es", "", 4), ("s", "", 4), ("ly", "", 4)):
        if w.endswith(suf) and len(w) - len(suf) >= mn: return w[:len(w) - len(suf)] + rep
    return w


_SYN = {"effective": "agreement", "hereof": "agreement", "herein": "agreement", "recipient": "receiving", "recipients": "receiving", "receiver": "receiving", "discloser": "disclosing"}   # 'the Effective Date' / 'the date hereof' are the ontology's AgreementDate anchor


def _toks(text):
    from a3_decompose import NUMW
    out = []
    for w in re.findall(r"[a-z0-9][a-z0-9'’]*", unicodedata.normalize("NFKC", text).lower()):
        if w in NUMW and w not in ("a", "an"): w = str(NUMW[w])
        out.append(_SYN.get(w, w))
    return out


def _blob(text):
    return re.sub(r"[^a-z0-9]", "", unicodedata.normalize("NFKC", text).lower())


def _key(s):
    return s[:5]


def _ctx(text):
    return ({stem(t) for t in _toks(text)}, _blob(text))


def _matches(word, ctx):
    """does `word` occur in the other text (same word stem, or as part of a joined compound such as 'reverseengineer')?"""
    stems, blob = ctx
    k = stem(word)
    if k in stems: return True
    if len(k) >= 4 and (k in blob or any(s.startswith(k[:5]) or k.startswith(s[:5]) for s in stems if len(s) >= 5)): return True
    return False


NOR_SRC = re.compile(r"\bnor\s+(will|shall|must|may|can)\b|\bneither\b[^.;]{0,80}\bnor\b|\bneither\s+(party|of\s+the\s+parties|\w+\s+party)\b|\bno\s+(party|person)\s+(shall|may|will)\b", re.I)
NOT_OBLIGED = re.compile(r"\b(shall|will|is|are)\s+not\s+(be\s+)?(obliged|obligated|required|compelled|bound)\s+to\b", re.I)          # the ABSENCE of a duty, not a ban
NOTHING_PREVENTS = re.compile(r"\b(nothing|no\s+provision)\b[^.;]{0,80}\b(shall|will|does)\s+(not\s+)?(prevent|restrict|prohibit|preclude|limit)\b", re.I)   # = a permission
EXEMPT_SRC = re.compile(r"\b(shall|will|does|do|is|are)\s+not\s+(apply|include|extend|cover|constitute|require)\b|\bnot\s+subject\s+to\b", re.I)
NEG_FORCE = re.compile(r"\b(shall|will|must|may|can|could|should|agrees?|undertakes?|agreed)\s+not\b|\bagrees?\s+not\s+to\b|\bcannot\b|\bno\s+right\b|\bnot\s+(be\s+)?(permitted|allowed|entitled)\b|\bmay\s+not\b|\bnever\b|\bprohibited\b|\bforbidden\b", re.I)
POS_OBL = re.compile(r"\b(shall|will|must|agrees?\s+to|undertakes?\s+to|is\s+required\s+to|are\s+required\s+to|obligated|responsible\s+for)\b", re.I)
POS_MAY = re.compile(r"\b(may|can|is\s+permitted|are\s+permitted|is\s+entitled|are\s+entitled|is\s+allowed|are\s+allowed)\b", re.I)
EXC_SRC = re.compile(r"\b(other\s+than|except(?:\s+for|\s+as)?|apart\s+from|save\s+for|besides|excluding|unless|without)\b", re.I)
NO_OTHER = re.compile(r"\bno\s+(\w+\s+){1,2}other\s+than\b|\bnot\s+(\w+\s+){0,3}other\s+than\b", re.I)    # 'shall use ... for no purpose other than X' = may only do X
ONLY_SRC = re.compile(r"\b(only|solely|exclusively)\b", re.I)
COND_SRC = re.compile(r"\b(to\s+the\s+extent|if|provided\s+that|provided|upon|when|whenever|in\s+case|in\s+the\s+event|subject\s+to|prior\s+to|before|after|where|as\s+soon\s+as|following|during|until|within|once|while|on\s+termination|at\s+the\s+time)\b", re.I)
NUM_SRC = re.compile(r"\b(\d+|one|two|three|four|five|six|seven|eight|nine|ten|twelve|thirty|sixty|ninety)\b|\b(year|month|week|day|hour)s?\b", re.I)
SOME_SRC = re.compile(r"\b(some|certain|no)\b", re.I)


from a3_decompose import VALUE_OPS as VALUE_OPS_NAMES


def verify(source, lines, check_roles=True):
    """source: the contract sentence. lines: the Narsese lines compiled for it. Returns a verdict with every issue named."""
    rec = reconstruct(lines)
    recon = " ".join(e for _, e in rec if not e.startswith("Definition:"))
    rec_main = [(l, e) for l, e in rec if not e.startswith("Definition:")]
    issues = []
    if not rec_main:
        return {"verdict": "NOT_TRANSLATED", "ok": False, "reconstruction": "", "issues": [("not_translated", "no Narsese was compiled for this statement")], "recon_lines": []}
    if any("cannot be read back" in e for _, e in rec):
        issues.append(("unreadable", "a Narsese line could not be parsed back"))
    src_l, rec_l = source.lower(), recon.lower()
    sblob, rblob = _ctx(source), _ctx(re.sub(r"assumed true for the test:", "", rec_l))
    # ---- role families named in the contract sentence must be named in the Narsese too (a dropped 'Receiving Party' changes who is bound)
    for fam, rx in ROLE_FAMILY.items():
        if rx.search(source) and not re.search(fam, rec_l):
            issues.append(("role_lost", f"the contract names the {fam} party; the Narsese does not"))
    # ---- the actor of every act must be one of the documented ontology roles, not a loose word
    for l, e in rec:
        if re.match(r"^if .* does not hold, it is not the case", e, re.I): continue
        m = re.match(r"^(?:assumed true for the test: )?(.*?) (must not|must|may) ", e, re.I)
        if m and not any(m.group(1).lower() == v for v in ROLE_EN.values()) and "[" not in m.group(1) and " holds" not in e.lower()[:60]:
            issues.append(("unmapped_actor", f"actor '{m.group(1)}' is not a documented ontology role"))
            break
    # ---- backward: material source words the Narsese does not carry
    miss = []
    for w in _toks(source):
        if w in FN or w in MODAL_WORDS or w in ROLE_WORDS or w in WEAK or w in QUANT or len(w) < 3 and not w.isdigit(): continue
        if not _matches(w, rblob): miss.append(w)
    miss = list(dict.fromkeys(miss))
    _all = [w for w in _toks(source) if not (w in FN or w in MODAL_WORDS or w in ROLE_WORDS or w in WEAK or w in QUANT or len(w) < 3 and not w.isdigit())]
    lex_cov = 1.0 - (len(set(miss)) / max(len(set(_all)), 1))
    # unless/except/other-than words are checked as cues, not as content
    _np_ = NOTHING_PREVENTS.search(source)
    if _np_: miss = [w for w in miss if w not in set(_toks(_np_.group(0)))]          # 'Nothing in this Agreement shall prevent ...' is the frame of a permission
    miss = [w for w in miss if w not in ("nothing", "prevent", "extent", "obliged", "unless", "except", "without", "besides", "excluding", "apart", "save", "only", "solely", "exclusively", "if", "provided", "upon", "whether")]
    if miss: issues.append(("missing", "the Narsese does not carry: " + ", ".join(miss[:10])))
    # ---- forward: Narsese content the contract does not support
    add = []
    body = re.sub(r"assumed true for the test:", " ", recon, flags=re.I)
    for w in _toks(body):
        if w in SCAFFOLD or w in FN or w in WEAK or len(w) < 3: continue
        if _matches(w, sblob): continue
        if len(w) > 8 and any(_matches(w[:i], sblob) and _matches(w[i:], sblob) for i in range(3, len(w) - 2)): continue   # joined compound: 'makeavailable'
        if w in ("non", "exhaustive", "list") and re.search(r"including|not limited|without limitation|such as|for example|e\.g", source, re.I): continue   # 'but not limited to' = non-exhaustive
        add.append(w)
    add = list(dict.fromkeys(add))
    if add: issues.append(("added", "the Narsese says something the contract sentence does not: " + ", ".join(add[:10])))
    # ---- a handle that names a structure (OtherThan..., AnyOf..., Within...) must be DEFINED by a `<handle <-> structure>` line in the same translation
    defined = set(re.findall(r"<(\w+)\s+<->", "\n".join(lines))) | set(re.findall(r"==>\s*<(\w+)\s*-->\s*Holds>", "\n".join(lines)))      # a group name is also defined by the rules that make its alternatives imply it
    ops = "|".join(sorted(VALUE_OPS_NAMES, key=len, reverse=True))
    for a in dict.fromkeys(re.findall(r"\b\w+?_((?:%s)[A-Z]\w*)" % ops, "\n".join(lines))):
        full = [x for x in re.findall(r"\b(\w+?_%s)\b" % re.escape(a), "\n".join(lines))][0]
        if full not in defined:
            issues.append(("undefined_handle", f"'{full}' names a structure but no definition line says what it is"))
    # ---- scope-aware semantic checks (where a word sits, not only that it occurs)
    issues += scope_checks(source, lines)
    _main_en = " ".join(e for _, e in rec_main)
    issues += role_checks(source, " ".join(e for _, e in rec_main if not re.match(r"^if .* does not hold, it is not the case", e, re.I)))
    issues += quantifier_checks(source, _main_en)
    issues += action_group_checks(source, lines)
    issues += condition_type_checks(source, [e for _, e in rec_main])
    # ---- unsupported assumed facts
    if any("assumed true" in e.lower() for _, e in rec):
        issues.append(("assumed_fact", "asserts a condition as true although the contract does not state it"))
    # ---- reversed / lost logic cues
    rneg = re.search(r"\bmust not\b", rec_l); rmay = re.search(r"\bmay\b", rec_l); rmust = re.search(r"\bmust\b(?! not)", rec_l)
    src_main = re.sub(r"\b(who|which|that|whom)\s+(\w+\s+)?(shall|will|must|may|can)\b", " ", source, flags=re.I)
    cues = []
    for kind, rx in (("neg", NEG_FORCE), ("neg", NOR_SRC), ("obl", POS_OBL), ("may", POS_MAY)):
        m_ = rx.search(src_main)
        if m_: cues.append((m_.start(), kind))
    first = min(cues)[1] if cues else None
    if NOTHING_PREVENTS.search(source): first = "may"
    if EXEMPT_SRC.search(source): first = None          # "shall not apply to ...", "does not include ...": an exemption/exclusion, not a ban
    s_neg, s_obl, s_may = first == "neg", first == "obl", first == "may"
    if rec and (rneg or rmay or rmust):
        if s_neg and not rneg: issues.append(("reversed", "contract forbids; the Narsese does not say 'must not'"))
        elif s_obl and rneg and not s_may and not NO_OTHER.search(source) and not ONLY_SRC.search(source) and not NEG_FORCE.search(src_main): issues.append(("reversed", "contract requires; the Narsese says 'must not'"))
        elif s_obl and rmay and not rmust and not rneg: issues.append(("reversed", "contract requires; the Narsese only says 'may'"))
        elif s_may and rneg and not ONLY_SRC.search(source) and not EXC_SRC.search(source): issues.append(("reversed", "contract permits; the Narsese says 'must not'"))
        elif s_may and rmust and not rmay and not ONLY_SRC.search(source): issues.append(("reversed", "contract permits; the Narsese says 'must'"))
    if re.search(r"\bunless\b|\bwithout\b(?!\s+(limitation|limiting|prejudice|delay|undue))", source, re.I) and not re.search(r"unless|does not hold|do not hold", rec_l):
        issues.append(("exception_lost", "the contract says 'unless/without' (a conditional exception); the Narsese does not show a condition that must NOT hold"))
    if re.search(r"\b(other\s+than|except|apart\s+from|save\s+for|besides|excluding)\b", source, re.I) and not re.search(r"other than|unless|does not hold|do not hold|does not include|except", rec_l):
        issues.append(("exception_lost", "the contract states an exclusion ('other than/except'); the Narsese does not show it"))
    if NOT_OBLIGED.search(source) and re.search(r"\bmust not\b", rec_l):
        issues.append(("reversed", "'not obliged to' is the ABSENCE of a duty; the Narsese turns it into a ban ('must not')"))
    if re.search(r"other than", rec_l) and not (EXC_SRC.search(source) or ONLY_SRC.search(source) or re.search(r"\bno\s+\w+\s+other\b", source, re.I)):
        issues.append(("added_exception", "the Narsese carries an 'other than' exclusion the contract sentence does not state"))
    if re.search(r"whether\s+or\s+not", source, re.I) and not re.search(r"whether", rec_l):
        issues.append(("whether_or_not_lost", "'whether or not X' means X does not matter; the Narsese does not say that (it may state 'not X' instead)"))
    if ONLY_SRC.search(source):
        if re.search(r"\bmust not\b", rec_l) and not re.search(r"other than|\bonly\b|does not hold", rec_l):
            issues.append(("only_lost", "'only' in the contract turns the rule into 'nothing other than...'; the Narsese forbids without the 'other than' (the meaning is reversed)"))
        elif not re.search(r"\bmust not\b", rec_l) and not re.search(r"\bonly\b|exhaustive|other than", rec_l):
            issues.append(("only_lost", "'only/solely' in the contract is not visible in the Narsese"))
    if SOME_SRC.search(source) and re.search(r"\bsome\b", source, re.I) and "some" not in rec_l:
        issues.append(("quantifier_lost", "'some' in the contract is not visible in the Narsese"))
    if NUM_SRC.search(source) and not NUM_SRC.search(recon):
        issues.append(("number_time_lost", "a number/duration in the contract is not visible in the Narsese"))
    # a time anchor ("from the date", "after termination") must survive together with the duration
    if re.search(r"\b(from|after|following|since)\s+(the\s+)?(date|termination|disclosure|signing|effective|expiration|expiry|execution)", source, re.I) \
            and not re.search(r"\b(from|after|following|since)\b[^.;\]]{0,30}\b(date|termination|disclosure|signing|effective|expiration|expiry|execution)\b", recon, re.I):
        issues.append(("time_anchor_lost", "the starting point of a period ('from the date…') is not visible in the Narsese: the word 'from/after' is lost"))
    if "if " in rec_l and not COND_SRC.search(source) and not re.search(r"\bunless|except|other than|without|only", src_l):
        issues.append(("added_condition", "the Narsese attaches a condition the contract sentence does not state"))
    # the SAME source sentence must not be the carrier of a condition it does not contain
    fatal = {"scope_error", "exception_operand_lost", "quantity_error", "time_relation_error", "quantifier_error", "list_operator_error", "missing", "added", "reversed", "exception_lost", "only_lost", "quantifier_lost", "number_time_lost", "time_anchor_lost",
             "added_condition", "added_exception", "undefined_handle", "actor_role_error", "recipient_role_error", "source_role_error", "ownership_error", "action_group_error", "condition_type_error", "assumed_fact", "role_lost", "unmapped_actor", "whether_or_not_lost", "unreadable", "not_translated"}
    ok = not any(k in fatal for k, _ in issues)
    return {"verdict": "PASS" if ok else "FAIL", "ok": ok, "reconstruction": recon, "issues": issues, "recon_lines": rec, "lexical_coverage": lex_cov}


def readability(text):
    """Automatic PROXY only (a person must still rate readability): share of text free of raw machine tokens and mean sentence length."""
    raw = re.findall(r"[A-Za-z]+_[A-Za-z]+|[a-z]+[A-Z][a-z]+|<|-->|==>|\$|\||\(\"|\\\"|--", text)
    sents = [s for s in re.split(r"(?<=[.])\s+", text) if s.strip()]
    wc = [len(s.split()) for s in sents] or [0]
    return {"raw_tokens": len(raw), "mean_sentence_words": sum(wc) / len(wc), "readable": not raw and max(wc) <= 45}


# ------------------------------------------------------------------ v12 role / quantifier / action-group / condition-type / ownership checks
_FAM = {"receiving": r"(?:receiving\s+party|recipient|receiver)", "disclosing": r"(?:disclosing\s+party|discloser)"}
_FAMRX = "|".join(f"(?P<{k}>{v})" for k, v in _FAM.items())
_MODAL_RX = re.compile(r"\b(shall|must|may|will|can|agrees?|undertakes?)\b", re.I)


def _fams(text):
    return {k for k, v in _FAM.items() if re.search(v, text, re.I)}


def role_positions(text):
    """who acts, who receives, who is the source, who OWNS: read from the grammar of an English sentence (same function for the contract
    sentence and for the reconstruction, so a swap of roles is a difference between the two results)."""
    t = unicodedata.normalize("NFKC", text)
    out = {"actor": set(), "recipient": set(), "source": set(), "owner": set()}
    m = _MODAL_RX.search(t)
    if not m:
        return out
    if re.match(r"\s+(not\s+)?be\s+\w+(ed|en)\b", t[m.end():]):          # passive: the grammar says who is the object, not the actor
        return {"actor": set(), "recipient": set(), "source": set(), "owner": set()}
    out["actor"] = _fams(re.split(r"[,;:]", t[:m.start()])[-1])
    rest = t[m.end():]
    for fam, rx in _FAM.items():
        r = r"(?:\bthe\s+|\bits\s+|\bsuch\s+|\bany\s+|\ba\s+)?%s" % rx
        for pm in re.finditer(r"\b(to|with)\s+(?:\w+\s+){0,1}?" + rx + r"(?!['’]s)", rest, re.I): out["recipient"].add(fam)
        for pm in re.finditer(r"\bfrom\s+(?:\w+\s+){0,1}?" + rx + r"(?!['’]s)", rest, re.I): out["source"].add(fam)
        for pm in re.finditer(rx + r"['’]s\b|\b(?:of|by)\s+(?:the\s+)?" + rx + r"(?!['’]s)", t, re.I): out["owner"].add(fam)
    return out


_COND_BEFORE = re.compile(r"\b(at|upon|if|unless|when|whenever|provided|subject\s+to|following|after|before|without)\b[^.;]*$", re.I)


def _owner_in_condition(source):
    """families whose possessive ("at the Disclosing Party's request") sits inside a condition clause: the Narsese carries them in the condition structure"""
    fams = set()
    for fam, rx in _FAM.items():
        for pm in re.finditer(rx + r"['’]s\b", source, re.I):
            if _COND_BEFORE.search(source[max(0, pm.start() - 40):pm.start()]):
                fams.add(fam)
    return fams


def role_checks(source, rec_main_text):
    issues = []
    s_r, n_r = role_positions(source), role_positions(rec_main_text)
    for fam in _owner_in_condition(source):
        if re.search(_FAM[fam], rec_main_text, re.I):
            s_r["owner"].discard(fam)
    for k, kind in (("actor", "actor_role_error"), ("recipient", "recipient_role_error"), ("source", "source_role_error"), ("owner", "ownership_error")):
        if s_r[k] and not s_r[k] <= n_r[k]:
            issues.append((kind, f"the contract says the {', '.join(sorted(s_r[k]))} party is the {k}; the Narsese has {', '.join(sorted(n_r[k])) or 'no such party'} there"))
    return issues


_QEQ = {"all": {"all", "each", "every", "both", "entire"}, "any": {"any", "each", "every", "all", "either", "one"}, "each": {"each", "every", "all", "both"},
        "every": {"each", "every", "all", "both"}, "some": {"some", "certain"}, "certain": {"some", "certain"}, "no": {"no", "not", "none", "neither"}}


def quantifier_checks(source, rec_text):
    """a quantifier of the contract must still stand in front of its noun in the reconstruction: deleting 'all' is as wrong as changing it to 'some'"""
    issues, rt = [], [stem(w) for w in _toks(rec_text)]
    rraw = [re.sub(r"['’]s$", "", w) for w in _toks(rec_text)]; rt = [stem(w) for w in rraw]
    for m in re.finditer(r"\b(all|any|each|every|some|certain|no)\s+(?:of\s+(?:the\s+|its\s+|their\s+)?)?([a-z'-]+(?:\s+[a-z'-]+)?)", unicodedata.normalize("NFKC", source), re.I):
        q = m.group(1).lower(); nxt = [w for w in m.group(2).lower().split() if w not in FN and w not in ("such", "other")]
        if not nxt or (q == "no" and (re.match(r"(later|longer|more|less|earlier|fewer|greater)", m.group(2), re.I) or NO_OTHER.search(source))) or (q == "any" and re.match(r"(and|or)\b", m.group(2), re.I)):
            continue
        if q in ("each", "every", "both") and nxt[0].startswith("part") and re.search(r"receiving party (must|may)", rec_text.lower()) and re.search(r"disclosing party (must|may)", rec_text.lower()):
            continue                       # 'each party' = the documented ontology expands it into BOTH roles as separate actors
        head = stem(nxt[0]); pos = [i for i, w in enumerate(rt) if w == head]
        if not pos:
            continue
        if not any(set(rraw[max(0, i - 4):i]) & _QEQ[q] or "of" in rraw[max(0, i - 4):i] and set(rraw[max(0, i - 7):i]) & _QEQ[q] for i in pos):
            issues.append(("quantifier_error", f"'{q} {nxt[0]}' in the contract: the quantifier is missing or changed in front of '{nxt[0]}' in the Narsese"))
    return issues


def action_group_checks(source, lines):
    """'must return OR destroy' is ONE duty with alternatives; 'return AND destroy' two duties. Check how the Narsese groups the contract's acts."""
    issues = []; trees, defs = [], {}
    for l in lines:
        try: t = parse(l.strip())
        except Exception: continue
        if isinstance(t, tuple) and t[0] == "<->" and isinstance(t[1], str): defs[t[1]] = t[2]
        else: trees.append(t)
    acts = []                                               # (pred, verb, group_id, group_op)
    for t in trees:
        n = t
        while isinstance(n, tuple) and n[0] == "==>": n = n[2]
        if not (isinstance(n, tuple) and n[0] == "-->" and n[2] in MODALITY): continue
        lv = _flat(n[1], "*")
        if len(lv) == 2 and isinstance(lv[1], str) and lv[1] in defs and isinstance(defs[lv[1]], tuple) and defs[lv[1]][1] in ("AnyOf", "AllOf"):
            for mm in _members(defs[lv[1]][2]):
                mm = defs.get(mm, mm) if isinstance(mm, str) else mm            # a member may be a short handle defined on its own line (split definitions)
                inner = mm[2] if isinstance(mm, tuple) and len(mm) == 3 and mm[1] == "Act" else mm
                v = next((x for x in _flat(inner, "*") if isinstance(x, str) and "_" not in x), None)
                if v: acts.append((n[2], words(v), lv[1], defs[lv[1]][1]))
        else:
            v = lv[1] if len(lv) > 1 and isinstance(lv[1], str) and "_" not in lv[1] else None
            if v: acts.append((n[2], words(v), None, None))
    if len(acts) < 2: return issues
    sl = source.lower(); pos = []
    for pred, v, g, op in acts:
        p = sl.find(v[:max(4, len(v) - 2)])
        if p >= 0: pos.append((p, pred, v, g, op))
    pos.sort()
    for a, b in zip(pos, pos[1:]):
        gap = sl[a[0] + len(a[2]):b[0]]
        has_or = bool(re.search(r"\bor\b|and/or", gap)); has_and = bool(re.search(r"\band\b", gap)) and not re.search(r"and/or", gap)
        same_group = a[3] and a[3] == b[3]
        if a[1] == "Obligated" and has_or and not has_and and not (same_group and a[4] == "AnyOf"):
            issues.append(("action_group_error", f"the contract offers '{a[2]} OR {b[2]}' as alternatives; the Narsese does not make them one either/or duty"))
        elif has_and and not has_or and same_group and a[4] == "AnyOf":
            issues.append(("action_group_error", f"the contract requires '{a[2]} AND {b[2]}'; the Narsese makes them alternatives"))
    return issues


def condition_type_checks(source, rec_lines):
    issues = []
    only_src = re.search(r"\b(only|solely)\s+(if|when|upon)\b", source, re.I); iff = re.search(r"if\s+and\s+only\s+if", source, re.I)
    only_rec = any(re.search(r"\bonly if\b", e) for e in rec_lines)
    suff_rec = any(re.search(r"(?<!only )\bif\b", e) and not re.match(r"if .* does not hold, it is not the case", e, re.I) for e in rec_lines)
    if (only_src or iff) and not only_rec:
        issues.append(("condition_type_error", "the contract states a NECESSARY condition ('only if'); the Narsese does not"))
    if iff and not suff_rec:
        issues.append(("condition_type_error", "'if and only if' also states a SUFFICIENT condition; the Narsese has only the necessary half"))
    if not (only_src or iff) and only_rec and re.search(r"\bif\b", source, re.I):
        issues.append(("condition_type_error", "the contract states a plain 'if' (sufficient); the Narsese says 'only if' (necessary)"))
    return issues


# ------------------------------------------------------------------ scope-aware semantic checks (structure, not word overlap)
from a3_decompose import FUNC as _FUNC, QUANT as _QUANT, stem as _dstem, tok as _dtok, NUMW as _NUMW

_UNITRX = r"(business\s+days?|years?|months?|weeks?|days?|hours?|minutes?)"
_NUMRX = r"(\d+|" + "|".join(sorted((w for w in _NUMW if w not in ("a", "an")), key=len, reverse=True)) + r")"


def _lem(text):
    return {_dstem(_SYN.get(w, w)) for w in _dtok(text) if w not in _FUNC and w not in _QUANT}


def _expand(t, defs, depth=0):
    """replace handles by their definitions"""
    if isinstance(t, str):
        return _expand(defs[t], defs, depth + 1) if t in defs and depth < 4 else t
    return tuple(_expand(x, defs, depth) if not isinstance(x, str) or x in defs else x for x in t) if isinstance(t, tuple) else t


def _atoms(t):
    if isinstance(t, str):
        return [words(t)]
    return [w for x in t[1:] for w in _atoms(x)] if isinstance(t, tuple) else []


def _walk(t, f):
    if isinstance(t, tuple):
        f(t)
        for x in t[1:]:
            _walk(x, f)


def semantic_facts(lines):
    trees, defs = [], {}
    for l in lines:
        try:
            t = parse(l.strip())
        except Exception:
            continue
        if isinstance(t, tuple) and t[0] == "<->" and isinstance(t[1], str):
            defs[t[1]] = t[2]
        else:
            trees.append(t)
    F = {"other": [], "dur": set(), "rel": [], "quant": set(), "lists": [], "whether": [], "neg_cond": set(), "pos_cond": set(), "has_struct": bool(defs)}
    def visit(n):
        if n[0] == "*" and len(n) == 3 and isinstance(n[1], str) and n[1] in VALUE_OPS:
            op, x = n[1], n[2]
            _ax = _atoms(_expand(x, defs))
            lem = set().union(*[_lem(a) for a in _ax]) if _ax else set()
            if op == "OtherThan": F["other"].append(lem)
            elif op == "Except": F["other"].append(lem)
            elif op == "WhetherOrNot": F["whether"].append(lem)
            elif op in ("Some", "Any", "All", "Each", "No"): F["quant"].add(op)
            elif op in ("From", "After", "Before", "Until", "Upon", "During"): F["rel"].append((op, lem))
            elif op == "Duration":
                m = _members(x)
                if len(m) >= 2 and isinstance(m[0], str): F["dur"].add((m[0], _dstem(m[1]) if isinstance(m[1], str) else ""))
            elif op in ("AnyOf", "AllOf"): F["lists"].append((op, [set().union(*[_lem(a) for a in _atoms(mm)]) if _atoms(mm) else set() for mm in _members(x)]))
    def cond(a, neg):
        if isinstance(a, tuple) and a[0] == "--":
            return cond(a[1], not neg)
        if isinstance(a, tuple) and a[0] == "&&":
            for z in a[1:]: cond(z, neg)
        elif isinstance(a, tuple) and a[0] == "-->" and a[2] == "Holds":
            lem = _lem(words(re.sub(r"^(ReceivingParty|DisclosingParty|BothParties|Agreement|ConfidentialInfo|ThirdParty|Other|Obligations)_", "", a[1])) if isinstance(a[1], str) else "")
            (F["neg_cond"] if neg else F["pos_cond"]).add(frozenset(lem))
    for t in trees:
        _walk(t, visit)
        if isinstance(t, tuple) and t[0] == "==>":
            cond(t[1], False)
    for h, st in defs.items():
        _walk(st, visit)
    return F


def scope_checks(source, lines):
    """independent source analysis vs the Narsese STRUCTURE: where a word sits matters, not only that it occurs"""
    F = semantic_facts(lines); issues = []; src = unicodedata.normalize("NFKC", source)
    # exclusion / other-than operand must sit INSIDE the OtherThan/Except operand
    for m in re.finditer(r"\b(other\s+than|except(?:\s+for|\s+as)?|apart\s+from|save\s+for|besides|excluding)\s+([^,;.()]{3,120})", src, re.I):
        want = _lem(re.split(r"\b(?:and|or)\b(?=\s+(?:if|where|provided|unless|that|which|who))", m.group(2))[0])
        if not want or not F["other"]:
            continue
        best = max(len(want & s) / len(want) for s in F["other"])
        if best < 0.6:
            elsewhere = want & set().union(*[_lem(l) for l in lines]) if lines else set()
            issues.append(("scope_error" if len(elsewhere) / len(want) >= 0.6 else "exception_operand_lost",
                           f"words after '{m.group(1)}' ({', '.join(sorted(want))[:60]}) are not inside the OtherThan operand"))
    for m in re.finditer(r"\b(whether\s+or\s+not|irrespective\s+of\s+whether|regardless\s+of\s+whether)\s+([^,;.()]{3,100})", src, re.I):
        want = _lem(m.group(2))
        if want and F["whether"] and max(len(want & s) / len(want) for s in F["whether"]) < 0.5:
            issues.append(("scope_error", "the words of the 'whether or not' clause are not inside the WhetherOrNot operand"))
    # unless X: X must be a negated condition (or an OtherThan operand)
    for m in re.finditer(r"\bunless\s+([^,;.()]{3,120})", src, re.I):
        want = _lem(m.group(1))
        pool = list(F["neg_cond"]) + F["other"]
        if want and pool and max(len(want & set(s)) / len(want) for s in pool) < 0.4:
            issues.append(("scope_error", "the 'unless' clause is not carried as a condition that must NOT hold"))
    # quantities
    for m in re.finditer(r"\b%s\s*(?:\(\d+\)\s*)?%s\b" % (_NUMRX, _UNITRX), src, re.I):
        n = str(_NUMW.get(m.group(1).lower(), m.group(1)))
        u = re.sub(r"s$", "", re.sub(r"\s+", "", m.group(2).lower()))
        if F["has_struct"] and F["dur"] and (n, u) not in F["dur"]:
            issues.append(("quantity_error", f"'{m.group(0)}' is not the duration in the Narsese ({sorted(F['dur'])})"))
    # time relation words and their anchors
    RELMAP = {"from": "From", "since": "From", "after": "After", "following": "After", "before": "Before", "prior to": "Before", "until": "Until", "upon": "Upon"}
    for m in re.finditer(r"\b(from|since|after|following|before|prior\s+to|until|upon)\s+(?:the\s+|such\s+|its\s+|their\s+)?([a-z][a-z' -]{2,80})", src, re.I):
        op = RELMAP[re.sub(r"\s+", " ", m.group(1).lower())]
        _anc = re.split(r"\b(?:and|or|shall|must|may|will|which|that|who|only|if|unless|provided)\b", m.group(2), 1, re.I)[0]
        want = _lem(" ".join(_anc.split()[:7]))
        if not want or not F["rel"] or not re.search(r"\bperiod|\bwithin|\bday|\bweek|\bmonth|\byear|\bdate|\bterminat|\bdisclos|\bclos|\bexpir|\beffective|\brequest|\bnotice|\bsign", m.group(2), re.I):
            continue
        ok = any((o == op or (op == "After" and o == "From")) and len(want & s) / len(want) >= 0.8 for o, s in F["rel"])
        if not ok:
            issues.append(("time_relation_error", f"'{m.group(1)} {m.group(2).strip()}' is not carried as {op} with that anchor"))
    # quantifiers that change meaning
    if re.search(r"\b(some|certain)\b", src, re.I) and F["has_struct"] and "Some" not in F["quant"]:
        issues.append(("quantifier_error", "'some' is not a Some operator in the Narsese"))
    # and / or between list members
    toks = [_dstem(w) for w in _dtok(src)]
    for op, mems in F["lists"]:
        mems = [m_ for m_ in mems if m_]
        if len(mems) < 2: continue
        a_ = [i for i, w in enumerate(toks) if w in mems[0]]; z_ = [i for i, w in enumerate(toks) if w in mems[-1]]
        if a_ and z_ and min(a_) < max(z_):
            seg = _dtok(src)[min(a_):max(z_) + 1]
            has_or, has_and = "or" in seg, "and" in seg
            if (op == "AnyOf" and not has_or and has_and) or (op == "AllOf" and has_or and not has_and):
                issues.append(("list_operator_error", f"the contract joins these members with '{'or' if has_or else 'and'}' but the Narsese says {op}"))
    return issues
