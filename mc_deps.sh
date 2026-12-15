#!/usr/bin/env bash
# Read-only check of the PBS dependency links of our waiting jobs. PBS keeps each link on both sides: the
# child's `depend` has afterok:<parent>, and the parent's has beforeok:<child>. Only the parent's side
# releases the child when the parent ends. On 15 Dec two E3 judge jobs still had afterok:<loop>, but their
# loops listed only the score array, so the judges stayed held after the loops exited 0.
# For each waiting job and each parent it waits for (afterok), prints one of
#   BROKEN  the parent waits or runs but does not list the child: the child will never be released
#   STUCK   every parent finished with exit 0, but the child is still held
#   ORPHAN  the parent failed or is gone: the child can never run
# then the number of links that are fine. For E3 jobs it prints the command that rebuilds the broken part
# of the chain (experiments/e3/resubmit.sh with FROM=... REPLACE=1).
#   ./mc_deps.sh            # on a frontend, from any directory
set -uo pipefail
export U="${USER:-petrkasp}"
read -r -d '' CHECK <<'PY' || true
import os, re, subprocess, sys


def run(args):
    p = subprocess.run(args, stdout=subprocess.PIPE, stderr=subprocess.PIPE, universal_newlines=True)
    return p.stdout


def parse(text):
    jobs, cur, key = {}, None, None
    for line in text.splitlines():
        if line.startswith("Job Id:"):
            cur = {"id": line.split(":", 1)[1].strip().split(".")[0]}
            jobs[cur["id"]] = cur
            key = None
        elif cur is not None and line.startswith("\t") and key:
            cur[key] += line.strip()
        elif cur is not None and " = " in line:
            key, val = line.split(" = ", 1)
            key = key.strip()
            cur[key] = val.strip()
    return jobs


def deps(job):
    out = {}
    for part in job.get("depend", "").split(","):
        if ":" not in part:
            continue
        kind, rest = part.split(":", 1)
        for x in rest.split(":"):
            m = re.match(r"\d+(\[\d*\])?", x)
            if m:
                out.setdefault(kind, []).append(m.group(0))
    return out


def env(job):
    e = {}
    for kv in job.get("Variable_List", "").split(","):
        k, _, v = kv.partition("=")
        e[k] = v
    return e


def what(job):
    e = env(job)
    parts = [job.get("Job_Name", "?")]
    for k in ("STAGE", "MODEL", "STRATEGY", "TAG", "SEED", "FOLD"):
        if e.get(k):
            parts.append("%s=%s" % (k, e[k]))
    if e.get("IN"):
        parts.append(os.path.basename(e["IN"]))
    return " ".join(parts)


def e3_fix(job):
    """FROM=... for experiments/e3/resubmit.sh that rebuilds this job and the jobs after it."""
    e = env(job)
    if job.get("Job_Name") == "e3_loop":
        if not (e.get("MODEL") and e.get("STRATEGY") and e.get("SEED")):
            return None
        return "FROM=loop REPLACE=1 experiments/e3/resubmit.sh %s %s%s %s" % (
            e["MODEL"], e["STRATEGY"], e.get("TAG", ""), e["SEED"])
    m = re.match(r"^([^+]+)\+([a-z-]+?)(\+sem)?_s(\d+)\.jsonl$", os.path.basename(e.get("IN", "")))
    if not m:
        return None
    if job.get("Job_Name") == "e3_sem":
        start = "judge"   # judge and semantic repair are rebuilt together
    elif job.get("Job_Name") == "e2_score":
        start = "semscore" if m.group(3) else "score"
    else:
        return None
    return "FROM=%s REPLACE=1 experiments/e3/resubmit.sh %s %s %s" % (start, m.group(1), m.group(2), m.group(4))


WAIT = set("QHWT")
ids = run(["qselect", "-u", os.environ["U"]]).split()
cur = parse(run(["qstat", "-f"] + ids)) if ids else {}
need = sorted({p for j in cur.values() if j.get("job_state") in WAIT
               for p in deps(j).get("afterok", []) if p not in cur})
hist = parse(run(["qstat", "-xf"] + need)) if need else {}

ok, bad, fixes = 0, [], []
for cid in sorted(cur):
    c = cur[cid]
    parents = deps(c).get("afterok", [])
    if c.get("job_state") not in WAIT or not parents:
        continue
    done_ok = 0
    for pid in parents:
        p = cur.get(pid) or hist.get(pid)
        if p is None:
            bad.append(("ORPHAN", pid, "gone", c, None))
        elif p.get("job_state") in ("F", "X"):
            ex = p.get("Exit_status", "?")
            if ex == "0":
                done_ok += 1
            else:
                bad.append(("ORPHAN", pid, "finished with exit %s" % ex, c, p))
        else:
            before = [x for k, v in deps(p).items() if k.startswith("before") for x in v]
            if cid in before:
                ok += 1
            else:
                bad.append(("BROKEN", pid, "%s %s, does not list it" % (p.get("job_state"), what(p)), c, p))
    if done_ok:
        if done_ok == len(parents) and c.get("job_state") == "H" and "s" in c.get("Hold_Types", ""):
            bad.append(("STUCK", ",".join(parents), "finished with exit 0", c, None))
        else:
            ok += done_ok

for kind, pid, why, c, p in bad:
    print("%-6s %s (%s %s) waits for %s: %s" % (kind, c["id"], c.get("job_state"), what(c), pid, why))
    # a failed parent is rebuilt too (a failed loop resumes from its checkpoint)
    fix = (kind == "ORPHAN" and p is not None and e3_fix(p)) or e3_fix(c)
    if fix and fix not in fixes:
        fixes.append(fix)
print("links fine: %d, problems: %d (waiting jobs checked: %d)"
      % (ok, len(bad), sum(1 for j in cur.values() if j.get("job_state") in WAIT)))
if fixes:
    print("to rebuild (cd ~/beq_plus_stage && E3_DIR=~/beq_plus_e3run DRY=1 ... first):")
    for f in fixes:
        print("  " + f)
PY
python3 -c "$CHECK"
