# Review sheets

All Yes/No marks in these workbooks were made by the author (Surya Narayan) without AI. Only column titles and sheet headings were relabelled; no mark was changed.

| File | What was reviewed | Main result |
|---|---|---|
| `Narsese_translation_review.xlsx` | 36 authored sentences (fresh 36, second live run) and the 17 held-out gold-span statements that the automatic checker passed (run 2) | Meaning preserved: 25 of 36; of the 33 automatic PASS on the 36 sentences, 25 correct; held-out PASS statements, 5 of 17 correct |
| `translation_v14_broad_review_corrected.xlsx` | The 90 development statements compiled by v14, with a conceptual and a broad (main idea) rubric | Conceptual meaning 45 of 90; main idea recognizable 71 of 90; readable 71 of 90 |
| `translation_v15_audit_checked.xlsx` | All 157 statements of the v15 evaluation workbook, with a very lenient (gist) rubric | Main idea recognizable and readable: 122 of 157 |

Notes
- The conceptual and broad rubrics measure whether the idea is recognizable, not lossless translation accuracy. They are not held-out estimates: these statements were used to find and fix faults.
- The `Audit` sheet in `translation_v15_audit_checked.xlsx` was written by an AI (Claude) and checked by the author, who agreed with all 20 classifications.
- Automatic PASS from the verifier is not human accuracy; see the stricter review in the first file.
- Code, scripts and drafting of the project were AI-assisted (Claude); see the project README.
