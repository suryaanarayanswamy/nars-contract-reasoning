# NARS contract reasoning

A capstone project (supervisor: Dr. Pei Wang). An LLM translates NDA clauses from ContractNLI into Narsese (the language of NARS); ONA (OpenNARS for Applications) reasons over the result. The main goal is an accurate, lossless, concise and claim-independent translation that a person who knows Narsese can read back. Beating the plain LLM is not a goal.

**Final report:** [`report/capstone_surya.pdf`](report/capstone_surya.pdf) (capstone report, December 2026). `FINAL_REPORT.md` is the older, generated v14 summary; the PDF is the complete report.

## Start here (fresh clone)
```
git clone https://github.com/suryaanarayanswamy/nars-contract-reasoning
cd nars-contract-reasoning
bash setup.sh                      # installs packages, downloads and builds ONA with bigger limits (needs git, a C compiler, python3)
export ONA_PATH=<folder setup.sh prints>
bash reproduce_all.sh              # all offline checks, no API key needed
```
Only the live LLM steps need a key: type `export OPENAI_API_KEY=...` in your own terminal (never commit it), then `python3 a3_holdout_eval.py --model gpt-4o`.
To translate a single contract and ask questions: `python3 a3_ask.py sample_nda.txt --pipeline`.

## Folder map
| Path | What it holds |
|---|---|
| `a3_*.py`, `a2_*.py` | the pipeline: extraction (`a3_translate`), decomposition and compiler (`a3_decompose`, `a3_core`), back-translation checker (`a3_backtrans`), claim alignment (`a3_align`), ONA runner (`a2_ona`), pieces (`a3_pieces`) |
| `ONTOLOGY.md` | the Narsese representation, with examples |
| `*_tests.py`, `a3_oracle.py`, `a3_mutation_test.py` | offline regression suites run by `reproduce_all.sh` |
| `dev15.json`, `fresh*.json`, `held45.json`, `holdout_v14*.json`, `eval*.json` | test sets (development sets are marked as such below) |
| `results_v14/` | frozen v14 results, including the first live held-out run |
| `results_v15_live/` | second live held-out run and its workbooks |
| `review/` | the author's manual review of the compiled translations |
| `saved_results/` | saved extractions that the offline checks replay |
| `releases/frozen_v14.zip` | the v14 code, unchanged (its hashes are in `results_v14/frozen.json`) |
| `workbooks/` | v14 and v15 before/after translation workbooks (the human-evaluation columns are empty) |
| `report/` | the final capstone report (`capstone_surya.pdf`) |
| `tools_old/`, `docs/` | older report scripts, slides and review sheets |

## File index (every file in the repository)

**Pipeline modules (run in this order)**
| File | What it does |
|---|---|
| `a3_translate.py` | Asks the LLM to translate a clause into the open semantic frame; repairs flagged problems (prompt versions a4.2 to a6.0) |
| `a3_decompose.py` | Turns a slot value (purpose, recipient, manner, time, ...) into an explicit Narsese structure; v15 keeps unanalysed words as a word list |
| `a3_core.py` | Translation checks and the deterministic Narsese compiler (no AI calls) |
| `a3_backtrans.py` | Rebuilds English from the Narsese alone and compares it with the source sentence (the checker) |
| `a3_align.py` | The only step that looks at a contract statement and the claim together; outputs a relation label, never edits the translation |
| `a3_scope.py` | External text rule for claims about marking ("expressly identified"); not produced by ONA |
| `a2_ona.py` | Runs ONA and parses its answer, including which input lines it came from |
| `a2_compile.py`, `a2_vocab.py` | Earlier (A2) compiler with mechanical audits, and the fixed vocabulary of logical predicates it uses |
| `a3_compact.py`, `a3_pieces.py` | Shorter Narsese, and one small readable piece per contract statement |
| `a3_run.py`, `a3_short_run.py` | Whole pipeline run; the same run with small pieces (`--pieces`) |
| `a3_fallback.py` | Uses the pipeline label only when its translation raised no real flag, otherwise the plain-LLM label |
| `a3_multi.py` | Multi-agent vote: several agents each run the whole pipeline |
| `a3_baseline.py`, `a3_compare.py` | Plain-LLM baseline on the same claims, and a side-by-side comparison |
| `a3_ask.py` | Terminal tool: reads a whole contract and answers questions with checked quotes |

