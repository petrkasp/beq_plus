#!/bin/bash
# E4 held-out generation (both folds x seeds 0-2, final playbooks) in a CERIT-SC JupyterHub notebook, for when
# run_eval_all.pbs doesn't get a GPU. Same server and Python environment as experiments/e5/jupyter_generate.sh:
# any whole GPU with >= 24 GB (Kimina-7B needs ~15 GB), 32 GB RAM, the brno2 home mounted. In a terminal:
#   curl -sL https://raw.githubusercontent.com/petrkasp/beq_plus/claude/project-thread-olblti/experiments/e4/jupyter_eval.sh | bash
# If the E5a generation is still running on this server, it waits for it to finish.
# Writes the same files as run_eval_all.pbs (beq_plus_e4/results/e4/generated), so that job skips what is done
# here. Safe to run again.
set -euo pipefail
META="${META:-$(ls -d /storage/brno2/home/*/beq_plus_e4 /home/meta/*/beq_plus_e4 2>/dev/null | head -1 | xargs -r dirname || true)}"
[ -n "$META" ] || { echo "beq_plus_e4 not found under /storage/brno2/home or /home/meta: is the brno2 home mounted?"; exit 1; }
unset PYTHONPATH PIP_CONSTRAINT  # set in NVIDIA's images, for their own Python packages
BRANCH="${BRANCH:-claude/project-thread-olblti}"
WORK="${WORK:-$HOME/e5a_work}"
SRC="$META/beq_plus_e4/results/e4"
DEST="$SRC/generated"
E5="$META/beq_plus_e5/results/e5/generated_k8s"
POLL="${POLL:-30}"; QUIET="${QUIET:-20}"   # polls without any E5a process before we stop waiting for it
for f in 0 1; do [ -s "$SRC/train/kimina-7b_f$f/final_playbook.json" ] || { echo "missing playbook of fold $f"; exit 1; }; done
mkdir -p "$WORK" "$DEST"

quiet=0
while [ -d "$WORK/venv" ] && [ "$(ls "$E5"/qwen3-8b-e5a_s[012].meta.json 2>/dev/null | wc -l)" -lt 3 ] && [ "$quiet" -lt "$QUIET" ]; do
  if pgrep -f "experiments[.]e2[.]generate|uv pip install" >/dev/null; then
    [ "$quiet" = -1 ] || echo "Waiting for the E5a generation to finish. Leave this open."
    quiet=-1   # say it once
  else
    [ "$quiet" = -1 ] && quiet=0
    quiet=$((quiet + 1))
  fi
  sleep "$POLL"
done
while pgrep -f "experiments[.]e2[.]generate" >/dev/null; do sleep "$POLL"; done
nvidia-smi --query-gpu=name,memory.total,memory.used --format=csv

export UV_CACHE_DIR="$WORK/uv-cache" HF_HOME="$WORK/hf"
PY="$WORK/venv/bin/python"
if ! env -u LD_LIBRARY_PATH "$PY" -c "import vllm" 2>/dev/null; then
  version_of() { ls "$META/beq_plus_e2/.env-e2/lib/python3.12/site-packages" | sed -n "s/^$1-\([0-9][^+]*\)\(+.*\)\{0,1\}\.dist-info\$/\1/p" | head -1; }
  VLLM="$(version_of vllm)"; TRF="$(version_of transformers)"
  [ -n "$VLLM" ] && [ -n "$TRF" ] || { echo "Could not read the E2 vllm/transformers versions"; exit 1; }
  echo "Installing vllm $VLLM, transformers $TRF (several quiet minutes)"
  python3 -m pip install -q --user uv
  python3 -m uv venv -q --clear --python 3.12 "$WORK/venv"
  python3 -m uv pip install -q --python "$PY" "vllm==$VLLM" "transformers==$TRF" numpy
fi
if env -u LD_LIBRARY_PATH "$PY" -c "import torch, sys; sys.exit(not torch.cuda.is_available())"; then unset LD_LIBRARY_PATH; fi
CODE="$WORK/beq_plus_e4"
rm -rf "$CODE"; git clone -q --depth 1 -b "$BRANCH" "${REPO_URL:-https://github.com/petrkasp/beq_plus}" "$CODE"
cd "$CODE"
files=()
for f in 0 1; do for s in 0 1 2; do
  name="kimina-7b+ace-final_f${f}_s${s}"
  files+=("$DEST/$name.jsonl")
  if [ -s "$DEST/$name.meta.json" ]; then echo "$name: already done"; continue; fi
  "$PY" -m experiments.e4.generate --model kimina-7b --seed "$s" --fold "$f" --n 8 --tag ace-final \
      --playbook "$SRC/train/kimina-7b_f${f}/final_playbook.json" --out "$WORK/out/$name.jsonl"
  cp "$WORK/out/$name.jsonl" "$DEST/$name.jsonl"
  cp "$WORK/out/$name.meta.json" "$DEST/$name.meta.json"   # last: marks the run as finished
done; done
all="$DEST/kimina-7b+ace-final_all.jsonl"
cat "${files[@]}" > "$all.tmp" && mv "$all.tmp" "$all"
wc -l "$all"   # 8,808 = 367 problems x 8 samples x 3 seeds
echo "E4 DONE. You can stop the server now (File > Hub Control Panel > Stop)."
