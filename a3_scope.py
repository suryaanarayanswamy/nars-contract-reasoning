"""Scope rule for claims about MARKING ("All Confidential Information shall be expressly identified/marked ...").

Why: the contract rarely states a duty to mark. The answer sits in how it DEFINES Confidential Information, so a duty-shaped
claim never meets a definition-shaped statement in ONA. This module reads the definition statements' own quotes (plain text,
deterministic, no AI) and answers only when the contract is clear. It is used ONLY when ONA found nothing (NotMentioned).

  marking NOT required  -> Contradiction   ("irrespective of whether marked", "failure to mark shall not affect", "any and all
                                            information", marking is only one OR-alternative)
  marking required      -> Entailment      ("information that is marked/identified as confidential" with no alternative)
Otherwise None (leave the pipeline's answer alone).
A broad definition with no marking wording is deliberately NOT answered: on the raw ContractNLI contracts that guess was right 4 times in 26."""
import os
import re

CLAIM = re.compile(r"\b(expressly|explicitly|clearly)\s+(identified|marked|designated|labell?ed)\b|\bshall be (marked|identified|designated)\b", re.I)

NOT_REQUIRED = re.compile(
    r"irrespective of whether|regardless of whether|whether or not\b[^.;]{0,40}\b(marked|identified|designated|labell?ed|so identified)\b|"
    r"whether or not the specific words|failure to (mark|identify|designate|label)\b|"
    r"(need|shall|will|is|are)\s+(not|no)\s+(be\s+)?(required\s+)?(to be\s+)?(marked|identified|designated|labell?ed)|"
    r"(not|no)\s+(need|required|requirement)\b[^.;]{0,30}\b(mark|identif|designat|label)|"
    r"without (any )?(marking|legend|designation)|whether or not (it is |they are )?(so )?(marked|identified)", re.I)

MARK = re.compile(
    r"\b(?:is|are|be|being|was|were|which is|that is|and)?\s*(?:duly |clearly |specifically |conspicuously |expressly |properly |recognizably |reasonably |also )*"
    r"(?:marked|identified|designated|labell?ed|stamped|indicated|declared|confirmed in writing)\b[^.;]{0,70}?\b(?:confidential|proprietary|secret)", re.I)

DEF = re.compile(r"(confidential|proprietary|\bCI\b|information)[^.;]{0,60}?\b(means?|shall mean|shall include|includes?|is defined as|refers to|consists? of)\b", re.I)
CATCHALL = re.compile(r"\b(any and all|all)\s+(confidential\s+|proprietary\s+|such\s+)?(information|data|material)", re.I)


def _optional(q, m):
    """is the marking phrase only ONE alternative of the definition (so marking is not needed)?"""
    before, after = q[:m.start()], q[m.end():]
    # non-exclusive wording or listed alternatives before the marking phrase: marking is one option, not the test
    if re.search(r"but not (be )?limited to|without limitation|\(\s*(i|ii|a|b|1|2)\s*\)|\[\(a\)", before, re.I):
        return True
    if re.search(r"\b(or|either)\s+(\(?[A-Za-z]\)\s*)?(is\s+|are\s+|that is\s+|which is\s+|if\s+)?(\w+ly\s+)*$", before) or re.search(r"\(A\)", before):
        return True
    if re.search(r"^[^.;]{0,80}?\bor\s+(\(?[B-Za-z]\)|clearly|known|which|that|reasonably|from|otherwise|information|is\b|are\b)", after):
        return True
    return False


def marking_label(quotes, claim_text):
    if os.environ.get("A3_NO_SCOPE"):                  # ablation switch: A3_NO_SCOPE=1 turns this rule off
        return None
    if not CLAIM.search(claim_text or ""):
        return None
    qs = [q for q in quotes if q]
    for q in qs:
        m = NOT_REQUIRED.search(q)
        if m:
            return "Contradiction", f"contract says marking is not needed: \"{q[max(0, m.start()-30):m.end()+30].strip()}\""
    defs = [q for q in qs if DEF.search(q) and re.search(r"confidential|\bCI\b|proprietary", q, re.I)]
    req = None
    for q in defs:
        m = MARK.search(q)
        if m:
            if _optional(q, m):
                return "Contradiction", f"marking is only one alternative in the definition: \"{q[:160]}\""
            req = q
    if req:
        return "Entailment", f"definition covers only information that is marked/identified: \"{req[:160]}\""
    return None