**Evaluation and tests (offline unless noted)**
| File | What it does |
|---|---|
| `reproduce_all.sh` | One command for all offline checks and the v15 replay; runs the live held-out evaluation only if `OPENAI_API_KEY` is set |
| `setup.sh`, `patch_ona.sh`, `requirements.txt` | Installs packages, downloads ONA and builds a copy with bigger limits |
| `a3_pattern_tests.py` | 19 correct forms must pass and 32 damaged ones must be caught |
| `a3_reasoning_tests.py` | 31 live ONA tests: does each operator support its intended conclusion |
| `a3_oracle.py` | Compiler and checker on correct hand-written extractions, plus structure mutations |
| `a3_independence_test.py` | The contract knowledge base is identical across claims |
| `a3_pieces_test.py` | Small pieces lose no line and give the whole-run label |
| `a3_mutation_test.py`, `finding_demos.py` | Does the checker notice lost meaning; re-runs the seven independent-review findings |
| `a3_holdout_eval.py` | Frozen held-out evaluation of six systems (needs an API key) |
| `a3_fresh_eval.py` | End-to-end run on the 36 authored sentences (needs an API key) |
| `a3_translation_replay.py` | Replays saved extractions through the current compiler and checker |
| `build_fresh45.py` | Builds a clean set from documents no earlier set used (`EXCLUDE_HELDOUT=1` also excludes the held-out documents) |
| `run_clean_test.sh` | Older clean-test script for the 30-row set (needs an API key) |
| `eval_translation.py`, `replay_any.py` | Development helpers from earlier rounds; `replay_any.py` has paths from the author's workspace and is not needed to reproduce results |

**Workbook and report builders**
| File | What it does |
|---|---|
| `make_v15_workbook.py` | Builds `workbooks/translation_v15_evaluation.xlsx` (previous v14 against improved v15 Narsese, with empty human columns) |
| `make_report4.py` | Builds `workbooks/translation_v14_evaluation.xlsx` from `results_v14/` |
| `make_final_report.py` | Writes `FINAL_REPORT.md` from `results_v14/` |
| `make_human_check.py` | Builds a human-check workbook for a finished run |
| `make_gold3.py`, `make_hyp_gold.py` | The hand-written gold translations (drafts for supervisor review) |

**Data and gold files**
| File | What it holds |
|---|---|
| `dev15.json`, `eval17.json`, `eval_fresh60.json`, `eval_ret_recon.json` | Development sets (14 to 60 rows) |
| `fresh15.json`, `fresh30.json`, `fresh45.json`, `held45.json` | Fresh and held-out sets of 15, 30, 45 and 45 rows; all were used to find faults after their first run |
| `holdout_v14.json`, `holdout_v14_retrieved.json` | The 57 held-out claims with gold evidence spans, and with retrieved spans |
| `fresh_sentences_v12.json` | The 36 authored test sentences |
| `a3_gold.json`, `a3_hyp_gold.json` | Hand-written gold translations of the contract rows and the 17 claims |
| `sample_nda.txt`, `sample_questions.txt` | A sample contract and questions for `a3_ask.py` |
| `eval17_a3_pieces_all.txt` | Small-piece cards for the 17-row gold set |

**Documents and records**
| File | What it holds |
|---|---|
| `ONTOLOGY.md` | The Narsese representation, with examples |
| `report/capstone_surya.pdf` | The final capstone report |
| `FINAL_REPORT.md` | The older v14 experimental summary, generated from `results_v14/` |
| `UPDATE_2026-12-03.md` | The written update sent to Dr. Wang on 3 December |
| `FROZEN.json`, `FROZEN_v15.json` | File hashes of the current (v15) code files; `FROZEN_v15.json` also lists `held45.json`. The v14 hashes are in `results_v14/frozen.json` and match `releases/frozen_v14.zip` |
| `.gitignore` | Keeps generated caches and reports out of the repository |

