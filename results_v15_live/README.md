# Held-out live runs (57 claims, gpt-4o)
- First live run (frozen v14 code; file `results_v14/holdout_v14_results.json`, workbook in `run1_first/`). 157 gold-span statements, 6 automatic PASS. Plain LLM 50/57, hybrid P5 37/57.
- `run2_second/`: second live run (updated compiler/checker, same prompt a3_translate.py). 149 statements, 17 automatic PASS. Plain LLM 49/57, hybrid P5 36/57.
Both files were originally named holdout_v14_results.json. Model extractions vary between runs.
The 57 held-out claims shaped the v15 fixes, so they are now development data.
`review/` holds the author's manual review of run 2 (fresh 36 and the 17 gold-span PASS statements).
Automatic PASS is not human accuracy.
