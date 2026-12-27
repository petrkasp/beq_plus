#!/bin/bash
# Scores follow-up runs inside a Kubernetes CPU job (k8s_score.yaml), when PBS starts no jobs.
#   RUNS="n3k noaug" BENCH="pnv fate" WORK=/scratch DEST=/work/followup bash experiments/e5/k8s_score.sh
# Lean 4.28 + Mathlib come from LEAN_STORE: the bundle of `stage_lean.sh pack` (lean428.tar.zst, upload it once),
# else an archive left by an earlier job, else the first job downloads them (slow: mathlib4 cloned at 0.6 MB/s).
# Resumable: finished rows are skipped. Runs whose generated files are missing are skipped with a message.
# Each Lean process is capped (LEAN_MEM_MB of address space, about 6 GB of it the mapped Mathlib files), so that
# one heavy problem can't take the whole container down. Rows that hit the cap are flagged, never counted as
# wrong; re-score them later on PBS with run_score_followup.pbs (120 GB, no cap).
set -euo pipefail
: "${RUNS:?set RUNS}" "${WORK:?set WORK}" "${DEST:?set DEST}"
BENCH="${BENCH:-pnv}"
WORKERS="${WORKERS:-3}"
LEAN_MEM_MB="${LEAN_MEM_MB:-16000}"
# The Lean REPL starts one thread per core of the node, not of the pod. 64 threads take 4.3 GB more address space
# than 4 before doing any work, so on a big node the cap was hit at once ("failed to create thread").
export LEAN_NUM_THREADS="${LEAN_NUM_THREADS:-4}"
LEAN_STORE="${LEAN_STORE:-/work/lean}"
export ELAN_HOME="$WORK/lean/elan"
export PATH="$WORK/lean/toolchain/bin:$ELAN_HOME/bin:$PATH"   # toolchain/: from the bundle
PROJECT="$WORK/lean/lean428"

if [ ! -f "$WORK/lean/.ready" ]; then
  mkdir -p "$WORK/lean" "$LEAN_STORE"
  if [ -f "$LEAN_STORE/lean428.tar.zst" ]; then
    uv run -q --no-project --with zstandard python -c "
import sys, tarfile, zstandard
with open(sys.argv[1], 'rb') as f, zstandard.ZstdDecompressor().stream_reader(f) as z, tarfile.open(fileobj=z, mode='r|') as t:
    t.extractall(sys.argv[2], filter='tar')
" "$LEAN_STORE/lean428.tar.zst" "$WORK/lean"
    mv "$WORK/lean/project" "$PROJECT"
  elif [ -f "$LEAN_STORE/lean428.tar" ]; then
    tar xf "$LEAN_STORE/lean428.tar" -C "$WORK/lean"
  else
    curl -sSfL https://raw.githubusercontent.com/leanprover/elan/master/elan-init.sh \
      | sh -s -- -y --no-modify-path --default-toolchain leanprover/lean4:v4.28.0
    ./setup_lean_project.sh "$PROJECT"
    tar cf "$LEAN_STORE/lean428.tar.$$" -C "$WORK/lean" elan lean428
    mv "$LEAN_STORE/lean428.tar.$$" "$LEAN_STORE/lean428.tar"
  fi
  touch "$WORK/lean/.ready"
fi
if [ ! -f "$WORK/venv-score/.ready" ]; then
  uv venv -q --clear --python 3.12 "$WORK/venv-score"
  uv pip install -q --python "$WORK/venv-score/bin/python" -r requirements.txt
  touch "$WORK/venv-score/.ready"
fi

status=0
for b in $BENCH; do
  case "$b" in pnv) x=""; opens="" ;; fate) x="_fate"; opens="--model-opens" ;; *) echo "unknown BENCH $b"; exit 1 ;; esac
  mkdir -p "$DEST/scored$x"
  for run in $RUNS; do
    for s in 0 1 2; do
      f="qwen3-8b-e5-${run}_s$s"
      [ -f "$DEST/generated$x/$f.meta.json" ] || { echo "$f ($b): not generated yet, skipped"; continue; }
      # second pass: only rows the first one flagged, one at a time with more memory and time
      st=0
      for pass in "$WORKERS $LEAN_MEM_MB 120 1" "1 22000 600 3"; do
        read -r w mem t attempts <<< "$pass"
        "$WORK/venv-score/bin/python" score.py --predictions "$DEST/generated$x/$f.jsonl" --out "$DEST/scored$x/$f.jsonl" \
            --workers "$w" --timeout "$t" --warmup-timeout 3600 --max-attempts "$attempts" --memory-limit-mb "$mem" \
            --reuse "$DEST/scored$x" --universe-retry $opens --lean-project "$PROJECT" && st=0 || st=$?
      done
      [ "$st" = 0 ] || status=$st
    done
    if ls "$DEST/scored$x"/qwen3-8b-e5-"${run}"_s?.jsonl >/dev/null 2>&1; then
      "$WORK/venv-score/bin/python" -m experiments.e2.compact "$DEST/scored$x"/qwen3-8b-e5-"${run}"_s?.jsonl --out-dir "$DEST/compact$x"
    fi
  done
done
echo "SCORING DONE (status $status)"
exit $status
