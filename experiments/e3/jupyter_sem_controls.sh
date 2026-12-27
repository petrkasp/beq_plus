#!/bin/bash
# GPU half of the semantic-round ablation (run_sem_controls.pbs) in a CERIT-SC JupyterHub notebook: only the
# answers are generated here, Lean runs later in check_sem_controls.pbs. Same server as
# experiments/e4/jupyter_eval.sh and the same Python environment (~/e5a_work/venv). In a terminal:
#   curl -sL https://raw.githubusercontent.com/petrkasp/beq_plus/<commit>/experiments/e3/jupyter_sem_controls.sh | bash
# Any whole GPU with >= 24 GB. Output: beq_plus_e3run/results/e3/semantic/answers/<BASE>+sem-<CONTROL>_s<s>.jsonl,
# each written only when complete. Safe to run again: finished files are skipped.
set -euo pipefail
# 24 GB cards: see jupyter_goedel.sh, which also runs these controls and resumes them
export E3_VLLM_KWARGS="${E3_VLLM_KWARGS:-{\"gpu_memory_utilization\": 0.92, \"max_num_seqs\": 32, \"max_model_len\": 20480\}}"
META="${META:-$(ls -d /storage/brno2/home/*/beq_plus_e3run /home/meta/*/beq_plus_e3run 2>/dev/null | head -1 | xargs -r dirname || true)}"
[ -n "$META" ] || { echo "beq_plus_e3run not found under /storage/brno2/home or /home/meta: is the brno2 home mounted?"; exit 1; }
unset PYTHONPATH PIP_CONSTRAINT  # set in NVIDIA's images, for their own Python packages
BRANCH="${BRANCH:-claude/project-thread-olblti}"
WORK="${WORK:-$HOME/e5a_work}"
R="$META/beq_plus_e3run/results/e3"
DEST="$R/semantic/answers"
PY="$WORK/venv/bin/python"
export UV_CACHE_DIR="$WORK/uv-cache" HF_HOME="$WORK/hf"
env -u LD_LIBRARY_PATH "$PY" -c "import vllm" || { echo "No Python environment in $WORK: use the server that ran E5a and E4 (its home folder)"; exit 1; }
if env -u LD_LIBRARY_PATH "$PY" -c "import torch, sys; sys.exit(not torch.cuda.is_available())"; then unset LD_LIBRARY_PATH; fi
if pgrep -f "experiments[.](e2|e4)[.]generate" >/dev/null; then echo "Another generation is still running here. Start this again when it is done."; exit 1; fi
nvidia-smi --query-gpu=name,memory.total,memory.used --format=csv
# loop.py and feedback.py import the Lean helpers (not used by the generation step). Nothing else of
# requirements.txt: datasets 4.4 and vLLM need different huggingface-hub versions.
if ! "$PY" -c "import importlib.util as u, sys; sys.exit(any(u.find_spec(m) is None for m in ('lean_interact', 'tqdm')))"; then
  python3 -m uv --version >/dev/null 2>&1 || python3 -m pip install -q --user uv
  python3 -m uv pip install -q --python "$PY" lean-interact==0.11.6 tqdm
fi
"$PY" -c "import vllm, transformers; print('vllm', vllm.__version__, 'transformers', transformers.__version__)"
CODE="$WORK/beq_plus_e3"
rm -rf "$CODE"; git clone -q --depth 1 -b "$BRANCH" "${REPO_URL:-https://github.com/petrkasp/beq_plus}" "$CODE"
cd "$CODE"
mkdir -p "$DEST" "$WORK/in" "$WORK/out"
for c in "kimina-7b kimina-7b+resample fresh single" "qwen3-8b qwen3-8b+repair-from-kimina blind chat"; do
  read -r model base control fmt <<< "$c"
  for s in 0 1 2; do
    name="${base}+sem-${control}_s${s}"
    if [ -s "$DEST/$name.jsonl" ]; then echo "$name: already done"; continue; fi
    cp "$R/generated/${base}_s${s}.jsonl" "$WORK/in/source.jsonl"
    cp "$R/semantic/judge/${base}_s${s}.jsonl" "$WORK/in/judge.jsonl"
    "$PY" -m experiments.e3.semantic repair --model "$model" --repair-format "$fmt" --control "$control" \
        --source "$WORK/in/source.jsonl" --judgments "$WORK/in/judge.jsonl" --out "$WORK/out/unused.jsonl" \
        --generate-only --completions "$WORK/out/$name.jsonl"
    cp "$WORK/out/$name.jsonl" "$DEST/$name.jsonl.tmp"; mv "$DEST/$name.jsonl.tmp" "$DEST/$name.jsonl"
  done
done
wc -l "$DEST"/*.jsonl
echo "E3 CONTROLS DONE. You can stop the server now (File > Hub Control Panel > Stop)."
