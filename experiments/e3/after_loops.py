#!/usr/bin/env python3
"""Keeps the E3 chains moving when PBS does not release the dependents of a finished job.

On 15 Dec PBS kept only the first dependent of a parent: every job submitted before 15 Dec, and the loops
resubmitted that morning, still listed their score job but no longer their judge (likely a PBS server
restart; the E4 smoke test lost its second fold the same way). Such a job stays held (hold type s) forever,
and users cannot release it. Every POLL seconds this script reads each chain's current job ids (the newest
jobs.txt line, scoring ids followed through rescore_jobs.txt, as resubmit.sh does), asks PBS for their
states, and
  - once a parent has ended with exit 0 (seen one poll earlier, so PBS has had time to release its
    dependents), replaces each dependent PBS still holds with experiments/e3/resubmit.sh FROM=<step>
    REPLACE=1, which submits it without the dependency (the parent is done and left its output);
  - after a failed loop, judge, semantic repair or scoring job, resubmits that step (the loop resumes from
    its checkpoint), at most RETRIES times per step;
  - for each AFTER_FILE line "PARENT CHILD COMMAND": once PARENT has ended with exit 0 and CHILD is still
    held, runs COMMAND (bash, from REPO) and then deletes CHILD; if PARENT failed, deletes a held CHILD.
It stops once every chain has finished (both scoring jobs done) or been given up, and every AFTER line is
handled. Before its walltime runs out it submits a copy of itself (same settings) and exits. Retries, given-up
steps and handled AFTER lines are kept in results/e3/after_loops.state.json, so a copy goes on where it stopped.
Run by experiments/e3/after_loops.pbs, which sets the environment:
  REPO, E3_DIR, CHAINS ("all" = every chain in jobs.txt, or "model:setup:seed ..."; the older
  "loop_id:model:setup:seed" form is accepted), POLL (600 s), RETRIES (2), AFTER_FILE, RENEW_AFTER (seconds;
  default: the job's walltime minus 30 min). DRY=1 only prints what it would do (resubmit.sh with DRY=1, no
  commands, nothing saved), e.g. on a frontend:
    cd ~/beq_plus_stage && REPO=$PWD E3_DIR=~/beq_plus_e3run DRY=1 MAX_POLLS=2 POLL=0 python3 experiments/e3/after_loops.py
An unexpected error (a bug, or output it cannot read) is logged, with the traceback the first time, and the
watcher goes on at the next poll; one chain's error does not stop the others. On 15 Dec at 22:34 the first
watcher died on a byte that was not UTF-8 in qstat output; command output is now decoded with replacement.
"""
import json
import os
import re
import signal
import subprocess
import sys
import time
import traceback

ROLES = ("loop", "score", "judge", "sem", "semscore")
PARENT = {"score": "loop", "judge": "loop", "sem": "judge", "semscore": "sem"}
LEAVES = ("score", "semscore")
# a step replaced by FROM=<step> also replaces these
COVERS = {"loop": ROLES, "judge": ("judge", "sem", "semscore"), "sem": ("sem", "semscore"),
          "score": ("score",), "semscore": ("semscore",)}


def log(msg):
    enc = getattr(sys.stdout, "encoding", None) or "utf-8"
    for line in str(msg).rstrip("\n").splitlines() or [""]:
        line = line.encode(enc, "backslashreplace").decode(enc, "replace")   # never fail on a character
        print("%s %s" % (time.strftime("%Y-%m-%dT%H:%M:%S"), line), flush=True)


def run(args, **kw):
    """(exit code, stdout, stderr); bytes that are not UTF-8 become U+FFFD instead of raising (qstat output
    held such a byte on 15 Dec)"""
    p = subprocess.run(args, stdout=subprocess.PIPE, stderr=subprocess.PIPE, universal_newlines=True,
                       encoding="utf-8", errors="replace", **kw)
    return p.returncode, p.stdout, p.stderr


def read_text(path):
    with open(path, encoding="utf-8", errors="replace") as f:
        return f.read()


def short(job_id):
    return job_id.split(".")[0]


def parse(text):
    """qstat -f output -> {short id: {attribute: value}} (wrapped lines joined)."""
    jobs, cur, key = {}, None, None
    for line in text.splitlines():
        if line.startswith("Job Id:"):
            cur = {"id": short(line.split(":", 1)[1].strip())}
            jobs[cur["id"]] = cur
            key = None
        elif cur is not None and line.startswith("\t") and key:
            cur[key] += line.strip()
        elif cur is not None and " = " in line:
            key, val = line.split(" = ", 1)
            key = key.strip()
            cur[key] = val.strip()
    return jobs


