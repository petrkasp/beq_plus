#!/bin/bash
# FATE generation on a GPU notebook (hub.cloud.e-infra.cz), for the weeks when PBS starts no jobs. Needs a GPU with
# 20 GB or more and the brno2 home mounted. Same code, versions, prompts and seeds as run_generate.pbs, and the same
# output folder: whatever finishes here is skipped by the PBS job. Safe to run again. In a notebook terminal:
#   curl -sL https://raw.githubusercontent.com/petrkasp/beq_plus/claude/project-thread-lahbwr/experiments/fate/jupyter.sh | bash
# Env: MODELS, SEEDS ("0+1+2").
set -euo pipefail
META="${META:-$(ls -d /storage/brno2/home/*/beq_plus_e2 /home/meta/*/beq_plus_e2 2>/dev/null | head -1 | xargs -r dirname || true)}"
[ -n "$META" ] || { echo "beq_plus_e2 not found under /storage/brno2/home or /home/meta: is the brno2 home mounted?"; exit 1; }
unset PYTHONPATH PIP_CONSTRAINT
MODELS="${MODELS:-kimina-7b qwen3-8b-e5a qwen3-8b-nothink goedel-v2-8b mathform-8b qwen3-8b}"
BRANCH="${BRANCH:-claude/project-thread-lahbwr}"
WORK="${WORK:-$HOME/fate_work}"
DEST="$META/beq_plus_fate/results/fate/generated"
mkdir -p "$WORK" "$DEST"
nvidia-smi --query-gpu=name,memory.total --format=csv
version_of() { ls "$META/beq_plus_e2/.env-e2/lib/python3.12/site-packages" | sed -n "s/^$1-\([0-9][^+]*\)\(+.*\)\{0,1\}\.dist-info\$/\1/p" | head -1; }
VLLM="$(version_of vllm)"; TRF="$(version_of transformers)"
[ -n "$VLLM" ] && [ -n "$TRF" ] || { echo "Could not read the E2 vllm/transformers versions"; exit 1; }
export UV_CACHE_DIR="$WORK/uv-cache" HF_HOME="$WORK/hf"
if ! "$WORK/venv/bin/python" -c "import vllm" 2>/dev/null; then
  python3 -m pip install -q --user uv
  python3 -m uv venv -q --clear --python 3.12 "$WORK/venv"
  python3 -m uv pip install -q --python "$WORK/venv/bin/python" "vllm==$VLLM" "transformers==$TRF" numpy
fi
if env -u LD_LIBRARY_PATH "$WORK/venv/bin/python" -c "import torch, sys; sys.exit(not torch.cuda.is_available())"; then
  unset LD_LIBRARY_PATH
fi
[ -d "$WORK/beq_plus" ] || git clone -q --depth 1 -b "$BRANCH" https://github.com/petrkasp/beq_plus "$WORK/beq_plus"
cd "$WORK/beq_plus"
for m in $MODELS; do
  echo "== $m"
  REPO="$PWD" MODEL="$m" SEEDS="${SEEDS:-0+1+2}" OUT_DIR="$DEST" PY="$WORK/venv/bin/python" PBS_O_HOME="$META" \
    bash experiments/fate/run_generate.pbs || echo "$m failed, continuing with the next model"
done
wc -l "$DEST"/*.jsonl
echo "FINISHED. Stop the server now (File > Hub Control Panel > Stop)."
