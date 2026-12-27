#!/bin/bash
# One E5 follow-up run on one GPU: QLoRA fine-tune, then generation on ProofNet-Verified and FATE (3 seeds, n = 8).
# Works in a PBS job (run_followup.pbs), a notebook terminal or a Kubernetes job; needs python3.12 or uv.
#
#   RUN=n3k WORK=/fast/dir DEST=/kept/dir bash experiments/e5/followup.sh      (from the repo root)
#
# RUN is one of (all with E5a's recipe, prompt and held-out rows; see README, "Follow-up runs"):
#   n3k, n13k      first 3,300 / 13,200 of E5a's training pairs (data-size curve, nested)
#   herald16k, numina16k   16,000 pairs from one source (which kind of data helps)
#   leanonly       E5a's Lean statements with the informal text and the theorem name hidden (control)
#   full           all usable Herald + human NuminaMath-LEAN pairs, 170,945 (data/e5/train_full.jsonl.gz)
#   noaug          full without Herald's machine-made competition statements (extract_aug_*), about 77,000:
#                  the same Mathlib coverage, less noise
# DEST/<RUN>/ keeps checkpoints and the adapter; DEST/generated/ (ProofNet-Verified) and DEST/generated_fate/
# hold the outputs, qwen3-8b-e5-<RUN>_s<seed>.jsonl.
# Safe to run again: training resumes from the last checkpoint, finished seeds are skipped.
# MICRO: sequences per step on the GPU (default 8; 4 on 24 GB cards). The effective batch stays 64.
# GPU_MEM: share of the GPU memory for vLLM (default 0.90; 0.96 on a 20 GB MIG slice).
set -euo pipefail
: "${RUN:?set RUN}" "${WORK:?set WORK}" "${DEST:?set DEST}"
SEEDS="${SEEDS:-0 1 2}"
MICRO="${MICRO:-8}"
VLLM_VERSION="${VLLM_VERSION:-0.35.0}"      # E2's versions; the PBS job passes E2's own venv as PY_GEN
MODEL=qwen3-8b-e5a                          # prompt and sampling config
NAME="qwen3-8b-e5-$RUN"
DATA=data/e5/train.jsonl.gz
case "$RUN" in
  n3k)       ARGS="--n-train 3300" ;;
  n13k)      ARGS="--n-train 13200" ;;
  herald16k) ARGS="--source herald --n-train 16000" ;;
  numina16k) ARGS="--source numina_human --n-train 16000" ;;
  leanonly)  ARGS="--lean-only" ;;
  full)      ARGS=""; DATA=data/e5/train_full.jsonl.gz ;;
  noaug)     ARGS="--drop-augmented"; DATA=data/e5/train_full.jsonl.gz ;;
  *) echo "unknown RUN=$RUN"; exit 1 ;;
esac
export TOKENIZERS_PARALLELISM=false
mkdir -p "$WORK" "$DEST"

make_venv() {  # dir, pip arguments...
  local dir="$1"; shift
  [ -f "$dir/.ready" ] && return
  rm -rf "$dir"
  if command -v uv >/dev/null; then
    uv venv -q --python 3.12 "$dir" && uv pip install -q --python "$dir/bin/python" "$@"
  else
    "${BASE_PYTHON:-python3.12}" -m venv "$dir" && "$dir/bin/pip" install -q --no-cache-dir "$@"
  fi
  touch "$dir/.ready"
}

nvidia-smi --query-gpu=name,memory.total --format=csv || true
if [ ! -f "$DEST/$RUN/final_eval.json" ]; then
  if [ -z "${PY_TRAIN:-}" ]; then
    make_venv "$WORK/venv-train" -r experiments/e5/requirements-train.txt
    PY_TRAIN="$WORK/venv-train/bin/python"
  fi
  "$PY_TRAIN" -m experiments.e5.train --data "$DATA" --out "$DEST/$RUN" --val-ids data/e5/val_ids.json \
      --batch "$MICRO" --grad-accum $((64 / MICRO)) $ARGS
fi

if [ -z "${PY_GEN:-}" ]; then
  make_venv "$WORK/venv-gen" "vllm==$VLLM_VERSION" numpy
  PY_GEN="$WORK/venv-gen/bin/python"
fi
generate() {  # dataset, output directory
  local s out
  mkdir -p "$DEST/$2"
  for s in $SEEDS; do
    out="$DEST/$2/${NAME}_s$s"
    if [ -f "$out.meta.json" ]; then echo "$out: already done"; continue; fi
    "$PY_GEN" -m experiments.e2.generate --model "$MODEL" --run-name "$NAME" --seed "$s" --n 8 --dataset "$1" --gpu-mem "${GPU_MEM:-0.90}" \
        --lora "$DEST/$RUN/adapter" --out "$WORK/$2/${NAME}_s$s.jsonl"
    cp "$WORK/$2/${NAME}_s$s.jsonl" "$DEST/$2/"
    cp "$WORK/$2/${NAME}_s$s.meta.json" "$DEST/$2/"    # last: marks the seed as finished
  done
}
generate data/proofnet_verified/proofnet-verified-4.28.jsonl generated
generate data/fate/fate-4.28.jsonl generated_fate
echo "RUN $RUN DONE"
