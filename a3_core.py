"""
A3 core: lossless-by-construction translation checks + deterministic Narsese compiler. NO AI calls here.

Why A3 exists
-------------
A2 forced every clause into 6 predicates x 15 canonical actions. Anything that did not fit (a second verb in
a list, a purpose, a recipient, "without retaining copies", the actor's name) was silently dropped, which is the
"partial translation" problem. A3 keeps EVERYTHING in an open structure and then checks, mechanically, that every
content word of the contract text is accounted for in some slot.

A translated statement (JSON):
{
 "id": "s1",
 "quote":      "<verbatim words of the contract this statement comes from>",
 "force":      "obligation | prohibition | permission | includes | excludes | survival",
 "force_text": "<the modal words, verbatim: 'shall not', 'may', 'will not be restricted from'>",
 "agent":      {"role": "ReceivingParty|DisclosingParty|BothParties|Agreement|ConfidentialInfo|Obligations|ThirdParty|Other",
                "name": "<how the contract names them, verbatim>"},
 "acts": [ {                                    # one entry per verb / alternative  (not for includes/excludes/survival)
     "verb": "copy",                            # free lemma of the verb actually used
     "verb_text": "reproduce",                  # verbatim
     "maps_to": "CreateCopy" | null,            # which of the 15 hypothesis actions this is (see a2_vocab.ACTIONS)
     "relation": "same | kind_of | broader",    # how the verb relates to maps_to
     "object": {"text": "...", "is_ci": true},  # is_ci: the object is the Confidential Information of this agreement
     "slots": {"recipient": {"text": "...", "term": "ThirdParty"}, "purpose": {...}, "manner": {...},
               "time": {...}, "place": {...}}   # any slot optional; each has verbatim text + a short PascalCase term
 } ],
 "items":      [ {"text": "...", "term": "...", "classes": ["technical","non_technical","oral_visual"]} ],  # includes/excludes
 "exhaustive": false,                           # includes: the definition lists ALL that is included ("means")
 "conditions": [ COND ],   # statement holds ONLY IF all of these
 "exceptions": [ COND ]    # statement does NOT hold if any of these
}
COND = {"atom": "PascalCase", "text": "<verbatim>", "frame": {"agent": "...", "verb": "...", "object": "..."}}   # leaf
     | {"text": "<verbatim>", "any": [COND, ...]}   | {"text": "<verbatim>", "all": [COND, ...]}

Also returned by the translator:  "ignored": [{"text": "<verbatim>", "why": "heading | list connective | ..."}]
"""
import unicodedata
import copy
import re, copy, itertools
import a2_compile as C
import a3_decompose as D

ROLES = ("ReceivingParty", "DisclosingParty", "BothParties", "Agreement", "ConfidentialInfo",
         "Obligations", "ThirdParty", "Other")
FORCES = ("obligation", "prohibition", "permission", "no_duty", "includes", "excludes", "survival", "fact")
FORCE_PRED = {"obligation": "Obligated", "prohibition": "Prohibited", "permission": "Permitted", "no_duty": "NotObligated",
              "includes": "Includes", "excludes": "Excludes", "survival": "Survives", "fact": "Fact"}
CLASS_ITEM = {"technical": "TechnicalInfo", "non_technical": "NonTechnicalInfo", "oral_visual": "VerbalInfo"}
# how a contract statement relates to a hypothesis (decided in the separate, logged alignment step - never by the translator)
RELATIONS = ("same", "kind_of", "broader", "outside", "conflicts", "unrelated")
SLOTS = ("recipient", "purpose", "manner", "time", "place", "source")
IDENT = re.compile(r"^[A-Za-z][A-Za-z0-9_]*$")


# =============================================================================== tokens / locating
TOK = re.compile(r"[A-Za-z0-9\ufb00-\ufb06]+(?:['’][A-Za-z\ufb00-\ufb06]+)?")   # ligature letters (ﬁ ﬂ ...) are letters, not word breaks
FUNCTION_WORDS = set("""the a an of to in on at by for with from as that which who whom whose any all each such this these
those is are was were be been being it its their his her or and but if unless except provided upon so than then there
herein hereof hereby hereunder thereof thereto therein whether also either both other another same
""".split())
NAME_SKIP = set("extent event case circumstances may shall will would can could should must".split())   # hedges: not useful in a NAME
UNITS = set("day days week weeks month months year years hour hours business percent".split())


def tokens(text):
    """[(word, start, end)] with list markers like (a) (ii) (y) dropped."""
    out = []
    for m in TOK.finditer(text):
        s, e = m.span()
        w = unicodedata.normalize("NFKC", m.group(0)).lower().replace("’", "'")      # "Conﬁdential" -> "confidential"
        pre, post = text[s - 1:s] if s else "", text[e:e + 1]
        if pre == "(" and post == ")" and re.fullmatch(r"[a-z]|[ivx]+|\d+", w):
            continue
        if post == ")" and pre in ("", " ") and re.fullmatch(r"[a-z]|[ivx]+|\d+", w):
            continue                                                  # "i)" style marker
        out.append((w, s, e))
    return out


def _find(seq, needle, start=0, end=None):
    end = len(seq) if end is None else end
    n = len(needle)
    for i in range(start, end - n + 1):
        if seq[i:i + n] == needle:
            return i
    return -1


def locate_all(text, ev_words, lo, hi):
    """Every occurrence (as token ranges) of each '...'-piece of `text` inside ev_words[lo:hi]."""
    out = []
    for p in re.split(r"\.\.\.|\u2026", text or ""):
        nt = [w for w, _, _ in tokens(p)]
        if not nt:
            continue
        pos = lo
        while True:
            i = _find(ev_words, nt, pos, hi)
            if i < 0:
                break
            out.append((i, i + len(nt)))
            pos = i + len(nt)
    return out


def _stitched(nt, ev_words, lo, hi):
    """Fallback: the quote was assembled from several places of the passage. Accept it only if EVERY word occurs in the passage,
    in order (runs of consecutive words are matched greedily); returns the token ranges used, else None."""
    hi = len(ev_words) if hi is None else hi
    ranges, pos, q = [], lo, 0
    while q < len(nt):
        best = None
        for i in range(pos, hi):
            if ev_words[i] != nt[q]:
                continue
            k = 0
            while q + k < len(nt) and i + k < hi and ev_words[i + k] == nt[q + k]:
                k += 1
            if best is None or k > best[1]:
                best = (i, k)
            if k >= 3 or (q + k == len(nt)):
                break
        if best is None:
            return None
        ranges.append((best[0], best[0] + best[1]))
        pos, q = best[0] + best[1], q + best[1]
    return ranges or None


def locate_tokens(text, ev_words, lo=0, hi=None):
    r = _locate_tokens(text, ev_words, lo, hi)
    if r is None:
        nt = [w for w, _, _ in tokens(re.sub(r"\.\.\.|\u2026", " ", text or ""))]
        if len(nt) >= 2:
            r = _stitched(nt, ev_words, lo, hi)
    return r


def _locate_tokens(text, ev_words, lo=0, hi=None):
    """Token ranges [(i, j)] where `text` (pieces separated by '...') occurs in order in ev_words[lo:hi]."""
    pieces = [p for p in re.split(r"\.\.\.|…", text or "") if tokens(p)]
    ranges, pos = [], lo
    for p in pieces:
        nt = [w for w, _, _ in tokens(p)]
        i = _find(ev_words, nt, pos, hi)
        if i < 0:
            return None
        ranges.append((i, i + len(nt)))
        pos = i + len(nt)
    return ranges or None


# =============================================================================== validation
def _ident(s):
    return isinstance(s, str) and IDENT.match(s)


def _clean_cond(c, errs, where):
    if not isinstance(c, dict):
        errs.append(f"{where}: condition is not an object"); return None
    out = {"text": str(c.get("text", ""))}
    for k in ("any", "all"):
        if k in c:
            kids = [_clean_cond(x, errs, where) for x in (c.get(k) or [])]
            kids = [x for x in kids if x]
            if not kids:
                errs.append(f"{where}: empty '{k}' condition"); return None
            out[k] = kids
            return out
    if not _ident(c.get("atom")) and c.get("text"):
        c = dict(c, atom=_term(None, c["text"], 5))            # harmless: name it from its own words
    if not _ident(c.get("atom")):
        errs.append(f"{where}: leaf condition needs a PascalCase 'atom', got {c.get('atom')!r}"); return None
    out["atom"] = c["atom"].replace("_", "")
    fr = c.get("frame")
    if isinstance(fr, dict):
        def _ft(v):                                   # the AI sometimes writes a role as an object {'role': 'DisclosingParty', 'name': ''}: its words, never the dict's field names
            if isinstance(v, dict):
                return str(v.get("name") or re.sub(r"(?<=[a-z])(?=[A-Z])", " ", str(v.get("role") or "")))
            if isinstance(v, (list, tuple)):
                return ", ".join(_ft(x) for x in v)
            if isinstance(v, str) and re.match(r"^\{\s*['\"]role['\"]", v):          # an already stringified dict (older saved frames)
                try:
                    import ast; return _ft(ast.literal_eval(v))
                except Exception:
                    pass
            return str(v)
        out["frame"] = {k: _ft(fr.get(k, "")) for k in ("agent", "verb", "object") if fr.get(k)}
    return out


def _as_text_obj(v, **extra):
    """LLMs sometimes give a bare string where an object is expected; accept it instead of crashing."""
    if isinstance(v, dict):
        return v
    if isinstance(v, str):
        return {"text": v, **extra}
    return {}


EXCL_WORDS = re.compile(r"\b(other\s+than|except(?:\s+for|\s+as)?|apart\s+from|besides|excluding|but\s+not|save\s+for)\b", re.I)
RESTRICTIVE = re.compile(r"^\s*(only|solely|exclusively)\b|\b(only|solely|exclusively)\s+(for|to|by|in|with|upon)\b", re.I)


_EXC_PREFIX = re.compile(r"^(OtherThan|Not|Except|Excluding|Besides|ApartFrom|SaveFor)(?=[A-Z]|$)")   # whole marker words only ("ExclusivePurpose" is NOT one)


def _camel_stems(term):
    return {re.sub(r"(ing|ed|es|s)$", "", w.lower())[:5] for w in re.findall(r"[A-Z]+(?![a-z])|[A-Z]?[a-z']+|\d+", term or "")}


def restore_slot_terms(acts):
    """The AI names every slot with a short label ('ExclusivePurpose'). When that label drops content words of the slot's own text
    ('...other than the exclusive purpose of EVALUATING A POSSIBLE TRANSACTION') the Narsese says less than the contract and a different
    thing is asked of ONA. Mechanical repair: a label that does not carry every content word of its text is rebuilt from that text
    (same words, same order, the slot's own name dropped from the front). Labels that already carry everything are untouched."""
    for a in acts:
        for key, sl in a["slots"].items():
            t = sl.get("text") or ""
            if not t:
                continue
            words_ = [w for w, _, _ in tokens(t) if w not in FUNCTION_WORDS and w not in NAME_SKIP]
            if not words_:
                continue
            if len(words_) > 4:
                continue                       # a whole clause does not fit in one label: left to the structured sub-term work (flagged by the checker)
            have = _camel_stems(sl.get("term"))
            need = [w for w in words_ if re.sub(r"(ing|ed|es|s)$", "", w)[:5] not in have and w != key]
            if need:
                ws = list(words_)
                if ws and ws[0] == key and len(ws) > 1:
                    ws = ws[1:]
                m_ = _EXC_PREFIX.match(sl.get("term") or "")
                sl["term"] = (m_.group(1) if m_ else "") + "".join(w.capitalize() for w in ws)   # keep an existing OtherThan/Not marker


