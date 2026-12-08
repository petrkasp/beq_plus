#!/bin/bash
# E2 end to end, after the 9 generation jobs have finished.
#   1. score every prediction file with the Lean 4.28 harness (BEq+ vs ProofNet-Verified)
#   2. aggregate into results/e2/summary.{md,json}
set -euo pipefail
WORKERS="${WORKERS:-8}"
mkdir -p results/e2/scored
for f in results/e2/generated/*.jsonl; do
  out="results/e2/scored/$(basename "$f")"
  [ -s "$out" ] && { echo "skip $out"; continue; }
  python score.py --predictions "$f" --out "$out" --workers "$WORKERS"
done
python -m experiments.e2.aggregate results/e2/scored/*.jsonl \
  --ks 1 8 --meta-dir results/e2/generated --out results/e2/summary