**Folders**
| Folder | What it holds |
|---|---|
| `results_v14/` | Frozen v14 results, including the first live held-out run (`holdout_v14_results.json`) and the oracle, harness and limitation files |
| `results_v15_live/` | The second live held-out run and its workbooks (the first run's JSON is in `results_v14/`) |
| `saved_results/` | Saved extractions that the offline checks replay |
| `review/` | The author's three review workbooks and their README |
| `workbooks/` | The v14 and v15 before-and-after evaluation workbooks |
| `releases/frozen_v14.zip` | The v14 code, unchanged |
| `report/` | The final capstone report (PDF) |
| `docs/` | Slides, the November translation-check sheets, held45 review sheets and example piece cards |
| `tools_old/` | Report scripts from earlier rounds |

## Results at a glance (held-out 57 claims, gpt-4o, two live runs)
| | Run 1 (frozen v14) | Run 2 (v15 code) |
|---|---|---|
| Plain LLM, gold spans | 50/57 | 49/57 |
| Hybrid P5, gold spans | 37/57 | 36/57 |
| Automatic verifier PASS | 6 of 157 | 17 of 149 |

Manual review of run 2 (author): 25 of the 33 automatic PASS statements on the 36 authored sentences kept their meaning, but only 5 of the 17 PASS statements on the held-out spans. Automatic PASS is a lack of detectable defects, not correctness. The 57 held-out claims shaped the v15 fixes, so they are development data; an untouched sample is built with `EXCLUDE_HELDOUT=1 python3 build_fresh45.py ...` (see Round 12). Open fault: some lines still exceed ONA's 128-slot limit. Code and report were prepared with AI assistance (Claude).

---

# Project log (oldest first; the current state is in the section above)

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

## Fixes of 10 Dec 2026 (after the first small-piece results)
- **"only for" / "other than" (new_4 and NDA clause 2.1.3).** `a3_core.fix_other_than_and_only`: an exception that starts with "other than" is merged back into the slot it qualifies (the claim is about the complement, not an exception); "only" just before a slot marks the slot restrictive, so "use only for X" forbids every other use instead of forbidding use for X. The restrictive slot is shown to the aligner and the read-back as "[i.e. every purpose OTHER THAN this one]". Prompt rule 11 and two audit flags (`restrictive_not_carried`, `other_than_as_exception`) back it up. Replay of new_4 with the saved translation and a correct alignment now gives Entailment (gold). Whether the live aligner now says "same" is untested.
- **Claim read-back.** `translate_hypothesis` now asks a second AI call to compare the claim with a plain-English rendering of its translation, repairs up to twice (kept only if fewer problems remain), and leaves what remains as `hypothesis_verifier_*` flags. Turn off with `A3_NO_CLAIM_READBACK=1`.
- **Flag fallback (`a3_fallback.py`).** Offline: `python3 a3_fallback.py fresh15_baseline_results.json fresh15_a3_results.json` prints plain, raw pipeline and pipeline-with-fallback side by side (fresh15: 13/15, 11/15, 13/15; on the 11 flagged rows the pipeline is right 7/11 and plain 9/11). Report raw and fallback separately.
- Prompt version is now a4.2, so old caches are not reused for translation.
- Not fixed: new_6 (missing inference), new_8 (trigger mismatch), new_20 ("whether or not so identified" implies no marking duty).

## Held-out result (10 Dec 2026): 45 rows never used for tuning (`held45.json`, files in `docs/held45_*`)
| | Correct |
|---|---|
| Plain GPT-4o | 39/45 (87%) |
| Pipeline (small pieces, raw) | 29/45 (64%): Entailment 9/15, Contradiction 5/15, NotMentioned 15/15 |
| Pipeline + flag fallback | 33/45 (73%) |
- Pieces labels equal the whole-run labels on 44/45 rows. No ONA dropped-statement or crash flags.
- When the pipeline commits to Entailment/Contradiction it is right 14/16 times. 14 of its 16 errors are missed connections (it answers NotMentioned because the aligner found nothing related).
- One claim type, "All Confidential Information shall be expressly identified by the Disclosing Party", is 8 of the 45 rows and 8 of the 16 errors (pipeline 0/8, plain 7/8). Without it: pipeline 29/37, plain 32/37.
- The flag fallback helps less than on fresh15 because 6 of the errors raised no flag.
- The "only for" repair worked on its target row (new_57, Entailment).
- Translation check of the 17 pieces that reached ONA (`docs/held45_translation_check.xlsx`, first pass by an AI reader, to be confirmed by a human): 8 right, 7 partly (meaning for the claim intact), 2 wrong (new_47 exception reversed, new_52 ban turned into a permission). Both wrong pieces belong to the two rows where the pipeline answered with a wrong or missing verdict despite finding a clause. A second pass that also read the Narsese (`docs/held45_translation_errors.xlsx`, 15 findings) found: names that hide the decisive word (new_11, new_46), conditions of the claim not linked to the contract's conditions (new_45), duplicated conjunctions (new_28), and that 6 of 17 verdicts exist only because the contract's own conditions are assumed true. Removing the line that asserts the claim directly changes no verdict.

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

## Narsese-layer fixes of 10 Dec 2026 (second round)

Found by hand-checking the held-out translations (see `docs/held45_translation_errors.xlsx`). All are deterministic code fixes in `a3_core.py` / `a3_pieces.py`:

- Duplicated conjunction parts are written once (`(A && A)` -> `A`), in `nest` and `conj_tree`.
- Filler words (extent, may, shall, ...) are not used as names; colliding names are shortened by first word + last words, not by a number.
- Carve-out polarity: an exception that starts with "without" becomes a condition; a condition/exception whose text lost a negation word of the quote moves to the other side; "is not entitled to", "may not", "no right" force a prohibition.
- Lenient mode no longer assumes a combined exception is both true (its parts hold) and false.

Checks: hand-translated 17-row set 14/17 before and after (pieces label = whole label 17/17); replay of the 45 saved held-out translations: no verdict changed. new_47 and new_52 now carry a faithful Narsese statement, but their verdict only changes after a live run (the aligner must see the new text).
**These fixes were derived from held-out failures, so the held-out set is no longer a clean test for them; the numbers in the "Held-out result" section are the clean "before-fix" numbers.**

Naming and noise fixes (same day): long names keep their meaning (filler words such as Some/Of/The dropped first, then first + last words; a combined atom keeps every component: `ReceivingParty_UniversityExpressWrittenConsentAndFullComplianceWithPrivacyLaws`); list words such as "Additionally" / "including" no longer sit inside the rules (they stay in the details layer). A "without ..." carve-out stays an exception when its atom names the presence (`UNLESS [the written authorization]`), and becomes a condition only when the atom names the absence (`WithoutConsent`).
Not changed on purpose: hand-written gold translations (ret_41 verb, ret_10/ret_45 alignment) and the lenient-mode assumption that turns "except in connection with the Transaction" into a permission (ret_20, ret_59).


## Clean test set and translation checks (10 Dec 2026, third round)

* `build_fresh45.py` builds `fresh45.json`: 45 rows (15 Entailment, 15 Contradiction, 15 NotMentioned) from 32 ContractNLI test documents that no earlier
  set, gold file or development example used (checked by document id and by evidence text). All 17 claim types occur; at most 2 rows per document and 3 per claim type.
  Run it exactly once on the final code. Do not change the code after looking at its results and then report the same numbers as clean.
* New checker rules (`a3_core.list_and_qualifier_audit`, prompt rules 12 and 13): `unsplit_list` (a list like "whether oral, written or electronic" must be
  one item per member) and `qualifier_dropped` ("to the extent ...", "without breach of ..." must be carried by some field). Both feed the existing repair step.
  They raise 0 false alarms on the 17 development rows. They are untested on a live model until the clean run.
* `make_human_check.py` writes `<set>_human_check.xlsx`: every statement (quote next to read-back), every piece, every claim without a piece, with Right/Partly/Wrong
  columns for a HUMAN, and a Summary sheet whose formulas give the faithfulness percentage.
* Offline checks after these changes: gold regression 14/17 and pieces == whole on 17/17; replay of the 45 saved held-out translations: 0 verdict changes.

## Translation fixes after the clean run (10 Dec 2026, fourth round)

The clean run (`fresh45`) scored 27/45. Its translation faults, and what was changed (all deterministic, no prompt change, nothing hand-edited in the data):
* **Echoed carve-out permissions** (`drop_carveout_echo`): the AI's second look wrote "inferred permission" statements that only repeat a sibling prohibition's
  exception ("shall not disclose ... without approval" -> "MAY disclose"). The compiler already derives that permission itself (and deliberately derives none for
  consent-like exceptions), so the copy is redundant and could be wrong: in clean_20 it carried the prohibition's condition, so the act became permitted whenever
  the condition held. These copies are now removed before checking; the raw translation still shows them.
* **'may' filed as a prohibition** (`fix_may_prohibition`): "except that counsel MAY, on notice, retain a copy" is a permission.
* **"use it only for X" read as the opposite**: the meaning was already compiled correctly (every other use forbidden), but the English read-back said
  "MUST NOT use ... only for X", which the independent reviewer rightly called reversed. The read-back now says "MAY ONLY (every other use is forbidden)".
* Replay of the 45 clean-run translations: 6 rows changed translation, 0 right answers lost; clean_20 no longer returns a wrong Entailment from a wrong permission.
  Gold regression unchanged (14/17, pieces == whole on 17/17).
* NOT fixed: "shall not be obliged to return" is still turned into a permission to return (wrong direction; needs a 'not obligated' predicate);
  a relative clause "reports prepared by the Receiving Party" can still become a spurious act (clean_11); aligner strictness (clean_12/14) is a separate step.

## Round 5: survival and conflict fixes (a3_core.py)

Found from the fresh30 / fresh45 / held45 runs, so those sets are NO LONGER clean for these fixes.

1. Survival claims: `transfers()` now returns True for a "survival" claim when the aligner says same / kind_of / broader (some obligation survives).
2. Conflicts: the "conflicts" branch of `_conclusion` could never fire (it was gated on `_live`, always False for conflicts). It now denies the claim for these pairs only: Obligated-vs-claimed Permitted, Prohibited-vs-claimed Permitted, Permitted-vs-claimed Prohibited.
3. A specific permission that reaches the claim ("may retain one copy") overrides the general conflict, so the knowledge base does not contradict itself.
4. A permission whose wording is "shall not / must not / may not" is turned into a prohibition (but "shall not apply" and "does not include" stay permissions).
5. `drop_carveout_echo` also drops an inferred carve-out echo when its quote overlaps the sibling prohibition's quote.

Offline checks (saved translations replayed, old alignment reused):
- Gold regression: 14/17, pieces == whole on 17/17 (unchanged).
- fresh30 20 -> 23/30, fresh45 27 -> 30/45, held45 29 -> 32/45. No previously correct row lost.
- These are replays on sets used to find the bugs, so they are NOT a fair estimate. A fair number needs a live run on unseen documents.
- Not fixed: definition-vs-duty claims, a too-strict aligner, "not obliged to" read as a permission, relative-clause acts.

## Round 6: scope rule for "must be marked / expressly identified" claims (a3_scope.py)

Problem: the claim is a duty ("All Confidential Information shall be expressly identified"), but the contract answers it through its
DEFINITION of Confidential Information, so a duty-shaped query never met a definition-shaped statement in ONA.

Rule (plain text, deterministic, no AI): used ONLY when the claim is about marking AND ONA returned NotMentioned. It reads the quotes of the translated statements.
- marking NOT needed -> Contradiction: "irrespective of whether marked", "failure to mark shall not affect", or marking is only one OR-alternative.
- marking required   -> Entailment: the definition covers only information that is marked / identified as confidential, with no alternative.
- anything else      -> no answer (left as NotMentioned). A broad definition with no marking wording is deliberately NOT answered (right 4 times in 26 on raw test/dev).
The verdict comes with a `scope_rule` field and a `scope_rule` flag naming the text it relied on, so it is checkable. It is NOT produced by ONA, and the report must say so.

Offline checks:
- Gold regression: 14/17, pieces == whole 17/17 (unchanged).
- Saved runs, rule applied to rows that were NotMentioned: fresh30 23 -> 25/30, held45 29 -> 34/45, fresh15 8 -> 9/15, fresh45 27 -> 27/45. No right answer lost.
- Raw ContractNLI test+dev contracts, rule alone on sentences that define Confidential Information: fires on 32, right on 23 (72%). Gold labels on mixed definitions
  ("marked OR labelled ...") are themselves inconsistent, which caps what any rule can get.
- Tuned while looking at these sets, so none of these numbers is a clean estimate. Only a live run on unseen documents is.
- Narrow by design: covers 1 of 17 claim types.

Ablation switch: `export A3_NO_SCOPE=1` turns the scope rule off (run the same set with and without it and report BOTH numbers). `unset A3_NO_SCOPE` turns it back on.

## Round 7: back-translation check and exception/term fixes (steps 1-2)

New `a3_backtrans.py`: Narsese -> English using ONLY the Narsese lines and a documented ontology (modality words, role names, slot names).
It never sees the contract sentence or the AI's form. `verify(source, lines)` then compares the sentence with that English in BOTH directions:
missing meaning, added meaning, reversed meaning (modality, exception, only, whether-or-not), lost numbers/time anchors, unsupported assumed facts, unmapped actors.
Plain code, no AI. It is a CHECK, not a proof: it was calibrated while looking at the human-marked fresh30 sheet, so its agreement with those marks is optimistic.

Compiler fixes (a3_core.py), generic, no sentence-specific rules:
1. The "OtherThan" marker test treated any term starting with "Excl" as already marked, so "ExclusivePurpose" lost the "other than" in "any purpose other than the exclusive purpose of ...". It now tests whole marker words only.
2. `restore_slot_terms`: a slot label that drops content words of its own text is rebuilt from that text (short slots only, an existing OtherThan/Not marker is kept). Long clauses are left alone and flagged.
3. Ligature letters (fi, fl, ...) are normalised (NFKC) in `tokens()`, so "Confidential" no longer becomes "con dential".

Checks: gold regression 14/17 (pieces == whole 17/17); ONA accepted all 71 compiled statements before and after; reasoning replays identical before/after on fresh30, fresh45, held45.
Tools: /tmp-free: `eval_translation.py`-style evaluation is reproduced by `make_human_check.py` + `a3_backtrans.verify`.

## Round 8 (v11): structured semantic decomposition

What changed
- `a3_decompose.py` (new): deterministic decomposer. Slot/object values become explicit structure `(*, OP, X)` with OP in OtherThan, Except, AnyOf, AllOf, Not, WhetherOrNot, Some/Any/All/Each/No, Qualified, Act, Duration, Period, Within, From, After, Before, Until, Upon, During, Immediately, AtAnyTime.
- The act tuple carries a SHORT readable handle (e.g. `purpose_OtherThanEvaluating`); a separate small line defines it: `<handle <-> (*, OtherThan, ...)>.` (writing the structure inline exceeded ONA's term-size limit).
- A structure is emitted ONLY when the decomposition is complete. Otherwise the slot is flagged PARTIAL and the old label stays; nothing misleading is approximated.
- Facts/definitions are compiled (pred `Fact`), never asserted as claim conclusions.
- Invented verbs are rejected (`unsupported act`). A condition/exception that sits in a DIFFERENT SENTENCE of the passage than its statement is kept as context only (`condition_context_check`, sentence level, needs the passage).
- Back-translator reads only the Narsese + documented ontology (incl. definition lines). The verifier now separates lexical coverage from scope-aware semantic checks (other-than/except operand, whether-or-not, unless, durations, time relations, some/any, and/or list operator, undefined handles, added exceptions).
- Statement status: COMPILED / PARTIAL / UNSUPPORTED / NOT_TRANSLATED. The ONA test assumptions are listed separately from the translation.

Tests (no API key needed)
- `python3 a3_pattern_tests.py` : 11 correct forms must verify PASS and be accepted by live ONA; 15 mutations (modality flip, OtherThan removed, definition deleted, AnyOf<->AllOf, duration number/unit, After->Before, All->Some) must FAIL. Result: 11/11 and 15/15 (a lexical-only check catches 7/15). Note: the verifier was fixed after this suite exposed gaps, so it is a development suite, not an independent test.
- Gold regression: `python3 a3_short_run.py eval17.json --translator gold --pieces` -> 14/17, pieces == whole on 17/17.
- Evaluation: `python3 tools_old/eval2.py CODE_DIR RESULTS.json HUMAN.xlsx OUT.json`, then `python3 tools_old/make_report2.py CODE_DIR OLD.json NEW.json OUT.xlsx`.

Limits
- Pattern-based decomposer; many long slot texts stay PARTIAL (flagged). fresh30/fresh45/held45 are no longer clean test sets.
- Prompt rules against invented actors/permissions are NOT added (cannot be tested without an API key); the code-side guard is.
- Old human marks apply to the OLD translations and were never edited; changed rows need new marks.

## Round 9 (v12): recursive statement representation (response to the independent code review)

Review findings and what changed (re-run them with `python3 finding_demos.py CODE_DIR`; v11 vs v12 side by side is in the workbook, sheet "Review findings")
1. Role swap passed -> `role_positions()` reads who ACTS / RECEIVES / is the SOURCE / OWNS from the grammar of the contract sentence AND of the read-back, and compares them (actor_role_error, recipient_role_error, source_role_error, ownership_error).
2. Deleted quantifier passed -> `quantifier_checks()`: every all/any/each/every/some/no of the sentence must still stand in front of its noun in the read-back (deletion AND substitution).
3. promptly = immediately = without undue delay -> three operators: Promptly, Immediately, WithoutUndueDelay (+ AsSoonAsPracticable).
4. Time anchor cut by regex -> `_anchor()` accepts the AgreementDate shorthand only on a FULL match; longer anchors are parsed as noun phrases, so `the date of the termination of this Agreement` stays `(*, Of, (*, Date, (*, Of, (*, Termination, Agreement))))`.
5. Definition items and statement-level details were opaque labels -> they go through the same recursive decomposer (`item_...`, `scope_...` handles + definition lines).
6. `return or destroy` became two duties -> `derive_act_op()` reads the connectors between the verbs in the SENTENCE; an obligation with alternatives is ONE group term `<(*, Role, acts_AnyOfReturnDestroy) --> Obligated>` with members `(*, Act, ...)`. Mixed and/or is flagged, not guessed.
7. `[to: receiving party]` read-back -> natural English ("... must disclose the confidential information to the disclosing party within 30 days after the agreement date.").

Recursive representation
- Noun phrases carry their relations as operators: Of, To, By, For, With, In, On, Under, About, OwnedBy (`its employees` -> `(*, OwnedBy, (*, Employees, ReceivingParty))`; a pronoun with more than one possible owner is flagged, not guessed).
- Long nested structures are written as several SMALL definition lines (ONA silently drops long terms): `split_defs`.
- Necessary vs sufficient conditions: `if C` -> `<C ==> S>`; `only if C` -> `<S ==> C>` plus the contrapositive `<(--, C) ==> (--, S)>`, and S is NOT asserted without C; `if and only if` -> both.
- Lists distribute into one fact per member only where that is logically valid (may A or B => may A, may B; must not A or B; must A and B).

Tests (no API key needed)
- `a3_pattern_tests.py`: 19 correct forms must verify PASS and be accepted by live ONA; 31 mutations (modality flip, actor/recipient swap, deleted quantifier, removed qualifier, AnyOf<->AllOf at list and at ACTION level, 'or' acts compiled as independent duties, changed ownership, time anchor cut, duration changed, Promptly->Immediately, necessary<->sufficient reversal ...) must FAIL. Full verifier 31/31; lexical-only baseline 16/31. Development suite (the verifier was fixed after it exposed gaps).
- `a3_reasoning_tests.py`: 22 LIVE ONA derivation tests (sufficient / necessary / iff conditions, either-or duty, distribution, handle <-> structure, role swap, owner change, axioms). Finding: NARS answers a question by weak ABDUCTION too (a permission "abduces" a duty with f=1.0, c~0.45) and labels used frequency only; set `A3_MIN_CONF=0.5` to ignore answers below that confidence (default 0 = unchanged behaviour).
- Pure vs hybrid reasoning: see the workbook Summary (ONA+alignment+assumed facts / without assumed facts / with the text scope rule / with the confidence floor).

Fresh end-to-end run on UNSEEN sentences (needs YOUR key; I could not run it)
    export OPENAI_API_KEY=...            # typed by you, never pasted
    python3 a3_fresh_eval.py fresh_sentences_v12.json fresh_v12_out.xlsx --model gpt-4o
  36 sentences written by Claude (not ContractNLI), each with an independent facet checklist. `--mock` only smoke-tests the script offline.
Extraction prompt: rules 14-18 (several acts / never invent / who does what to whom / condition type / exact quantifiers and time words), PROMPT_VERSION a5.0. Untested live.

Reasoning-time input (disclosed)
- `K.reasoning_lines()`: a `<handle <-> structure>` definition line is given to ONA only when its handle or structure also occurs in the claim. Measured on one 88-line definition: seven definition lines made ONA lose a derivation the same knowledge base makes without them (ONA working memory, not logic). The translation and the workbook keep every definition line.
- Confidence floor `A3_MIN_CONF` (default 0 = off): see the abduction finding above.
- Pure vs hybrid, as reported in the workbook: (a) ONA + claim alignment, no assumed facts (`A3_STRICT=1` in replay_any.py); (b) + assumed condition facts (lenient mode); (c) + the text scope rule `a3_scope.py` (outside ONA); (d) with the confidence floor. Claim alignment (same / kind_of / broader / outside / conflicts) is always a non-ONA input.

Known limits (v12)
- The decomposer is deterministic and pattern-based: clauses it cannot decompose completely are flagged PARTIAL (never approximated). Infinitive clauses ("to keep ..."), relative clauses, parentheticals, 'A, B and C as necessary' and pronouns with more than one possible owner are flagged.
- Distribution of lists into per-member facts and group terms for either/or duties are generated by code; alignment of those new units to a claim is made by the aligner (not tested live: no API key).

## Round 10 (v13 patch): fixes from the first live fresh run (36 unseen sentences)
Checker false alarms fixed: 'disclosing'/'receiving' as VERBS no longer count as party names; 'Recipient/Discloser' = the party roles; CamelCase condition atoms are split before matching an 'unless' clause; 'neither party shall' = negative; 'only/solely ... other than' with 'shall' is not 'reversed'; 'Nothing in this Agreement shall prevent' = permission; 'to the extent' is a condition cue; 'each party' = both roles; renderer: 'in any manner other than X', 'any third party', 'X other than Y'.
New real checks: 'not obliged to' (absence of a duty) must not become 'must not'; the code now marks such a statement UNSUPPORTED instead of compiling a ban.
Prompt a5.1 rules 19-21 (not obliged; survival keeps its period; time anchors are not conditions): untested live.

## Round 11 (v14): representation, oracle experiment, frozen held-out evaluation
**One command:** `bash reproduce_all.sh [model]` (offline suites always; the API-dependent held-out evaluation when `OPENAI_API_KEY` is set).
New representation (documented in `ONTOLOGY.md`): conditions as clause structures `(*, Cond, subject, verb, object, modifiers)`; event anchors `(*, Event, (*, Act, Receiving, ...))`;
comparatives `AtLeastAs/AtMostAs/EquallyAs`; reduced relative clauses `Which`; infinitive complements `ToDo`; survival with an explicit subject; `NotObligated` (absence of a duty, axiom AX6);
the counterparty `OtherParty` (resolved to the opposite role); statement-level details shared by 3+ units written once as a `Context` handle (shorter lines, same meaning).
New checks: `a3_oracle.py` (compiler capability with correct hand-written extractions: 13/13, 21/21 structure mutations detected), `a3_independence_test.py` (the translator receives only the
contract text; the contract KB is byte-identical across claims), `a3_pieces_test.py` (pieces lose no line; pieces label = whole label), `a3_holdout_eval.py` (six systems on identical claims,
accuracy / macro-F1 / per-class P,R,F1 / confusion matrices, Narsese size, depth, opaque atoms, unsupported counts, empty human columns), `a3_run.verifier_flags` (the back-translation verifier now feeds
the LLM repair step with precise problems). Held-out set: `build_fresh45.py` (document-level split; documents used by ANY development file are excluded) -> `holdout_v14.json` (gold-span evidence) and
`holdout_v14_retrieved.json` (retrieved spans, no gold). Prompt version a6.0 (UNTESTED live).


## Round 12 (v15): translation quality only (14 Dec 2026)

Goal set by the author: accurate, lossless, concise, claim-independent translation. Outperforming the plain LLM is NOT a goal.
Trigger: the frozen v14 held-out run gave only 6 of 157 automatic PASS. v14 is preserved unchanged in `releases/frozen_v14.zip` and `results_v14/`.

* **Method.** The saved extraction frames of the v14 held-out run were re-run through the v15 validator, compiler and checker (`a3_translation_replay.py`), so differences come only from code, not from a different LLM answer. 20 statements were audited by hand (`workbooks/translation_v15_evaluation.xlsx`, sheet *Audit (AI review)*; AI review, not human annotation; the author's marks on it are in `review/translation_v15_audit_checked.xlsx`).
* **Findings.** Most failures are genuine, not verifier errors: glued labels that dropped words, undefined handles, lines longer than ONA's 128-slot limit (silently dropped), `six (6) months` blocking the time parser, `their` resolved to the wrong party, invented statements, and extraction faults (definitions, carve-outs, nominal phrases). Verifier false alarms were real but smaller: exceptions of the same sentence that lie after the quote, and modal/discourse words.
* **Fixes (generic, no per-row rules).** Defined word lists (`Words`/`Seq`) instead of glued labels; split action-group definitions; numeral parentheses; `up to N ... after`; never guess `their`; inferred non-modal statements removed and recorded as unsupported; checker compares with the quote plus the carried spans found in the passage; modal/discourse lexicon.
* **Result on identical extractions.** automatic PASS 6 -> 12; PARTIAL 2 -> 17; opaque atoms of 3+ words 47 -> 4; lines above 128 slots 3 -> 0; undefined handles 15 -> 3; relationship faults reported 89 -> 64 statements. 119 of 150 statements are still reported as semantic loss/error and are labelled UNSUPPORTED until a person reviews them.
* **Regression.** pattern 19/19 and 32/32, reasoning 31/31, oracle 13/13 and 21/21, claim independence 86/86, pieces 0 lost lines, gold 14/17 (pieces 13/17): all unchanged.
* **Not done.** No new LLM extraction (no key here): prompt a6.0 rules and extraction-stage faults are untouched. The 57 held-out claims are now a development set. A NEW untouched sample must be built and run: `EXCLUDE_HELDOUT=1 python3 build_fresh45.py test.json dev.json holdout_v15.json 20 ho15` then `python3 a3_holdout_eval.py --model gpt-4o --data holdout_v15.json --out holdout_v15_results`.