def _keep_polarity(a):
    """A slot term is a short label made by the AI; it must not lose 'other than' (the claim 'no use for any purpose OTHER THAN X' is about the
    complement of X). Prefix OtherThan when the slot text says so and the term does not."""
    restrictive = False
    for key, sl in list(a["slots"].items()) + [("object", a["object"])]:
        t = sl.get("text", "") or ""
        if not t:
            continue
        if EXCL_WORDS.search(t):
            term = sl.get("term") or _term(None, t, 6)
            if not _EXC_PREFIX.match(term):
                sl["term"] = "OtherThan" + term
        elif key != "object" and RESTRICTIVE.search(t):
            restrictive = True
            term = sl.get("term") or _term(None, t, 6)
            if not _EXC_PREFIX.match(term):
                sl["term"] = "OtherThan" + term
    return restrictive


def _ws(x):
    return re.sub(r"\s+", " ", x or "").strip().lower()


def fix_other_than_and_only(s, acts):
    """Two wordings the AI often mis-files, repaired mechanically (the slot text stays a verbatim part of the quote):
    1. 'for any purpose OTHER THAN X' written as a slot 'for any purpose' plus an exception 'other than X'  ->  one slot
       'for any purpose other than X' (the claim is about the complement of X, not an exception to a prohibition).
    2. 'use ONLY for X' where 'only' sits just before the slot text in the quote  ->  the slot is restrictive (OtherThan),
       so the statement forbids every other use instead of forbidding use for X."""
    q = _ws(s.get("quote"))
    notes = []
    was_list = isinstance(s.get("exceptions"), list)
    exc = list(s["exceptions"]) if was_list else []
    for ex in list(exc):
        if not isinstance(ex, dict) or not re.match(r"^\s*other\s+than\b", ex.get("text") or "", re.I):
            continue
        hit = False
        for a in acts:
            for key, sl in list(a["slots"].items()) + [("object", a["object"])]:
                t = sl.get("text") or ""
                comb = _ws(t + " " + ex["text"])
                if t and comb in q:
                    sl["text"] = re.sub(r"\s+", " ", t + " " + ex["text"]).strip()
                    hit = True
                    break
            if hit:
                break
        if hit:
            exc.remove(ex)
            notes.append("other_than_merged")
    if was_list:
        s["exceptions"] = exc
    restrictive = False
    for a in acts:
        for key, sl in a["slots"].items():
            t = _ws(sl.get("text"))
            if not t or EXCL_WORDS.search(t) or RESTRICTIVE.search(t):
                continue
            p = q.find(t)
            if p > 0 and re.search(r"\b(only|solely|exclusively)\s*$", q[max(0, p - 14):p]):
                term = sl.get("term") or _term(None, sl["text"], 6)
                if not _EXC_PREFIX.match(term):
                    sl["term"] = "OtherThan" + term
                restrictive = True
                notes.append("only_marked")
    return restrictive, notes


_NEGW = re.compile(r"\b(not|no|never|nor|neither)\b", re.I)
_NEG_FORCE = re.compile(r"\b(not|no)\s+(be\s+)?(entitled|permitted|allowed|authori[sz]ed|free)\b|\bmay\s+not\b|\bno\s+right\b|\bcannot\b|\bshall\s+not\s+be\s+entitled\b", re.I)


def _dropped_negation(text, quote):
    """True when the words of `text` occur in `quote` in order, with at most 3 quote words skipped between them, and a negation word of
    the quote is among the skipped ones (the AI skipped a 'not'). The BEST alignment is used: the one that skips the fewest words."""
    NEG = {"not", "no", "never", "nor", "neither"}
    tw = re.findall(r"[a-z0-9']+", (text or "").lower())
    qw = re.findall(r"[a-z0-9']+", (quote or "").lower())
    if len(tw) < 2 or not qw or (set(tw) & NEG):
        return False
    best = None
    for start in (i for i, w in enumerate(qw) if w == tw[0]):
        pos, last = [start], start
        for w in tw[1:]:
            try:
                last = qw.index(w, last + 1)
            except ValueError:
                pos = None
                break
            pos.append(last)
        if pos is None:
            continue
        skipped = pos[-1] - pos[0] + 1 - len(tw)
        if best is None or skipped < best[0]:
            best = (skipped, pos)
    if best is None or best[0] == 0 or best[0] > 3:
        return False                                   # not found, contiguous (nothing skipped) or too loose to be a dropped word
    pos = best[1]
    gap = {qw[i] for i in range(pos[0], pos[-1] + 1) if i not in set(pos)}
    return bool(gap & NEG)


_ABSENCE_ATOM = re.compile(r"^(Without|No|Lack|Absence|Missing|Not|Non|Failure)", re.I)


def _absence_atom(e):
    """True when the atom of this exception (or of its first leaf) is named for the ABSENCE of something ('WithoutPriorWrittenConsent')."""
    if e.get("atom"):
        return bool(_ABSENCE_ATOM.match(e["atom"]))
    kids = e.get("all") or e.get("any") or []
    return bool(kids) and all(isinstance(k, dict) and _absence_atom(k) for k in kids)


def fix_carveout_polarity(s):
    """Three mistakes in the DIRECTION of a carve-out, repaired mechanically (the words themselves are never changed):
    1. an exception that starts with 'without' ('shall not X WITHOUT the consent of Y'): if its atom names the absence it is a CONDITION (the ban holds when it holds); if the atom names the presence it stays an exception and only the double negative 'UNLESS [without ...]' is removed from the text;
    2. a condition or exception whose text lost a 'not' that the quote has between its words ('in the event of the statement NOT being signed'):
       P-with-the-not-dropped as a condition = an exception for P, and the other way round;
    3. a 'permission' whose own modal words are negative ('is not entitled to') is a prohibition."""
    notes = []
    quote = s.get("quote") or ""
    conds, excs = list(s.get("conditions") or []), list(s.get("exceptions") or [])
    keep_e = []
    for e in excs:
        if isinstance(e, dict) and re.match(r"^\s*without\b", e.get("text") or "", re.I) and not WITHOUT_VERBING.match(e.get("text") or ""):
            if _absence_atom(e):
                conds.append(e); notes.append("without_to_condition")      # the atom itself means 'there is no consent': the ban holds when it holds
            else:
                e2 = dict(e); e2["text"] = re.sub(r"^\s*without\s+", "", e["text"], flags=re.I)   # the atom means 'there is consent': it stays an exception
                keep_e.append(e2); notes.append("without_stripped")        # and the English reads UNLESS [the consent], not the double negative
        elif isinstance(e, dict) and "any" not in e and "all" not in e and _dropped_negation(e.get("text"), quote):
            conds.append(e); notes.append("exception_lost_not")
        else:
            keep_e.append(e)
    keep_c = []
    for c in conds:
        if isinstance(c, dict) and "any" not in c and "all" not in c and _dropped_negation(c.get("text"), quote) \
           and not any(c is x for x in excs):
            keep_e.append(c); notes.append("condition_lost_not")
        else:
            keep_c.append(c)
    s["conditions"], s["exceptions"] = keep_c, keep_e
    ft0 = s.get("force_text") or ""
    if s.get("force") == "permission" and (_NEG_FORCE.search(ft0) or (
            re.search(r"\b(shall|will|must|may|can|agrees?|undertakes?)\s+not\b", ft0, re.I) and not EXEMPT_CUE.search(ft0))):
        s["force"] = "prohibition"; notes.append("negative_permission_to_prohibition")
    if notes:
        s["_fixed"] = notes
    return s


def coerce_statement(s):
    """Repair harmless shape deviations (string instead of object, single item instead of list)."""
    if not isinstance(s, dict):
        return s
    s = dict(s)
    f = str(s.get("force") or "").strip().lower()
    if f and f not in FORCES:                                     # harmless synonyms for the force word
        syn = {"means": "includes", "mean": "includes", "define": "includes", "defines": "includes", "definition": "includes",
               "include": "includes", "contains": "includes", "covers": "includes", "exclude": "excludes", "excluded": "excludes",
               "state": "fact", "states": "fact", "statement": "fact", "declaration": "fact", "survive": "survival", "survives": "survival",
               "must": "obligation", "shall": "obligation", "obligated": "obligation", "required": "obligation", "duty": "obligation",
               "prohibited": "prohibition", "forbidden": "prohibition", "may": "permission", "permitted": "permission", "allowed": "permission"}
        if f in syn:
            if syn[f] == "includes" and f in ("means", "mean", "define", "defines", "definition"):
                s["exhaustive"] = True
            s["force"] = syn[f]
        elif s.get("items"):                                       # unknown word, but it lists items => a definition
            s["force"] = "includes"
        elif s.get("acts"):
            s["force"] = "fact"                                    # keep the content rather than drop it; the audit still checks it
    if isinstance(s.get("agent"), dict) and not s["agent"].get("role") and s["agent"].get("name"):
        s["agent"] = dict(s["agent"], role=_term(None, s["agent"]["name"], 3))      # name it from its own words
    if isinstance(s.get("agent"), str):
        s["agent"] = {"role": s["agent"] if s["agent"] in ROLES else "Other", "name": s["agent"]}
    acts = s.get("acts")
    if isinstance(acts, dict):
        acts = [acts]
    fixed = []
    for a in acts or []:
        if isinstance(a, str):
            a = {"verb": a, "verb_text": a}
        if isinstance(a, dict):
            a = dict(a)
            if isinstance(a.get("verb"), dict):
                a["verb"] = a["verb"].get("term") or a["verb"].get("text") or ""
            a["object"] = _as_text_obj(a.get("object"), is_ci=False)
            slots = a.get("slots")
            a["slots"] = {k: _as_text_obj(v) for k, v in slots.items()} if isinstance(slots, dict) else {}
            fixed.append(a)
    s["acts"] = fixed
    if isinstance(s.get("exceptions"), list):
        s["exceptions"] = [dict(e) if isinstance(e, dict) else e for e in s["exceptions"]]
    ctx_restr, _notes = fix_other_than_and_only(s, fixed)
    restore_slot_terms(fixed)
    restr = [_keep_polarity(a) for a in fixed]
    if ctx_restr:
        restr.append(True)
    if any(restr) and s.get("force") in ("obligation", "permission"):
        s["force"] = "prohibition"        # "must use ONLY for X" / "may use only for X" forbids every other use
        s["_restrictive"] = True
    items = s.get("items")
    if isinstance(items, (str, dict)):
        items = [items]
    s["items"] = [({"text": i, "classes": []} if isinstance(i, str) else i) for i in (items or []) if isinstance(i, (str, dict))]
    for k in ("conditions", "exceptions", "details"):
        v = s.get(k)
        if isinstance(v, (str, dict)):
            v = [v]
        out = []
        for c in v or []:
            if isinstance(c, str):
                c = {"slot": "detail", "text": c} if k == "details" else {"atom": _term(None, c), "text": c}
            if isinstance(c, dict) and k in ("conditions", "exceptions") and not (c.get("atom") or c.get("any") or c.get("all")):
                # the AI wrote a bare act-frame (role/verb/object/slots) instead of {atom,text,frame}: keep it as a condition
                if not c.get("text"):
                    bits = [str(c.get("verb_text") or c.get("verb") or "")]
                    o = c.get("object")
                    bits.append(str(o.get("text") if isinstance(o, dict) else o or ""))
                    for sl in (c.get("slots") or {}).values():
                        bits.append(str(sl.get("text") if isinstance(sl, dict) else sl or ""))
                    c = dict(c, text=str(s.get("quote") or " ".join(b for b in bits if b)), atom=_term(None, " ".join(bits), 5))
                else:
                    c = dict(c, atom=_term(None, c["text"], 5))
            if isinstance(c, dict):
                out.append(c)
        s[k] = out
    return fix_may_prohibition(fix_carveout_polarity(s))


