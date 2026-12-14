#!/bin/bash
# Replaces the contents of your GitHub repository with this folder's files (history is kept: it makes ONE new commit).
# Run it on your Mac. Git asks for your GitHub login or token in the terminal; nothing is stored here.
#   bash push_to_github.sh https://github.com/<your-user>/<your-repo>.git
set -e
URL="$1"; [ -n "$URL" ] || { echo "Usage: bash push_to_github.sh https://github.com/<user>/<repo>.git"; exit 1; }
HERE="$(cd "$(dirname "$0")" && pwd)"
WORK="$(mktemp -d)"; cd "$WORK"
git clone "$URL" repo && cd repo
BRANCH="$(git symbolic-ref --short HEAD 2>/dev/null || echo main)"   # works on an empty repo too
echo "Repository cloned. Current branch: $BRANCH. Files there now:"; git ls-files 2>/dev/null | head -50
git rm -r -q --ignore-unmatch . || true                 # remove the previous files
cp -a "$HERE"/. ./ && rm -f push_to_github.sh && rm -rf __pycache__   # copy the new files in
git add -A
echo; echo "Changes to be committed:"; git status --short | head -80
echo; read -p "Push this to $URL ($BRANCH)? Type yes: " OK; [ "$OK" = "yes" ] || { echo "Cancelled, nothing pushed."; exit 0; }
git commit -q -m "Add readable small-piece Narsese (a3_pieces), compaction, contract Q&A tool (a3_ask), review sheets and docs

Co-Authored-By: Claude Sonnet 5.5 <noreply@anthropic.com>
Claude-Session: https://claude.ai/code/session_01FSBTnHf1ZeGe4rh4XPPLGw"
git push -u origin "$BRANCH"
echo "Done."
