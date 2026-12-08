#!/bin/bash
# E2 end to end, after the 9 generation jobs have finished.
#   1. score every prediction file with the Lean 4.28 harness (BEq+ vs ProofNet-Verified)
#   2. aggregate into results/e2/summary.{md,json}
set -euo pipefail
WORKERS="${WORKERS:-3}"   # ~4 GB RAM per worker; 3 on a 4-core/16 GB node
: "${LEAN_PROJECT:?set LEAN_PROJECT to the dir made by setup_lean_project.sh}"
mkdir -p results/e2/scored
for f in $(ls results/e2/generated/*_s[0-9].jsonl | grep -v _smoke_); do
  out="results/e2/scored/$(basename "$f")"
  # score.py appends and skips finished rows, so re-running resumes
  python score.py --predictions "$f" --out "$out" --workers "$WORKERS" --lean-project "$LEAN_PROJECT"
done
# shards (*.shardIofN.jsonl) and whole-file outputs are read together; the last row per sample wins
python -m experiments.e2.aggregate results/e2/scored/*.jsonl \
  --ks 1 8 --meta-dir results/e2/generated --out results/e2/summary