def fix_may_prohibition(s):
    """(1) A 'prohibition' whose own modal is 'may' / 'can' / 'is permitted' and that has no negative wording is a PERMISSION
    ('except that the counsel MAY, on notice, retain a copy' is a permission, not a ban).
    (2) A 'prohibition' the AI wrote for "use it ONLY for X" (no negative wording, an 'only/solely for' slot) is marked restrictive, so the English
    read-back says 'MAY ONLY' instead of the reversed-sounding 'MUST NOT ... only for X'. The words are never changed."""
    if s.get("force") != "prohibition" or s.get("inferred"):
        return s
    if not s.get("_restrictive"):
        q = s.get("quote") or ""
        for cnd in (s.get("conditions") or []) + (s.get("exceptions") or []):
            if cnd.get("text"):
                q = re.sub(re.escape(cnd["text"]), " ", q, flags=re.I)
        ft = s.get("force_text") or ""
        ctx = q + " " + ft
        negword = re.search(r"\b(not|no|never|neither|nor|without)\b", ctx, re.I)
        if re.search(r"^\s*(may|can|is\s+permitted\s+to|are\s+permitted\s+to|is\s+entitled\s+to|shall\s+be\s+entitled\s+to)\s*$", ft, re.I) and \
           not NEG_CUE.search(ctx) and not negword and not WITHOUT_VERBING.search(ctx):
            s["force"] = "permission"
        elif not NEG_CUE.search(ctx) and not negword and \
                any(RESTRICTIVE.search((sl or {}).get("text", "")) for a in s["acts"] for sl in a["slots"].values()):
            s["_restrictive"] = True
    return s


CARVE_WORDS = re.compile(r"^\s*(without|unless|except|other\s+than|save|provided)\b", re.I)


_MODAL_CUE = re.compile(r"\b(shall|will|must|may|can|could|should|would|need|needs|agree|agrees|agreed|undertake|undertakes|required|requires|obliged|obligat\w*|entitled|permitted|allowed|"
                        r"right|prohibit\w*|forbid\w*|restricted|cannot|not|no|never|liable|responsible|without|unless|except|other\s+than|save|provided|only|subject)\b", re.I)


def unsupported_inferred(stmts):
    """An AI-INFERRED obligation/permission/prohibition whose own 'modal words' are not a modal at all (e.g. force_text 'prepared by': a participle of a descriptive
    clause turned into a permission) adds a duty or right that the sentence does not contain. It is removed from the knowledge base and RECORDED as unsupported
    (never silently dropped). -> (kept, [ {stmt, quote, force_text, reason} ])"""
    keep, bad = [], []
    for i, s in enumerate(stmts):
        if s.get("inferred") and s.get("force") in ("obligation", "permission", "prohibition", "no_duty") and not _MODAL_CUE.search(s.get("force_text") or ""):
            bad.append({"stmt": s.get("_orig", i), "quote": s.get("quote", ""), "force_text": s.get("force_text", ""),
                        "reason": f"inferred {s['force']} whose modal words '{s.get('force_text', '')}' are not a modal: the sentence does not state it"})
        else:
            keep.append(s)
    return keep, bad


def drop_carveout_echo(stmts):
    """The compiler itself derives 'the exception of a prohibition permits the act' (implied_permissions; consent-like exceptions deliberately
    derive nothing). An AI-written 'inferred permission' that merely repeats a sibling prohibition's carve-out is therefore redundant, and it can be
    WRONG (clean_20: it carried the prohibition's condition instead of the carve-out, so the act became permitted whenever the condition held).
    Such statements are removed here; the audit trail keeps them in the raw translation."""
    drop = set()
    for i, s in enumerate(stmts):
        if not (s.get("inferred") and s["force"] == "permission" and CARVE_WORDS.match(s.get("force_text") or "")):
            continue
        verbs = {a["verb"] for a in s["acts"]}
        for j, p in enumerate(stmts):
            if j != i and not p.get("inferred") and p["force"] == "prohibition" and verbs <= {a["verb"] for a in p["acts"]} and \
               (p["exceptions"] or (s["quote"].strip() and (s["quote"].strip() in p["quote"] or p["quote"].strip() in s["quote"]))):
                drop.add(i)
                break
    return [s for i, s in enumerate(stmts) if i not in drop], len(drop)


def condition_context_check(stmts, evidence):
    """A condition/exception that sits in a DIFFERENT SENTENCE of the passage than the statement it was attached to is not compiled as that
    statement's condition (that is how 'upon termination' of the previous sentence leaked into 'Employee shall not retain...'). It is kept as
    `context` and flagged, so a person decides. Anything that cannot be located in the passage is left alone. -> (stmts, flags)"""
    import bisect
    norm = lambda x: re.sub(r"\s+", " ", unicodedata.normalize("NFKC", x or "")).lower().strip()
    ev = norm(evidence)
    bounds = [m.end() for m in re.finditer(r"[.;]\s+(?=[\(\[\"“A-Za-z0-9])", ev)]
    sent = lambda p: bisect.bisect_right(bounds, p)
    flags = []
    for i, s in enumerate(stmts):
        qp = ev.find(norm(s["quote"])[:50])
        if qp < 0:
            continue
        for key in ("conditions", "exceptions"):
            keep = []
            for c in s[key]:
                t = norm(c.get("text") or "") if isinstance(c, dict) else ""
                tp = ev.find(t[:50]) if t else -1
                if tp >= 0 and sent(tp) != sent(qp) and "any" not in c and "all" not in c:
                    s.setdefault("context", []).append({"kind": key, "text": c.get("text", "")})
                    flags.append({"type": "condition_from_other_sentence", "stmt": i, "level": "warn",
                                  "detail": f"the {key[:-1]} '{(c.get('text') or '')[:70]}' is in a different sentence; not compiled as a condition of this statement"})
                else:
                    keep.append(c)
            s[key] = keep
    return stmts, flags


def verify_source(s, evidence=""):
    """The text the back-translation is compared with = the statement's quote PLUS the verbatim condition/exception spans that the statement itself carries and that
    really occur in the passage (the extractor's quote often stops before an 'except ...' clause of the SAME sentence; comparing only with the quote then reports the
    clause as 'added'). A span that cannot be found in the passage is NOT added, so a hallucinated condition is still caught."""
    norm = lambda x: re.sub(r"\s+", " ", unicodedata.normalize("NFKC", x or "")).lower().strip()
    ev, q = norm(evidence), norm(s.get("quote"))
    extra = []
    def walk(c):
        t = (c.get("text") or "").strip() if isinstance(c, dict) else ""
        if t and norm(t) not in q and norm(t) in ev:
            extra.append(t)
        for k in ("any", "all"):
            for kid in (c.get(k, []) if isinstance(c, dict) else []):
                walk(kid)
    for key in ("conditions", "exceptions"):
        for c in s.get(key) or []:
            walk(c)
    return (s.get("quote") or "") + ("".join(" " + t for t in dict.fromkeys(extra)) if extra else "")


def validate_statement(s):
    try:
        return _validate_statement(coerce_statement(s))
    except Exception as e:                      # never let one malformed statement crash a run
        return None, [f"malformed statement ({type(e).__name__}: {e})"]


_ONLY_LEAD = re.compile(r"^\s*(?:(?:for|to|by|in|with|upon)\s+)?(?:only|solely|exclusively)\s+(?:(?:for|to|by|in|with|upon)\s+)?", re.I)


def derive_act_op(quote, acts):
    """How do the acts of ONE statement relate? Read from the words BETWEEN the acts' verbs in the sentence: 'return or destroy' -> or,
    'copy, reproduce and distribute' -> and, mixed -> 'mixed' (not guessed). None when the acts cannot be located."""
    if len(acts) < 2:
        return None
    ql = (quote or "").lower(); pos = []
    for a in acts:
        vt_ = (a.get("verb_text") or a.get("verb") or "").lower().strip()
        p = ql.find(vt_) if vt_ else -1
        if p < 0 and vt_:
            p = ql.find(vt_[:max(4, len(vt_) - 3)])
        if p < 0:
            return None
        pos.append((p, vt_))
    pos.sort()
    gaps = [ql[pos[i][0] + len(pos[i][1]): pos[i + 1][0]] for i in range(len(pos) - 1)]
    ors = sum(bool(re.search(r"\bor\b|and/or", g)) for g in gaps); ands = sum(bool(re.search(r"\band\b", g)) and not re.search(r"and/or", g) for g in gaps)
    if ors and ands and not all(re.search(r"\bor\b", g) for g in gaps[-1:]) and len(gaps) > 1:
        return "mixed"
    if ors and not ands: return "or"
    if ands and not ors: return "and"
    if ors and ands: return "mixed"
    return "and" if all("," in g or g.strip() == "" for g in gaps) else None


_NEC = re.compile(r"(if\s+and\s+only\s+if|only\s+if|solely\s+if|only\s+when|solely\s+when|only\s+upon|only\s+(?:to\s+the\s+extent|in\s+the\s+event))\s*$", re.I)


def derive_cond_type(quote, ctext):
    """'if C' states a SUFFICIENT condition (C holds -> the rule applies); 'only if C' a NECESSARY one (the rule applies -> C holds);
    'if and only if' both. Read from the words right before the condition text in the sentence; nothing found -> sufficient."""
    ql = re.sub(r"\s+", " ", (quote or "").lower()); ct = re.sub(r"\s+", " ", (ctext or "").lower()).strip()
    p = ql.find(ct[:40]) if ct else -1
    if p < 0:
        return "sufficient"
    pre = ql[max(0, p - 40):p]
    m = _NEC.search(pre) or (re.search(r"(only\s+if|solely\s+if|if\s+and\s+only\s+if)\s*$", pre + ct[:0]))
    if not m and re.match(r"^(only|solely)\s+(if|when|upon)\b", ct):
        m = re.match(r"^(only|solely)\s+(if|when|upon)\b", ct)
    if not m:
        return "sufficient"
    return "both" if re.search(r"if\s+and\s+only\s+if", m.group(0) if hasattr(m, "group") else "") else "necessary"


def _structure(text, key, term, self_term=None):
    """Explicit structure of a slot/object value (a3_decompose). A value is only written when the decomposition is COMPLETE; otherwise the
    slot is marked partial with the reason, never approximated. 'only X' (the AI marked the slot restrictive) becomes OtherThan(X)."""
    only = bool(term and re.match(r"OtherThan", term) and not EXCL_WORDS.search(text))
    d = D.decompose(_ONLY_LEAD.sub("", text) if only else text, key, self_term)
    val = d["value"]
    if only and d["complete"]:
        base = val or D.leaf(_ONLY_LEAD.sub("", text))[0]
        val = D.vt("OtherThan", base) if base else None
    return {"value": val, "ref": D.handle(val) if val else None, "partial": not d["complete"], "partial_notes": d["notes"]}


