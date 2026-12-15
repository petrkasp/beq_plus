#!/usr/bin/env bash
# Read-only report on the thesis runs, for a status update: our jobs by state; every job that ran
# (from PBS history: exit code, walltime used, node, what it ran) with the key lines of its log
# (Lean staging, warm-up times, last progress line, errors, kills); dependency links PBS may never
# release (mc_deps.sh); the end of the E3 watcher's log; E3 progress (loop, judge and semantic-repair
# outputs); E4 training runs (evals, steps, start of the best playbook).
# Run on a frontend from this repo:   ./mc_report.sh 2>&1 | tee ~/mc_report.txt
# Env: E3_DIR (default ~/beq_plus_e3run), E4_DIR (default ~/beq_plus_e4), SINCE_HOURS (default 48: jobs
# that started longer ago are only counted).
set -uo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
U="${USER:-petrkasp}"
E3_DIR="${E3_DIR:-$HOME/beq_plus_e3run}"
E4_DIR="${E4_DIR:-$HOME/beq_plus_e4}"

echo "== $(date -Is) on $(hostname)"
echo "== our jobs by state (Q queued, H held, R running)"
qstat -u "$U" | tail -n +6 | awk '{print $10}' | sort | uniq -c

echo "== jobs that ran (PBS history): id name state exit walltime node | what | log"
read -r -d '' PARSE_JOBS <<'PY' || true
import os, re, sys, time

jobs, cur, key = [], None, None
for line in sys.stdin:
    line = line.rstrip("\n")
    if line.startswith("Job Id:"):
        cur = {"id": line.split(":", 1)[1].strip().split(".")[0]}
        jobs.append(cur)
        key = None
    elif cur is not None and line.startswith("\t") and key:
        cur[key] += line.strip()
    elif cur is not None and " = " in line:
        key, val = line.strip().split(" = ", 1)
        cur[key] = val


def what(j):
    env = {}
    for kv in j.get("Variable_List", "").split(","):
        k, _, v = kv.partition("=")
        env[k] = v
    parts = [env[k] for k in ("STAGE", "MODEL", "STRATEGY") if env.get(k)]
    if env.get("TAG"):
        parts.append(env["TAG"])
    if env.get("SEED"):
        parts.append("s" + env["SEED"])
    if env.get("FOLD"):
        parts.append("fold " + env["FOLD"])
    if env.get("IN"):
        parts.append(os.path.basename(env["IN"]))
    if env.get("EXTRA"):
        parts.append("EXTRA=" + env["EXTRA"])
    return " ".join(parts)


def log_lines(path):
    try:
        with open(path, errors="replace") as f:
            text = f.read().splitlines()
    except OSError:
        return ["  (log not readable: %s)" % path]
    out, warm = [], []
    progress = [l for l in text if re.match(r"^(round \d+:|\[step \d+|\[eval\])", l)]
    for l in text:
        m = re.search(r"warm-up done in (\d+) s", l)
        if m and "[main]" not in l:
            warm.append(int(m.group(1)))
        if ("stage_lean:" in l or "[main] page-cache" in l or "server :800" in l or "Cgroup" in l
                or "PBS: job killed" in l or "did not start" in l
                or re.match(r"^\w*(Error|Exception)\b", l)):
            out.append("  " + l[:220])
    if warm:
        out.append("  worker warm-ups: %d, max %d s" % (len(warm), max(warm)))
    out += ["  " + l[:220] for l in progress[-3:]]
    return out[:14]


def started_hours_ago(j):
    try:
        return (time.time() - time.mktime(time.strptime(j.get("stime", ""), "%a %b %d %H:%M:%S %Y"))) / 3600
    except ValueError:
        return None


since = float(os.environ.get("SINCE_HOURS", "48"))
old = [j for j in jobs if j.get("job_state") != "R" and (started_hours_ago(j) or 0) > since]
if old:
    print("(%d jobs that started more than %g h ago are left out)" % (len(old), since))
for j in sorted((j for j in jobs if j not in old), key=lambda j: j["id"]):
    host = j.get("exec_host", "-").split("/")[0]
    print("%s %s %s exit=%s used=%s %s started %s | %s" % (
        j["id"], j.get("Job_Name", "?"), j.get("job_state", "?"), j.get("Exit_status", "-"),
        j.get("resources_used.walltime", "-"), host, j.get("stime", "-")[4:16], what(j)))
    if j.get("job_state") == "F":
        for l in log_lines(j.get("Output_Path", "").split(":", 1)[-1]):
            print(l)
PY
ids="$(qselect -x -u "$U" -s RFE 2>/dev/null | tr '\n' ' ')"
if [ -n "$ids" ]; then
  # shellcheck disable=SC2086
  qstat -x -f $ids 2>/dev/null | SINCE_HOURS="${SINCE_HOURS:-48}" python3 -c "$PARSE_JOBS"
else
  echo "(none)"
fi

echo
echo "== dependency links PBS may never release (mc_deps.sh)"
bash "$HERE/mc_deps.sh"

echo
echo "== E3 watcher (experiments/e3/after_loops.pbs): jobs and the end of its log"
qselect -u "$U" -N e3_after 2>/dev/null | tr '\n' ' '; echo
tail -n "${WATCH_LINES:-25}" "$E3_DIR/results/e3/after_loops.log" 2>/dev/null || echo "(no log)"

echo
if [ -f "$HERE/experiments/e3/progress.py" ] && [ -d "$E3_DIR/results/e3" ]; then
  python3 "$HERE/experiments/e3/progress.py" "$E3_DIR/results/e3"
fi

echo
echo "== E4 training runs in $E4_DIR/results/e4/train"
for d in "$E4_DIR"/results/e4/train/*/; do
  [ -d "$d" ] || continue
  echo "-- $(basename "$d"): $(ls "$d" | tr '\n' ' ')"
  python3 - "$d" <<'PY'
import json, os, sys
d = sys.argv[1]
def rows(p):
    try:
        return [json.loads(l) for l in open(os.path.join(d, p)) if l.strip()]
    except (OSError, json.JSONDecodeError):
        return []
for e in rows("evals.jsonl"):
    print(f"  eval step {e['step']}: val BEq+@1 {100*e.get('beq1',0):.1f} TC@1 {100*e.get('tc1',0):.1f} "
          f"solved {e.get('solved')}/{e.get('problems')} flagged {e.get('flagged')} | {e.get('bullets')} bullets "
          f"{e.get('chars')} chars | {e.get('seconds')} s")
for s in rows("steps.jsonl"):
    t, refl, cur = s.get("train", {}), s.get("reflections", []), s.get("curator", {})
    ops = cur.get("ops", []) or []
    print(f"  step {s['step']}: train BEq+@1 {100*t.get('beq1',0):.1f} TC@1 {100*t.get('tc1',0):.1f} | reflections "
          f"{sum(r.get('parsed', False) for r in refl)}/{len(refl)}, with lessons {sum(bool(r.get('lessons')) for r in refl)} | "
          f"curator called {cur.get('called')} parsed {cur.get('parsed')} ops ok "
          f"{sum(o.get('result') == 'ok' for o in ops)}/{len(ops)} | {s.get('playbook')} | {s.get('seconds')}")
try:
    best = json.load(open(os.path.join(d, "summary.json"))).get("best")
    print(f"  summary: best = {best}")
except (OSError, json.JSONDecodeError):
    print("  no summary.json (run not finished)")
PY
  if [ -f "$d/best_playbook.md" ]; then echo "  best_playbook.md (first 25 lines):"; head -25 "$d/best_playbook.md" | sed 's/^/    /'; fi
done
