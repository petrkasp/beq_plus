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

run() {  # prints the command, runs it unless DRY=1, returns its status
  echo "+ $*"; [ "$DRY" = 1 ] && return 0
  "$@" && return 0
  local rc=$?; echo "  ^ failed (exit $rc)"; return $rc
}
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
# qorder is its own inverse, so a second run must see the current order: it is taken from `qstat -u`
# (which lists jobs in queue order), and swaps already made are also recorded in $STATE and never repeated.
STATE="${RETUNE_STATE:-$HOME/.mc_retune_qorder}"
declare -A POS=()
p=0
while read -r id; do POS["$(jobnum "$id")"]=$((p++)); done < <(qstat -u "$USER" 2>/dev/null | awk 'f {print $1} /^---/ {f = 1}')
by=queue
for j in "${front[@]}" "${others[@]}"; do [ -n "${POS[$(jobnum "$j")]:-}" ] || by=jobnumber; done
place() { if [ "$by" = queue ]; then echo "${POS[$(jobnum "$1")]}"; else jobnum "$1"; fi; }
n=${#front[@]}
mapfile -t all < <(for j in "${front[@]}" "${others[@]}"; do echo "$(place "$j") $j"; done | sort -n | cut -d' ' -f2)
declare -A isfront=()
for j in "${front[@]}"; do isfront["$j"]=1; done
late=(); early=()
for j in "${all[@]:$n}"; do [ -n "${isfront[$j]:-}" ] && late+=("$j"); done
for j in "${all[@]:0:$n}"; do [ -z "${isfront[$j]:-}" ] && early+=("$j"); done
echo "== order (by $by): ${n} front jobs, ${#late[@]} of them behind other loops"
for x in "${!late[@]}"; do
  pair="$(jobnum "${late[$x]}") $(jobnum "${early[$x]}")"
  if grep -qxF "$pair" "$STATE" 2>/dev/null; then echo "  already swapped once: $pair (see $STATE)"; continue; fi
  if run qorder "${late[$x]}" "${early[$x]}" && [ "$DRY" != 1 ]; then echo "$pair" >> "$STATE"; fi
done
echo "done$([ "$DRY" = 1 ] && echo ' (dry run, nothing changed)')"
