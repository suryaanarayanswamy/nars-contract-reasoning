# NARS contract reasoning

Tests whether an LLM that translates NDA clauses and claims into Narsese, with ONA (OpenNARS for Applications) doing the reasoning, can label ContractNLI claims (Entailment / Contradiction / NotMentioned) and explain why. Compared against a plain-LLM baseline. Capstone project (supervisor: Dr. Pei Wang).

## Quick start
1. Build ONA with larger limits: `bash patch_ona.sh ~/path/to/OpenNARS-for-Applications`, then `export ONA_PATH=<folder it prints>`
2. `export OPENAI_API_KEY=...` (type it in your terminal; never commit it)
3. Pipeline: `python3 a3_run.py dev15.json --translator llm`
4. Plain-LLM baseline: `python3 a3_baseline.py fresh15.json`, comparison: `python3 a3_compare.py ...`
5. Multi-agent vote: `python3 a3_multi.py dev15.json --agents 3`
6. Engine-only test with hand translations (no API key): `python3 a3_run.py eval17.json --translator gold`

Test sets: `dev15.json`, `fresh15.json`, `eval17.json`, `eval_fresh60.json`, `eval_ret_recon.json`. Gold translations: `a3_gold.json`, `a3_hyp_gold.json`. Slides, speaking script and the human translation-check sheet are in `docs/`.

**Status (3 Dec 2026): see the section "Small readable pieces (Dec 2026)" right below.** Older notes further down are kept as the project log.

---

# Small readable pieces (Dec 2026)

Supervisor feedback (1 Dec): the Narsese is still too big; split it into small pieces, feed each to ONA, keep it humanly readable.

**What was added**
- `a3_compact.py`: drops facts that cannot reach the question and groups three or more same-shaped rules into one `<$x --> P>` rule.
- `a3_pieces.py`: one piece per contract statement (linked carve-out statements share a piece, same-shape single-item pieces are merged). Each piece is shown as a card with the contract quote, the short Narsese, a plain-English gloss for every line, and its own ONA verdict. Only-Entailment gives Entailment, only-Contradiction gives Contradiction, both gives the more confident one, none gives NotMentioned.
- `a3_short_run.py`: `a3_run.py` plus `--pieces`. Writes `<name>_pieces_all.txt` (all cards) and `<name>_pieces/<id>.txt`. `a3_ask.py` imports this file.
- `a3_ask.py`: terminal tool. Reads a whole contract and answers questions like a person, with quotes that are checked against the text (`--pipeline` also runs the Narsese pipeline, `--strict` asks the reader for quote-backed answers only).
- `docs/fresh15_translation_check*.xlsx`, `docs/fresh15_translation_comparison.xlsx` (Nov): translations of the fresh15 clauses by several models, side by side, for human checking.
- `docs/fresh15_pieces_check.xlsx`: one row per piece for human Right/Wrong marking; `docs/fresh15_a3_pieces_all.txt`: all cards for fresh15.

**Run**
```
export OPENAI_API_KEY=...            # typed in the terminal, never committed
python3 a3_short_run.py fresh15.json --translator llm --pieces
python3 a3_ask.py sample_nda.txt --pipeline        # then type questions (see sample_questions.txt)
```

**Results so far (fresh15, GPT-4o, 15 rows)**
| | Correct |
|---|---|
| Plain GPT-4o baseline | 13/15 |
| Pipeline (whole Narsese) | 11/15 |
| Pipeline with small pieces | 11/15, labels identical to the whole run on 15/15 rows |
| Fallback: any real flag, use the plain label (computed offline) | 13/15 |

Size examples (Narsese lines): new_5 27 to 7, new_9 23 to 13, new_3 29 to 17. Wrong rows: new_4 ("only for"/"other than" lost), new_6 (missing inference), new_8 (trigger mismatch, gold debatable), new_20 (phrase dropped).
Contract Q&A on `sample_nda.txt` (12 questions): plain reader 10/12. On the 6 questions also run through the pipeline, plain was right 4/6 and the pipeline 2/6; 4 of the 5 flagged pipeline answers were wrong.