def _defs_for(prefix, sl):
    """definition lines of one structured value: sub-structures get their own small handle lines (ONA drops long terms), the top handle carries the slot prefix"""
    if not sl.get("value"):
        return []
    parts = D.split_defs(prefix + sl["ref"], sl["value"])
    return [(h, st) for h, st in parts]


def _grounded(text, quote, need=0.7):
    ws = [D.stem(w) for w in D.tok(text) if w not in D.FUNC and w not in D.QUANT]
    if not ws:
        return True
    qs = {D.stem(w) for w in D.tok(quote)}
    qb = re.sub(r"[^a-z0-9]", "", " ".join(D.tok(quote)))
    return sum(1 for w in ws if w in qs or (len(w) >= 5 and w in qb)) / len(ws) >= need


def _validate_statement(s):
    errs = []
    if not isinstance(s, dict):
        return None, ["statement is not an object"]
    force = s.get("force")
    if force not in FORCES:
        errs.append(f"force must be one of {FORCES}, got {force!r}")
    ag = s.get("agent") or {}
    role = ag.get("role")
    if not _ident(role):
        errs.append(f"agent.role must be a PascalCase identifier (e.g. ReceivingParty), got {role!r}")
    else:
        role = role.replace("_", "")
    if not str(s.get("quote", "")).strip():
        errs.append("quote is empty")
    out = {"id": str(s.get("id", "")), "quote": str(s.get("quote", "")), "force": force,
           "force_text": str(s.get("force_text", "")), "agent": {"role": role, "name": str(ag.get("name", ""))},
           "acts": [], "items": [], "exhaustive": bool(s.get("exhaustive", False)), "inferred": bool(s.get("inferred", False)),
           "conditions": [], "exceptions": [], "segment": s.get("segment"), "_restrictive": bool(s.get("_restrictive"))}
    if force in ("obligation", "prohibition", "permission", "no_duty", "fact"):
        acts = s.get("acts") or []
        if not acts and force != "fact":
            errs.append("an obligation/prohibition/permission/fact needs at least one act")
        for a in acts:
            if not isinstance(a, dict) or not str(a.get("verb", "")).strip():
                errs.append("each act needs a 'verb'"); continue
            if not _grounded(str(a.get("verb_text") or a.get("verb")), str(s.get("quote", "")), need=0.5):
                errs.append(f"unsupported act: the verb {str(a.get('verb_text') or a.get('verb'))!r} does not occur in the sentence it is attached to")
            mt = a.get("maps_to")                      # optional hand label, used only by the test-oracle aligner
            if mt in ("", "none", "None"):
                mt = None
            rel = a.get("relation") or "same"
            obj = a.get("object") or {}
            slots = {}
            for k, v in (a.get("slots") or {}).items():
                if k in SLOTS and isinstance(v, dict) and str(v.get("text", "")).strip():
                    slots[k] = {"text": str(v["text"]), "term": _term(v.get("term"), v["text"])}
                    slots[k].update(_structure(str(v["text"]), k, slots[k]["term"], role))
            out["acts"].append({"verb": re.sub(r"[^a-z0-9]+", "_", str(a["verb"]).lower()).strip("_"),
                                "verb_text": str(a.get("verb_text", "")), "maps_to": mt, "relation": rel,
                                "object": dict({"text": str(obj.get("text", "")), "is_ci": bool(obj.get("is_ci", False))}, **_structure(str(obj.get("text", "")), "object", "", role)),
                                "slots": slots})
    elif force in ("includes", "excludes"):
        for it in s.get("items") or []:
            cl = [c for c in (it.get("classes") or []) if c in CLASS_ITEM]       # optional hand label (oracle aligner only)
            if not str(it.get("text", "")).strip():
                errs.append("item needs text"); continue
            out["items"].append(dict({"text": str(it["text"]), "term": _term(it.get("term"), it["text"]), "classes": cl},
                                     **_structure(str(it["text"]), "item", "", role)))
        if not out["items"]:
            errs.append("includes/excludes needs at least one item")
    out["details"] = []
    for d in s.get("details") or []:
        if isinstance(d, dict) and str(d.get("text", "")).strip():
            _dslot = re.sub(r"[^a-z0-9]+", "_", str(d.get("slot", "detail")).lower()).strip("_") or "detail"
            out["details"].append(dict({"slot": _dslot, "text": str(d["text"]), "term": _term(d.get("term"), d["text"])},
                                       **(_structure(str(d["text"]), _dslot, "", role) if _dslot not in NOISE_SLOTS else {})))
    out["context"] = []
    for key in ("conditions", "exceptions"):
        for c in s.get(key) or []:
            cc = _clean_cond(c, errs, key)
            if not cc:
                continue
            if key == "conditions":
                cc["type"] = derive_cond_type(out["quote"], cc.get("text", ""))
            out[key].append(cc)
    dop = derive_act_op(out["quote"], out["acts"])            # the SENTENCE decides; the AI's own act_op is used only when the sentence cannot be read
    op = dop if dop in ("and", "or") else (s.get("act_op") if dop is None and s.get("act_op") in ("and", "or") else None)
    out["act_op"] = op
    out["act_op_mixed"] = dop == "mixed"                      # 'A or B and C': the grouping is not guessed -> flagged by the harness
    return (None, errs) if errs else (out, [])


def _term(term, text, n=4):
    if isinstance(term, str) and _ident(term):
        return term.replace("_", "")
    ws = [w for w, _, _ in tokens(text) if w not in FUNCTION_WORDS and w not in NAME_SKIP]
    ws = [re.sub(r"[^A-Za-z0-9]", "", re.sub(r"['\u2019]s$", "", w)) for w in ws]          # an apostrophe is not a legal character of a Narsese atom
    ws = [w for w in ws if w][:n]
    return "".join(w.capitalize() for w in ws) or "Unspecified"


# =============================================================================== ledger (nothing may be silently lost)
def _walk_cond_texts(c, acc):
    acc.append(c["text"])
    for k in ("any", "all"):
        for kid in c.get(k, []):
            _walk_cond_texts(kid, acc)


def _slot_texts(s):
    """All verbatim texts a statement claims to represent."""
    t = [s["force_text"], s["agent"]["name"]]
    for a in s["acts"]:
        t += [a["verb_text"], a["object"]["text"]] + [v["text"] for v in a["slots"].values()]
    t += [it["text"] for it in s["items"]] + [d["text"] for d in s["details"]]
    for c in s["conditions"] + s["exceptions"]:
        _walk_cond_texts(c, t)
    return [x for x in t if x and x.strip()]


def content_mask(etoks):
    """True for tokens that carry meaning (not function words / outline numbers)."""
    ew = [w for w, _, _ in etoks]
    mask = []
    for i, w in enumerate(ew):
        if w in FUNCTION_WORDS:
            mask.append(False)
        elif re.fullmatch(r"\d+", w):
            nxt = ew[i + 1] if i + 1 < len(ew) else ""
            mask.append(nxt in UNITS)
        else:
            mask.append(True)
    return mask


CUES_IN_IGNORED = re.compile(r"\b(shall|must|may|will|not|no|never|unless|except|only|agree\w*|permit\w*|prohibit\w*|"
                             r"obligat\w*|require\w*|disclos\w*|return\w*|destroy\w*|copy|copies)\b", re.I)


TRIGGERS = {"if", "unless", "except", "without", "provided", "upon", "save", "only", "within", "prior", "subject",
            "notwithstanding", "whenever", "where", "until", "before", "after", "during", "nor", "neither", "not", "no"}


def clean_ignored(items):
    """The AI sometimes returns plain strings here; accept them."""
    out = []
    for i in items or []:
        if isinstance(i, str):
            out.append({"text": i, "why": ""})
        elif isinstance(i, dict) and str(i.get("text", "")).strip():
            out.append({"text": str(i["text"]), "why": str(i.get("why", ""))})
    return out


def ledger(evidence, stmts, ignored=()):
    ignored = clean_ignored(ignored)
    """Which content words of the evidence are represented by some slot? Returns
    {covered_pct, orphans:[{word, pos}], flags:[...], n_content}."""
    ev = C.norm(evidence)
    etoks = tokens(ev)
    ew = [w for w, _, _ in etoks]
    mask = content_mask(etoks)
    covered = [False] * len(ew)
    flags = []
    q_ranges = []
    for si, s in enumerate(stmts):
        qr = locate_tokens(s["quote"], ew)
        if not qr:
            flags.append({"type": "ungrounded_quote", "stmt": si, "detail": s["quote"][:100]})
            q_ranges.append(None)
            continue
        q_ranges.append(qr)
        lo, hi = qr[0][0], qr[-1][1]
        own = set()
        for text in _slot_texts(s):
            r = locate_all(text, ew, lo, hi) or locate_tokens(text, ew)
            if not r:
                flags.append({"type": "ungrounded_slot", "stmt": si, "detail": text[:100]})
                continue
            for a, b in r:
                for k in range(a, b):
                    covered[k] = True
                    own.add(k)
        # a statement must itself carry the condition/limit words and content words of ITS OWN quote
        lost = []
        for qa, qb in qr:
            for k in range(qa, qb):
                if k in own:
                    continue
                if (mask[k] or ew[k] in TRIGGERS) and ew[k] not in lost:
                    lost.append(ew[k])
        if lost:
            flags.append({"type": "statement_incomplete", "stmt": si,
                          "detail": "words of this statement's own quote that none of its fields carry: " + " ".join(lost[:20])})
        if not s["force_text"].strip():
            flags.append({"type": "no_force_text", "stmt": si, "detail": "force_text (the modal words) is empty"})
    for ig in ignored:
        r = locate_tokens(ig.get("text", ""), ew)
        if not r:
            flags.append({"type": "ungrounded_ignored", "detail": str(ig.get("text", ""))[:100]}); continue
        for a, b in r:
            for k in range(a, b):
                covered[k] = True
        if CUES_IN_IGNORED.search(ig.get("text", "")):
            flags.append({"type": "ignored_has_cue",
                          "detail": f"'{ig['text'][:80]}' was ignored ({ig.get('why', '?')}) but contains legal wording"})
    orphans = [{"word": ew[k], "pos": etoks[k][1]} for k in range(len(ew)) if mask[k] and not covered[k]]
    n_content = sum(mask)
    pct = 1.0 if not n_content else 1 - len(orphans) / n_content
    if orphans:
        flags.append({"type": "unrepresented_words",
                      "detail": "content words not in any slot: " + " ".join(o["word"] for o in orphans[:25])
                                + (" ..." if len(orphans) > 25 else "")})
    return {"covered_pct": pct, "orphans": orphans, "flags": flags, "n_content": n_content}


# =============================================================================== semantic audits
NEG_CUE = re.compile(r"\b(shall|will|may|must|can|agrees?|undertakes?)\s+not\b|\bagrees?\s+not\s+to\b|\bnot\s+(be\s+)?(permitted|allowed)\b|"
                     r"\bprohibit\w*|\bneither\b|\bnor\b|\bno\s+(other\s+)?(right|license|licence)\b|\bnot\s+for\s+any\b|"
                     r"\bwithout\s+(the\s+)?(prior\s+|express\s+|written\s+)", re.I)
