#!/bin/bash
# Replaces the held E3 BEq+ scoring arrays (put on hold by mc_retune.sh) by scoring jobs that reuse verdicts:
# statements that already have a clean verdict (E2 outputs kept at turn 0, loop finals kept by the semantic
# round, other E3 files, duplicates within a file) are copied instead of re-run in Lean (score.py --reuse).
# Run on a frontend once the E3 GPU loops have started (Metacentrum's fairshare tip: small jobs after the big
# ones). E3_DIR is the E3 run (jobs.txt, generated/, scored/); REPO is the code the scoring jobs use and needs
# score.py --reuse. Both default to the current directory, so the E3 worktree itself need not be updated:
#   cd ~/beq_plus_stage && E3_DIR=~/beq_plus_e3run DRY=1 experiments/e3/rescore.sh     # print the commands only
#   cd ~/beq_plus_stage && E3_DIR=~/beq_plus_e3run experiments/e3/rescore.sh
# Each held array (score=, semscore= in results/e3/jobs.txt) is replaced by one job over the whole file,
# `afterok` on its loop or semantic repair while that is still waiting or running; new ids go to
# results/e3/rescore_jobs.txt. Arrays without a user hold (running, finished, deleted, or only waiting for
# their dependency, like the reuse jobs of resubmit.sh) are left alone.
set -uo pipefail
REPO="${REPO:-$PWD}"
E3_DIR="$(cd "${E3_DIR:-$PWD}" && pwd)"
E2_DIR="${E2_DIR:-$HOME/beq_plus_e2}"
SCOREPY="${SCOREPY:-$E2_DIR/.env-score/bin/python}"
REUSE="${REUSE:-$E2_DIR/results/e2/scored:$E3_DIR/results/e3/scored}"
WALLTIME="${WALLTIME:-4:00:00}"
DRY="${DRY:-0}"
JOBS_TXT=$E3_DIR/results/e3/jobs.txt
LOG=$E3_DIR/results/e3/rescore_jobs.txt
[ -r "$JOBS_TXT" ] || { echo "no $JOBS_TXT: set E3_DIR to the E3 run" >&2; exit 1; }
[ -x "$SCOREPY" ] || { echo "missing $SCOREPY" >&2; exit 1; }
[ -f "$REPO/score.py" ] && grep -q -- '"--reuse"' "$REPO/score.py" || { echo "score.py here has no --reuse: update the worktree" >&2; exit 1; }

field() { qstat -f "$1" 2>/dev/null | sed -n "s/^ *$2 = //p" | head -n 1; }

declare -A LINE ORDER
i=0
while read -r m st s rest; do
  case "${rest:-}" in *loop=*) ;; *) continue ;; esac
  LINE["$m $st $s"]="$rest"; ORDER["$m $st $s"]=$((i++))
done < "$JOBS_TXT"

for k in $(for k in "${!LINE[@]}"; do echo "${ORDER[$k]}:$k"; done | sort -n | cut -d: -f2- | tr ' ' '|'); do
  k="${k//|/ }"; read -r m st s <<<"$k"
  unset F; declare -A F=()
  for tok in ${LINE[$k]}; do F["${tok%%=*}"]="${tok#*=}"; done
  for kind in score semscore; do
    old="${F[$kind]:-}"; [ -n "$old" ] || continue
    if [ "$kind" = score ]; then parent="${F[loop]}"; in="$E3_DIR/results/e3/generated/${m}+${st}_s${s#s}.jsonl"
    else parent="${F[sem]}"; in="$E3_DIR/results/e3/generated/${m}+${st}+sem_s${s#s}.jsonl"; fi
    if [ "$(field "$old" job_state)" != H ]; then echo "skip $k $kind: $old is not held"; continue; fi
    case "$(field "$old" Hold_Types)" in *u*) ;; *) echo "skip $k $kind: $old waits only for its dependency (no user hold)"; continue ;; esac
    dep=()
    case "$(field "$parent" job_state)" in
      Q|H|R|E|W|T) dep=(-W depend=afterok:"$parent") ;;
      *) [ -s "$in" ] || { echo "skip $k $kind: $parent is gone and $in is missing"; continue; } ;;
    esac
    cmd=(qsub "${dep[@]}" -l walltime="$WALLTIME"
         -v "REPO=$REPO,IN=$in,NSHARDS=1,OUT_DIR=$E3_DIR/results/e3/scored,PY=$SCOREPY,TIMEOUT=600,MAX_ATTEMPTS=3,REUSE=$REUSE"
         "$REPO/experiments/e2/run_score.pbs")
    if [ "$DRY" = 1 ]; then echo "+ ${cmd[*]}"; echo "+ qdel $old"; continue; fi
    new=$("${cmd[@]}") || { echo "qsub failed for $k $kind; kept $old" >&2; continue; }
    qdel "$old" || echo "qdel $old failed: delete it by hand" >&2
    echo "$k $kind old=$old new=$new" | tee -a "$LOG"
  done
done
