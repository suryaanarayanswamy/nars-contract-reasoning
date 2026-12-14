"""Structured semantic decomposition of a slot value (a purpose, recipient, manner, time, ... clause) into an EXPLICIT Narsese term.

The old way squeezed a whole clause into one atomic label ('purpose_OtherThanExclusivePurposeEvaluatingPossibleTransaction'): ONA cannot
see inside it and a person cannot tell where "other than" ends. Here the relations are written out:
   (*, purpose, (*, OtherThan, (*, Qualified, (*, Exclusive, (*, Act, (*, evaluating, PossibleTransaction))))))
Every structured value is a binary product whose FIRST element is an operator word from VALUE_OPS (ONA reads only two parts of a compound).
Operators: OtherThan, Except, AnyOf, AllOf, Not, WhetherOrNot, Some/Any/All/Each/No, Qualified, Act,
           Duration, Period, Within, From, After, Before, Until, Upon, During, Immediately.
Plain code, no AI, no per-sentence rules. What it cannot decompose is returned as INCOMPLETE with a note: nothing is silently approximated."""
import re
import unicodedata

VALUE_OPS = {"Context", "Which", "ToDo", "Comparison", "AtLeastAs", "AtMostAs", "EquallyAs", "Event", "OtherThan", "Except", "AnyOf", "AllOf", "Not", "WhetherOrNot", "Some", "Any", "All", "Each", "No", "Qualified", "Act",
             "Duration", "Period", "Within", "From", "After", "Before", "Until", "Upon", "During", "Immediately", "AtAnyTime",
             "Promptly", "WithoutUndueDelay", "NonExhaustive", "AsSoonAsPracticable", "Words", "Seq", "Of", "To", "By", "For", "With", "In", "On", "Under", "About", "OwnedBy"}
SLOT_OPS = {"purpose", "recipient", "manner", "time", "place", "source", "object", "scope", "detail", "definition"}

FUNC = set("""a an the of to in on at by for with from as that which who whom whose this these those its their his her our your my is are
was were be been being it hereof herein hereby thereof therein thereto such said and or nor but if then than into onto within upon etc
other another same also may shall will would can could should must""".split())
GENERIC = set("purpose purposes person persons party parties use way manner means basis reason source sources information thing things form case circumstances extent time".split())
QUANT = {"some": "Some", "certain": "Some", "any": "Any", "all": "All", "each": "Each", "every": "Each", "no": "No"}
NUMW = {"a": 1, "an": 1, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10,
        "twelve": 12, "fifteen": 15, "twenty": 20, "thirty": 30, "forty": 40, "sixty": 60, "ninety": 90}
UNIT = r"(?:business\s+days?|years?|months?|weeks?|days?|hours?|minutes?)"
NUM = r"(?:\d+|" + "|".join(sorted((w for w in NUMW if w not in ("a", "an")), key=len, reverse=True)) + r"|an?)"
EXC = re.compile(r"\b(other\s+than|except(?:\s+for|\s+as)?|apart\s+from|save\s+for|besides|excluding|but\s+not)\b", re.I)
ANCHORS = {"agreementdate": re.compile(r"^(?:the\s+)?(?:date\s+(?:herein|hereof|of\s+(?:this|the)\s+agreement)|(?:agreement\s+|effective\s+)date(?:\s+(?:hereof|of\s+(?:this|the)\s+agreement))?)$", re.I)}
PREPS = {"of": "Of", "to": "To", "by": "By", "from": "From", "for": "For", "under": "Under", "with": "With", "in": "In", "on": "On",
         "about": "About", "regarding": "About", "concerning": "About", "pursuant to": "Under"}
PRON = {"its", "their", "his", "her", "our"}
_AMBIG_OWNER = [False]
_PARTYISH = re.compile(r"\b(party|parties|recipient|discloser|receiver|employee|employees|affiliate|affiliates|company|person|persons|entity|entities|representative|representatives|advisor|advisors|contractor|contractors)\b", re.I)


def tok(text):
    text = unicodedata.normalize("NFKC", text or "")
    return [w.lower().replace("’", "'") for w in re.findall(r"[A-Za-z0-9][A-Za-z0-9'’]*", text)]