class NoAnswer(Exception):
    pass


def pbs_states(ids):
    """{short id: attributes, or None if PBS does not know the job}; NoAnswer if PBS did not answer."""
    ids = sorted({short(i) for i in ids if i})
    out = {}
    for k in range(0, len(ids), 50):
        chunk = ids[k:k + 50]
        _, so, se = run(["qstat", "-xf"] + chunk)
        got = parse(so)
        unknown = {short(m.group(1)) for m in re.finditer(r"Unknown Job Id:? (\S+)", se)}
        missing = [i for i in chunk if i not in got and i not in unknown]
        if missing:
            raise NoAnswer("%s (no answer about %s)" % (" ".join(se.split())[:200], " ".join(missing[:3])))
        for i in chunk:
            out[i] = got.get(i)
    return out


def classify(attrs):
    if attrs is None:
        return "gone"
    js = attrs.get("job_state", "?")
    if js in ("F", "X"):
        return "ok" if attrs.get("Exit_status") == "0" else "fail"
    if js in ("R", "E", "B", "S", "U"):
        return "run"
    return "wait"   # Q H W T M


def brief(job_id, attrs):
    """26526494(F:0), 26526496(H), 26424269[](gone) or -"""
    if not job_id:
        return "-"
    if attrs is None:
        return "%s(gone)" % short(job_id)
    js, ex = attrs.get("job_state", "?"), attrs.get("Exit_status")
    return "%s(%s%s)" % (short(job_id), js, ":" + ex if ex and js in ("F", "X") else "")


def held_by_pbs(attrs):
    """held only because of a dependency (users cannot release that hold; a user hold is left alone)"""
    holds = attrs.get("Hold_Types", "") if attrs else ""
    return attrs is not None and attrs.get("job_state") == "H" and "s" in holds and "u" not in holds


