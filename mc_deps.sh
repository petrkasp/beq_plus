#!/usr/bin/env bash
# Read-only check of the PBS dependency links of our waiting jobs. PBS keeps each link on both sides: the
# child's `depend` has afterok:<parent>, and the parent's has beforeok:<child>. Only the parent's side
# releases the child when the parent ends. On 15 Dec two E3 judge jobs still had afterok:<loop>, but their
# loops listed only the score array, so the judges stayed held after the loops exited 0.
# For each waiting job and each parent it waits for (afterok), prints one of
#   BROKEN  the parent waits or runs but does not list the child: the child will never be released
#   STUCK   every parent finished with exit 0, but the child is still held
#   ORPHAN  the parent failed or is gone: the child can never run
# then the number of links that are fine. For E3 jobs it prints the resubmit.sh calls (FROM=... REPLACE=1)
# that repair them: jobs submitted before 15 Dec never recorded new dependents, so a chain whose loop has not
# started is rebuilt from the loop, and the judge or scoring of a running loop waits until the loop ends.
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


def e3_chain(job):
    """(model, setup, seed, role) of an E3 job, role in loop, judge, sem, score, semscore; or None."""
    e = env(job)
    if job.get("Job_Name") == "e3_loop":
        if e.get("MODEL") and e.get("STRATEGY") and e.get("SEED"):
            return e["MODEL"], e["STRATEGY"] + e.get("TAG", ""), e["SEED"], "loop"
        return None
    m = re.match(r"^([^+]+)\+([a-z-]+?)(\+sem)?_s(\d+)\.jsonl$", os.path.basename(e.get("IN", "")))
    if not m:
        return None
    if job.get("Job_Name") == "e3_sem":
        role = "judge" if e.get("STAGE") == "judge" else "sem"
    elif job.get("Job_Name") == "e2_score":
        role = "semscore" if m.group(3) else "score"
    else:
        return None
    return m.group(1), m.group(2), m.group(4), role


def cmd(chain, start):
    return "FROM=%s REPLACE=1 experiments/e3/resubmit.sh %s %s %s" % (start, chain[0], chain[1], chain[2])


WAIT = set("QHWT")
ids = run(["qselect", "-u", os.environ["U"]]).split()
cur = parse(run(["qstat", "-f"] + ids)) if ids else {}
known = dict(cur)
frontier = [j for j in cur.values() if j.get("job_state") in WAIT]
for _ in range(4):   # parents and their parents up to the loop, from PBS history if they are done
    need = sorted({p for j in frontier for p in deps(j).get("afterok", []) if p not in known})
    if not need:
        break
    got = parse(run(["qstat", "-xf"] + need))
    known.update(got)
    frontier = list(got.values())


def chain_loop(job):
    for _ in range(5):
        if job is None or job.get("Job_Name") == "e3_loop":
            return job
        ps = deps(job).get("afterok", [])
        job = known.get(ps[0]) if ps else None
    return None


def suggest(kind, c, p):
    """resubmit.sh call that repairs this link, or ("later", call) when it must wait for a running loop.
    Parents submitted before 15 Dec never record new dependents, so a new job never waits for an old one:
    a chain whose loop has not started is rebuilt from the loop, and the judge or scoring of a running
    loop is submitted once the loop has ended."""
    ch = e3_chain(c)
    if ch is None:
        return None
    loop = chain_loop(c)
    if loop is None:
        pc = e3_chain(p) if p is not None else None
        return cmd(pc, "loop" if pc[3] == "loop" else "judge") if (kind == "ORPHAN" and pc) else None
    after_loop = "score" if ch[3] == "score" else "judge"
    ls = loop.get("job_state")
    if ls in WAIT:
        return cmd(ch, "loop")
    if ls in ("F", "X"):
        return cmd(ch, after_loop) if loop.get("Exit_status") == "0" else cmd(ch, "loop")
    return ("later", "after %s ends: %s" % (loop["id"], cmd(ch, after_loop)))


ok, bad = 0, []
for cid in sorted(cur):
    c = cur[cid]
    parents = deps(c).get("afterok", [])
    if c.get("job_state") not in WAIT or not parents:
        continue
    done_ok = 0
    for pid in parents:
        p = known.get(pid)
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

now, later = {}, []
for kind, pid, why, c, p in bad:
    print("%-6s %s (%s %s) waits for %s: %s" % (kind, c["id"], c.get("job_state"), what(c), pid, why))
    s = suggest(kind, c, p)
    if isinstance(s, tuple):
        if s[1] not in later:
            later.append(s[1])
    elif s:
        key = " ".join(s.split()[-3:])
        starts = now.setdefault(key, [])
        if s not in starts:
            starts.append(s)
print("links fine: %d, problems: %d (waiting jobs checked: %d)"
      % (ok, len(bad), sum(1 for j in cur.values() if j.get("job_state") in WAIT)))
if now:
    print("to rebuild now (cd ~/beq_plus_stage && E3_DIR=~/beq_plus_e3run DRY=1 ... first):")
    for key, starts in now.items():
        for s in ([x for x in starts if x.startswith("FROM=loop ")] or starts):   # FROM=loop rebuilds everything
            print("  " + s)
if later:
    print("to submit once the loop has ended (its old dependents can never be released):")
    for s in later:
        print("  " + s)
PY
python3 -c "$CHECK"
