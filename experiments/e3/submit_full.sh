#!/bin/bash
# Full E3 on MetaCentrum: compile loop, scoring and the semantic round, chained with PBS dependencies.
# Run on a frontend from the repo (a worktree is fine):
#   cd ~/beq_plus_e3run && experiments/e3/submit_full.sh            # DRY=1 to print the qsub calls only
# Per seed (SEEDS, default "0 1 2"), turn 0 from the E2 generations (E2_DIR/results/e2/generated):
#   kimina-7b     repair (chat), repair-single, resample
#   goedel-v2-8b  repair (chat), resample
#   qwen3-8b      repair (chat), resample
#   kimina-7b>qwen3-8b  repair: Kimina drafts (its E2 sample), Qwen3 repairs (file *+repair-from-kimina_s*)
# Each loop output -> score (4 shards, strict BEq+ guard = scorer default) and
#                  -> judge (Qwen3-8B) -> one semantic repair turn (+sem) -> score.
# Job ids go to results/e3/jobs.txt. Afterwards:
#   $SCOREPY -m experiments.e3.analyze results/e3/scored/*.jsonl \
#       --judgments results/e3/semantic/judge/*.jsonl --out results/e3/summary
set -euo pipefail
REPO=$PWD
E2_DIR="${E2_DIR:-$HOME/beq_plus_e2}"
SCOREPY="${SCOREPY:-$E2_DIR/.env-score/bin/python}"
SEEDS="${SEEDS:-0 1 2}"
DRY="${DRY:-0}"
N="${N:-8}"; MAX_TURNS="${MAX_TURNS:-4}"
mkdir -p results/e3
LOG=results/e3/jobs.txt

for f in "$SCOREPY" "$E2_DIR/.env-e2/bin/python"; do [ -x "$f" ] || { echo "missing $f" >&2; exit 1; }; done
for m in kimina-7b goedel-v2-8b qwen3-8b; do for s in $SEEDS; do
  [ -s "$E2_DIR/results/e2/generated/${m}_s${s}.jsonl" ] || { echo "missing E2 file ${m}_s${s}" >&2; exit 1; }
done; done

sub() {  # qsub wrapper: prints the job id
  if [ "$DRY" = 1 ]; then echo "qsub $*" >&2; echo "DRY.$RANDOM"; else qsub "$@"; fi
}
score() {  # dep, file
  sub -W depend=afterok:"$1" -J 0-3 \
    -v "REPO=$REPO,IN=$2,NSHARDS=4,OUT_DIR=results/e3/scored,PY=$SCOREPY,TIMEOUT=600,MAX_ATTEMPTS=3" \
    experiments/e2/run_score.pbs
}
run() {  # model strategy seed tag fmt init_model
  local m=$1 st=$2 s=$3 tag=$4 fmt=$5 initm=$6
  local init="$E2_DIR/results/e2/generated/${initm}_s${s}.jsonl"
  local out="results/e3/generated/${m}+${st}${tag}_s${s}.jsonl"
  local extra=""; [ "$fmt" = single ] && extra="--repair-format single"
  local j; j=$(sub -v "MODEL=$m,STRATEGY=$st,SEED=$s,REPO=$REPO,N=$N,MAX_TURNS=$MAX_TURNS,WORKERS=8,INIT=$init,INIT_MODEL=$initm,TAG=$tag,EXTRA=$extra" \
    experiments/e3/run_loop.pbs)
  local sc jd sr ss
  sc=$(score "$j" "$out")
  jd=$(sub -W depend=afterok:"$j" -v "STAGE=judge,IN=$out,REPO=$REPO" experiments/e3/run_semantic.pbs)
  local semfmt=chat; [ "$m" = kimina-7b ] && semfmt=single   # Kimina copies its answer in a chat
  sr=$(sub -W depend=afterok:"$jd" -v "STAGE=repair,IN=$out,MODEL=$m,FORMAT=$semfmt,REPO=$REPO" experiments/e3/run_semantic.pbs)
  ss=$(score "$sr" "results/e3/generated/${m}+${st}${tag}+sem_s${s}.jsonl")
  line="$m $st$tag s$s loop=$j score=$sc judge=$jd sem=$sr semscore=$ss"
  if [ "$DRY" = 1 ]; then echo "$line"; else echo "$line" | tee -a "$LOG"; fi
}

for s in $SEEDS; do
  run kimina-7b    repair   "$s" ""            chat   kimina-7b
  run kimina-7b    repair   "$s" "-single"     single kimina-7b
  run kimina-7b    resample "$s" ""            chat   kimina-7b
  run goedel-v2-8b repair   "$s" ""            chat   goedel-v2-8b
  run goedel-v2-8b resample "$s" ""            chat   goedel-v2-8b
  run qwen3-8b     repair   "$s" ""            chat   qwen3-8b
  run qwen3-8b     resample "$s" ""            chat   qwen3-8b
  run qwen3-8b     repair   "$s" "-from-kimina" chat  kimina-7b
done
