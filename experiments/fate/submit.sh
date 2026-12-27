#!/bin/bash
# Submit the FATE runs from a MetaCentrum frontend, in the repo checkout: one GPU job per model (3 seeds x 8 samples),
# each followed by one scoring job. One dependent per parent, because PBS here releases only the first.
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
  g=$(sub -N "fg_${m:0:12}" -o results/fate/logs/ -v "MODEL=$m,REPO=$REPO" experiments/fate/run_generate.pbs)
  s=$(sub -N "fs_${m:0:12}" -o results/fate/logs/ -W "depend=afterok:$g" -v "MODEL=$m,REPO=$REPO" experiments/fate/run_score.pbs)
  echo "$(date '+%F %T') $m gen=$g score=$s" | if [ "${DRY:-0}" = 1 ]; then cat; else tee -a "$LOG"; fi
done