def stem(w):
    w = w.lower().strip("'’")
    for suf, rep, mn in (("ies", "y", 2), ("ied", "y", 2), ("ing", "", 4), ("ed", "", 4), ("es", "", 4), ("s", "", 4), ("ly", "", 4)):
        if w.endswith(suf) and len(w) - len(suf) >= mn:
            return w[:len(w) - len(suf)] + rep
    return w


def _bal(parts):
    parts = list(parts)
    if len(parts) == 1:
        return parts[0]
    m = len(parts) // 2
    return f"(*, {_bal(parts[:m])}, {_bal(parts[m:])})"


def vt(op, *args):
    """a structured value: (*, OP, X)  - X is one term (several arguments are balanced pairs)."""
    return f"(*, {op}, {_bal(args)})"


def leaf(text):
    """-> (CamelCase term of at most 4 content words, complete?). More words than that = NOT complete (never a longer label)."""
    if re.fullmatch(r"\s*(?:the\s+)?other\s+part(?:y|ies)\s*", text or "", re.I):
        return "OtherParty", True                       # 'other' is NOT a function word here: it names the counterparty
    ws = [w for w in tok(text) if w not in FUNC and w not in QUANT]
    ws = [re.sub(r"[^a-z0-9]", "", w) for w in ws]
    ws = [w for w in ws if w]
    if not ws:
        return None, True
    if re.search(r"(?<![\w])(or|and|nor|and/or)(?![\w])|/", text or "", re.I) and len(ws) >= 2:
        return "".join(w.capitalize() for w in ws[:4]), False       # a label would silently drop the 'or'/'and': never glued, kept as a word list instead
    return "".join(w.capitalize() for w in ws[:4]), len(ws) <= 4


def _num(s):
    s = s.lower()
    return int(s) if s.isdigit() else NUMW.get(s)


def _anchor(text, self_term=None):
    """The reference point of a time relation. Only a COMPLETE match is the AgreementDate shorthand; anything longer is parsed as a noun phrase
    (so 'the date of the termination of this Agreement' keeps its 'termination of' relation instead of being cut down to AgreementDate)."""
    t = re.sub(r"^\s*(the|a|an|such)\s+", "", text.strip(" ,;."), flags=re.I)
    if ANCHORS["agreementdate"].match(t):
        return "AgreementDate", True
    ev = _event(t, self_term)
    if ev:
        return ev
    v, ok, _n = _np(t, self_term)
    if v:
        return v, ok
    return leaf(t)


def _event(t, self_term=None):
    """A gerund clause used as a time anchor: 'receiving a written request from the Disclosing Party' ->
       (*, Event, (*, Act, Receiving, WrittenRequest, (*, From, DisclosingParty)))   - the relation, the object AND the source stay separate parts."""
    m = re.match(r"^(?P<v>[A-Za-z]+ing)\s+(?P<rest>.+)$", t.strip(), re.I)
    if not m or m.group("v").lower() in ("including", "excluding", "during", "pending", "regarding", "concerning"):
        return None
    rest = m.group("rest"); src = None
    ms = re.search(r"\s(from|by|to)\s+(.+)$", rest, re.I)
    if ms:
        rest, src = rest[:ms.start()], (ms.group(1).lower(), ms.group(2))
    ov, ook, _ = _np(rest, self_term); o = ov or leaf(rest)[0]
    if not o or not leaf(rest)[1] and not ov:
        return None
    args = [m.group("v").capitalize(), o]; ok = ook
    if src:
        sv, sok, _ = _np(src[1], self_term); sx = sv or _lf(src[1], self_term)
        if not sx:
            return None
        args.append(vt(PREPS[src[0]], sx)); ok = ok and sok
    return vt("Event", vt("Act", *args)), ok


_DET = re.compile(r"^(?:the|a|an|this|that|such|said|these|those)\s+", re.I)


COUNTER = {"ReceivingParty": "DisclosingParty", "DisclosingParty": "ReceivingParty"}


def _lf(text, self_term=None):
    """leaf() that resolves 'the other party' to the counterparty of the acting role when that role is known (else the atom OtherParty)"""
    l = leaf(text)[0]
    return COUNTER.get(self_term, l) if l == "OtherParty" else l


