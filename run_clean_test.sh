#!/bin/bash
# Clean test: 30 rows from documents never used for development or earlier tests. Run from the contract-nli folder.
# Before running, type this yourself in the same terminal window (do not paste the key anywhere else):
#     export OPENAI_API_KEY=your-key-here
#     export ONA_PATH=~/Downloads/OpenNARS-for-Applications_big
set -e
[ -z "$OPENAI_API_KEY" ] && { echo "OPENAI_API_KEY is not set"; exit 1; }
python3 a3_short_run.py fresh30.json --translator llm --pieces        # the pipeline  -> fresh30_a3_results.json, fresh30_a3_pieces_all.txt
python3 a3_baseline.py fresh30.json                                   # the plain LLM on the same rows (check its --help if the name differs)
python3 make_human_check.py fresh30.json                              # -> fresh30_human_check.xlsx : YOU mark it