class Watcher:
    def __init__(self, env):
        self.repo = os.path.abspath(env["REPO"])
        self.e3 = os.path.abspath(env["E3_DIR"])
        self.res = os.path.join(self.e3, "results", "e3")
        self.poll = int(env.get("POLL", "600"))
        self.retries = int(env.get("RETRIES", "2"))
        self.after_file = env.get("AFTER_FILE", "")
        self.chains_arg = env.get("CHAINS", "all").split()
        self.env = env
        self.dry = env.get("DRY") == "1"
        self.state_path = os.path.join(self.res, "after_loops.state.json")
        try:
            with open(self.state_path) as f:
                self.state = json.load(f)
        except (OSError, ValueError):
            self.state = {}
        for k, v in (("retries", {}), ("gave_up", []), ("after_done", []), ("failed_calls", {})):
            self.state.setdefault(k, v)
        self.seen_ok = set()     # jobs seen ended with exit 0 in an earlier poll
        self.last_status = {}    # chain -> last logged status line
        self.done = set()        # chains finished or given up
        self.stop = False        # set by SIGTERM (qdel): finish the current step, then exit
        self.errors = {}         # last traceback line -> how often it was seen

    # ----------------------------------------------------------------- chains
    def save(self):
        if self.dry:
            return
        tmp = self.state_path + ".tmp"
        with open(tmp, "w") as f:
            json.dump(self.state, f, indent=1, sort_keys=True)
        os.replace(tmp, self.state_path)

    def wanted(self):
        """chain keys (model, setup, seed) to watch"""
        if self.chains_arg == ["all"]:
            return sorted(self.read_chains())
        keys = []
        for tok in self.chains_arg:
            parts = tok.split(":")
            if len(parts) == 4:
                parts = parts[1:]   # loop_id:model:setup:seed
            if len(parts) != 3:
                raise SystemExit("bad CHAINS entry %r (model:setup:seed)" % tok)
            keys.append((parts[0], parts[1], parts[2].lstrip("s")))
        return keys

    def read_chains(self):
        """{(model, setup, seed): {role: job id}} from the newest jobs.txt line of each chain, with the
        scoring ids followed through the replacements logged by rescore.sh"""
        chains = {}
        try:
            for line in read_text(os.path.join(self.res, "jobs.txt")).splitlines():
                m = re.match(r"^(\S+) (\S+) s(\d+) (loop=.*)$", line.strip())
                if m:
                    ids = dict(t.split("=", 1) for t in m.group(4).split() if "=" in t)
                    chains[(m.group(1), m.group(2), m.group(3))] = {r: ids.get(r, "") for r in ROLES}
        except OSError:
            pass
        repl = []
        try:
            for line in read_text(os.path.join(self.res, "rescore_jobs.txt")).splitlines():
                m = re.match(r"^(\S+) (\S+) s(\d+) (score|semscore) old=(\S+) new=(\S+)", line.strip())
                if m:
                    repl.append(((m.group(1), m.group(2), m.group(3)), m.group(4), short(m.group(5)), m.group(6)))
        except OSError:
            pass
        for key, ids in chains.items():
            for kind in ("score", "semscore"):
                cur, hops = ids[kind], 0
                while cur and hops < 20:
                    nxt = [new for k, kd, old, new in repl if k == key and kd == kind and old == short(cur)]
                    if not nxt or short(nxt[-1]) == short(cur):
                        break
                    cur, hops = nxt[-1], hops + 1
                ids[kind] = cur
        return chains

    def output(self, key, role):
        m, setup, seed = key
        name = "%s+%s_s%s" % (m, setup, seed)
        return os.path.join(self.e3, {
            "loop": "results/e3/generated/%s.jsonl" % name,
            "judge": "results/e3/semantic/judge/%s.jsonl" % name,
            "sem": "results/e3/generated/%s+%s+sem_s%s.jsonl" % (m, setup, seed),
            "score": "results/e3/scored/%s.jsonl" % name,
            "semscore": "results/e3/scored/%s+%s+sem_s%s.jsonl" % (m, setup, seed),
        }[role])

    # ----------------------------------------------------------------- actions
    def resubmit(self, key, step):
        m, setup, seed = key
        env = dict(os.environ, E3_DIR=self.e3, FROM=step, REPLACE="1", REPO=self.repo, DRY="1" if self.dry else "0")
        rc, so, se = run([os.path.join(self.repo, "experiments/e3/resubmit.sh"), m, setup, seed],
                         cwd=self.repo, env=env, stdin=subprocess.DEVNULL)
        for line in (so + se).splitlines():
            log("    " + line)
        tag = "%s %s s%s %s" % (m, setup, seed, step)
        if rc == 0:
            self.state["failed_calls"].pop(tag, None)
        else:
            n = self.state["failed_calls"].get(tag, 0) + 1
            self.state["failed_calls"][tag] = n
            log("  resubmit.sh FROM=%s failed (%d in a row)" % (step, n))
        return rc == 0

    def step_chain(self, key, ids, st, prev_ok):
        """one look at a chain: returns True once it needs nothing more"""
        m, setup, seed = key
        name = "%s %s s%s" % key
        attrs = {r: st.get(short(ids[r])) if ids[r] else None for r in ROLES}
        eff = {}
        for r in ROLES:
            c = classify(attrs[r]) if ids[r] else "gone"
            if c == "gone":   # unknown to PBS (history expired) or no id: go by the output file
                c = "ok" if os.path.exists(self.output(key, r)) else "fail"
            eff[r] = c
        status = " ".join("%s=%s" % (r, brief(ids[r], attrs[r])) for r in ROLES)
        if self.last_status.get(key) != status:
            log("%s: %s" % (name, status))
            self.last_status[key] = status

        def ended_ok_earlier(role):   # the parent ended with exit 0 at least one poll ago
            i = short(ids[role])
            return attrs[role] is None or i in prev_ok

        def given_up(role):
            return "%s %s" % (name, role) in self.state["gave_up"]

        todo = []
        if eff["loop"] == "fail" and not given_up("loop"):
            todo.append(("loop", "retry"))
        elif eff["loop"] == "ok":
            for role in ("score", "judge", "sem", "semscore"):
                p = PARENT[role]
                if eff[p] != "ok" or given_up(role):
                    continue
                if eff[role] == "wait" and held_by_pbs(attrs[role]) and ended_ok_earlier(p):
                    todo.append((role, "held"))
                elif eff[role] == "fail":
                    todo.append((role, "retry"))
        # FROM=judge also replaces the semantic repair and its scoring, FROM=sem the scoring
        steps = [t for t in todo if not any(o != t[0] and t[0] in COVERS[o] for o, _ in todo)]
        for role, why in steps:
            tag = "%s %s" % (name, role)
            if why == "retry":
                n = self.state["retries"].get(tag, 0)
                if n >= self.retries:
                    log("%s: %s %s failed again, giving up after %d retries" % (name, role, short(ids[role]) or "-", n))
                    self.state["gave_up"].append(tag)
                    self.save()
                    continue
                if not self.dry:
                    self.state["retries"][tag] = n + 1
                log("%s: %s %s failed (exit %s): FROM=%s REPLACE=1, retry %d of %d" % (
                    name, role, short(ids[role]) or "-", (attrs[role] or {}).get("Exit_status", "?"), role, n + 1, self.retries))
            else:
                log("%s: %s %s is still held although %s %s ended with exit 0: FROM=%s REPLACE=1" % (
                    name, role, short(ids[role]), PARENT[role], short(ids[PARENT[role]]), role))
            self.resubmit(key, role)
            if self.state["failed_calls"].get("%s %s" % (name, role), 0) >= 3:
                log("%s: giving up on %s after 3 failed resubmit.sh calls" % (name, role))
                self.state["gave_up"].append(tag)
            self.save()
        if steps:
            return False
        # finished once both scoring jobs are done or given up (themselves or a step before them)
        for leaf in LEAVES:
            if eff[leaf] == "ok":
                continue
            r, chain_up = leaf, []
            while r:
                chain_up.append(r)
                r = PARENT.get(r)
            if not any(given_up(r) for r in chain_up):
                return False
        return True

    def after_lines(self):
        if not self.after_file:
            return []
        lines = []
        try:
            for line in read_text(self.after_file).splitlines():
                line = line.strip()
                if line and not line.startswith("#"):
                    parent, child, cmd = (line.split(None, 2) + ["", ""])[:3]
                    if parent and child and cmd:
                        lines.append((short(parent), short(child), cmd))
        except OSError as e:
            log("cannot read AFTER_FILE: %s" % e)
        return [x for x in lines if "%s %s" % x[:2] not in self.state["after_done"]]

    def step_after(self, parent, child, cmd, st, prev_ok):
        p, c = st.get(parent), st.get(child)
        pc = classify(p)
        tag = "%s %s" % (parent, child)
        if pc in ("wait", "run"):
            return
        if pc == "ok":
            if not held_by_pbs(c):
                log("%s ended with exit 0 and %s is %s: nothing to do" % (parent, child, (c or {}).get("job_state", "gone")))
            elif parent not in prev_ok:
                return
            elif self.dry:
                log("%s ended with exit 0 but %s is still held: would run %s, then qdel %s" % (parent, child, cmd, child))
                return
            else:
                log("%s ended with exit 0 but %s is still held: running %s" % (parent, child, cmd))
                rc, so, se = run(["bash", "-c", cmd], cwd=self.repo, stdin=subprocess.DEVNULL)
                for line in (so + se).splitlines():
                    log("    " + line)
                if rc != 0:
                    n = self.state["failed_calls"].get(tag, 0) + 1
                    self.state["failed_calls"][tag] = n
                    log("  the command failed (exit %d, %d in a row)%s" % (rc, n, ", giving up" if n >= 3 else ""))
                    if n < 3:
                        self.save()
                        return
                else:
                    self.qdel(child)
        else:
            log("%s %s: deleting %s, which waits for it" % (parent, "failed" if p else "is unknown to PBS", child))
            if held_by_pbs(c):
                self.qdel(child)
        self.state["after_done"].append(tag)
        self.save()

    def qdel(self, job):
        if self.dry:
            log("  would qdel %s" % job)
            return
        for _ in range(3):
            run(["qdel", job])
            try:
                if classify(pbs_states([job]).get(short(job))) in ("ok", "fail", "gone"):
                    log("  deleted %s" % job)
                    return
            except NoAnswer:
                pass
            time.sleep(5)
        log("  could not delete %s: delete it by hand" % job)

    # ----------------------------------------------------------------- main loop
    def renew(self):
        jid = self.env.get("PBS_JOBID", "")
        args = ["qsub", "-v", ",".join("%s=%s" % (k, self.env[k]) for k in (
            "REPO", "E3_DIR", "CHAINS", "POLL", "RETRIES", "AFTER_FILE") if self.env.get(k)),
            os.path.join(self.repo, "experiments/e3/after_loops.pbs")]
        rc, so, se = run(args, cwd=self.repo)
        log("walltime nearly used up: submitted the next watcher %s%s" % (so.strip(), se.strip()) if rc == 0
            else "could not submit the next watcher (%s), trying again at the next poll" % " ".join(se.split()))
        if rc == 0:
            log("== %s hands over" % (jid or "this watcher"))
        return rc == 0

    def unexpected(self, where):
        """log the error being handled (the full traceback the first time, then one line) and go on"""
        tb = traceback.format_exc().rstrip()
        last = tb.splitlines()[-1] if tb else "?"
        n = self.errors.get(last, 0) + 1
        self.errors[last] = n
        if n == 1:
            log("unexpected error in %s; going on at the next poll:\n%s" % (where, tb))
        else:
            log("unexpected error in %s again (%d times): %s" % (where, n, last))

    def on_term(self, signum, frame):
        self.stop = True
        log("SIGTERM: stopping after the current step")

    def poll_once(self):
        """one look at every chain and AFTER line; True once nothing is left to watch"""
        chains = self.read_chains()
        keys = [k for k in self.wanted() if k not in self.done]
        missing = [k for k in keys if k not in chains]
        for k in missing:
            log("%s %s s%s: not in jobs.txt, not watched" % k)
            self.done.add(k)
        keys = [k for k in keys if k in chains]
        after = self.after_lines()
        ids = [i for k in keys for i in chains[k].values()] + [x for a in after for x in a[:2]]
        try:
            st = pbs_states(ids)
        except NoAnswer as e:
            log("PBS did not answer: %s; trying again at the next poll" % e)
            return False
        prev_ok = set(self.seen_ok)
        for k in keys:
            if self.stop:
                break
            try:
                finished = self.step_chain(k, chains[k], st, prev_ok)
            except Exception:
                self.unexpected("chain %s %s s%s" % k)
                continue
            if finished:
                up = [t for t in self.state["gave_up"] if t.startswith("%s %s s%s " % k)]
                log("%s %s s%s: " % k + ("finished" if not up else "done, gave up on " + ", ".join(t.split()[-1] for t in up)))
                self.done.add(k)
        for a in after:
            if self.stop:
                break
            try:
                self.step_after(a[0], a[1], a[2], st, prev_ok)
            except Exception:
                self.unexpected("AFTER line %s %s" % a[:2])
        self.seen_ok |= {i for i, a in st.items() if classify(a) == "ok"}
        return all(k in self.done for k in keys) and not self.after_lines()

    def watch(self, renew_after=None, max_polls=None):
        signal.signal(signal.SIGTERM, self.on_term)
        start, polls = time.time(), 0
        keys = self.wanted()
        log("watching %d chains, poll every %d s, %d retries per step%s" % (
            len(keys), self.poll, self.retries, ", AFTER_FILE " + self.after_file if self.after_file else ""))
        while True:
            try:
                if self.poll_once():
                    log("== every chain is finished or given up and every AFTER line handled")
                    return 0
            except Exception:
                self.unexpected("this poll")
            polls += 1
            if max_polls is not None and polls >= max_polls:
                return 0
            if renew_after is not None and time.time() - start > renew_after:
                try:
                    if self.renew():
                        return 0
                except Exception:
                    self.unexpected("submitting the next watcher")
            if polls % 6 == 0:
                log("still watching %d chains" % sum(1 for k in keys if k not in self.done))
            end = time.time() + self.poll
            while not self.stop and time.time() < end:
                time.sleep(min(5, end - time.time()))
            if self.stop:
                self.save()
                log("== stopped (SIGTERM)")
                return 0


def walltime_seconds(env):
    jid = env.get("PBS_JOBID")
    if not jid:
        return None
    _, so, _ = run(["qstat", "-f", jid])
    wt = parse(so).get(short(jid), {}).get("Resource_List.walltime", "")
    m = re.match(r"^(\d+):(\d+):(\d+)$", wt)
    return int(m.group(1)) * 3600 + int(m.group(2)) * 60 + int(m.group(3)) if m else None


def main():
    env = dict(os.environ)
    for k in ("REPO", "E3_DIR"):
        if not env.get(k):
            raise SystemExit("set %s" % k)
    renew_after = env.get("RENEW_AFTER")
    if renew_after:
        renew_after = int(renew_after)
    else:
        wall = walltime_seconds(env)
        renew_after = max(wall - 1800, 600) if wall else None
    max_polls = int(env["MAX_POLLS"]) if env.get("MAX_POLLS") else None   # for tests
    return Watcher(env).watch(renew_after, max_polls)


if __name__ == "__main__":
    sys.exit(main())