**Caveats.** fresh15 was used while tuning, so it is not a clean test. The 45 other rows of `eval_fresh60.json` (not in fresh15) are the planned held-out run. Translation quality has not yet been marked by a human (the Right/Wrong column is empty). The claim side has only a word check, no second-model read-back.

**Next.** Claim read-back check and a rule for "not ... other than" / "only for"; held-out run; hand-mark the pieces sheet; write-up.

---

# A4: hypothesis-independent translation

**What changed.** The translator no longer sees the hypothesis and has no fixed action list.
Contract passages and the hypothesis go through the SAME prompt into the SAME open frame
(force, agent, acts with verb/object/slots, items, conditions, exceptions, verbatim quotes).
Nothing is tuned to the 17 NDA hypotheses, so a new dataset needs no new tables.

**Where contract and hypothesis meet.** One separate, logged step (`align`): for each contract unit it
returns same / kind_of / broader / outside / unrelated plus a one-line reason. It never edits the translation.
`transfers(relation, modality)` then decides which modalities carry over
(same: all; kind_of: Permitted/Obligated; broader: Prohibited; outside + OnlyIncludes: negated head).
Generic axioms AX1-AX5 (permitted vs prohibited vs obligated) replace the old hypothesis-specific axioms.

**Narsese carries the full meaning.** Every act is one tuple (role, verb, object, every filled slot, details);
the hypothesis query is its own full tuple, not a short summary. Conditions/exceptions are rule antecedents.

**Checks unchanged:** word ledger, per-statement completeness, grounding, semantic audit, independent verifier, repair loop.

**Results (hand translations + oracle aligner, i.e. the plumbing, not the AI):** 14/17 on the former misses, ret_5 correct.
Misses: ret_10, ret_45 (retrieval), ret_59 (gold conflict with ret_20; needs professor decision).
**Not yet tested:** the real AI translator and AI aligner (needs your key, typed in your terminal only).

Run: `export OPENAI_API_KEY=...` (terminal), `python3 a3_run.py eval_ret_recon.json --translator llm`