def _np(t, self_term=None, depth=0):
    """Noun phrase -> (value|None, complete, notes). Relations inside the phrase are written as operators, not glued into one label:
       'Confidential Information of the Disclosing Party' -> (*, Of, ConfidentialInformation, DisclosingParty);  its employees -> (*, OwnedBy, Employees, <actor>);
       the Disclosing Party's Representatives -> (*, OwnedBy, Representatives, DisclosingParty). None + complete = a plain short leaf."""
    t = re.sub(r"\s+", " ", (t or "")).strip(" ,;.")
    # multi-word prepositions first: 'with respect to X' is ABOUT X, never 'with' + 'respect to'
    t = re.sub(r"\b(with\s+respect\s+to|in\s+respect\s+of|with\s+regard\s+to|in\s+relation\s+to|in\s+connection\s+with|relating\s+to|pertaining\s+to|regarding|concerning)\b", "about", t, flags=re.I)
    t = re.sub(r"\b(pursuant\s+to|in\s+accordance\s+with)\b", "under", t, flags=re.I)
    t = _DET.sub("", t)
    if not t or depth > 4:
        return None, bool(not t), []
    m = re.match(r"^(its|their|his|her|our)\s+(.+)$", t, re.I)
    if m:
        owned, ok, n = _np(m.group(2), self_term, depth + 1)
        owned = owned or leaf(m.group(2))[0]
        if _AMBIG_OWNER[0]:
            return None, False, [f"possessive '{m.group(1)}' could refer to more than one party mentioned before it: not guessed"]
        if not self_term:
            return None, False, [f"possessive '{m.group(1)}' without a known owner: not guessed"]
        return (vt("OwnedBy", owned, self_term) if owned else None), ok, n
    m = re.match(r"^(.+?)['’]s\s+(.+)$", t)
    if m:
        ov, ook, on = _np(m.group(1), self_term, depth + 1); ow = ov or _lf(m.group(1), self_term)
        dv, dok, dn = _np(m.group(2), self_term, depth + 1); dw = dv or leaf(m.group(2))[0]
        if ow and dw:
            return vt("OwnedBy", dw, ow), ook and dok, on + dn
    mt = re.sub(r"\([^()]*\)", lambda x: " " * len(x.group(0)), t)
    for m in re.finditer(r"\s(pursuant to|relating to|pertaining to|of|to|by|from|for|under|with|in|on|about|regarding|concerning)\s", mt, re.I):
        p = re.sub(r"\s+", " ", m.group(1).lower()); p = {"relating to": "about", "pertaining to": "about"}.get(p, p)
        head, tail = t[:m.start()], t[m.end():]
        hw = tok(head)
        if not hw:
            continue
        if len(hw) > 1 and re.search(r"(ed|en)$", hw[-1]) and len(hw[-1]) > 4 and hw[-1] not in FUNC and p in ("by", "in", "on", "under", "from", "with", "for") and depth < 3:
            # a reduced relative clause: 'Confidential Information STORED IN routine backups', 'information REQUIRED BY law'
            hd = " ".join(head.split()[:-1]); part = head.split()[-1]
            hv, hok, hn = _np(hd, self_term, depth + 1); h_ = hv or leaf(hd)[0]
            tv, tok2, tn = _np(tail, self_term, depth + 1); t_ = tv or _lf(tail, self_term)
            if h_ and t_ and (tv or leaf(tail)[1]):
                return vt("Which", h_, vt("Act", part.lower(), vt(PREPS[p], t_))), hok and tok2, hn + tn
        if len(hw) > 1 and any(re.search(r"(ed|ing)$", w) and len(w) > 4 for w in hw[-1:]) and p in ("by", "to", "in", "under", "from", "with"):
            return None, False, [f"a verb form before '{p}' ('{head[-30:]}'): the relation is not guessed"]
        if p == "to" and re.match(r"^[a-z]+\b", tail) and tail.split()[0].lower() not in FUNC and tail.split()[0].lower() not in QUANT and tail.split()[0].lower() not in PRON:
            return None, False, [f"'to {tail.split()[0]} ...' looks like an infinitive clause, not a recipient: not decomposed"]
        hl, hok = leaf(head)
        tv, tok_, tn = _np(tail, self_term, depth + 1); tw = tv or _lf(tail, self_term)
        if hl and tw:
            _, tl_ok = leaf(tail) if not tv else (None, True)
            return vt(PREPS[p], hl, tw), hok and tok_ and tl_ok, tn
        return None, False, ["noun phrase could not be completed"]
    return None, True, []


