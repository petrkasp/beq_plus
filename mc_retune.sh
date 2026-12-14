#!/bin/bash
# Queue changes from the compute strategy (Dec 2026) for jobs that are already submitted. Nothing is
# deleted and every change can be undone (qalter back, `qrls -h u`):
#   - E3 Kimina and Goedel-V2 loops, all judge and semantic-repair jobs: walltime -> 8 h (they need 0.5-2 h;
#     a shorter request lets the scheduler start them in gaps). Qwen3-8B loops keep their 24 h.
#   - E4 smoke test: walltime -> 6 h; it and the E3 seed-0 loops move ahead of our other queued jobs (qorder).
#   - E3 BEq+ scoring arrays (score=, semscore=): user hold, so CPU scoring doesn't eat the fairshare the GPU
#     jobs need. Later, experiments/e3/rescore.sh replaces them by scoring jobs that reuse verdicts.
# Usage (on a frontend, from this repo):
#   DRY=1 ./mc_retune.sh [E4_SMOKE_ID] [JOBS_TXT]    # print the commands only
#   ./mc_retune.sh 26435173
# JOBS_TXT defaults to ~/beq_plus_e3run/results/e3/jobs.txt (written by experiments/e3/submit_full.sh).
set -uo pipefail
SMOKE="${1:-}"
JOBS_TXT="${2:-$HOME/beq_plus_e3run/results/e3/jobs.txt}"
DRY="${DRY:-0}"
SHORT="${SHORT_WALLTIME:-8:00:00}"
SMOKE_WT="${SMOKE_WALLTIME:-6:00:00}"
[ -r "$JOBS_TXT" ] || { echo "cannot read $JOBS_TXT" >&2; exit 1; }

run() { echo "+ $*"; if [ "$DRY" != 1 ]; then "$@" || echo "  ^ failed (exit $?)"; fi; }
field() { qstat -f "$1" 2>/dev/null | sed -n "s/^ *$2 = //p" | head -n 1; }
secs() { local IFS=:; set -- $1; echo $(( 10#${1:-0} * 3600 + 10#${2:-0} * 60 + 10#${3:-0} )); }
jobnum() { local n="${1%%.*}"; echo "${n%%[*}"; }
waiting() { case "$(field "$1" job_state)" in Q|H) return 0 ;; *) return 1 ;; esac; }

shorten() {  # id walltime: lower the requested walltime of a queued or held job, never raise it
  local id=$1 want=$2 have
  waiting "$id" || { echo "  skip $id: not queued or held"; return; }
  have=$(field "$id" Resource_List.walltime)
  if [ -n "$have" ] && [ "$(secs "$have")" -gt "$(secs "$want")" ]; then
    run qalter -l walltime="$want" "$id"
  else
    echo "  keep $id: walltime ${have:-?}"
  fi
}

# Latest line per (model, setup, seed): a resubmission appends a new line for the same run.
declare -A LINE ORDER
i=0
while read -r m st s rest; do
  case "${rest:-}" in *loop=*) ;; *) continue ;; esac
  LINE["$m $st $s"]="$rest"; ORDER["$m $st $s"]=$((i++))
done < "$JOBS_TXT"
echo "${#LINE[@]} E3 runs in $JOBS_TXT"

front=(); others=()
if [ -n "$SMOKE" ]; then
  echo "== E4 smoke test $SMOKE"
  shorten "$SMOKE" "$SMOKE_WT"
  [ "$(field "$SMOKE" job_state)" = Q ] && front+=("$SMOKE")
fi
for k in $(for k in "${!LINE[@]}"; do echo "${ORDER[$k]}:$k"; done | sort -n | cut -d: -f2- | tr ' ' '|'); do
  k="${k//|/ }"; read -r m st s <<<"$k"
  unset F; declare -A F=()
  for tok in ${LINE[$k]}; do F["${tok%%=*}"]="${tok#*=}"; done
  echo "== $k"
  case "$m" in kimina*|goedel*) shorten "${F[loop]}" "$SHORT" ;; esac
  for j in "${F[judge]:-}" "${F[sem]:-}"; do [ -n "$j" ] && shorten "$j" "$SHORT"; done
  for j in "${F[score]:-}" "${F[semscore]:-}"; do
    [ -n "$j" ] || continue
    if waiting "$j"; then run qhold -h u "$j"; else echo "  skip $j: not queued or held"; fi
  done
  if [ "$(field "${F[loop]}" job_state)" = Q ]; then
    if [ "$s" = s0 ]; then front+=("${F[loop]}"); else others+=("${F[loop]}"); fi
  fi
done

# Put every front job (E4 smoke test, E3 seed 0) ahead of the other queued loops: qorder swaps the places of
# two jobs, so each front job behind the first ${#front[@]} places swaps with an other job inside them.
n=${#front[@]}
mapfile -t all < <(for j in "${front[@]}" "${others[@]}"; do echo "$(jobnum "$j") $j"; done | sort -n | cut -d' ' -f2)
declare -A isfront=()
for j in "${front[@]}"; do isfront["$j"]=1; done
late=(); early=()
for j in "${all[@]:$n}"; do [ -n "${isfront[$j]:-}" ] && late+=("$j"); done
for j in "${all[@]:0:$n}"; do [ -z "${isfront[$j]:-}" ] && early+=("$j"); done
echo "== order: ${n} front jobs, ${#late[@]} of them behind other loops"
for x in "${!late[@]}"; do run qorder "${late[$x]}" "${early[$x]}"; done
echo "done$([ "$DRY" = 1 ] && echo ' (dry run, nothing changed)')"