OBL_CUE = re.compile(r"\b(shall|must|will|agrees?\s+to|required\s+to|undertakes?|obligat\w*)\b", re.I)
PERM_CUE = re.compile(r"\b(may|permitted|allowed|entitled|free\s+to|can|not\s+apply|not\s+be\s+(restricted|prevented|precluded|in\s+breach|liable))\b", re.I)
EXEMPT_CUE = re.compile(r"\b(not\s+apply|do(es)?\s+not\s+apply|exclud\w*|exempt\w*|not\s+be\s+(restricted|prevented|precluded|prohibited|in\s+breach|liable|deemed\s+to\s+(have\s+)?breach\w*)|"
                        r"no\s+obligation|not\s+(be\s+)?required\s+to|neither\s+\w+\s+(will|shall)\s+be\s+required|free\s+to|neither\s+\w+\s+(will|shall)\s+be\s+(restricted|prevented|precluded|prohibited)|"
                        r"nothing\s+in\s+this\s+agreement\s+(shall\s+)?(prevent|restrict|prohibit)\w*|"
                        r"shall\s+not\s+(be\s+)?(restricted|prevented|precluded|limited)|shall\s+not\s+(include|cover|extend\s+to))\b", re.I)
EXC_START = re.compile(r"^\s*(except|unless|other than)\b", re.I)
COND_START = re.compile(r"^\s*(provided|if|only if|upon|within|to the extent|who have|having)\b", re.I)
WITHOUT_VERBING = re.compile(r"\bwithout\s+(retaining|keeping|making|copying|reproducing|disclosing|using|storing|"
                             r"preserving|archiving|duplicating)\b", re.I)

SEED_VERBS = {
    "copy": "CreateCopy", "reproduce": "CreateCopy", "duplicate": "CreateCopy", "reprint": "CreateCopy",
    "photocopy": "CreateCopy", "replicate": "CreateCopy", "retain": "RetainCopies", "keep": "RetainCopies",
    "solicit": "SolicitRepresentatives", "recruit": "SolicitRepresentatives", "hire": "SolicitRepresentatives",
    "disassemble": "ReverseEngineer", "decompile": "ReverseEngineer", "reverse": "ReverseEngineer",
    "destroy": "ReturnOrDestroy", "return": "ReturnOrDestroy", "erase": "ReturnOrDestroy", "redeliver": "ReturnOrDestroy",
}


def semantic_audit(stmts, evidence):
    flags = []
    for i, s in enumerate(stmts):
        q = s["quote"]
        for c in s["conditions"] + s["exceptions"]:       # judge the modal wording, not the carve-out's wording
            if c["text"]:
                q = re.sub(re.escape(c["text"]), " ", q, flags=re.I)
        ctx = q + " " + s["force_text"]
        f = s["force"]
        if s.get("inferred"):
            flags.append({"type": "inferred_statement", "stmt": i, "level": "info",
                          "detail": "meaning is implied rather than stated; a human should confirm"})
            continue
        neg, obl, perm, exempt = NEG_CUE.search(ctx), OBL_CUE.search(ctx), PERM_CUE.search(ctx), EXEMPT_CUE.search(ctx)
        if f in ("permission", "obligation") and neg and not exempt and not WITHOUT_VERBING.search(q):
            if not (f == "permission" and not NEG_CUE.search(s["force_text"])):
                flags.append({"type": "modality_mismatch", "stmt": i,
                              "detail": f"wording has a negative cue ('{neg.group(0)}') but force is {f}"})
        if f == "prohibition" and exempt:
            flags.append({"type": "exemption_read_as_prohibition", "stmt": i,
                          "detail": f"'{exempt.group(0)}' is an exemption/permission wording but force is prohibition "
                                    f"(\"not restricted\", \"not in breach\", \"shall not apply\" => PERMISSION)"})
        if f == "prohibition" and not neg and not WITHOUT_VERBING.search(ctx) and not re.search(r"\b(only|solely|sole|limit\w*|restrict\w*|except|no\s+event)\b", ctx, re.I):
            flags.append({"type": "modality_mismatch", "stmt": i, "detail": "prohibition, but wording has no negative/restrictive cue"})
        if f == "obligation" and perm and not obl:
            flags.append({"type": "modality_mismatch", "stmt": i, "detail": "obligation, but wording only says 'may'"})
        if f == "permission" and obl and not perm and not exempt:
            flags.append({"type": "modality_mismatch", "stmt": i, "detail": "permission, but wording says 'shall'"})
        if f in ("obligation", "permission", "prohibition") and not s.get("_restrictive") and \
           re.search(r"\b(only|solely|exclusively)\s+(for|to|by|in|with|upon)\b", s["quote"], re.I) and \
           not any(RESTRICTIVE.search(sl.get("text", "")) or str(sl.get("term", "")).startswith("OtherThan")
                   for a in s["acts"] for sl in a["slots"].values()):
            flags.append({"type": "restrictive_not_carried", "stmt": i,
                          "detail": "the quote says 'only for/to/by ...' but no slot carries it; keep 'only ...' inside the slot text (rule 11)"})
        for c in s["exceptions"]:
            if re.match(r"^\s*other\s+than\b", c.get("text") or "", re.I):
                flags.append({"type": "other_than_as_exception", "stmt": i,
                              "detail": f"'{c['text'][:70]}' is filed as an exception; 'other than ...' belongs inside the slot text (rule 11)"})
        for c in s["conditions"]:
            if EXC_START.match(c["text"]):
                flags.append({"type": "exception_as_condition", "stmt": i, "detail": f"condition starts like an exception: '{c['text'][:70]}'"})
        for c in s["exceptions"]:
            if COND_START.match(c["text"]):
                flags.append({"type": "condition_as_exception", "stmt": i, "detail": f"exception starts like a condition: '{c['text'][:70]}'"})
        if f == "prohibition" and re.search(r"\bexcept\b", q, re.I) and s["conditions"] and not s["exceptions"]:
            flags.append({"type": "exception_as_condition", "stmt": i, "detail": "quote says 'except' but the carve-out is recorded as a condition"})
        # 'without retaining/keeping/making ... copies' is a prohibition of its own
        if WITHOUT_VERBING.search(q) and f in ("obligation", "permission"):
            m = WITHOUT_VERBING.search(q)
            has = any(a["verb"] in ("retain", "keep", "store", "preserve", "archive", "copy", "reproduce", "disclose", "use", "make", "duplicate")
                      for st in stmts if st["force"] == "prohibition" for a in st["acts"])
            if not has:
                flags.append({"type": "without_clause_missing_prohibition", "stmt": i,
                              "detail": f"'{m.group(0)}' states a prohibition of its own; add a prohibition statement"})
        for c in s["conditions"] + s["exceptions"]:
            alts = len(re.findall(r"\bor\b", c["text"]))
            if len(c["text"]) > 140 and alts >= 3 and "any" not in c and "all" not in c:
                flags.append({"type": "compressed_condition", "stmt": i,
                              "detail": f"one atom stands for {alts + 1}+ alternatives; use an 'any' condition with one leaf each"})
    return flags + list_and_qualifier_audit(stmts)


# ---- lists and qualifiers that must not disappear into one name (error classes E3, E5, E6, E7 of the held-out check)
LIST_INTRO = re.compile(r"\b(?:whether|including|such as|e\.g\.)\b[^;:]*", re.I)
QUALIFIERS = [re.compile(r"\bto the extent\b[^,;.]{0,60}", re.I),
              re.compile(r"\bwithout (?:any )?(?:breach|violation|fault)\b[^,;.]{0,50}", re.I)]


def _list_members(text):
    """'whether of an oral, written or electronically retrievable nature' -> ['oral', 'written', 'electronically retrievable']"""
    if re.search(r"\bwhether or not\b", text or "", re.I):
        return []
    m = re.search(r"\bwhether\b(?:\s+(?:of|in|by))?\s+(?:an?\s+|the\s+)?(.+?)(?:\s+(?:nature|form|kind|type|manner|medium)\b|$)", text or "", re.I)
    if not m:
        return []
    parts = [p.strip(" ,.;") for p in re.split(r",|\bor\b|\band\b", m.group(1)) if p.strip(" ,.;")]
    return [re.sub(r"^(?:an?|the)\s+", "", p, flags=re.I) for p in parts] if len(parts) >= 2 else []


def list_and_qualifier_audit(stmts):
    flags = []
    for i, s in enumerate(stmts):
        parts = [s["force_text"], s["agent"]["name"]]
        for a in s["acts"]:
            parts += [a["verb_text"], a["object"]["text"]] + [v["text"] for v in a["slots"].values()]
        parts += [it["text"] for it in s["items"]] + [d["text"] for d in s["details"]]
        for cnd in s["conditions"] + s["exceptions"]:
            _walk_cond_texts(cnd, parts)
        blob = " ".join(p for p in parts if p).lower()
        item_blob = " ".join(it["text"].lower() for it in s["items"])
        # (1) 'whether of an oral, written or electronic nature' lives in a detail/slot: every member must also be its own item
        if s["force"] in ("includes", "excludes"):
            for d in s["details"] + [{"text": it["text"]} for it in s["items"]]:
                mem = _list_members(d["text"])
                miss = [m for m in mem if m.split()[0].lower()[:5] not in item_blob]
                if mem and miss:
                    flags.append({"type": "unsplit_list", "stmt": i,
                                  "detail": f"the list {mem} is inside one detail/item, but {miss} is not its own item; add one item per member (rule 12)"})
                    break
        # (2) a qualifier of the quote ('to the extent practicable', 'without breach of ...') that no field carries
        for rx in QUALIFIERS:
            m = rx.search(s["quote"])
            if m:
                key = " ".join(re.findall(r"[a-z]+", m.group(0).lower())[:3])
                if key and key not in " ".join(re.findall(r"[a-z]+", blob)):
                    flags.append({"type": "qualifier_dropped", "stmt": i,
                                  "detail": f"the quote says '{m.group(0)[:60]}' but no field carries it; put it in a condition, slot or detail (rule 13)"})
    return flags


# =============================================================================== English rendering (deterministic)
def _w(p):
    return C.words(p) if re.search(r"[a-z][A-Z]", p) else p.replace("_", " ")


def render_cond(c):
    if "any" in c:
        return "(" + " OR ".join(render_cond(k) for k in c["any"]) + ")"
    if "all" in c:
        return "(" + " AND ".join(render_cond(k) for k in c["all"]) + ")"
    return f"[{c['text']}]"


def _act_text(a):
    bits = [a["verb"].replace("_", " ") + (f" (\"{a['verb_text']}\")" if a["verb_text"] and a["verb_text"].lower() != a["verb"] else "")]
    if a["object"]["text"]:
        bits.append("object: \"" + a["object"]["text"] + "\"")
    for k, v in a["slots"].items():
        t = f"{k}: \"{v['text']}\""
        if str(v.get("term", "")).startswith("OtherThan") and not (EXCL_WORDS.search(v["text"]) or RESTRICTIVE.search(v["text"])):
            t += f" [i.e. every {k} OTHER THAN this one, because the passage says 'only']"
        bits.append(t)
    return " | ".join(bits)