def _time_unused_marker():
    return None


def _time(t, self_term=None):
    t = re.sub(r"^\s*(for|during|throughout)\s+", "", t.strip(), flags=re.I).strip(" ,;.")
    if re.fullmatch(r"(immediately|forthwith)", t, re.I):
        return vt("Immediately", "Now"), True, []
    if re.fullmatch(r"promptly", t, re.I):
        return vt("Promptly", "Now"), True, []
    if re.fullmatch(r"without\s+undue\s+delay", t, re.I):
        return vt("WithoutUndueDelay", "Now"), True, []
    if re.fullmatch(r"without\s+delay", t, re.I):
        return vt("Immediately", "Now"), True, []
    if re.fullmatch(r"as\s+soon\s+as\s+(reasonably\s+)?(practicable|possible)", t, re.I):
        return vt("AsSoonAsPracticable", "Now"), True, []
    m = re.fullmatch(r"(before|prior\s+to)\s+or\s+within\s+(%s)\s*(?:\(\d+\)\s*)?(%s)\s+(after|following)\s+(.+)" % (NUM, UNIT), t, re.I)
    if m:
        a, ok = _anchor(m.group(5), self_term); n = _num(m.group(2)); u = re.sub(r"s$", "", m.group(3).lower()).replace(" ", "")
        if a and n:
            return vt("AnyOf", vt("Before", a), vt("Within", vt("Duration", str(n), u.capitalize()), vt("After", a))), ok, []
    m = re.fullmatch(r"(?:(within)\s+)?(?:a\s+period\s+of\s+)?(%s)\s*(?:\(\d+\)\s*)?(%s)(?:\s+(after|following|from|of|since|before|prior\s+to)\s+(.+))?" % (NUM, UNIT), t, re.I)
    if m:
        n = _num(m.group(2)); u = re.sub(r"s$", "", m.group(3).lower()).replace(" ", "").capitalize()
        if n:
            dur = vt("Duration", str(n), u)
            if m.group(4):
                rel = {"after": "After", "following": "After", "from": "From", "since": "From", "of": "From", "before": "Before"}.get(re.sub(r"\s+", " ", m.group(4).lower()), "Before")
                a, ok = _anchor(m.group(5), self_term)
                if a:
                    return vt("Within" if m.group(1) else "Period", dur, vt(rel, a)), ok, []
            return vt("Within" if m.group(1) else "Period", dur), True, []
    if re.fullmatch(r"(at\s+)?(any|all)\s+times?", t, re.I):
        return vt("AtAnyTime", "Always"), True, []
    m = re.fullmatch(r"(upon|prior\s+to|before|after|following|until|during)\s+(.+)", t, re.I)
    if m:
        rel = {"upon": "Upon", "on": "Upon", "at": "Upon", "prior to": "Before", "before": "Before", "after": "After", "following": "After",
               "until": "Until", "during": "During"}[re.sub(r"\s+", " ", m.group(1).lower())]
        a, ok = _anchor(m.group(2), self_term)
        if a:
            return vt(rel, a), ok, []
    return None, True, []


def _mask(t):
    holes = []
    def rep(m):
        holes.append(m.group(0)); return f"\x00{len(holes)-1}\x00"
    return re.sub(r"\([^()]*\)", rep, t), holes


