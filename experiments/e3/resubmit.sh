#!/bin/bash
# Resubmits one E3 chain whose loop failed (e.g. killed for lack of memory) or whose dependents PBS
# deleted: the loop resumes from its checkpoint (<out>.state.jsonl; trajectories frozen by a Lean
# failure are re-checked), then judge -> semantic repair as in submit_full.sh, and both BEq+ scoring
# jobs with verdict reuse as in rescore.sh. Run on a frontend:
#   cd ~/beq_plus_stage && E3_DIR=~/beq_plus_e3run DRY=1 experiments/e3/resubmit.sh kimina-7b repair 0
#   cd ~/beq_plus_stage && E3_DIR=~/beq_plus_e3run experiments/e3/resubmit.sh kimina-7b repair 0
# SETUP as in jobs.txt: repair, repair-single, resample, repair-from-kimina (qwen3-8b only).
# The loop, judge and repair jobs run the E3 run's own code (E3_DIR, like the rest of the run);
# the scoring jobs run this repo's (REPO, needs score.py --reuse). The new ids are appended to
# jobs.txt in its format, so later scripts find the newest chain.
# Env: LOOP_SELECT (e.g. "1:ncpus=4:ngpus=1:mem=80gb:scratch_local=20gb:gpu_mem=40gb"; default: the
# script's own), LOOP_WALLTIME (default 24 h for qwen3-8b, else 8 h), SEM_WALLTIME (8 h), DRY.
set -euo pipefail
[ $# -eq 3 ] || { echo "usage: $0 MODEL SETUP SEED" >&2; exit 2; }
m=$1; setup=$2; s=$3
REPO="${REPO:-$PWD}"
E3_DIR="$(cd "${E3_DIR:-$PWD}" && pwd)"
E2_DIR="${E2_DIR:-$HOME/beq_plus_e2}"
SCOREPY="${SCOREPY:-$E2_DIR/.env-score/bin/python}"
REUSE="${REUSE:-$E2_DIR/results/e2/scored:$E3_DIR/results/e3/scored}"
DRY="${DRY:-0}"
case "$m" in qwen3-8b) LOOP_WALLTIME="${LOOP_WALLTIME:-24:00:00}" ;; *) LOOP_WALLTIME="${LOOP_WALLTIME:-8:00:00}" ;; esac
SEM_WALLTIME="${SEM_WALLTIME:-8:00:00}"

st=$setup; tag=""; fmt=chat; initm=$m; extra=""
case "$setup" in
  repair|resample) ;;
  repair-single) st=repair; tag=-single; fmt=single; extra="--repair-format single" ;;
  repair-from-kimina) st=repair; tag=-from-kimina; initm=kimina-7b ;;
  *) echo "unknown SETUP $setup" >&2; exit 2 ;;
esac
init="$E2_DIR/results/e2/generated/${initm}_s${s}.jsonl"
out="results/e3/generated/${m}+${st}${tag}_s${s}.jsonl"
[ -s "$init" ] || { echo "missing $init" >&2; exit 1; }
[ -x "$SCOREPY" ] || { echo "missing $SCOREPY" >&2; exit 1; }
grep -q -- '"--reuse"' "$REPO/score.py" || { echo "score.py in $REPO has no --reuse" >&2; exit 1; }
if [ -s "$E3_DIR/$out.state.jsonl" ]; then echo "resuming from $out.state.jsonl"; else echo "no checkpoint: the loop starts from turn 0"; fi

sub() {
  if [ "$DRY" = 1 ]; then echo "+ qsub $*" >&2; echo "DRY.$RANDOM"; else qsub "$@"; fi
}
sel=(); [ -n "${LOOP_SELECT:-}" ] && sel=(-l "select=$LOOP_SELECT")
cd "$E3_DIR"
j=$(sub ${sel[@]+"${sel[@]}"} -l walltime="$LOOP_WALLTIME" \
  -v "MODEL=$m,STRATEGY=$st,SEED=$s,REPO=$E3_DIR,N=8,MAX_TURNS=4,WORKERS=8,INIT=$init,INIT_MODEL=$initm,TAG=$tag,EXTRA=$extra" \
  experiments/e3/run_loop.pbs)
score() {  # dependency, input file
  sub -W depend=afterok:"$1" -l walltime=4:00:00 \
    -v "REPO=$REPO,IN=$E3_DIR/$2,NSHARDS=1,OUT_DIR=$E3_DIR/results/e3/scored,PY=$SCOREPY,TIMEOUT=600,MAX_ATTEMPTS=3,REUSE=$REUSE" \
    "$REPO/experiments/e2/run_score.pbs"
}
sc=$(score "$j" "$out")
jd=$(sub -W depend=afterok:"$j" -l walltime="$SEM_WALLTIME" -v "STAGE=judge,IN=$out,REPO=$E3_DIR" experiments/e3/run_semantic.pbs)
semfmt=chat; [ "$m" = kimina-7b ] && semfmt=single   # as submit_full.sh: Kimina copies its answer in a chat
sr=$(sub -W depend=afterok:"$jd" -l walltime="$SEM_WALLTIME" -v "STAGE=repair,IN=$out,MODEL=$m,FORMAT=$semfmt,REPO=$E3_DIR" experiments/e3/run_semantic.pbs)
ss=$(score "$sr" "results/e3/generated/${m}+${st}${tag}+sem_s${s}.jsonl")
line="$m $st$tag s$s loop=$j score=$sc judge=$jd sem=$sr semscore=$ss"
if [ "$DRY" = 1 ]; then echo "$line"; else echo "$line" | tee -a results/e3/jobs.txt; fi