def render(s):
    """Plain-English reading of EVERYTHING recorded for a statement. No AI."""
    f = s["force"]
    who = f"{_w(s['agent']['role'])}" + (f" (\"{s['agent']['name']}\")" if s["agent"]["name"] else "")
    head = {"obligation": "MUST", "prohibition": "MUST NOT", "permission": "MAY", "no_duty": "IS NOT OBLIGED TO", "fact": "STATES"}.get(f)
    if f == "prohibition" and s.get("_restrictive"):
        head = "MAY ONLY (every other use is forbidden)"           # 'use it only for X' is a limit; 'MUST NOT use only for X' reads as the reverse
    if f in ("obligation", "prohibition", "permission", "no_duty", "fact"):
        acts = []
        for a in s["acts"]:
            acts.append(_act_text(a))
        core = f"{who} {head} (\"{s['force_text']}\"): " + "  ;  ".join(acts)
    elif f in ("includes", "excludes"):
        its = ", ".join(f"\"{i['text']}\"" + (f" [{'/'.join(i['classes'])}]" if i["classes"] else "") for i in s["items"])
        core = f"{who} {'INCLUDES' if f == 'includes' else 'EXCLUDES'}" + (" (exhaustive)" if s["exhaustive"] else "") + f": {its}"
    else:
        core = f"{who}: obligations SURVIVE termination (\"{s['force_text']}\")"
    if s.get("details"):
        core += "  [" + "; ".join(f"{d['slot']}: \"{d['text']}\"" for d in s["details"]) + "]"
    if s["conditions"]:
        core += "  -- ONLY IF " + " AND ".join(render_cond(c) for c in s["conditions"])
    if s["exceptions"]:
        core += "  -- UNLESS " + " OR ".join(render_cond(c) for c in s["exceptions"])
    return core


# =============================================================================== flatten + compile to Narsese
def _roles(role):
    return ["ReceivingParty", "DisclosingParty"] if role == "BothParties" else [role]


def _dnf(c):
    """Condition -> list of alternatives; each alternative is a list of leaf atoms."""
    if "any" in c:
        return [alt for k in c["any"] for alt in _dnf(k)]
    if "all" in c:
        alts = [[]]
        for k in c["all"]:
            alts = [a + b for a in alts for b in _dnf(k)]
        return alts
    return [[c["atom"]]]


def _and_dnf(conds):
    alts = [[]]
    for c in conds:
        alts = [a + b for a in alts for b in _dnf(c)]
    return alts


def nest(op, parts):
    """ONA keeps only the FIRST TWO components of any compound ((*, a, b, c) is read as (a * b)). So every product / conjunction / disjunction
    is written as BINARY pairs. They are BALANCED ((*, (*, a, b), (*, c, d))) and not chained, because ONA stores a term as a binary tree in a
    fixed array: a chain of n pairs needs 2^n slots, a balanced tree only log2(n) levels. Nothing is lost."""
    parts = list(parts)
    if op in ("&&", "||"):
        parts = list(dict.fromkeys(parts))            # (A && A) is A, (A || A) is A: never write the same part twice
    if len(parts) == 1:
        return parts[0]
    m = len(parts) // 2
    return f"({op}, {nest(op, parts[:m])}, {nest(op, parts[m:])})"


def conj_tree(ps):
    """A conjunction of >2 statements as a balanced tree of binary conjunctions, plus the inner conjunctions that ONA must be told hold
    (it does not compose them by itself): -> (term, [(inner_term, [leaf, ...]), ...])"""
    ps = list(dict.fromkeys(ps))                      # same part twice = once
    if len(ps) == 1:
        return ps[0], []
    if len(ps) == 2:
        return f"(&&, {ps[0]}, {ps[1]})", []
    m = len(ps) // 2
    L, pl = conj_tree(ps[:m]); R, pr = conj_tree(ps[m:])
    prem = pl + pr
    if m > 1: prem.append((L, ps[:m]))
    if len(ps) - m > 1: prem.append((R, ps[m:]))
    return f"(&&, {L}, {R})", prem


def _id(x):
    return re.sub(r"[^A-Za-z0-9]", "", x) or "X"


NOISE_SLOTS = {"connective", "illustration"}      # 'Additionally', 'including' say nothing about the rule; they stay in the details layer


def _detail_args(s):
    return [f"{d['slot']}_" + (d["ref"] if d.get("value") else _id(d["term"])) for d in s.get("details", []) if d.get("slot") not in NOISE_SLOTS]


def _ctx_compact(det):
    """Statement-level details shared by every unit of a statement (3 or more of them) are written ONCE as a context handle:
       <context_X <-> (*, Context, (*, d1, (*, d2, d3)))>.  Every unit line then carries one short leaf instead of repeating the details (same meaning, shorter lines)."""
    if len(det) < 3:
        return det, []
    struct = D.vt("Context", *sorted(det))
    h = D.handle_named("context_" + "".join(re.sub(r"^[a-z]+_", "", x)[:10] for x in sorted(det)[:3]), struct)
    return [h], D.split_defs(h, struct)


def det_defs(s):
    """definition lines for statement-level details and definition items that carry a structure"""
    out = []
    for d in s.get("details", []):
        if d.get("slot") not in NOISE_SLOTS and d.get("value"):
            out += _defs_for(f"{d['slot']}_", d)
    for it in s.get("items", []):
        if it.get("value"):
            out += _defs_for("item_", it)
    return out


_COND_CUE = re.compile(r"^\s*(?:and\s+|or\s+)?(?:only\s+if|solely\s+if|if\s+and\s+only\s+if|provided\s+that|provided|unless|if|when|whenever|where|once|in\s+the\s+event\s+that|in\s+the\s+event|to\s+the\s+extent\s+that|to\s+the\s+extent|so\s+long\s+as|as\s+long\s+as)\s+", re.I)


def cond_struct(c, role):
    """A leaf condition as an explicit clause structure instead of an opaque atom:
       (*, Cond, subject, VerbWords, object, residual...)   e.g. each affiliate is bound by obligations at least as protective as this Agreement
       -> (*, Cond, (*, Each, Affiliate), (*, IsBoundBy, (*, Comparison, ...))).  Words of the clause that the frame does not cover (manner, time, place...)
       are decomposed too; if any part cannot be decomposed completely the structure is NOT written (the clause is flagged, never approximated).
       -> (struct | None, notes)"""
    fr = c.get("frame") or {}
    verb, agent, obj = (fr.get("verb") or "").strip(), (fr.get("agent") or "").strip(), (fr.get("object") or "").strip()
    text = _COND_CUE.sub("", c.get("text") or "").strip(" ,;.")
    if not verb or not (agent or obj) or not text:
        return None, []
    notes = []
    norm = lambda w: D.stem(re.sub(r"['’]s$", "", w))
    covered = {norm(w) for part in (agent, verb, obj) for w in D.tok(part)}
    resid = [w for w in D.tok(text) if norm(w) not in covered and w not in ("and", "or")]
    parts = []
    if agent:
        d = D.decompose(agent, "detail", role); x = d["value"] or D.leaf(agent)[0]
        if not x or not d["complete"]:
            return None, ["condition subject not decomposed: " + "; ".join(d["notes"] or [agent])]
        parts.append(x)
    else:
        parts.append("Unspecified")
    parts.append("".join(w.capitalize() for w in re.findall(r"[A-Za-z]+", verb)) or "Holds")
    if obj:
        d = D.decompose(obj, "object", role); x = d["value"] or D.leaf(obj)[0]
        if not x or not d["complete"]:
            return None, ["condition object not decomposed: " + "; ".join(d["notes"] or [obj])]
        parts.append(x)
    rt = " ".join(resid).strip()
    rt_words = [w for w in D.tok(rt) if w not in D.FUNC]
    if rt_words:
        m = re.match(r"^(" + "|".join(D.PREPS) + r")\s+(.+)$", rt, re.I)
        if m:
            tail = D.decompose(m.group(2), "manner", role); tv = tail["value"] or D.leaf(m.group(2))[0]
            if not tv or not tail["complete"]:
                return None, ["condition modifier not decomposed: " + rt]
            parts.append(D.vt(D.PREPS[m.group(1).lower()], tv))
        else:
            d = D.decompose(rt, "manner", role); x = d["value"] or D.leaf(rt)[0]
            if not x or not d["complete"]:
                return None, ["condition modifier not decomposed: " + rt]
            parts.append(x)
    return D.vt("Cond", *parts), notes


def cond_defs(s, role):
    out = []
    def walk(c):
        for k in ("any", "all"):
            for kid in c.get(k, []):
                walk(kid)
        if "any" in c or "all" in c or not c.get("atom"):
            return
        st, notes = cond_struct(c, role)
        c["struct_notes"] = notes
        if st:
            out.extend(D.split_defs(f"{role}_{c['atom']}", st))
        elif len(D.words_words(c.get("text") or "")) >= 2:           # clause not analysed: its exact words are kept as a defined word list, not only a glued label
            c["struct_notes"] = list(c.get("struct_notes") or []) + ["clause structure not analysed: the exact words are kept as a Words list"]
            out.extend(D.split_defs(f"{role}_{c['atom']}", D.words_struct(c["text"])))
    for c in list(s.get("conditions") or []) + list(s.get("exceptions") or []):
        walk(c)
    return out


def rich_arglist(role, a, extra=()):
    args = [_id(role), _id(a["verb"])]
    if a["object"]["text"]:
        args.append("object_" + a["object"]["ref"] if a["object"].get("value") else "object_" + _term(None, a["object"]["text"], 8))
    for k in SLOTS:
        if k in a["slots"]:
            sl = a["slots"][k]
            args.append(f"{k}_" + sl["ref"] if sl.get("value") else f"{k}_" + _id(sl["term"]))
    return args + list(extra)


def act_defs(a):
    """[(slot_handle, structure)] for every structured value of this act: written as separate small definition lines."""
    out = _defs_for("object_", a["object"])
    for k in SLOTS:
        sl = a["slots"].get(k)
        if sl and sl.get("value"):
            out += _defs_for(f"{k}_", sl)
    return out


def rich_args(role, a, extra=()):
    """The WHOLE act as one Narsese tuple: role, verb, object, every filled slot (tagged by slot name) and the statement's details."""
    return nest("*", rich_arglist(role, a, extra))


MODAL = {"obligation": "MUST", "prohibition": "MUST NOT", "permission": "MAY", "no_duty": "IS NOT OBLIGED TO"}


def _unparse(t):
    return t if isinstance(t, str) else f"({t[0]}, " + ", ".join(_unparse(x) for x in t[1:]) + ")"


def list_members(value):
    """'(*, AnyOf, (*, a, b))' -> ('AnyOf', ['a', 'b']) ; anything else -> (None, [])"""
    import a3_backtrans as B
    try:
        t = B.parse(value)
    except Exception:
        return None, []
    if isinstance(t, tuple) and t[0] == "*" and len(t) == 3 and t[1] in ("AnyOf", "AllOf"):
        return t[1], [_unparse(m) for m in B._members(t[2])]
    return None, []


# which list operators DISTRIBUTE into one fact per member without changing the meaning (so ONA can answer a question about ONE member)
DISTRIBUTES = {("AnyOf", "Permitted"), ("AnyOf", "Prohibited"), ("AllOf", "Obligated"), ("AllOf", "Permitted")}


def member_acts(a, pred):
    """'may disclose to A or B' = may disclose to A, and may disclose to B: derived acts, one per member (the list itself stays in the main unit)"""
    out = []
    for key in ["object"] + list(SLOTS):
        sl = a["object"] if key == "object" else a["slots"].get(key)
        if not sl or not sl.get("value"):
            continue
        op, mem = list_members(sl["value"])
        if not op or (op, pred) not in DISTRIBUTES or len(mem) < 2:
            continue
        for m in mem:
            a2 = copy.deepcopy(a)
            tgt = a2["object"] if key == "object" else a2["slots"][key]
            if m.startswith("("):
                tgt.update({"value": m, "ref": D.handle(m)})
            else:
                tgt.pop("value", None); tgt.pop("ref", None)
                tgt["term"] = m; tgt["text"] = re.sub(r"([a-z])([A-Z])", r"\1 \2", m)
            out.append(a2)
        break                                           # one list per act: nested lists are not multiplied out
    return out