def _split_list(t):
    """'a, b, c and d' -> ('AllOf', [a,b,c,d]);  'a or b' -> ('AnyOf', [a,b]);  mixed and/or -> None (ambiguous scope, not guessed)."""
    if re.search(r"\bas\s+(necessary|required|needed|applicable|appropriate|permitted)\b", t, re.I):
        return "AMBIG", None           # 'A, B and C as necessary': does the qualifier belong to the last member or to the whole list? not guessed
    mt, holes = _mask(t)
    has_or = re.search(r"\bor\b|\band/or\b", mt, re.I); has_and = re.search(r"\band\b(?!/or)", re.sub(r"\band/or\b", "", mt, flags=re.I), re.I)
    if has_or and has_and:
        return "MIXED", None
    if not (has_or or has_and) and "," not in mt:
        return None, None
    op = "AnyOf" if has_or else "AllOf"
    parts = [p.strip() for p in re.split(r",\s*(?:and/or\s+|and\s+|or\s+)?|\s+and/or\s+|\s+(?:and|or)\s+", mt, flags=re.I) if p and p.strip()]
    if len(parts) < 2:
        return None, None
    PREP = {"to", "by", "of", "in", "on", "at", "for", "with", "from", "into", "under", "over", "between", "about", "against"}
    edge = [w for p in parts for w in (tok(p)[:1] + tok(p)[-1:])]
    inner_prep = any(w in PREP for w in tok(re.sub(r"\x00\d+\x00", "", parts[-1])))
    ADJ = re.compile(r"^(sole|special|valuable|unique|absolute|proprietary|confidential|technical|financial|commercial|written|oral|electronic|verbal|tangible|"
                     r"intangible|general|specific|reasonable|material|public|private|secret|other|additional|appropriate|similar|relevant|any)$|"
                     r"(al|ive|ous|ic|ary|ent|ble|ful|less|ed|ing)$", re.I)
    first_w = tok(parts[0])
    adj_series = len(first_w) == 1 and bool(ADJ.search(first_w[0])) and len(tok(parts[-1])) >= 2
    cw = [len([w for w in tok(re.sub(r"\x00\d+\x00", "", p)) if w not in FUNC and w not in QUANT]) for p in parts]
    if adj_series or any(w in PREP for w in edge) or inner_prep or re.search(r"\bwhether\b", t, re.I) or max(cw) > 3 or (cw[0] >= 3 and min(cw[1:]) <= 1) or min(cw) == 0:
        return "AMBIG", None           # shared head ('information concerning X or Y'), adjective series ('valuable, special and unique asset'), a whether-clause
    return op, [re.sub(r"\x00(\d+)\x00", lambda m: holes[int(m.group(1))], p) for p in parts]


