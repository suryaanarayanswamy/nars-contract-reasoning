#!/usr/bin/env bash
# One-time setup for a fresh clone:  bash setup.sh
# Installs the Python packages, downloads OpenNARS-for-Applications (ONA) and builds the patched copy with bigger limits.
# Needs: git, a C compiler (gcc or clang), python3 + pip.  It never asks for or stores an API key.
set -e
cd "$(dirname "$0")"
pip3 install -q -r requirements.txt || pip3 install -q --break-system-packages -r requirements.txt
ONA_SRC="${ONA_SRC:-$HOME/OpenNARS-for-Applications}"
if [ ! -d "$ONA_SRC" ]; then git clone --depth 1 https://github.com/opennars/OpenNARS-for-Applications "$ONA_SRC"; fi
bash patch_ona.sh "$ONA_SRC" | tee /tmp/ona_setup.out
BIG="${ONA_SRC%/}_big"
echo
echo "Setup finished. In every new terminal run:"
echo "    export ONA_PATH=\"$BIG\""
echo "Then check everything offline (no API key needed):   bash reproduce_all.sh"