def flatten(stmts):
    """-> units: one per (statement, act-or-item, role). Each unit carries its full Narsese tuple (`rich`) and a plain-English `desc`.
    Nothing here knows any hypothesis."""
    units = []
    for si, s in enumerate(stmts):
        f = s["force"]
        det = _detail_args(s)
        det, _ctxdefs = _ctx_compact(det)
        for role in _roles(s["agent"]["role"]):
            _n0 = len(units)
            base = {"stmt": si, "role": role, "conds": [c for c in s["conditions"] if c.get("type", "sufficient") in ("sufficient", "both")],
                    "nec": [c for c in s["conditions"] if c.get("type") in ("necessary", "both")], "excs": s["exceptions"], "relation": None, "why": "",
                    "exhaustive": s["exhaustive"]}
            if f == "obligation" and s.get("act_op") == "or" and len(s["acts"]) > 1:
                # "must return OR destroy" is ONE duty with alternatives, not two duties: the group is a single explicit term
                members = sorted(D.vt("Act", nest("*", rich_arglist(role, a, det)[1:])) for a in s["acts"])
                struct = D.vt("AnyOf", *members)
                gh = D.handle_named("acts_AnyOf" + "".join(_id(a["verb"]).capitalize() for a in s["acts"])[:22], struct)
                units.append({**base, "act": None, "item": None, "pred": FORCE_PRED[f], "kind": "group",
                              "rich": nest("*", [_id(role), gh]), "args": [_id(role), gh],
                              "defs": [d for a in s["acts"] for d in act_defs(a)] + det_defs(s) + D.split_defs(gh, struct),
                              "desc": f"{role} MUST (one of) " + " OR ".join(_act_text(a) for a in s["acts"])})
            elif f in ("obligation", "prohibition", "permission", "no_duty", "fact"):
                for ai, a in enumerate(s["acts"]):
                    units.append({**base, "act": ai, "item": None, "pred": FORCE_PRED[f], "kind": "act",
                                  "rich": rich_args(role, a, det), "args": rich_arglist(role, a, det), "defs": act_defs(a) + det_defs(s),
                                  "desc": f"{role} {MODAL.get(f, 'STATES')} {_act_text(a)}"})
                    for a2 in (member_acts(a, FORCE_PRED[f]) if f != "fact" else []):
                        units.append({**base, "act": ai, "item": None, "pred": FORCE_PRED[f], "kind": "act", "derived": True,
                                      "rich": rich_args(role, a2, det), "args": rich_arglist(role, a2, det), "defs": act_defs(a2) + det_defs(s),
                                      "desc": f"{role} {MODAL.get(f, 'STATES')} {_act_text(a2)}"})
            elif f in ("includes", "excludes"):      # "excludes" ("does not include X") was silently dropped before: it is now a unit too
                for ii, it in enumerate(s["items"]):
                    units.append({**base, "act": None, "item": ii, "pred": FORCE_PRED[f], "kind": "item",
                                  "rich": nest("*", [_id(role), "item_" + (it["ref"] if it.get("value") else _id(it["term"]))] + det),
                                  "args": [_id(role), "item_" + (it["ref"] if it.get("value") else _id(it["term"]))] + det, "defs": det_defs(s),
                                  "desc": f"{role} {f.upper()} \"{it['text']}\""})
            elif f == "survival":
                sname = (s["agent"].get("name") or "").strip()
                sd = D.decompose(sname, "detail", role) if sname and not re.fullmatch(r"(the\s+)?(both\s+)?(parties|party|receiving party|disclosing party)", sname, re.I) else {"value": None, "complete": True}
                sv = sd["value"]; sref = D.handle(sv) if sv else None
                sleaf = None if sv else (D.leaf(sname)[0] if sname and not re.fullmatch(r"(the\s+)?(both\s+)?(parties|party)", sname, re.I) else None)
                sarg = ["subject_" + sref] if sv else (["subject_" + sleaf] if sleaf else [])
                sdefs = _defs_for("subject_", {"value": sv, "ref": sref}) if sv else []
                units.append({**base, "act": None, "item": None, "pred": "Survives", "kind": "survival",
                              "rich": nest("*", [_id(role), "survive"] + sarg + det), "args": [_id(role), "survive"] + sarg + det, "defs": det_defs(s) + sdefs,
                              "desc": f"{role}: {s['agent']['name'] or 'obligations'} SURVIVE (\"{s['force_text']}\")"})
            _cd = cond_defs(s, role) + _ctxdefs
            for u in units[_n0:]:
                u["defs"] = list(u.get("defs") or []) + _cd
    return units


def T(a, x, p):
    return f"<(*, {a}, {x}) --> {p}>"


def HT(role, x):
    """A condition leaf as <Role_Atom --> Holds>: one term level shallower than a (*, role, atom) pair, so deep
    AND/OR trees still fit the 128-slot ONA build that macOS can start."""
    return f"<{role}_{x} --> Holds>"


def transfers(rel, pred, kind):
    """May a contract statement (this modality, this relation to the hypothesis) be asserted AS the hypothesis statement?"""
    if rel not in ("same", "kind_of", "broader"):
        return False
    if kind == "item":
        return pred == "Includes"          # a covered item shows the hypothesis' kind of information is covered
    if kind == "survival":
        return True                        # same / kind_of / broader: "these obligations survive" (or "all do") shows that SOME obligations survive
    if rel == "same":
        return True
    if rel == "kind_of":                   # one specific way of doing it: permission / obligation carry over, a ban does not
        return pred in ("Permitted", "Obligated")
    return pred == "Prohibited"            # broader: forbidding the wider act forbids the narrower one


def cond_term(c, role):
    """A condition as ONE Narsese term that keeps its OR / AND structure: (||, <..Holds>, <..Holds>), (&&, ...) or a single <..Holds>."""
    if "any" in c:
        return nest("||", [cond_term(k, role) for k in c["any"]])
    if "all" in c:
        return nest("&&", [cond_term(k, role) for k in c["all"]])
    return HT(role, c.get("atom") or _term(None, c.get("text", ""), 5))


def hypothesis_from_stmt(s):
    """A translated hypothesis -> the single Narsese statement it is asking about: {"tuple", "pred", "desc"}."""
    units = flatten([s])
    if not units:
        return None
    u = units[0]
    tup = u["rich"]
    args = list(u["args"])
    pred = "OnlyIncludes" if (u["kind"] == "item" and s["exhaustive"]) else u["pred"]
    whens = [cond_term(c, u["role"]) for c in s["conditions"]]
    defs = []
    if whens:
        tup = nest("*", args + whens)
        # a deep AND/OR condition inside the conclusion does not fit the 128-slot ONA build that macOS can start. Then the
        # composite is NAMED by a condition atom, and its full structure is kept in a definition line <(||, ...) ==> <Name --> Holds>>.
        import a2_ona as _O
        for i, w in enumerate(whens):
            if _O.slots_needed(f"<<x --> Holds> ==> <{tup} --> {pred}>>") <= _O.build_limit() - 1 or not w.startswith(("(||", "(&&")):
                continue
            leaves = re.findall(r"<(\w+)_(\w+) --> Holds>", w)
            op = "Or" if w.startswith("(||") else "And"
            name = f"{u['role']}_when" + op + "".join(a[:14] for _, a in leaves)
            atom = f"<{name} --> Holds>"
            defs.append(f"<{w} ==> {atom}>.")
            whens[i] = atom
            tup = nest("*", args + whens)
    return {"tuple": tup, "pred": pred, "desc": render(s), "n_units": len(units), "defs": defs}


CONSENT = re.compile(r"\b(consent|authori[sz]\w*|approv\w*|permission|agree(s|d|ment)?\s+(in\s+writing|of)|waiv\w*)\b", re.I)


def _cond_text(c):
    acc = []
    _walk_cond_texts(c, acc)
    return " ".join(acc)


def _live(u):
    return transfers(u["relation"], u["pred"], u["kind"])


def implied_permissions(units):
    """An exception that names a real circumstance ("except as required for the Transaction") means the action IS
    permitted in that circumstance => derive a Permitted unit. An exception that is only the OTHER party's consent
    or authorisation is not a circumstance the recipient can rely on, so it derives nothing (policy, see README)."""
    out = []
    for u in units:
        if u["pred"] != "Prohibited" or u["kind"] != "act" or u["relation"] not in ("same", "kind_of", "broader"):
            continue
        for e in u["excs"]:
            if CONSENT.search(_cond_text(e)):
                continue
            out.append({**u, "pred": "Permitted", "conds": [e], "excs": [], "derived_from": "exception"})
    return units + out


def link_carveouts(units):
    """A specific permission on the same act becomes an exception of the general prohibition (both aligned to the same hypothesis)."""
    units = implied_permissions(copy.deepcopy(units))
    links = []
    for pi, p in enumerate(units):
        if p["pred"] != "Prohibited" or p["kind"] != "act" or not _live(p):
            continue
        for qi, q in enumerate(units):
            if q["pred"] != "Permitted" or q["kind"] != "act" or not _live(q) or q["role"] != p["role"]:
                continue
            if q["stmt"] == p["stmt"] and not q.get("derived_from"):
                continue
            alts = _and_dnf(q["conds"]) if q["conds"] else [[f"CarveOut{q['stmt']}"]]
            for alt in alts:
                atom = alt[0] if len(alt) == 1 else "And".join(alt)
                p["excs"] = p["excs"] + [{"text": "(carve-out permitted elsewhere)", "atom": atom, "linked": True}]
            links.append((p["stmt"], q["stmt"]))
    return units, sorted(set(links))


def _emit_rule(role, conds, excs, concl, ui, base, extra, seen, cond_names, pre=()):
    """concl holds if all `conds` hold and no `excs` holds (and the `pre` statements hold)."""
    exc_atoms, derived_comb = [], set()
    for e in excs:
        for alt in _dnf(e):
            if len(alt) == 1:
                exc_atoms.append(alt[0])
            else:
                comb = "And".join(alt)
                exc_atoms.append(comb)
                if all(a in cond_names for a in alt):
                    derived_comb.add(comb)                 # its parts are assumed to hold, so the combined exception holds: never ALSO assume it does not
                lhs, prem = conj_tree([HT(role, a) for a in alt])
                ln = f"<{lhs} ==> {HT(role, comb)}>."
                if ln not in seen:
                    seen.add(ln); base.append((ln, ui))
                for term, leaves in prem:                      # inner conjunctions ONA must be told about (all leaves are assumed true only if all atoms are conditions)
                    if all(a in cond_names for a in alt) and f"{term}." not in seen:
                        seen.add(f"{term}."); extra.append((f"{term}.", ui))
    alts = _and_dnf(conds)
    if len(alts) > 1:
        # several alternative conditions ("if A, or B, or C"): name them ONCE (3 small rules <A ==> AnyOf>, <B ==> AnyOf>, ...) and let every
        # conclusion use that name. Repeating the full rule per alternative made a 30-item definition 3x bigger and ONA too slow to answer.
        name = "AnyOf_" + "_".join(a[:12] for alt in alts for a in alt[:1])
        for alt in alts:
            if len(alt) == 1:
                lhs, prem = HT(role, alt[0]), []
            else:
                lhs, prem = conj_tree([HT(role, a) for a in alt])
            ln = f"<{lhs} ==> {HT(role, name)}>."
            if ln not in seen:
                seen.add(ln); base.append((ln, ui))
            for term, leaves in prem:
                if all(a in cond_names for a in alt) and f"{term}." not in seen:
                    seen.add(f"{term}."); extra.append((f"{term}.", ui))
            for a in alt:
                if a in cond_names and f"{HT(role, a)}." not in seen:
                    seen.add(f"{HT(role, a)}."); extra.append((f"{HT(role, a)}.", ui))
        alts = [[name]]
        cond_names = set(cond_names) | {name}
        cond_names.discard(None)
    for alt in alts:
        ants = list(pre) + [HT(role, a) for a in alt] + [f"(--, {HT(role, a)})" for a in exc_atoms]
        if not ants:
            line = f"{concl}."
        else:
            lhs, prem = conj_tree(ants)
            line = f"<{lhs} ==> {concl}>."
            holds = set(pre) | {HT(role, a) for a in alt} | \
                {f"(--, {HT(role, a)})" for a in exc_atoms if a not in cond_names and not a.startswith("CarveOut")}
            for term, leaves in prem:
                if all(l in holds for l in leaves) and f"{term}." not in seen:
                    seen.add(f"{term}."); extra.append((f"{term}.", ui))
            for a in alt + exc_atoms:
                t = HT(role, a)
                if a in derived_comb:
                    continue
                l2 = f"{t}." if ((a in cond_names) or a.startswith("CarveOut")) else f"(--, {t})."
                if l2 not in seen:
                    seen.add(l2); extra.append((l2, ui))
        if line not in seen:
            seen.add(line); base.append((line, ui))


