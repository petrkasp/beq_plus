#!/bin/bash
# E3's best setup without Kimina, in a CERIT-SC JupyterHub notebook (Kimina was trained on ProofNet). Paste in a
# terminal of the server that ran E5a and E4 (it needs ~/e5a_work/venv and the mounted brno2 home):
#   curl -sL https://raw.githubusercontent.com/petrkasp/beq_plus/<commit>/experiments/e3/jupyter_goedel.sh | bash
# Any whole GPU, or a "MIG (20GB)" slice of an A100 (too small for step 1, which is then skipped); 4 CPUs, 32 GB RAM.
# It may be pasted while an earlier copy still runs: it waits until step 1 is done, stops the earlier copy and takes
# over. Runs:
#   1. the blind control of the semantic round, if its answers are missing (scored by check_sem_controls.pbs)
#   2. Qwen3 instead of Goedel answers the critique of Goedel's +resample statements (tag +sem-qwen3)
#   3. Lean: typecheck of 2.
#   4. per seed: Qwen3 repairs Goedel's failed drafts (3 more turns), Qwen3 judge, Qwen3 critique turn
#   5. only with FP8: the critique turn on Kimina's statements again (tag +sem-fp8), to compare with the bf16 run
# On a 24 GB card steps 2-5 use Qwen/Qwen3-8B-FP8: the bf16 weights leave room for only ~10 requests at a time, which
# gave 100 tokens/s on an A10 (23 Dec 2026), i.e. almost 5 days for step 4.
# Steps 1-2 need no Lean. Safe to stop at any time and run again: every finished batch is kept in results/e3/gen_cache*
# in the brno2 home (a server can be killed without warning: 23 Dec 2026), and finished files are skipped. SEEDS="2"
# limits it to some seeds; never run a seed here while run_goedel.pbs works on it. Results and a log go to
# beq_plus_e3run/results/e3 in the brno2 home; BEq+ is scored elsewhere (score_goedel.pbs).
set -euo pipefail

