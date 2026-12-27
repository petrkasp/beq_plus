#!/bin/bash
# The whole strong-model comparison on a CPU notebook server (hub.cloud.e-infra.cz; no GPU needed): both benchmarks,
# seeds 0-2, repair and resampling through the e-INFRA API, and BEq+ scoring at the same time.
# Ask for 16 CPUs and 128 GB of memory, with the brno2 home mounted. In a notebook terminal:
#   curl -sLo strong.sh https://raw.githubusercontent.com/petrkasp/beq_plus/claude/project-thread-9wbfwz/experiments/strong/jupyter.sh
#   bash strong.sh
# It asks for the API key (not shown, not stored). Safe to run again: every answer is saved at once in
# ~/beq_plus_strong/results on the brno2 home, and a new run continues from there.
# Env: BENCHES, SEEDS, N, LIMIT, SCORE_WORKERS, CONCURRENCY, META (the brno2 home), WORK (local disk).
set -euo pipefail
META="${META:-$(ls -d /storage/brno2/home/*/beq_plus_e2 /home/meta/*/beq_plus_e2 2>/dev/null | head -1 | xargs -r dirname || true)}"
[ -n "$META" ] || { echo "beq_plus_e2 not found under /storage/brno2/home or /home/meta: is the brno2 home mounted?"; exit 1; }
WORK="${WORK:-/tmp/strong_work}"
BRANCH="${BRANCH:-claude/project-thread-9wbfwz}"
export OUT_DIR="${OUT_DIR:-$META/beq_plus_strong/results}"
export CONCURRENCY="${CONCURRENCY:-4}" LEAN_PROJECT="$WORK/lean428" PYTHON="$WORK/venv/bin/python"
export UV_CACHE_DIR="$WORK/uv-cache" ELAN_HOME="$WORK/elan" XDG_CACHE_HOME="$WORK/cache" PATH="$WORK/elan/bin:$PATH"
unset PYTHONPATH PIP_CONSTRAINT
mkdir -p "$WORK" "$OUT_DIR/logs"
exec 9>"$OUT_DIR/.lock"
flock -n 9 || { echo "Another run is already using $OUT_DIR. Stop it first."; exit 1; }

if [ -z "${OPENAI_API_KEY:-}" ]; then
  read -rsp "e-INFRA API key (it stays invisible), then Enter: " OPENAI_API_KEY </dev/tty; echo
fi
export OPENAI_API_KEY
code=$(curl -s -o /dev/null -w '%{http_code}' -K - https://llm.ai.e-infra.cz/v1/models <<<"header = \"Authorization: Bearer $OPENAI_API_KEY\"")
[ "$code" = 200 ] || { echo "The API refused the key (HTTP $code). Run the script again with the right key."; exit 1; }

# Lean loads far more slowly from the network home, so everything it needs goes to the local disk (about 15 GB).
if [ ! -x "$PYTHON" ] || ! "$PYTHON" -c "import lean_interact, openai" 2>/dev/null; then
  python3 -m pip install -q --user uv
  python3 -m uv venv -q --clear --python 3.12 "$WORK/venv"
fi
[ -d "$WORK/beq_plus" ] || git clone -q --depth 1 -b "$BRANCH" https://github.com/petrkasp/beq_plus "$WORK/beq_plus"
cd "$WORK/beq_plus"
git pull -q --ff-only || true
"$PYTHON" -c "import lean_interact, openai" 2>/dev/null || python3 -m uv pip install -q --python "$PYTHON" -r requirements.txt openai
if [ ! -f "$WORK/lean.ok" ]; then
  echo "Installing Lean and Mathlib (about 5 minutes)"
  curl -sSfL https://raw.githubusercontent.com/leanprover/elan/master/elan-init.sh | sh -s -- -y --no-modify-path --default-toolchain none
  elan default leanprover/lean4:v4.28.0
  ./setup_lean_project.sh "$LEAN_PROJECT" >"$OUT_DIR/logs/lean_setup.log" 2>&1
  touch "$WORK/lean.ok"
fi

# 3 Lean processes check statements between the turns; the rest score. About 9 GB each (some proofs need that).
mem=$(cat /sys/fs/cgroup/memory.max 2>/dev/null || echo max)
[ "$mem" = max ] && mem=$(awk '/MemTotal/{print $2*1024}' /proc/meminfo)
cpus=$(nproc)
read -r quota period 2>/dev/null </sys/fs/cgroup/cpu.max || quota=max
[ "$quota" = max ] || cpus=$((quota / period))
workers=$(( mem / 9000000000 - 3 )); [ "$workers" -gt $((cpus - 4)) ] && workers=$((cpus - 4)); [ "$workers" -lt 1 ] && workers=1
SCORE_WORKERS="${SCORE_WORKERS:-$workers}"
echo "$cpus CPUs, $((mem / 1000000000)) GB: $SCORE_WORKERS scoring workers. Results: $OUT_DIR"

runs=()
for seed in ${SEEDS:-0 1 2}; do for bench in ${BENCHES:-pnv fate}; do for strategy in resample repair; do
  runs+=("$bench $strategy $seed")
done; done; done
meta_of() { echo "$OUT_DIR/$1/generated/${MODEL:-gpt-oss-120b}+$2_s$3.meta.json"; }

generate() {
  for r in "${runs[@]}"; do
    read -r bench strategy seed <<<"$r"
    [ -f "$(meta_of $r)" ] && continue
    BENCH=$bench STRATEGY=$strategy SEED=$seed SCORE=0 WORKERS=3 experiments/strong/run_loop.sh || return 1
  done
}
generate >>"$OUT_DIR/logs/generate.log" 2>&1 &
gen=$!
trap 'kill $gen 2>/dev/null || true' EXIT
failed=0
for r in "${runs[@]}"; do
  read -r bench strategy seed <<<"$r"
  echo "$(date '+%d.%m. %H:%M') waiting for the answers: $r"
  while [ ! -f "$(meta_of $r)" ]; do
    if ! kill -0 $gen 2>/dev/null && [ ! -f "$(meta_of $r)" ]; then
      echo "Generation stopped. Last lines of the log:"; tail -5 "$OUT_DIR/logs/generate.log"
      echo "Run the script again to continue."; exit 1
    fi
    sleep 20
  done
  echo "$(date '+%d.%m. %H:%M') scoring: $r"
  BENCH=$bench STRATEGY=$strategy SEED=$seed GENERATE=0 WORKERS=$SCORE_WORKERS experiments/strong/run_loop.sh \
    >>"$OUT_DIR/logs/score.log" 2>&1 || { echo "scoring failed: $r (see $OUT_DIR/logs/score.log)"; failed=1; }
done
[ "$failed" = 0 ] || { echo "Some scoring failed. Run the script again."; exit 1; }
echo "FINISHED. Stop the server now (File > Hub Control Panel > Stop)."