def _val(t, key, depth=0, self_term=None):
    """-> (value_string_or_None, complete, notes).  value None + complete = a plain short leaf (the caller keeps its ordinary atom)."""
    t = unicodedata.normalize("NFKC", t or "").strip(" ,;.")
    t = re.sub(r"\b(thereof|etc\.?)\b", "", t, flags=re.I)
    t = re.sub(r",\s*in\s+whole\s+or\s+in\s+part\s*,?", " ", t, flags=re.I)
    t = re.sub(r"\bhis\s+or\s+her\b", "their", t, flags=re.I); t = re.sub(r"\bhe\s+or\s+she\b", "they", t, flags=re.I)
    t = re.sub(r"\b(with\s+respect\s+to|in\s+respect\s+of|with\s+regard\s+to|in\s+relation\s+to|in\s+connection\s+with|relating\s+to|pertaining\s+to|regarding|concerning)\b", "about", t, flags=re.I)
    t = re.sub(r"\b(pursuant\s+to|in\s+accordance\s+with)\b", "under", t, flags=re.I)
    t = re.sub(r"\s+", " ", t).strip(" ,;.")
    notes = []
    _NX = r"[, ]*\b(?:(?:including|included)\b[, ]*)?(?:but\s+not|without)\s+(?:being\s+)?limit(?:ed|ation)?(?:\s+to)?[, ]*"
    if re.search(_NX, " " + t + " ", re.I):                    # 'including but not limited to' / 'without limitation': a NON-EXHAUSTIVE marker, never an exclusion
        rest = re.sub(_NX, " ", " " + t + " ", flags=re.I).strip(" ,;.")
        if not rest:
            return vt("NonExhaustive", "Including"), True, []
        v, ok, n = _val(rest, key, depth + 1, self_term)
        inner = v or leaf(rest)[0]
        return (vt("NonExhaustive", inner) if inner else None), ok, n
    if not t or depth > 3:
        return None, bool(not t), notes
    m = re.match(r"(?:whether\s+or\s+not|irrespective\s+of\s+whether|regardless\s+of\s+whether)\s+(.+)", t, re.I)
    if m:
        v, ok, n = _val(m.group(1), key, depth + 1, self_term)
        x = v or leaf(m.group(1))[0]
        return (vt("WhetherOrNot", x) if x else None), ok, n
    if key == "time" or re.search(r"\b%s\b" % UNIT, t, re.I) and re.search(r"\b%s\b" % NUM, t, re.I):
        t = re.sub(r"^(?:at\s+any\s+time\s+)?(?:up\s+to|no\s+later\s+than|not\s+later\s+than)\s+(?=%s\b)" % NUM, "within ", t, flags=re.I)      # 'up to six months after X' = within six months after X
        v, ok, n = _time(t, self_term)
        if v:
            return v, ok, n
    mc = re.match(r"^(?P<head>.+?)\s+(?:that\s+(?:is|are)\s+|which\s+(?:is|are)\s+)?(?P<deg>at\s+least|no\s+less|not\s+less|at\s+most|no\s+more|not\s+more|equally)\s+(?:as\s+)?(?P<adj>[A-Za-z\-]+)\s+as\s+(?P<ref>.+)$", t, re.I)
    if mc:
        op = {"at least": "AtLeastAs", "no less": "AtLeastAs", "not less": "AtLeastAs", "at most": "AtMostAs", "no more": "AtMostAs", "not more": "AtMostAs", "equally": "EquallyAs"}[re.sub(r"\s+", " ", mc.group("deg").lower())]
        hv, hok, hn = _val(mc.group("head"), key, depth + 1, self_term); h = hv or leaf(mc.group("head"))[0]
        rv, rok, rn = _val(mc.group("ref"), key, depth + 1, self_term); r = rv or leaf(mc.group("ref"))[0]
        if h and r:
            return vt("Comparison", h, vt(op, mc.group("adj").capitalize(), r)), hok and rok, hn + rn
    if key == "purpose":
        mi = re.match(r"^(?:in\s+order\s+)?to\s+(?P<verb>[a-z]+)\s+(?P<obj>.+)$", t, re.I)
        if mi and mi.group("verb").lower() not in FUNC:
            obj = mi.group("obj"); comp = None
            mq = re.match(r"^(?P<o>.+?)\s+(?P<c>secret|confidential|private|safe|secure|strictly\s+confidential)$", obj, re.I)
            if mq and mi.group("verb").lower() in ("keep", "hold", "treat", "maintain", "remain", "render", "make"):
                obj, comp = mq.group("o"), mq.group("c")
            ov, ook, on = _val(obj, "object", depth + 1, self_term); o = ov or _lf(obj, self_term)
            if o:
                if comp:
                    o = vt("Qualified", re.sub(r"\s+", "", comp.title()), o)
                return vt("Act", mi.group("verb").lower(), o), ook, on
    if key == "object" and depth == 0:
        mt_ = re.match(r"^(?P<np>.+?)\s+to\s+(?P<verb>[a-z]+)\s+(?P<obj>.+)$", t, re.I)
        if mt_ and mt_.group("verb").lower() not in FUNC and mt_.group("verb").lower() not in QUANT and not re.search(r"\b(to|from)\b", mt_.group("np"), re.I):
            nv, nok, nn = _val(mt_.group("np"), "object", depth + 1, self_term); n_ = nv or _lf(mt_.group("np"), self_term)
            ov, ook, on = _val(mt_.group("obj"), "object", depth + 1, self_term); o_ = ov or _lf(mt_.group("obj"), self_term)
            if n_ and o_:
                return vt("ToDo", n_, vt("Act", mt_.group("verb").lower(), o_)), nok and ook, nn + on
    t0 = re.sub(r"^(?:for|to|by|in|from|with|upon|at|on|as|about|under)\s+", "", t, flags=re.I) if depth == 0 else t
    m = EXC.search(t0)
    if m:
        head, rest = t0[:m.start()], t0[m.end():]
        rv, rok, rn = _val(rest, key, depth + 1, self_term)
        r = rv or leaf(rest)[0]
        if not r:
            return None, False, ["exclusion with an empty operand"]
        hw = [w for w in tok(head) if w not in FUNC and w not in QUANT and (w not in GENERIC or key in ("recipient", "source")) and w != key]
        if not hw:
            return vt("OtherThan", r), rok, rn
        hv, hok, hn = _val(head, key, depth + 1, self_term)
        return vt("Except", hv or leaf(head)[0], r), rok and hok, rn + hn
    if key == "purpose" or depth > 0 and key == "purpose":
        m = re.match(r"^(?:the\s+|a\s+|an\s+|any\s+)?(?P<mods>(?:[A-Za-z\-]+\s+)*?)(?:purposes?|reasons?|aims?|objectives?)\s+(?:of|to)\s+(?P<verb>[A-Za-z]+ing)\s+(?P<obj>.+)$", t0, re.I)
        m2 = re.match(r"^(?P<verb>[A-Za-z]+ing)\s+(?P<obj>.+)$", t0, re.I)
        mm = m or m2
        if mm:
            ov, ook, on = _val(mm.group("obj"), "object", depth + 1, self_term)
            obj = ov or leaf(mm.group("obj"))[0]
            if obj:
                act = vt("Act", mm.group("verb").lower(), obj)
                mods = [w for w in tok(m.group("mods")) if w not in FUNC and w not in QUANT] if m else []
                for md in reversed(mods):
                    act = vt("Qualified", md.capitalize(), act)
                return act, ook, on
    m = re.match(r"^(some|certain|any|all|each|every|no)\s+(?:of\s+)?(.+)$", t0, re.I)
    if m and key != "time":
        q = QUANT[m.group(1).lower()]
        v, ok, n = _val(m.group(2), key, depth + 1, self_term)
        inner = v or leaf(m.group(2))[0]
        if inner:
            if v and v.startswith("(*, AnyOf") or v and v.startswith("(*, AllOf"):
                if q in ("Any", "All"):
                    return v, ok, n                       # the list operator already says it
            return vt(q, inner), ok, n
    if depth < 2 and key not in ("time", "purpose"):
        op, parts = _split_list(t0)
        if op == "MIXED":
            return None, False, ["mixed 'and'/'or' in one phrase: scope not decomposed, not guessed"]
        if op == "AMBIG":
            return None, False, ["list scope is ambiguous (shared head, adjective series, long members or a whether-clause): not decomposed, not guessed"]
        if op:
            vals, allok = [], True
            for p in parts:
                v, ok, n = _val(p, key, depth + 2, self_term)
                x = v or leaf(p)[0]
                if not x:
                    continue
                vals.append(x); allok = allok and ok; notes += n
            if len(vals) >= 2:
                return vt(op, *vals), allok, notes
    m = re.search(r"\b(who|whom|whose|which|that)\b", t0, re.I)
    if m and m.start() > 0:
        head = leaf(t0[:m.start()])
        return None, False, [f"relative clause not decomposed: '{t0[m.start():]}'"]
    if re.search(r"\([^)]*\)", t0):
        notes.append("parenthetical not represented: " + re.search(r"\([^)]*\)", t0).group(0))
        t1 = re.sub(r"\([^)]*\)", "", t0)
        l, ok = leaf(t1)
        return None, False, notes
    npv, npok, npn = _np(t0, self_term)
    if npv or not npok:
        return npv, npok, notes + npn
    l, ok = leaf(t0)
    if not ok:
        return None, False, [f"more than 4 content words and no structure found: '{t0[:80]}'"]
    return None, True, notes


