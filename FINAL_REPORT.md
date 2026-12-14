# Final experimental report (v14)

**Objective.** Translate ContractNLI NDA text into accurate, lossless, concise, claim-independent Narsese, let ONA classify claims (Entailment / Contradiction / NotMentioned), and compare with a plain-LLM baseline.

**Honesty box.** (1) Automatic verifier PASS is *not* human-verified accuracy; all human columns are empty and the user's earlier marks (8 Yes / 106 No on v8/v10-era translations) are untouched. (2) fresh30, fresh45, held45 and the 36 fresh sentences are *development* sets (errors were found and fixed on them); the 36 sentences, their facet lists, the gold translations and the 17 fixed claim translations were written by Claude. (3) The held-out evaluation is built and frozen but **not run** here (it needs the user's API key): no held-out number exists yet. (4) Assumed facts are reasoning assumptions, not contract content.

## 1. Where did each remaining failure come from?
See workbook sheet *Failure attribution* (23 entries). Summary of stages: extraction (the AI form is incomplete or invents a verb), representation (the Narsese had no formal way to say it), compilation (decomposer bugs), verification (the checker raised false alarms), ONA reasoning (weak abduction; commonsense), dataset (evidence/label problems). Most failures of the two live fresh runs were representation or verification problems, not ONA.

## 2. Oracle experiment (compiler capability independent of the LLM)
Hand-written *correct* extractions of the failing sentences go through the unchanged validate -> compile -> back-translate -> verify -> live ONA path: **13/13 pass** (the first run of this experiment, before the representation changes of this round, passed 5/12; part of those failures were mistakes in my own hand-written forms, which I corrected, so 5/12 is not a clean before-number). Mutating these Narsese lines (quantifier, comparative, event relation, source party, duration, necessary/sufficient, owner, counterparty...) is detected 21/21 times. So every error class in the request (lost quantifiers, qualifiers, survival periods, temporal relations, comparatives, purpose clauses, absence of obligation) is now *expressible and checkable*; whether the LLM extracts it is what the live run measures.

## 3. Representation and size (same 90 saved fresh30 statements, same current verifier for every version)

| version | compiled | partial (flagged) | not translated | ONA accepted | auto PASS | definition lines | mean line chars | max line chars |
|---|---|---|---|---|---|---|---|---|
| v10 | 71 | 0 | 19 | 71 | 12 | 0 | 115 | 322 |
| v11 | 55 | 34 | 1 | 89 | 12 | 25 | 111 | 322 |
| v12 | 55 | 34 | 1 | 89 | 11 | 88 | 109 | 322 |
| v14 | 59 | 30 | 1 | 89 | 14 | 130 | 104 | 322 |

Previously passing statements stay passing: 11/11 (v12 -> v14). 8 statements carry an old human 'yes'; they are listed in the workbook, never edited. The saved extractions are the OLD AI outputs, so most FAIL verdicts are extraction errors that only a new live extraction can change. Size changes: statement-level details shared by 3+ units are written once as a *Context* handle (shorter lines, nothing lost); conditions become clause structures with short handles. The longest remaining lines are long AND/OR condition lists inside one rule; every line is below the 128-slot ONA limit (checked).

## 4. The three remaining gold-regression failures (14/17)

* **ret_10** (gold Entailment, system NotMentioned): ONA reasoning / world knowledge (not translation). The sentence is translated faithfully. The Entailment label needs a commonsense step ('held for the SOLE benefit of the Disclosing Party' => 'no right is granted to the Receiving Party') that no statement or axiom of the ontology provides. The aligner correctly calls the statement 'unrelated' to the claim's act. Not changed: adding a rule written for this row would be tuning.
* **ret_45** (gold Entailment, system NotMentioned): dataset / evidence mismatch (not translation). The evidence supplied for this row never mentions independent development. The ContractNLI annotation rests on other spans of the same document, so from the supplied text 'NotMentioned' is the correct output. Not changed.
* **ret_59** (gold Contradiction, system Entailment): label disagreement (translation and reasoning are consistent). A ban with the exception 'except in connection with the Transaction' leaves copying permitted in that circumstance, so 'some copies in some circumstances' IS supported by the text as supplied; the dataset label is Contradiction. The translation records the exception and the system's answer follows from it. Not changed (gold labels are never edited to raise a score).

