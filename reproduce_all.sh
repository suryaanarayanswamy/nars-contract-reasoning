#!/usr/bin/env bash
# v15: after the offline steps, the NEW untouched sample must be built and run by you (see README, Round 12).
# ONE COMMAND to reproduce the complete evaluation.     usage:  bash reproduce_all.sh [model]
#   needs:  export ONA_PATH=<your patched OpenNARS-for-Applications folder>      (bash patch_ona.sh <ONA folder> builds it)
#           export OPENAI_API_KEY=...        (type it in YOUR terminal; only the last step needs it)
set -e
MODEL="${1:-gpt-4o}"
pip3 install -q -r requirements.txt 2>/dev/null || true
echo "=== 1/6 offline: pattern + mutation tests (19 correct forms, 32 mutations)";           python3 a3_pattern_tests.py | tail -3
echo "=== 2/6 offline: live-ONA reasoning tests (does each operator support its conclusion?)"; python3 a3_reasoning_tests.py | tail -2
echo "=== 3/6 offline: ORACLE experiment (compiler capability without the LLM) + structure mutations"; python3 a3_oracle.py | tail -3
echo "=== 4/6 offline: claim-independence + small-piece checks";  python3 a3_independence_test.py saved_results/fresh45_a3_results.json saved_results/held45_a3_results.json | tail -4
python3 a3_pieces_test.py saved_results/fresh45_a3_results.json | tail -3
echo "=== 5/6 offline: gold regression (17 rows, oracle alignment)"; python3 a3_short_run.py eval17.json --translator gold --pieces | grep -E "accuracy|pieces label"

echo "=== v15: translation-only replay of the frozen v14 held-out extractions through the v15 code (no API) + comparison workbook"
python3 a3_translation_replay.py saved_results/holdout_v14_results.json holdout_v14.json replay_v15.json
python3 make_v15_workbook.py saved_results/holdout_v14_results.json holdout_v14.json replay_v15.json translation_v15_evaluation.xlsx | head -1
if [ -z "$OPENAI_API_KEY" ]; then
  echo "=== 6/6 SKIPPED: set OPENAI_API_KEY in your terminal, then run:   python3 a3_holdout_eval.py --model $MODEL"
  exit 0
fi
echo "=== 6/6 API: FROZEN held-out evaluation (57 claims from 28 documents never used in development)"
python3 a3_holdout_eval.py --model "$MODEL"
echo "=== also: fresh end-to-end extraction on the 36 unseen sentences (prompt a6.0)"
python3 a3_fresh_eval.py fresh_sentences_v12.json fresh_v14_out.xlsx --model "$MODEL"
echo "DONE: holdout_v14_results.xlsx / .json, fresh_v14_out.xlsx, FROZEN.json"
