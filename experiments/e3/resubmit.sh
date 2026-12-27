#!/bin/bash
# Resubmits one E3 chain, or its tail, e.g. after the loop failed (killed for lack of memory, context
# overflow) or PBS dropped or lost a dependency (mc_deps.sh finds those):
#   FROM=loop (default)  loop -> score; loop -> judge -> semantic repair -> semscore
#   FROM=judge           judge -> semantic repair -> semscore
#   FROM=sem             semantic repair -> semscore (the judge's verdicts are kept)
#   FROM=score           only the BEq+ scoring of the loop output
#   FROM=semscore        only the BEq+ scoring of the semantic-repair output
# The loop resumes from its checkpoint (<out>.state.jsonl; trajectories frozen by a Lean failure are
# re-checked). A new job whose parent still waits or runs gets afterok on it; a parent that is done must
# have left its output file. Scoring reuses verdicts as in rescore.sh. REPLACE=1 first deletes the jobs
# being replaced (the chain's current ids from jobs.txt and rescore_jobs.txt) if they have not started,
# and stops if one is running. Run on a frontend:
#   cd ~/beq_plus_stage && E3_DIR=~/beq_plus_e3run DRY=1 experiments/e3/resubmit.sh kimina-7b repair 0
#   cd ~/beq_plus_stage && E3_DIR=~/beq_plus_e3run experiments/e3/resubmit.sh kimina-7b repair 0
#   cd ~/beq_plus_stage && E3_DIR=~/beq_plus_e3run FROM=judge REPLACE=1 experiments/e3/resubmit.sh kimina-7b resample 0
# SETUP as in jobs.txt: repair, repair-single, resample, repair-from-kimina (qwen3-8b only).
# The loop, judge and repair jobs run the E3 run's own code (E3_DIR, like the rest of the run);
# the scoring jobs run this repo's (REPO, needs score.py --reuse). The chain's ids after the change are
# appended to jobs.txt in its format, so later scripts find the newest chain.
# Env: FROM, REPLACE, LOOP_SELECT (default 1:ncpus=4:ngpus=1:mem=80gb:scratch_local=20gb:gpu_mem=40gb, 64gb for
# kimina-7b; the E3 run's run_loop.pbs asks for 12 CPUs), LOOP_WALLTIME (default 24 h for qwen3-8b, else 8 h),
# SEM_WALLTIME (8 h), DRY.
set -euo pipefail
trap 'record; echo "resubmit.sh stopped (line $LINENO): run the same command again once PBS answers" >&2' ERR
trap '' PIPE   # a closed stdout makes echo fail (then ERR records the new ids) instead of killing the script
trap '' TERM   # qdel of the watcher that runs this: finish (a few PBS calls) and record the ids, not stop halfway
RECORDED=0
record() {  # append the chain's ids to jobs.txt once anything new was submitted (also when stopped halfway,
            # so that the same command run again finds and replaces the new jobs); the newest line wins
  [ "$DRY" != 1 ] && [ "$RECORDED" = 0 ] || return 0
  local k new=0
  for k in loop score judge sem semscore; do [ "${ID[$k]:-}" = "${OLD[$k]:-}" ] || new=1; done
  [ "$new" = 1 ] || return 0
  echo "$key loop=${ID[loop]:-} score=${ID[score]:-} judge=${ID[judge]:-} sem=${ID[sem]:-} semscore=${ID[semscore]:-}" >>"$JOBS_TXT"
  RECORDED=1
}
[ $# -eq 3 ] || { echo "usage: $0 MODEL SETUP SEED" >&2; exit 2; }
m=$1; setup=$2; s=$3
REPO="${REPO:-$PWD}"
E3_DIR="$(cd "${E3_DIR:-$PWD}" && pwd)"
E2_DIR="${E2_DIR:-$HOME/beq_plus_e2}"
SCOREPY="${SCOREPY:-$E2_DIR/.env-score/bin/python}"
REUSE="${REUSE:-$E2_DIR/results/e2/scored:$E3_DIR/results/e3/scored}"
FROM="${FROM:-loop}"; REPLACE="${REPLACE:-0}"; DRY="${DRY:-0}"
case "$m" in qwen3-8b) LOOP_WALLTIME="${LOOP_WALLTIME:-24:00:00}" ;; *) LOOP_WALLTIME="${LOOP_WALLTIME:-8:00:00}" ;; esac
case "$m" in kimina-7b) mem=64gb ;; *) mem=80gb ;; esac
LOOP_SELECT="${LOOP_SELECT:-1:ncpus=4:ngpus=1:mem=$mem:scratch_local=20gb:gpu_mem=40gb}"
SEM_WALLTIME="${SEM_WALLTIME:-8:00:00}"
case "$FROM" in loop|judge|sem|score|semscore) ;; *) echo "FROM must be loop, judge, sem, score or semscore" >&2; exit 2 ;; esac

st=$setup; tag=""; initm=$m; extra=""
case "$setup" in
  repair|resample) ;;
  repair-single) st=repair; tag=-single; extra="--repair-format single" ;;
  repair-from-kimina) st=repair; tag=-from-kimina; initm=kimina-7b ;;
  *) echo "unknown SETUP $setup" >&2; exit 2 ;;