_ARTICLES = {"a", "an", "the"}


def _bal(items):
    """balanced pair tree (ONA reads two parts per compound): [a, b, c] -> (*, a, (*, b, c))"""
    if len(items) == 1:
        return items[0]
    k = (len(items) + 1) // 2
    return f"(*, {_bal(items[:k])}, {_bal(items[k:])})"


def words_words(text):
    """every word of a phrase, in order, as short lowercase atoms (articles dropped; a possessive 's becomes the word 'poss'; hyphens split). Nothing else is dropped."""
    t = unicodedata.normalize("NFKC", text or "").replace("\u2019", "'")
    out = []
    for w in re.findall(r"[A-Za-z0-9]+(?:'s)?", t):
        w = w.lower()
        if w.endswith("'s"):
            out += [w[:-2], "poss"]
        elif w not in _ARTICLES:
            out.append(w)
    return [x for x in out if x]


def words_struct(text, chunk=8):
    """STRUCTURE NOT ANALYSED -> the exact words are kept, in order, as a defined word list (Words). Used instead of a glued label that silently drops words:
    (*, Words, w1 w2 ...) for up to `chunk` words, (*, Seq, ...) of Words chunks for a longer phrase. The sentence is still flagged PARTIAL: this carries the
    words, it does not claim to carry their logical relations."""
    ws = words_words(text)
    if not ws:
        return None
    parts = [f"(*, Words, {_bal(ws[i:i + chunk])})" for i in range(0, len(ws), chunk)]
    return parts[0] if len(parts) == 1 else f"(*, Seq, {_bal(parts)})"


