# Narsese ontology used by the pipeline (v14)

Everything the translator writes is built from the pieces below. A reader who knows Narsese needs only this page to read a knowledge base; the
back-translator (`a3_backtrans.py`) reads the SAME pieces to produce English **from the Narsese alone**.

## 1. Statements (one line per act, claim-independent)
| Contract meaning | Narsese |
|---|---|
| duty | `<ACT --> Obligated>.` |
| ban | `<ACT --> Prohibited>.` |
| permission | `<ACT --> Permitted>.` |
| **absence of a duty** ("shall not be obliged to X") | `<ACT --> NotObligated>.` (AX6: not obligated ⇒ not `Obligated`; it is neither a ban nor a permission) |
| definition includes / excludes | `<(*, Role, item_X) --> Includes>.` / `Excludes` |
| obligations survive | `<(*, Role, survive, subject_S, time_T) --> Survives>.` (S = what survives) |
| a plain stated fact | `<ACT --> Fact>.` |

`ACT` = `(*, (*, Role, verb), (*, object_O, recipient_R, purpose_P, manner_M, time_T, place_L, source_S))`. ONA reads two parts per compound, so every tuple is a balanced pair tree.
Roles: `ReceivingParty`, `DisclosingParty`, `BothParties` (expanded into one statement per party), `Agreement`, `ConfidentialInfo`, `Obligations`, `ThirdParty`, `Other`.
`OtherParty` = the counterparty of the acting role (resolved to `DisclosingParty`/`ReceivingParty` when the acting role is known).

## 2. Conditions
* sufficient (default, "if/when/provided that"): `<<Role_C --> Holds> ==> <ACT --> Obligated>>.`
* necessary ("only if", "solely when"): `<<ACT --> P> ==> <Role_C --> Holds>>.` plus the contrapositive `<(--, <Role_C --> Holds>) ==> (--, <ACT --> P>)>.` (the act is NOT asserted without C)
* "if and only if": both. "unless C": `(--, <Role_C --> Holds>)` as the condition. Several conditions: `(&&, ...)`, `(||, ...)`.
* **A condition is a clause, not an opaque atom**: `<Role_C <-> (*, Cond, subject, VerbWords, object, modifiers...)>.`

## 3. Structured values `(*, OP, X)` (what used to be glued into labels)
| OP | meaning | OP | meaning |
|---|---|---|---|
| `OtherThan X` | any value except X | `Except (Y, X)` | Y other than X |
| `AnyOf (a,b)` / `AllOf (a,b)` | one of / all of the members | `Not X`, `WhetherOrNot X` | negation, "whether or not" |
| `Some / Any / All / Each / No X` | quantifier on X | `Qualified (adj, X)` | X with a restricting qualifier ("sole purpose") |
| `Act (verb, obj…)` | an act used as a value ("the act of evaluating X") | `ToDo (X, Act)` | "X to do Act" (require X to return …) |
| `Event (Act …)` | a gerund clause as a time anchor ("receiving a written request from X") | `Which (X, Act)` | reduced relative clause ("information *stored in* backups") |
| `Of / To / By / For / With / In / On / Under / About (a, b)` | prepositional relation | `OwnedBy (X, owner)` | possessive: X belongs to owner |
| `Comparison (X, rel)` with `AtLeastAs / AtMostAs / EquallyAs (Adj, Y)` | "obligations at least as protective as Y" | `NonExhaustive X` | "including but not limited to" |
| `Duration (n, Unit)` | a length of time | `Within / Period (Duration, rel?)` | "within N days after …", "for a period of N years from …" |
| `From / After / Before / Until / Upon / During X` | time relation with its anchor | `Immediately`, `Promptly`, `WithoutUndueDelay`, `AsSoonAsPracticable`, `AtAnyTime` | the four distinct promptness words are NOT interchangeable |

Long values get a short readable **handle** and one or more small definition lines `<Handle <-> (*, OP, X)>.` (ONA drops terms longer than 128 slots; each definition line is ≤ 72 characters).
A structure is written **only if its decomposition is complete**; otherwise the slot is marked `PARTIAL` with the reason and nothing is approximated.

## 4. Action groups
"return **or** destroy" is ONE duty: `<(*, Role, acts_AnyOf…) --> Obligated>.` with `<acts_AnyOf… <-> (*, AnyOf, (*, (*, Act, …), (*, Act, …)))>.`
Lists distribute into one fact per member only where logically valid: `AnyOf` for Permitted/Prohibited, `AllOf` for Obligated/Permitted.

## 5. Axioms (written once, `a3_core.AXIOMS`)
AX1 permitted ⇒ not prohibited · AX2 prohibited ⇒ not permitted · AX3 obligated ⇒ permitted · AX4 obligated ⇒ not prohibited · AX5 prohibited ⇒ not obligated · AX6 not-obligated ⇒ not obligated-act.

## 6. Reasoning stage (the ONLY claim-dependent part)
1. optional evidence retrieval (which spans are read), 2. alignment: one relation label per statement (`same, kind_of, broader, outside, conflicts, unrelated`),
3. bridge rule `<rich_head ==> claim conclusion>` from that label, 4. piece selection, 5. the external text rule `a3_scope.py`.
Label from the answer's frequency: ≥ 0.5 Entailment, ≤ 0.05 Contradiction, else NotMentioned. *Assumed facts* (lenient mode: "the written request was made") are
reasoning assumptions, **not** contract content, and are reported separately.

## v15 additions (translation-quality round)

| Construct | Meaning |
| --- | --- |
| `(*, Words, w1 w2 ...)` | **Structure not analysed.** The exact words of a phrase, in order, as a balanced pair tree of lowercase atoms (articles dropped, a possessive `'s` written as the word `poss`, hyphens split). It is always defined on its own line `<handle <-> (*, Words, ...)>`. It carries the words, **not** their logical relations, so any statement that contains one is reported PARTIAL and is never counted as a verified translation. |
| `(*, Seq, ...)` | Several `Words` chunks of one long phrase (8 words per chunk) in order. |

Why: a long or ambiguous phrase used to be glued into one label (`RequirementsOfficiallyCommunicatedMePciiProgramManagerPcii`), which silently truncated words, dropped `or`/`and`, and hid the omission. Now nothing is dropped; the reader can see exactly which words were not analysed.

Related rules (v15): a numeral repeated in a parenthesis (`six (6) months`) is read as the number once; `up to N <unit> after X` = `Within(Duration(N,unit), After(X))`; `their` is never resolved to a party; an AI-inferred obligation/permission whose modal words are not a modal (for example `prepared by`, `means`) is removed and recorded as unsupported; an action-group definition is split into short lines so no line exceeds ONA's 128-slot limit.