esac
init="$E2_DIR/results/e2/generated/${initm}_s${s}.jsonl"
out="results/e3/generated/${m}+${st}${tag}_s${s}.jsonl"
semout="results/e3/generated/${m}+${st}${tag}+sem_s${s}.jsonl"
judgeout="results/e3/semantic/judge/${m}+${st}${tag}_s${s}.jsonl"   # as run_semantic.pbs
key="$m $st$tag s$s"
JOBS_TXT="$E3_DIR/results/e3/jobs.txt"
RESCORE_TXT="$E3_DIR/results/e3/rescore_jobs.txt"
[ -s "$init" ] || { echo "missing $init" >&2; exit 1; }
[ -x "$SCOREPY" ] || { echo "missing $SCOREPY" >&2; exit 1; }
grep -q -- '"--reuse"' "$REPO/score.py" || { echo "score.py in $REPO has no --reuse" >&2; exit 1; }

short() { echo "${1%%.*}"; }   # 26424269[].pbs-m1.metacentrum.cz -> 26424269[]
TMPQ=$(mktemp); trap 'rm -f "$TMPQ"' EXIT
# job_state of a job: "" once it has finished or been deleted (qstat fails then, which is no error here),
# "?" if PBS did not answer three times (e.g. "Failed to receive auth token", seen on 15 Dec)
state() {
  [ -n "$1" ] || return 0
  local i out
  for i in 1 2 3; do
    if out=$(qstat -f "$1" 2>"$TMPQ"); then sed -n 's/^ *job_state = //p' <<<"$out" | head -n 1; return 0; fi
    case "$(cat "$TMPQ")" in *"has finished"*|*"Unknown Job"*|*"has been deleted"*) return 0 ;; esac
    sleep 5
  done
  echo "?"
}
follow() {  # kind id -> its newest id after the replacements logged by rescore.sh
  local kind=$1 id=$2 nxt
  while [ -n "$id" ]; do
    nxt=$(awk -v p="$key $kind old=" -v id="$(short "$id")" '
      index($0, p) == 1 { o = $0; sub(/.* old=/, "", o); sub(/ .*/, "", o); sub(/\..*/, "", o)
                          if (o == id) { n = $0; sub(/.* new=/, "", n); last = n } }
      END { print last }' "$RESCORE_TXT" 2>/dev/null || true)
    [ -n "$nxt" ] && [ "$(short "$nxt")" != "$(short "$id")" ] || break
    id=$nxt
  done
  echo "$id"
}

# the chain's current ids: the newest jobs.txt line for it, scoring ids followed through rescore_jobs.txt
declare -A ID=()
line=$(awk -v k="$key loop=" 'index($0, k) == 1' "$JOBS_TXT" 2>/dev/null | tail -n 1 || true)
for tok in $line; do case "$tok" in *=*) ID["${tok%%=*}"]="${tok#*=}" ;; esac; done
for kind in score semscore; do ID[$kind]=$(follow "$kind" "${ID[$kind]:-}"); done
declare -A OLD=(); for k in "${!ID[@]}"; do OLD[$k]=${ID[$k]}; done
if [ "$FROM" != loop ] && [ -z "${ID[loop]:-}" ]; then echo "no chain for '$key' in $JOBS_TXT" >&2; exit 1; fi
echo "current chain: loop=${ID[loop]:-} score=${ID[score]:-} judge=${ID[judge]:-} sem=${ID[sem]:-} semscore=${ID[semscore]:-}"

