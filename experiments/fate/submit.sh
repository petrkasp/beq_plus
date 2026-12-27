#!/bin/bash
# Submit the FATE runs from a MetaCentrum frontend, in the repo checkout: one GPU job per model (3 seeds x 8 samples),
# which submits its own scoring job when all seeds are written (no afterok: PBS here loses those links).
#   experiments/fate/submit.sh          generation, then scoring
#   experiments/fate/submit.sh score    scoring only, if a generation job could not submit it (see results/fate/jobs.txt)
# DRY=1 prints the qsub calls only. Submit again to resume; do not submit while the same model's job is queued.
set -euo pipefail
REPO=$PWD
E2="$HOME/beq_plus_e2"
MODELS="${MODELS:-kimina-7b goedel-v2-8b mathform-8b qwen3-8b-e5a qwen3-8b-nothink qwen3-8b}"
LOG="$REPO/results/fate/jobs.txt"
for f in "$E2/.env-e2/bin/python" "$E2/.env-score/bin/python" "$HOME/lean428/lakefile.lean" data/fate/fate-4.28.jsonl \
         "$HOME/beq_plus_e5/results/e5/train/e5a/adapter/adapter_model.safetensors"; do
  [ -s "$f" ] || { echo "missing $f" >&2; exit 1; }
done
mkdir -p results/fate/logs
sub() { if [ "${DRY:-0}" = 1 ]; then echo "qsub $*" >&2; echo DRY; else qsub "$@"; fi; }
for m in $MODELS; do
  if [ "${1:-gen}" = score ]; then
    j=$(sub -N "fs_${m:0:12}" -o results/fate/logs/ -v "MODEL=$m,REPO=$REPO" experiments/fate/run_score.pbs)
  else
    j=$(sub -N "fg_${m:0:12}" -o results/fate/logs/ -v "MODEL=$m,REPO=$REPO,SUBMIT_SCORE=1" experiments/fate/run_generate.pbs)
  fi
  echo "$(date '+%F %T') $m ${1:-gen}=$j" | if [ "${DRY:-0}" = 1 ]; then cat; else tee -a "$LOG"; fi
done