## Fixes after the first real AI run (eval_ret_recon, 60 rows)
- A statement was dropped whole when the AI left out a condition's name (ret_22 -> "No contract statements"). Now the name is derived from the condition's own words.
- A "fact" statement with no act (a plain definition) is no longer rejected (ret_3).
- Quotes the AI stitched together from separate places (ret_5, ret_30, ret_59) were flagged "ungrounded" and wiped the ledger to 0%. Now accepted if every word is in the passage, in order. The prompt also tells the AI to copy quotes contiguously.
- "Only includes" claims (ret_3, ret_7): any contract item broader than, outside, or unrelated to the claim now refutes it.
- The hypothesis condition term is short (it was a long concatenation of every alternative's text).
- Aligner prompt: judge the verb separately from the object; list of verbs are separate acts.
Known and unfixed: ret_8/ret_22 need an inferred permission ("may disclose if it became known from another source" implies acquiring it was allowed); ret_59 vs ret_20 policy conflict; ret_10/ret_45 retrieval.

## Fixes after the 2nd real run (46/60 = 77%; A2 was 43/60)
- Force word "means"/"defines"/"states"... is mapped to a valid force instead of rejecting (and losing) the whole statement (ret_33).
- Prompt: definitions/scope of the protected information are always `includes` statements (ret_28, ret_29, ret_33).
- Prompt: exclusions defined by what the recipient does/gets (independently developed, received from a third party) add an inferred permission for that activity (ret_1, 13, 22, 56); duties presupposing access (restrict access, require to sign) add an inferred permission to share (ret_32).
- Hypothesis gets one repair round when its own words are not all carried (ret_41).
- "Neither party shall be required to ..." recognised as an exemption.

## Conditions keep their OR / AND inside the Narsese (hypothesis question)
`cond_term()` writes a condition as `(||, <(*,Role,AtomA) --> Holds>, <(*,Role,AtomB) --> Holds>)` (any) or `(&&, ...)` (all) inside the question tuple, instead of one long concatenated word.

## Multi-agent check and fresh-data comparison (21 Oct)
**Multi-agent (`a3_multi.py`)**: N agents (default 3), each with a different point of view (standard / careful lawyer / formal logician) run the WHOLE pipeline
(translate contract + claim, checks, repair, implied-permission pass, alignment, ONA). The label is decided by vote (tie: highest ONA confidence);
rows where agents disagree are listed for review. `python3 a3_multi.py FILE --agents 3`. `--self-test` checks the voting logic without AI.

**Fresh test set (`eval_fresh60.json`)**: 60 rows (20 per label) from 52 ContractNLI test/dev documents that none of the 60 development rows came from.
Entailment/Contradiction rows carry the gold evidence spans; NotMentioned rows carry the 2 most lexically similar spans of the same document (hard negatives), or none.
Gold evidence isolates translation + reasoning from retrieval.

**Baseline (`a3_baseline.py`)**: the same model gets the same hypothesis and evidence and answers directly. `a3_compare.py` prints both side by side.

## IMPORTANT: ONA limits found on 22 Oct (affects all earlier ONA results)
1. ONA keeps only the first TWO parts of any compound: (*, a, b, c) is read as (a * b); (&&, A, B, C) as (A && B). Fixed: all products/conjunctions/disjunctions are written as BALANCED binary pairs; inner conjunctions are asserted as assumptions (lenient mode).
2. ONA stores a term as a binary tree in a fixed array (64 slots by default). Larger statements are SILENTLY DROPPED. Fixed: balanced trees need only log2(n) levels, and `patch_ona.sh` builds ONA with larger limits and smoke-tests each build. On macOS (arm64) a 256-slot build compiles but does not start (dyld cannot map it), so 128/1023 is the ceiling there; the encoding was made shallower to fit.
3. Names longer than 31 characters are cut by ONA (collisions possible). Fixed: names above 31 characters get a stable short form (prefix + hash) when fed to ONA.
4. `a2_ona.run` now reports `dropped` (statements fed but not echoed) and a3_run flags `ona_dropped_lines`; a start-up check warns if the ONA build is too small.
Also: slot terms keep "OtherThan" when the slot text says "other than / except"; "must use ONLY for X" is treated as a prohibition of every other use.
Hand-translation regression with the bigger build: 14/17 (unchanged). Earlier AI-run numbers (46/60, 49/60, fresh15) were produced with the small build and must be re-measured.

## Changes 23-26 Oct (a4.2)
- `a2_ona.run` raises on a real crash (exit code, stderr) instead of returning "no answer"; ONA's own assertion (exit code 1, e.g. "COMPOUND_TERM_SIZE_MAX too small") returns no answer with an `error` field and a3_run flags `ona_error`.
- Condition leaves are `<Role_Atom --> Holds>` (one level shallower). A deep AND/OR condition inside the hypothesis is named by a condition atom `<Role_whenOr... --> Holds>` and its full structure is kept in a definition line (`hypothesis_logic["defs"]`, listed in the `axioms` of the results).
- Several alternative conditions are named once (`AnyOf_...`) and every conclusion uses that name (112 lines down to 54 on ret_16). Knowledge bases above 40 lines run 10 cycles instead of 50 (answers are stable) and the ONA timeout scales with size.
- "Excludes" clauses ("does not include X") are now units: they deny "includes", assert "excludes", and (policy, to be confirmed) imply a permission for an aligned hypothesis act.
- New alignment relation `conflicts` (an obligation incompatible with the hypothesis act, e.g. "must return or destroy" vs "may retain"): denies the permission.
- dev15 (14 rows) with the AI translator: 8/14. The hand-translation regression stays at 14/17. Alignment labels are not stable across prompt versions (ret_8, ret_11 flipped), see the multi-agent test.
- `translation_check_sheet.xlsx`: human check of translation quality (34 clauses, 14 hypotheses).