sub() {  # qsub; tried once more after a PBS connection error
  if [ "$DRY" = 1 ]; then echo "+ qsub $*" >&2; echo "DRY.$RANDOM"; return 0; fi
  local i out
  for i in 1 2; do
    if out=$(qsub "$@" 2>"$TMPQ"); then echo "$out"; return 0; fi
    cat "$TMPQ" >&2
    case "$(cat "$TMPQ")" in *auth*|*onnect*|*Permission*|*"timed out"*) sleep 10 ;; *) return 1 ;; esac
  done
  return 1
}
linked() {  # parent child: warn if PBS did not record the link on the parent's side (it would never release it).
            # PBS can take a few seconds to record it (26531573 listed 26531575 later on 15 Dec), so look 3 times.
  [ "$DRY" = 1 ] && return 0
  local i
  for i in 1 2 3; do
    { qstat -f "$1" 2>/dev/null || true; } | tr -d '\n\t' | grep -q "beforeok:[^ ]*$(short "$2")" && return 0
    sleep 5
  done
  echo "WARNING: $(short "$1") does not list $(short "$2"), so PBS may never release it (mc_deps.sh; after_loops.pbs replaces it)" >&2
}
drop() {  # delete a job of the current chain that has not started; stop if that fails
  local id=$1 js i
  [ -n "$id" ] || return 0
  js=$(state "$id")
  case "$js" in
    "") return 0 ;;   # finished or gone
    Q|H|W|T) ;;
    "?") echo "PBS did not answer about $id: nothing submitted for this chain, run this again" >&2; exit 1 ;;
    *) echo "$id is $js: stop it first or choose another FROM" >&2; exit 1 ;;
  esac
  if [ "$DRY" = 1 ]; then echo "+ qdel $id ($js)"; return 0; fi
  if [ "$js" = Q ]; then   # hold it first, so it cannot start between this check and the qdel
    qhold -h u "$id" 2>/dev/null || true
    case "$(state "$id")" in
      ""|Q|H|W|T) ;;
      *) echo "$id started meanwhile: stop it first or choose another FROM" >&2; exit 1 ;;
    esac
  fi
  for i in 1 2 3; do
    qdel "$id" 2>/dev/null || true
    if [ -z "$(state "$id")" ]; then echo "deleted $id ($js)"; return 0; fi
    sleep 5
  done
  echo "could not delete $id: nothing submitted for this chain, run this again" >&2; exit 1
}
after() {  # parent id, file it leaves -> qsub dependency (none once the parent is done and left the file)
  local js; js=$(state "$1")
  case "$js" in
    Q|H|W|T|R|E|B) echo "-W depend=afterok:$1" ;;
    "?") echo "PBS did not answer about $1: nothing changed, run this again" >&2; return 1 ;;
    *) [ -s "$E3_DIR/$2" ] || { echo "${1:-the parent} is not waiting or running and $2 is missing" >&2; return 1; } ;;
  esac
}
score() {  # dependency args, input file
  sub $1 -l walltime=4:00:00 \
    -v "REPO=$REPO,IN=$E3_DIR/$2,NSHARDS=1,OUT_DIR=$E3_DIR/results/e3/scored,PY=$SCOREPY,TIMEOUT=600,MAX_ATTEMPTS=3,REUSE=$REUSE" \
    "$REPO/experiments/e2/run_score.pbs"
}

# check the parents before deleting anything
dep=""
case "$FROM" in
  judge|score) dep=$(after "${ID[loop]}" "$out") ;;
  sem) dep=$(after "${ID[judge]:-}" "$judgeout") ;;
  semscore) dep=$(after "${ID[sem]:-}" "$semout") ;;
esac
if [ "$REPLACE" = 1 ]; then
  case "$FROM" in
    loop) for k in loop score judge sem semscore; do drop "${ID[$k]:-}"; done ;;
    judge) for k in judge sem semscore; do drop "${ID[$k]:-}"; done ;;
    sem) for k in sem semscore; do drop "${ID[$k]:-}"; done ;;
    score|semscore) drop "${ID[$FROM]:-}" ;;
  esac
fi

cd "$E3_DIR"
semfmt=chat; [ "$m" = kimina-7b ] && semfmt=single   # as submit_full.sh: Kimina copies its answer in a chat
case "$FROM" in
  loop)
    if [ -s "$out.state.jsonl" ]; then echo "resuming from $out.state.jsonl"; else echo "no checkpoint: the loop starts from turn 0"; fi
    ID[loop]=$(sub -l select="$LOOP_SELECT" -l walltime="$LOOP_WALLTIME" \
      -v "MODEL=$m,STRATEGY=$st,SEED=$s,REPO=$E3_DIR,N=8,MAX_TURNS=4,WORKERS=8,INIT=$init,INIT_MODEL=$initm,TAG=$tag,EXTRA=$extra" \
      experiments/e3/run_loop.pbs)
    ID[score]=$(score "-W depend=afterok:${ID[loop]}" "$out"); linked "${ID[loop]}" "${ID[score]}"
    dep="-W depend=afterok:${ID[loop]}" ;;
  score) ID[score]=$(score "$dep" "$out"); [ -z "$dep" ] || linked "${ID[loop]}" "${ID[score]}" ;;
  semscore) ID[semscore]=$(score "$dep" "$semout"); [ -z "$dep" ] || linked "${ID[sem]}" "${ID[semscore]}" ;;
esac
if [ "$FROM" = loop ] || [ "$FROM" = judge ]; then
  ID[judge]=$(sub $dep -l walltime="$SEM_WALLTIME" -v "STAGE=judge,IN=$out,REPO=$E3_DIR" experiments/e3/run_semantic.pbs)
  [ -z "$dep" ] || linked "${ID[loop]}" "${ID[judge]}"
  dep="-W depend=afterok:${ID[judge]}"
fi
if [ "$FROM" = loop ] || [ "$FROM" = judge ] || [ "$FROM" = sem ]; then
  ID[sem]=$(sub $dep -l walltime="$SEM_WALLTIME" \
    -v "STAGE=repair,IN=$out,MODEL=$m,FORMAT=$semfmt,REPO=$E3_DIR" experiments/e3/run_semantic.pbs)
  [ -z "$dep" ] || linked "${dep##*:}" "${ID[sem]}"
  ID[semscore]=$(score "-W depend=afterok:${ID[sem]}" "$semout"); linked "${ID[sem]}" "${ID[semscore]}"
fi
record   # jobs.txt first: a closed stdout must not lose the new ids
echo "$key loop=${ID[loop]} score=${ID[score]:-} judge=${ID[judge]:-} sem=${ID[sem]:-} semscore=${ID[semscore]:-}"