def _conclusion(u, hyp):
    """The hypothesis statement (or its denial) this unit supports, or None."""
    if u["pred"] == "Fact" or u["kind"] == "group":
        return None                                    # a stated fact is compiled and readable, but never asserted AS a duty/permission of a claim
    t, hp = hyp["tuple"], hyp["pred"]
    if u["kind"] == "item":
        rel, covers = u["relation"], u["relation"] in ("same", "kind_of", "broader")
        if u["pred"] == "Excludes":
            # the definition says the item is NOT confidential information: the claim that it is included is false, a claim that it is
            # excluded is true, and (policy, as for exceptions) the recipient may then do with it what the hypothesis asks (a permission)
            if not covers:
                return None
            return {"Includes": f"(--, <{t} --> Includes>)", "Excludes": f"<{t} --> Excludes>",
                    "Permitted": f"<{t} --> Permitted>"}.get(hp)
        if hp == "Includes" and covers:
            return f"<{t} --> Includes>"
        if hp == "Excludes" and covers:
            return f"(--, <{t} --> Excludes>)"
        if hp == "OnlyIncludes" and rel in ("outside", "broader", "unrelated"):   # anything beyond the category => "only" is false
            return f"(--, <{t} --> OnlyIncludes>)"
        return None
    if u["relation"] == "conflicts":
        # the statement cannot hold together with the hypothesis, and its modality says which side of the hypothesis it denies:
        #   a duty or a ban ('must return all', 'shall not retain') denies a claimed permission ('may retain');
        #   a permission or a duty denies a claimed ban; a ban denies a claimed duty.
        # Only the unambiguous pairs: a duty or a ban denies a claimed permission, and a permission denies a claimed ban. Duty-vs-ban pairs
        # ('must destroy' vs 'shall not retain') are NOT treated as conflicts: the two normally agree, and the aligner's 'conflicts' there came from
        # a mistranslated statement in the held-out runs.
        denies = {("Obligated", "Permitted"), ("Prohibited", "Permitted"), ("Permitted", "Prohibited"), ("NotObligated", "Obligated"), ("Obligated", "NotObligated")}
        if u.get("_overridden") or (u["pred"], hp) not in denies:
            return None
        return f"(--, <{t} --> {hp}>)"
    return f"<{t} --> {u['pred']}>" if _live(u) else None


def compile_units(units, hyp):
    """-> (base, extra): lists of (narsese_line, unit_index). `extra` = lenient-mode assumptions about condition atoms.
    For every unit: (1) the act as ONE full statement, (2) if aligned to the hypothesis, a bridge and a direct rule to the hypothesis statement."""
    base, extra, seen = [], [], set()
    cond_names = {a for u in units for alt in _and_dnf(u["conds"]) for a in alt}
    # a SPECIFIC permission that reaches the hypothesis ('notwithstanding the above, may retain one copy') is an exception to the general duty or ban
    # that conflicts with it: the general conflict must not also be asserted (that would make the knowledge base contradict itself)
    for u in units:
        u["_overridden"] = bool(u["relation"] == "conflicts" and u["pred"] in ("Obligated", "Prohibited") and
                                any(v is not u and v["role"] == u["role"] and v["pred"] == "Permitted" and v["kind"] == "act" and _live(v) for v in units))
    for ui, u in enumerate(units):
        for h, struct in u.get("defs") or []:                      # what each short handle MEANS, as its own small explicit line
            dl = f"<{h} <-> {struct}>."
            if dl not in seen:
                seen.add(dl); base.append((dl, ui))
        rich_head = f"<{u['rich']} --> {u['pred']}>"
        nec_only = bool(u.get("nec")) and not u["conds"]
        for nc in u.get("nec") or []:                              # NECESSARY condition ('only if C'): the head implies C; it is NOT a sufficient trigger
            ct = cond_term(nc, u["role"])
            ln = f"<{rich_head} ==> {ct}>."
            if ln not in seen:
                seen.add(ln); base.append((ln, ui))
            if "any" not in nc and "all" not in nc:
                cp = f"<(--, {ct}) ==> (--, {rich_head})>."
                if cp not in seen:
                    seen.add(cp); base.append((cp, ui))
        if not nec_only:
            _emit_rule(u["role"], u["conds"], u["excs"], rich_head, ui, base, extra, seen, cond_names)
        concl = _conclusion(u, hyp)
        if nec_only:
            concl = None                                           # 'may X only if C' does not say 'may X': nothing is concluded without C being established
        if concl:
            br = f"<{rich_head} ==> {concl}>."
            if br not in seen:
                seen.add(br); base.append((br, ui))
            _emit_rule(u["role"], u["conds"], u["excs"], concl, ui, base, extra, seen, cond_names)
    # an exhaustive definition ("means ...") whose every item lies inside the hypothesis' category: the hypothesis' "only includes" holds
    if hyp["pred"] == "OnlyIncludes":
        by_stmt = {}
        for ui, u in enumerate(units):
            if u["kind"] == "item" and u["pred"] == "Includes":
                by_stmt.setdefault((u["stmt"], u["role"]), []).append(ui)
        for (si, role), uis in by_stmt.items():
            if all(units[i]["relation"] in ("same", "kind_of") for i in uis) and units[uis[0]].get("exhaustive"):
                pre = [f"<{units[i]['rich']} --> Includes>" for i in uis]
                u0 = units[uis[0]]
                _emit_rule(role, u0["conds"], u0["excs"], f"<{hyp['tuple']} --> OnlyIncludes>", uis[0], base, extra, seen, cond_names, pre)
    return base, extra


def reasoning_lines(base, hyp, query=""):
    """What ONA is GIVEN vs what is TRANSLATED. A `<handle <-> structure>` definition line explains a handle to a reader; ONA needs it only to match
    the claim's own structure. Measured: seven such lines made a 88-line knowledge base lose a derivation that the same base derives without
    them (ONA's working memory, not the logic). So a definition line goes to ONA only when its handle or its structure also occurs in the claim
    (query / hypothesis tuple / hypothesis definitions). The translation itself is never shortened; this is a reasoning-time choice and is reported."""
    ctx = " ".join([query, hyp.get("tuple", "")] + list(hyp.get("defs", [])))
    keep = []
    for l, u in base:
        m = re.match(r"^<(\S+)\s+<->\s+(.*)>\.$", l)
        if m and m.group(1) not in ctx and m.group(2) not in ctx:
            continue
        keep.append((l, u))
    return keep


def detail_lines(stmts):
    """The part of the meaning that does not gate the verdict but IS in the knowledge base: every verb, object,
    recipient, purpose, manner, time, place, item, and condition frame becomes a queryable Narsese relation."""
    out = []
    S = lambda x: re.sub(r"[^A-Za-z0-9]", "", x) or "X"
    for si, s in enumerate(stmts):
        sid = f"s{si}"
        out.append((f"<{sid} --> [{s['force']}]>.", si))
        out.append((f"<(*, {sid}, {S(s['agent']['role'])}) --> Agent>.", si))
        for ai, a in enumerate(s["acts"]):
            aid = f"{sid}a{ai}"
            out.append((f"<(*, {sid}, {aid}) --> Act>.", si))
            out.append((f"<(*, {aid}, {S(a['verb'])}) --> Verb>.", si))
            if a["maps_to"]:
                out.append((f"<(*, {aid}, {a['maps_to']}) --> CountsAs>.", si))
            if a["object"]["text"]:
                out.append((f"<(*, {aid}, {_term(None, a['object']['text'])}) --> Object>.", si))
            for k, v in a["slots"].items():
                out.append((f"<(*, {aid}, {S(v['term'])}) --> {k.capitalize()}>.", si))
        for it in s["items"]:
            out.append((f"<(*, {sid}, {S(it['term'])}) --> Item>.", si))
        for d in s["details"]:
            out.append((f"<(*, {sid}, {S(d['term'])}) --> {d['slot'].title().replace('_','')}>.", si))
        def cond_rel(c, kind, ci=[0]):
            ci[0] += 1
            cid = f"{sid}c{ci[0]}"
            out.append((f"<(*, {sid}, {cid}) --> {kind}>.", si))
            for k in ("any", "all"):
                for kid in c.get(k, []):
                    ci2 = cond_rel(kid, kind="Part")
                    out.append((f"<(*, {cid}, {ci2}) --> {k.capitalize()}Of>.", si))
            fr = c.get("frame") or {}
            for k, v in fr.items():
                out.append((f"<(*, {cid}, {S(v)}) --> {k.capitalize()}>.", si))
            if c.get("atom"):
                out.append((f"<(*, {cid}, {S(c['atom'])}) --> Atom>.", si))
            return cid
        for c in s["conditions"]:
            cond_rel(c, "Condition")
        for c in s["exceptions"]:
            cond_rel(c, "Exception")
    return out


AXIOMS = [
    ("AX1", "If an action is permitted, it is not prohibited.", "<<$x --> Permitted> ==> (--, <$x --> Prohibited>)>."),
    ("AX2", "If an action is prohibited, it is not permitted.", "<<$x --> Prohibited> ==> (--, <$x --> Permitted>)>."),
    ("AX3", "If an action is obligatory, it is permitted.", "<<$x --> Obligated> ==> <$x --> Permitted>>."),
    ("AX4", "If an action is obligatory, it is not prohibited.", "<<$x --> Obligated> ==> (--, <$x --> Prohibited>)>."),
    ("AX5", "If an action is prohibited, it is not obligatory.", "<<$x --> Prohibited> ==> (--, <$x --> Obligated>)>."),
    ("AX6", "If there is no duty to do an action, the action is not obligatory (and, unlike a ban, it is NOT thereby prohibited or permitted).", "<<$x --> NotObligated> ==> (--, <$x --> Obligated>)>."),
]
AX_LINES = [(a[2], None) for a in AXIOMS]
