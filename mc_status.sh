#!/usr/bin/env bash
# Read-only MetaCentrum status for the thesis runs: our jobs, why the queued ones wait, queue load and
# how many GPU nodes are up. Run on a frontend: ./mc_status.sh [JOB_ID ...]  (extra ids: full details)
set -uo pipefail
U="${USER:-petrkasp}"
echo "== $(date -Is) on $(hostname)"
echo "== our jobs by state (Q queued, H held by a dependency, R running)"
qstat -u "$U" | tail -n +6 | awk '{print $10}' | sort | uniq -c
echo "== our jobs: id queue name walltime state"
qstat -u "$U" -w | tail -n +6 | awk '{print $1, $3, $4, $9, $10}'
for f in "$HOME"/beq_plus_e3run/results/e3/jobs.txt; do [ -f "$f" ] && { echo "== $f"; cat "$f"; }; done
# One queued job of each kind, plus any ids given: the scheduler's comment says what it waits for.
ids="$*"
first_q() { qstat -u "$U" -w | awk -v n="$1" '$4 ~ n && $10 == "Q" {print $1; exit}'; }
for n in e3_loop e4_ace e2_score; do ids="$ids $(first_q "$n")"; done
for j in $ids; do
  echo "== qstat -f $j"
  qstat -f "$j" 2>/dev/null | grep -E 'Job_Name|job_state|queue =|comment|estimated|Resource_List.select|Resource_List.walltime|qtime'
done
echo "== queues"
qstat -Q gpu gpu_long q_2h q_4h q_1d 2>/dev/null
echo "== GPU nodes by cluster and state"
pbsnodes -av -F json 2>/dev/null | python3 -c '
import collections, json, sys
nodes = json.load(sys.stdin)["nodes"]
n, g, a = collections.Counter(), collections.Counter(), collections.Counter()
for name, v in nodes.items():
    k = int(v.get("resources_available", {}).get("ngpus", 0) or 0)
    if k <= 0:
        continue
    key = (name.split(".")[0].rstrip("0123456789"), v.get("state", "?"))
    n[key] += 1; g[key] += k; a[key] += int(v.get("resources_assigned", {}).get("ngpus", 0) or 0)
for key in sorted(n):
    print(f"{key[0]:12s} {key[1]:32s} nodes={n[key]:3d} gpus={g[key]:3d} assigned={a[key]:3d}")
' || echo "(pbsnodes -F json not available)"
