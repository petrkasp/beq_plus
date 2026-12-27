#!/bin/bash
# E5a generation (3 seeds) in a CERIT-SC JupyterHub notebook, for when no Metacentrum GPU job starts.
# JupyterHub (https://hub.cloud.e-infra.cz) runs on Kubernetes, outside PBS, with the Metacentrum account.
# Start a server with: a PyTorch image with GPU, one whole GPU (A40 / A100 / H100 / RTX PRO 6000),
# 4 CPUs, 32 GB RAM, and the brno2 Metacentrum home ("Mount selected home directory" checked). In a terminal:
#   curl -sL https://raw.githubusercontent.com/petrkasp/beq_plus/claude/project-thread-76hz9m/experiments/e5/jupyter_generate.sh | bash
#
# Same code, prompts, seeds and vLLM/transformers versions as the PBS jobs (versions are read from the
# E2 venv in the mounted home). Results go to beq_plus_e5/results/e5/generated_k8s/ in that home, a
# directory no PBS job writes to. Safe to run again: finished seeds are skipped.
set -euo pipefail
# The spawn form shows the mount point /storage/brno2/home/<username>; the docs say /home/meta/<username>.
META="${META:-$(ls -d /storage/brno2/home/*/beq_plus_e5 /home/meta/*/beq_plus_e5 2>/dev/null | head -1 | xargs -r dirname || true)}"
[ -n "$META" ] || { echo "beq_plus_e5 not found under /storage/brno2/home or /home/meta: is the brno2 home mounted?"; exit 1; }
unset PYTHONPATH PIP_CONSTRAINT  # set in NVIDIA's images, for their own Python packages
SEEDS="${SEEDS:-0 1 2}"
BRANCH="${BRANCH:-claude/project-thread-76hz9m}"
WORK="${WORK:-$HOME/e5a_work}"
ADAPTER_SRC="$META/beq_plus_e5/results/e5/train/e5a/adapter"
DEST="$META/beq_plus_e5/results/e5/generated_k8s"
mkdir -p "$WORK" "$DEST"
nvidia-smi --query-gpu=name,memory.total,driver_version --format=csv
df -h "$WORK" | tail -1

version_of() { ls "$META/beq_plus_e2/.env-e2/lib/python3.12/site-packages" | sed -n "s/^$1-\([0-9][^+]*\)\(+.*\)\{0,1\}\.dist-info\$/\1/p" | head -1; }
VLLM="$(version_of vllm)"; TRF="$(version_of transformers)"
[ -n "$VLLM" ] && [ -n "$TRF" ] || { echo "Could not read the E2 vllm/transformers versions"; exit 1; }
echo "vllm $VLLM, transformers $TRF (as in the E2 runs)"

export UV_CACHE_DIR="$WORK/uv-cache" HF_HOME="$WORK/hf"
if ! "$WORK/venv/bin/python" -c "import vllm" 2>/dev/null; then
  python3 -m pip install -q --user uv
  python3 -m uv venv -q --clear --python 3.12 "$WORK/venv"
  python3 -m uv pip install -q --python "$WORK/venv/bin/python" "vllm==$VLLM" "transformers==$TRF" numpy
fi
# NVIDIA's images put their own CUDA libraries first; the venv brings its own
if env -u LD_LIBRARY_PATH "$WORK/venv/bin/python" -c "import torch, sys; sys.exit(not torch.cuda.is_available())"; then
  unset LD_LIBRARY_PATH
fi
[ -d "$WORK/beq_plus" ] || git clone -q --depth 1 -b "$BRANCH" https://github.com/petrkasp/beq_plus "$WORK/beq_plus"
[ -f "$WORK/adapter/adapter_model.safetensors" ] || { rm -rf "$WORK/adapter.tmp"; cp -r "$ADAPTER_SRC" "$WORK/adapter.tmp"; mv "$WORK/adapter.tmp" "$WORK/adapter"; }

cd "$WORK/beq_plus"
for s in $SEEDS; do
  name="qwen3-8b-e5a_s$s"
  if [ -f "$DEST/$name.meta.json" ]; then echo "$name: already done"; continue; fi
  "$WORK/venv/bin/python" -m experiments.e2.generate --model qwen3-8b-e5a --seed "$s" --n 8 \
      --lora "$WORK/adapter" --out "$WORK/out/$name.jsonl"
  cp "$WORK/out/$name.jsonl" "$DEST/"
  cp "$WORK/out/$name.meta.json" "$DEST/"   # last: marks the seed as finished
done
wc -l "$DEST"/*.jsonl
echo "ALL DONE. You can stop the server now (File > Hub Control Panel > Stop)."