None is a translation error, none was tuned. With the new default confidence floor the *pieces* mode scores 13/17 (one row's derivation chain spans two statements and a single piece yields only a weak answer): see limitations.

## 5. Claim independence and small pieces
`a3_independence_test.py`: the contract-translation functions receive the contract text only (checked statically; `process()` now passes `{id, evidence}` and nothing else) and the knowledge base compiled from the same statements is byte-identical across different claims (86/86 rows). Claim-dependent stages, all after translation and all logged: evidence retrieval, the LLM alignment label, the bridge rules built from it (about 17% of lines), piece selection, the external scope rule. `a3_pieces_test.py`: the pieces lose no translated line (0/45 rows) and the saved piece labels equal the whole-KB labels on 45/45 rows (before the confidence floor).

## 6. Systems compared on the same claims (DEVELOPMENT sets only, replayed offline from saved extractions and alignments)

### held45 (n=45, not a clean test set)

| system | accuracy | macro F1 | Ent P/R | Con P/R | NM P/R |
|---|---|---|---|---|---|
| P0 plain LLM | 87% | 0.87 | 0.92/0.80 | 0.78/0.93 | 0.93/0.87 |
| P1 native ONA | 42% | 0.32 | 0.00/0.00 | 1.00/0.27 | 0.37/1.00 |
| P2 ONA + claim alignment | 58% | 0.56 | 1.00/0.40 | 1.00/0.33 | 0.44/1.00 |
| P3 + assumed facts | 71% | 0.71 | 1.00/0.60 | 1.00/0.53 | 0.54/1.00 |
| P4 + external scope rule | 69% | 0.69 | 1.00/0.47 | 1.00/0.60 | 0.52/1.00 |
| P5 complete hybrid | 82% | 0.83 | 1.00/0.67 | 1.00/0.80 | 0.65/1.00 |
| pieces (small pieces, hybrid config) | 82% | 0.83 | 1.00/0.67 | 1.00/0.80 | 0.65/1.00 |

Confusion matrices (rows = gold, columns = predicted Ent/Con/NM) are in the workbook.

### fresh30 (n=30, not a clean test set)

| system | accuracy | macro F1 | Ent P/R | Con P/R | NM P/R |
|---|---|---|---|---|---|
| P0 plain LLM | 80% | 0.81 | 0.64/0.90 | 1.00/0.70 | 0.89/0.80 |
| P1 native ONA | 47% | 0.40 | 0.50/0.10 | 1.00/0.30 | 0.40/1.00 |
| P2 ONA + claim alignment | 67% | 0.66 | 0.80/0.40 | 1.00/0.60 | 0.53/1.00 |
| P3 + assumed facts | 77% | 0.77 | 0.86/0.60 | 1.00/0.70 | 0.62/1.00 |
| P4 + external scope rule | 73% | 0.73 | 0.83/0.50 | 1.00/0.70 | 0.59/1.00 |
| P5 complete hybrid | 83% | 0.83 | 0.88/0.70 | 1.00/0.80 | 0.71/1.00 |
| pieces (small pieces, hybrid config) | 83% | 0.83 | 0.88/0.70 | 1.00/0.80 | 0.71/1.00 |

Confusion matrices (rows = gold, columns = predicted Ent/Con/NM) are in the workbook.

### Translation quality of the saved extractions recompiled with v14 (automatic measures; NOT human-verified)

| measure | held45 | fresh30 |
|---|---|---|
| statements | 113 | 89 |
| AUTOMATIC verifier PASS (not human-verified) | 4/113 | 14/89 |
| PARTIAL (honestly flagged) | 39 | 30 |
| NOT_TRANSLATED / unsupported | 1 | 0 |
| Narsese syntax valid (live ONA accepted, nothing dropped) | 112/113 | 89/89 |
| mean lexical coverage (words of the contract sentence found in the read-back) | 0.628 | 0.704 |
| mean line length (chars) | 117.3 | 109.6 |
| max line length (chars) | 302 | 322 |
| mean nesting depth | 3.04 | 3.06 |
| max nesting depth | 6 | 6 |
| max ONA slots of one line (limit 128) | 127 | 127 |
| Narsese lines that do not parse (invalid syntax) | 0 | 0 |
| definition lines (relations kept outside atoms) | 180 | 130 |
| opaque undefined atoms with 3+ words | 31 | 23 |
| opaque undefined atoms with 4+ words | 18 | 14 |
| statements with a logical-relationship error flagged by the verifier (role/quantifier/condition/group/time/ownership/modality) | 77 | 45 |

These statements come from OLD AI extractions: the relationship-error counts are mostly extraction errors the new prompt/closed loop must fix. One held45 line is not accepted by ONA and the longest line uses 127 of 128 ONA slots; both are open items.

P1 native ONA = LLM-free ontology matching; P2 adds the LLM alignment; P3 adds assumed facts (not contract content); P4 adds the external scope rule; P5 = all of them. The plain LLM scores higher than every ONA configuration on these development sets; the ONA value is the explicit, checkable Narsese and the audit trail.

## 7. Held-out evaluation (frozen, pending the API run)
`holdout_v14.json` (gold-span evidence, 57 claims) and `holdout_v14_retrieved.json` (same claims, evidence = top-3 retrieved spans, no gold): 28 test documents never used in any development file (document-level split; `FROZEN.json` records file hashes). One command: `bash reproduce_all.sh` (or `python3 a3_holdout_eval.py --model gpt-4o`). It reports for every system accuracy, macro-F1, per-class precision/recall/F1 and confusion matrices, plus faithfulness (automatic), coverage, syntax validity, relationship-error counts, line length, nesting depth, opaque atoms, unsupported statements, and empty human columns.

## 8. Live fresh extraction on 36 unseen sentences (two runs of the user)
Run 1 (prompt a5.0): auto PASS 20 then 27 when the same saved Narsese is re-judged by the v14 checker (checker false alarms removed). Run 2 (prompt a5.1): 25 then 26. The raw extraction JSON was not saved, so v14 compilation could not be replayed on it; v14 is measured by the oracle and by the next live run.

## 9. Remaining limitations
* **The extraction prompt a6.0 is untested live.** Rules 19-24 (no_duty, survival period, time anchors, conditions as clauses, other party, comparatives) have only been exercised with hand-written (oracle) forms. Whether the LLM follows them is measured only by the live run in reproduce_all.sh.
* **Held-out result not available yet.** The held-out set (57 claims, 28 documents) is built and frozen, but the API-dependent evaluation needs the user's key. No held-out number is claimed anywhere in this package.
* **Automatic verifier PASS is not human accuracy.** The back-translation verifier is code written by the same author as the compiler. The human columns (yellow) are empty; the user's earlier marks (8 Yes / 106 No) apply to the OLD v8/v10-era translations and are shown read-only.
* **Development sets are not clean.** fresh30, fresh45, held45 and the 36 fresh sentences were used to find and fix errors. The 36 sentences and their facet checklists were written by Claude, not taken from ContractNLI; gold translations and hypothesis frames were also written by Claude.
* **Pattern-based decomposer.** The decomposer parses the English of each slot with rules; it flags (PARTIAL) what it cannot decompose completely instead of approximating, so coverage depends on the patterns it knows. Participle-before-preposition is read as a reduced relative clause ('information stored in X'), which can be wrong for an active verb.
* **Claim-dependent reasoning stage.** Evidence retrieval, the LLM alignment, bridge rules, piece selection and the a3_scope rule depend on the claim. They are reported separately and never counted as translation. Assumed facts (lenient mode) are not contract content.
* **Native ONA is weak.** With only the ontology-native relation (no LLM alignment) most claims come out NotMentioned; the alignment step carries most of the matching work.
* **Plain LLM baseline is strong on this protocol.** On the development sets the plain LLM scores above the NARS pipeline; the pipeline's value is the explicit, checkable Narsese and the audit trail, not (yet) higher accuracy.
* **Three gold-regression failures are not translation errors.** ret_10 needs commonsense, ret_45's evidence does not contain the answer, ret_59's label disagrees with the text. They were analysed, not tuned.
* **ONA specifics.** The patched ONA build has a 128-slot term limit; lines longer than that are dropped silently (the runner checks and flags it). NARS abduction can give a weak answer from a permission; a confidence floor (A3_MIN_CONF) is available but off by default.

## 10. Reproduce
`bash reproduce_all.sh [model]` (needs `ONA_PATH`; `OPENAI_API_KEY` only for the last step). Files: see README.md and ONTOLOGY.md.