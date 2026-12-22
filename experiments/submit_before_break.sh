#!/bin/bash
# Short runs to start before MetaCentrum's break (no new PBS jobs from 23 Dec 2026 afternoon to 3 Jan 2027).
# Run on a frontend from ~/beq_plus_stage; DRY=1 prints the qsub calls only.
#  1. E4: held-out evaluation of the learned playbooks (1 GPU job, then 1 scoring job)
#  2. E3: ablation of the semantic round's critique (2 GPU jobs, each with 1 scoring job)
#  3. E1 on the E2 models: E2's samples against the original ProofNet and ProofNet# references (9 CPU jobs)
# The cluster is full, so the jobs ask for little (GPU: 2 CPUs, 2-4 h; scoring: 8 CPUs; 6 workers filled 40 GB and stalled, hence 72).
# Every parent has one dependent (PBS here only releases the first). All jobs resume when submitted again.
set -euo pipefail
REPO=$PWD
E2="$HOME/beq_plus_e2"; E3="$HOME/beq_plus_e3run"; E4="$HOME/beq_plus_e4"
PY="$E2/.env-score/bin/python"
LOG="$HOME/before_break_jobs.txt"
need=("$PY" "$E2/.env-e2/bin/python" "$E4"/results/e4/train/kimina-7b_f{0,1}/final_playbook.json)
for s in 0 1 2; do
  for b in kimina-7b+resample qwen3-8b+repair-from-kimina; do
    need+=("$E3/results/e3/generated/${b}_s$s.jsonl" "$E3/results/e3/semantic/judge/${b}_s$s.jsonl")
  done
  for m in kimina-7b goedel-v2-8b qwen3-8b; do need+=("$E2/results/e2/generated/${m}_s$s.jsonl"); done
done
for f in "${need[@]}"; do [ -s "$f" ] || { echo "missing $f" >&2; exit 1; }; done
mkdir -p "$E4/results/e4/generated" "$E4/results/e4/scored" "$E2/results/e2/scored_refs"

sub() { if [ "${DRY:-0}" = 1 ]; then echo "qsub $*" >&2; echo "DRY$RANDOM"; else qsub "$@"; fi; }
score() {  # dependency ('' = none), input, output dir, reuse, more variables
  local dep=()
  [ -n "$1" ] && dep=(-W "depend=afterok:$1")
  # Independent jobs start 4 min apart: they share LeanInteract's cache lock on NFS (see lean_env._repl_config).
  [ -z "$1" ] && { dep=(-a "$(date -d "+$((4 * NTH)) min" +%Y%m%d%H%M)"); }
  sub ${dep[@]+"${dep[@]}"} -l select=1:ncpus=8:mem=72gb:scratch_local=16gb -v "REPO=$REPO,PY=$PY,WORKERS=6,IN=$2,OUT_DIR=$3,REUSE=$4$5" experiments/e2/run_score.pbs
}
note() { if [ "${DRY:-0}" = 1 ]; then echo "$*"; else echo "$*" | tee -a "$LOG"; fi; }

g=$(sub -v "REPO=$REPO,E4_DIR=$E4" experiments/e4/run_eval_all.pbs)
s=$(score "$g" "$E4/results/e4/generated/kimina-7b+ace-final_all.jsonl" "$E4/results/e4/scored" "$E2/results/e2/scored" ,TIMEOUT=600,MAX_ATTEMPTS=3)
note "e4 eval gen=$g score=$s"
for c in "kimina-7b kimina-7b+resample fresh single" "qwen3-8b qwen3-8b+repair-from-kimina blind chat"; do
  read -r m b ctl fmt <<< "$c"
  wt=4:00:00; [ "$m" = kimina-7b ] && wt=2:00:00   # Kimina answers in ~100 tokens, Qwen3 thinks
  g=$(sub -l "walltime=$wt" -v "REPO=$REPO,E3_DIR=$E3,MODEL=$m,BASE=$b,CONTROL=$ctl,FORMAT=$fmt" experiments/e3/run_sem_controls.pbs)
  s=$(score "$g" "$E3/results/e3/generated/${b}+sem-${ctl}_all.jsonl" "$E3/results/e3/scored" "$E2/results/e2/scored:$E3/results/e3/scored" ,TIMEOUT=600,MAX_ATTEMPTS=3)
  note "e3 $b+sem-$ctl gen=$g score=$s"
done
NTH=0
for m in kimina-7b goedel-v2-8b qwen3-8b; do for k in 0 1 2; do
  NTH=$((NTH + 1))
  s=$(score "" "$E2/results/e2/generated/${m}_s$k.jsonl" "$E2/results/e2/scored_refs" "$E2/results/e2/scored_refs" ",REFERENCES=proofnet+proofnet_sharp")
  note "e1 refs ${m}_s$k score=$s"
done; done