main() {
SEEDS="${SEEDS:-0 1 2}"
META="${META:-$(ls -d /storage/brno2/home/*/beq_plus_e3run /home/meta/*/beq_plus_e3run 2>/dev/null | head -1 | xargs -r dirname || true)}"
[ -n "$META" ] || { echo "beq_plus_e3run not found under /storage/brno2/home or /home/meta: is the brno2 home mounted?"; exit 1; }
unset PYTHONPATH PIP_CONSTRAINT  # set in NVIDIA's images, for their own Python packages
BRANCH="${BRANCH:-claude/project-thread-olblti}"
WORK="${WORK:-$HOME/e5a_work}"
R="$META/beq_plus_e3run/results/e3"; G="$R/generated"; J="$R/semantic/judge"; ANS="$R/semantic/answers"
E2="$META/beq_plus_e2/results/e2/generated"
PY="$WORK/venv/bin/python"
CACHE="$R/gen_cache"; OUT="$WORK/out"; IN="$WORK/in"
mkdir -p "$ANS" "$J" "$R/notebook_logs" "$CACHE" "$OUT" "$IN" "$WORK/bin"
exec > >(tee -a "$R/notebook_logs/goedel.log") 2>&1
echo "=== $(date -Is) start"
export UV_CACHE_DIR="$WORK/uv-cache" HF_HOME="$WORK/hf"
env -u LD_LIBRARY_PATH "$PY" -c "import vllm" || { echo "No Python environment in $WORK: use the server that ran E5a and E4 (its home folder)"; exit 1; }
if env -u LD_LIBRARY_PATH "$PY" -c "import torch, sys; sys.exit(not torch.cuda.is_available())"; then unset LD_LIBRARY_PATH; fi
for s in 0 1 2; do for f in "$E2/goedel-v2-8b_s$s.jsonl" "$G/goedel-v2-8b+resample_s$s.jsonl" "$J/goedel-v2-8b+resample_s$s.jsonl"; do
  [ -s "$f" ] || { echo "missing $f"; exit 1; }
done; done

# /proc instead of pgrep and ps, which a notebook image may lack
running() { local p; for p in /proc/[0-9]*; do   # the first generation found on this server
  { tr '\0' ' ' < "$p/cmdline"; } 2>/dev/null | grep -qE "[-]m experiments[.](e[24][.]generate|e3[.](semantic|loop)) " && { echo "${p#/proc/}"; return 0; }
done; true; }
parent_of() { sed -n 's/^PPid:[[:space:]]*//p' "/proc/$1/status" 2>/dev/null || true; }   # the process may just have ended
tree() { local p; echo "$1"; for p in /proc/[0-9]*; do [ "$(parent_of "${p#/proc/}")" = "$1" ] && tree "${p#/proc/}"; done; true; }
n=0
while r=$(running) && [ -n "$r" ]; do
  blind=$(ls "$ANS"/qwen3-8b+repair-from-kimina+sem-blind_s[012].jsonl 2>/dev/null | wc -l || true)
  parent=$(parent_of "$r")
  if [ "$blind" = 3 ] && [ "$(cat "/proc/$parent/comm" 2>/dev/null)" = bash ] && grep -q "e3.semantic\|e3.loop" "/proc/$r/cmdline" 2>/dev/null; then
    echo "=== $(date -Is) the blind control is done; stopping the earlier copy of this script and taking over"
    kill $(tree "$parent") 2>/dev/null || true   # parent first, so that it starts nothing new
    sleep "${RETRY_S:-20}"; continue
  fi
  [ $((n++ % 10)) = 0 ] && echo "$(date +%H:%M) an earlier run is still working on this server; waiting for the blind control ($blind of 3 files)"
  sleep "${WAIT_S:-60}"
done
nvidia-smi -L || true
# nvidia-smi shows the whole card for a MIG slice; torch shows the slice
GPU_MB=$("$PY" -c "import torch; print(torch.cuda.get_device_properties(0).total_memory // 2**20)")
echo "GPU memory: $GPU_MB MiB"
if ! "$PY" -c "import importlib.util as u, sys; sys.exit(any(u.find_spec(m) is None for m in ('lean_interact', 'tqdm', 'rich', 'zstandard')))"; then
  python3 -m uv --version >/dev/null 2>&1 || python3 -m pip install -q --user uv
  python3 -m uv pip install -q --python "$PY" lean-interact==0.11.6 tqdm rich zstandard
fi
CODE="$WORK/beq_plus_e3"
rm -rf "$CODE"; git clone -q --depth 1 -b "$BRANCH" "${REPO_URL:-https://github.com/petrkasp/beq_plus}" "$CODE"
cd "$CODE"; git log --oneline -1 | cat

# Qwen3-8B with its 32k context needs 4.5 GB of cache next to 15.3 GB of weights, and vLLM needs up to 1.5 GB
# itself: on a 24 GB card it starts only with nearly all of the memory. If that fails, a 20k context: it still
# holds a 4k prompt and the longest answer allowed (16k), so it can only matter for long repair histories.
MEM=('{}' '{"gpu_memory_utilization": 0.92, "max_num_seqs": 32, "max_model_len": 20480}'
     '{"gpu_memory_utilization": 0.92, "max_num_seqs": 32, "max_model_len": 20480, "enforce_eager": true}')
if [ "$GPU_MB" -lt 30000 ]; then
  MEM[0]='{"gpu_memory_utilization": 0.97, "max_num_seqs": 12, "max_num_batched_tokens": 4096}'
fi
level=0
gen() {  # a generation step; after a failure again with the next memory setting, which later steps keep
  while ! E3_VLLM_KWARGS="${MEM[$level]}" "$PY" -m "$@"; do
    level=$((level + 1))
    [ "$level" -lt "${#MEM[@]}" ] || { echo "=== $(date -Is) failed with every memory setting; see the errors above"; exit 1; }
    echo "=== $(date -Is) that failed; trying again with ${MEM[$level]}"
    sleep "${RETRY_S:-20}"
  done
}
put() { cp "$1" "$2.tmp"; mv "$2.tmp" "$2"; }   # complete files only

answers() {  # step 1 and 2: model source-name tag, other arguments -> semantic/answers/<source><tag>_s<s>.jsonl
  local model=$1 base=$2 tag=$3 s name; shift 3
  for s in $SEEDS; do
    name="$base$tag"_s$s
    if [ -s "$ANS/$name.jsonl" ]; then echo "$name: answers already there"; continue; fi
    cp "$G/${base}_s$s.jsonl" "$IN/source.jsonl"; cp "$J/${base}_s$s.jsonl" "$IN/judge.jsonl"
    gen experiments.e3.semantic repair --model "$model" "$@" --source "$IN/source.jsonl" --judgments "$IN/judge.jsonl" \
        --out "$OUT/unused.jsonl" --generate-only --completions "$OUT/$name.jsonl" --gen-cache "$CACHE/$name.jsonl"
    put "$OUT/$name.jsonl" "$ANS/$name.jsonl"
    echo "=== $(date -Is) $name: answers written"
  done
}
if [ "$GPU_MB" -lt 21500 ]; then
  echo "=== $(date -Is) this GPU is too small for the bf16 weights: skipping the controls (step 1)"
else
  answers kimina-7b kimina-7b+resample +sem-fresh --repair-format single --control fresh
  answers qwen3-8b qwen3-8b+repair-from-kimina +sem-blind --control blind
  echo "=== $(date -Is) BLIND CONTROL DONE"
fi

QWEN=()   # model arguments of the later steps
if [ "$GPU_MB" -lt 30000 ]; then
  echo "=== $(date -Is) trying Qwen3-8B-FP8"
  cat > "$OUT/fp8_test.py" <<'P'
import time
from vllm import LLM, SamplingParams
if __name__ == "__main__":
    llm = LLM(model="Qwen/Qwen3-8B-FP8", gpu_memory_utilization=0.92, max_num_seqs=24, max_model_len=32768)
    ask = lambda q: llm.get_tokenizer().apply_chat_template([{"role": "user", "content": q}], tokenize=False, add_generation_prompt=True)
    t = time.time()
    out = llm.generate([ask(f"What is {i} * 17? Think step by step.") for i in range(24)], SamplingParams(temperature=0, max_tokens=512))
    n = sum(len(o.outputs[0].token_ids) for o in out)
    good = sum(str(i * 17) in o.outputs[0].text for i, o in enumerate(out))
    print(f"FP8 test: {n / (time.time() - t):.0f} tokens/s, {good} of 24 answers contain the right number")
    raise SystemExit(good < 12)
P
  if "$PY" "$OUT/fp8_test.py"; then
    QWEN=(--model-path Qwen/Qwen3-8B-FP8); CACHE="$R/gen_cache_fp8"; mkdir -p "$CACHE"; level=0
    MEM[0]='{"gpu_memory_utilization": 0.92, "max_num_seqs": 24}'
    echo "=== $(date -Is) using Qwen3-8B-FP8"
  elif [ "$GPU_MB" -lt 21500 ]; then
    echo "=== $(date -Is) FP8 does not work here, and this GPU is too small for the bf16 weights"; exit 1
  else
    echo "=== $(date -Is) FP8 does not work here; staying with the bf16 weights"
  fi
fi
answers qwen3-8b goedel-v2-8b+resample +sem-qwen3 --reviser qwen3 "${QWEN[@]}"
echo "=== $(date -Is) GOEDEL CRITIQUE DONE"

# Lean + Mathlib from the bundle in the brno2 home, unpacked once into this server's home (not /tmp: pods that
# exceed their local-disk limit are evicted). stage_lean.sh calls zstd, which notebook images lack.
if ! command -v zstd >/dev/null; then
  printf '#!%s\nimport shutil, sys, zstandard\nwith open(sys.argv[-1], "rb") as f:\n    shutil.copyfileobj(zstandard.ZstdDecompressor().stream_reader(f), sys.stdout.buffer, 1 << 20)\n' "$PY" > "$WORK/bin/zstd"
  chmod +x "$WORK/bin/zstd"; export PATH="$WORK/bin:$PATH"
fi
export SCRATCHDIR="$WORK/lean" LEAN_BUNDLE_DIR="$META/lean_bundles"
mkdir -p "$SCRATCHDIR"
limit=$(cat /sys/fs/cgroup/memory.max 2>/dev/null || cat /sys/fs/cgroup/memory/memory.limit_in_bytes 2>/dev/null || echo max)
W=2; case "$limit" in ''|*[!0-9]*|????????????????*) ;; *) W=$(( (limit / 1000000000 - 16) / 8 )); [ "$W" -lt 2 ] && W=2; [ "$W" -gt 8 ] && W=8 ;; esac
LEAN=(--lean-project "$META/lean428" --workers "${WORKERS:-$W}")
echo "memory limit $limit, ${LEAN[*]}"
"$PY" - "$META/lean428" <<'P' || { echo "Lean does not work on this server; steps 1 and 2 are done and can be typechecked elsewhere"; exit 1; }
import sys, time
from lean_interact import AutoLeanServer, Command
from lean_env import make_repl_config
t = time.time()
r = AutoLeanServer(make_repl_config("v4.28.0", sys.argv[1])).run(
    Command(cmd="import Mathlib\ntheorem X (n : \u2115) : n + 0 = n := by sorry"), timeout=3600)
bad = [m.data for m in r.messages if m.severity == "error"]
print(f"Lean check after {time.time() - t:.0f} s:", bad or "ok")
sys.exit(bool(bad))
P

for s in $SEEDS; do
  name=goedel-v2-8b+resample+sem-qwen3_s$s
  if [ -s "$G/$name.meta.json" ]; then echo "$name exists"; continue; fi
  "$PY" -m experiments.e3.semantic repair --model qwen3-8b --reviser qwen3 "${QWEN[@]}" --source "$G/goedel-v2-8b+resample_s$s.jsonl" \
      --judgments "$J/goedel-v2-8b+resample_s$s.jsonl" --completions "$ANS/$name.jsonl" --out "$OUT/$name.jsonl" "${LEAN[@]}"
  put "$OUT/$name.jsonl" "$G/$name.jsonl"; put "$OUT/$name.meta.json" "$G/$name.meta.json"
done
echo "=== $(date -Is) GOEDEL CRITIQUE TYPECHECKED"

for s in $SEEDS; do
  name=qwen3-8b+repair-from-goedel_s$s; sem=qwen3-8b+repair-from-goedel+sem_s$s
  if [ ! -s "$G/$name.meta.json" ]; then
    cp "$E2/goedel-v2-8b_s$s.jsonl" "$IN/drafts.jsonl"; cp "$G/goedel-v2-8b+resample_s$s.jsonl" "$IN/checks.jsonl"
    gen experiments.e3.loop --model qwen3-8b --strategy repair --seed $s --n 8 --max-turns 4 --out "$OUT/$name.jsonl" \
        --init-from "$IN/drafts.jsonl" --init-model goedel-v2-8b --init-checks "$IN/checks.jsonl" \
        --gen-cache "$CACHE/$name.jsonl" "${QWEN[@]}" ${LOOP_EXTRA:-} "${LEAN[@]}"
    put "$OUT/$name.jsonl" "$G/$name.jsonl"; put "$OUT/$name.meta.json" "$G/$name.meta.json"
  fi
  if [ ! -s "$J/$name.jsonl" ]; then
    gen experiments.e3.semantic judge --inputs "$G/$name.jsonl" --out "$OUT/judge_$name.jsonl" --gen-cache "$CACHE/judge_$name.jsonl" "${QWEN[@]}"
    put "$OUT/judge_$name.jsonl" "$J/$name.jsonl"
  fi
  if [ ! -s "$G/$sem.meta.json" ]; then
    gen experiments.e3.semantic repair --model qwen3-8b --source "$G/$name.jsonl" --judgments "$J/$name.jsonl" \
        --out "$OUT/$sem.jsonl" --gen-cache "$CACHE/$sem.jsonl" "${QWEN[@]}" "${LEAN[@]}"
    put "$OUT/$sem.jsonl" "$G/$sem.jsonl"; put "$OUT/$sem.meta.json" "$G/$sem.meta.json"
  fi
  echo "=== $(date -Is) GOEDEL REPAIR SEED $s DONE"
done
if [ "${#QWEN[@]}" -gt 0 ]; then
  base=qwen3-8b+repair-from-kimina
  answers qwen3-8b $base +sem-fp8 --reviser fp8 "${QWEN[@]}"
  for s in $SEEDS; do
    name=$base+sem-fp8_s$s
    [ -s "$G/$name.meta.json" ] && continue
    "$PY" -m experiments.e3.semantic repair --model qwen3-8b --reviser fp8 "${QWEN[@]}" --source "$G/${base}_s$s.jsonl" \
        --judgments "$J/${base}_s$s.jsonl" --completions "$ANS/$name.jsonl" --out "$OUT/$name.jsonl" "${LEAN[@]}"
    put "$OUT/$name.jsonl" "$G/$name.jsonl"; put "$OUT/$name.meta.json" "$G/$name.meta.json"
  done
fi
echo "=== $(date -Is) ALL DONE. You can stop the server now (File > Hub Control Panel > Stop)."
}
main "$@" </dev/null