_NUMPAREN = re.compile(r"\b((?:\w+[- ])?\w+)\s*\(\s*(\d+)\s*\)")


def _strip_number_parens(text):
    """'six (6) months' -> 'six months': a parenthesis that only repeats the number just written in words carries no extra meaning"""
    def f(m):
        w = m.group(1).split()[-1].split("-")
        n = _num(m.group(1).split()[-1])
        if m.group(2).isdigit() and (n == int(m.group(2)) or w[-1].isdigit() and w[-1] == m.group(2)):
            return m.group(1)
        return m.group(0)
    return _NUMPAREN.sub(f, text or "")


def decompose(text, key="detail", self_term=None):
    """-> {"value": '(*, OP, X)' | None, "complete": bool, "notes": [...]}. value None + complete = ordinary short atom is enough."""
    pm = re.search(r"\b(its|their|his|her|our)\b", text or "", re.I)
    _AMBIG_OWNER[0] = bool(pm and (_PARTYISH.search((text or "")[:pm.start()]) or pm.group(1).lower() == "their"))      # 'their' (plural antecedent: others? the parties? employees?) is never guessed       # 'the Disclosing Party and its counsel': whose counsel? not guessed
    text = _strip_number_parens(text)
    v, ok, notes = _val(text, key, 0, self_term)
    if v and not ok:                      # a lossy structure would be a misleading approximation: flag it instead
        notes = notes + ["a partial structure was NOT emitted: " + v]
        v = None
    if not ok and not v and len(words_words(text)) >= 2:       # never a truncated or glued label: keep every word in a defined word list
        notes = notes + ["structure not analysed: the exact words are kept as a Words list"]
        v = words_struct(text)
    return {"value": v, "complete": bool(ok), "notes": notes}


_HANDLES = {}


def handle(struct):
    """A short readable handle for a structure, e.g. (*, OtherThan, (*, Act, (*, evaluating, PossibleTransaction))) -> 'OtherThanEvaluating'.
    The handle is only a name: the explicit relations are written on a separate definition line <handle <-> structure>."""
    atoms = [a for a in re.findall(r"[A-Za-z0-9]+", struct)]
    ops = [a for a in atoms if a in VALUE_OPS]
    leaves = [a for a in atoms if a not in VALUE_OPS]
    h = ops[0] if ops else ""
    for x in leaves[:3]:                                   # whole words only: a handle is a NAME, never cut in the middle of a word
        nxt = x[:1].upper() + x[1:]
        if len(h) + len(nxt) > 40: break
        h += nxt
    h = h or "Value"
    old = _HANDLES.get(h)
    if old is not None and old != struct:
        import hashlib
        h = h[:22] + "_" + hashlib.md5(struct.encode()).hexdigest()[:4]
    _HANDLES[h] = struct
    return h


def handle_named(name, struct):
    """like handle(), but the readable name is chosen by the caller (used for action groups); collisions get a short hash"""
    h = name[:40]
    old = _HANDLES.get(h)
    if old is not None and old != struct:
        import hashlib
        h = h[:25] + "_" + hashlib.md5(struct.encode()).hexdigest()[:4]
    _HANDLES[h] = struct
    return h


def _close(s, i):
    depth = 0
    for k in range(i, len(s)):
        depth += s[k] == "("; depth -= s[k] == ")"
        if depth == 0: return k + 1
    return -1


def split_defs(top_handle, struct, max_len=72):
    """A recursive structure is written as SEVERAL SMALL definition lines, each short enough for ONA (a long nested term is silently dropped):
    the largest inner operator node becomes its own named handle until every line fits. -> [(handle, structure), ...] (inner ones first)."""
    out, cur = [], struct
    for _ in range(8):
        if len(cur) <= max_len:
            break
        best = None
        for m in re.finditer(r"\(\*, (%s), " % "|".join(sorted(VALUE_OPS, key=len, reverse=True)), cur):
            if m.start() == 0: continue
            j = _close(cur, m.start())
            if j > 0 and (best is None or j - m.start() > best[1] - best[0]) and j - m.start() < len(cur) - 2:
                best = (m.start(), j)
        if not best: break
        node = cur[best[0]:best[1]]
        sub = split_defs(handle(node), node, max_len)
        out += sub
        cur = cur[:best[0]] + sub[-1][0] + cur[best[1]:]
    return out + [(top_handle, cur)]
