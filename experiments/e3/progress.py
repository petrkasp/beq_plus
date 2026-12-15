"""E3 progress before scoring: what each loop, judge and semantic-repair output holds so far.

Reads an E3 results dir (default results/e3): finished loop outputs (generated/*.jsonl with
.meta.json), checkpoints of loops still running (*.state.jsonl), judge outputs
(semantic/judge/*.jsonl) and semantic-repair outputs (generated/*+sem_s*.jsonl). Standard
library only, so it runs with any python3 on a frontend, and it reads the files line by line.

    python3 experiments/e3/progress.py [E3_RESULTS_DIR]

Loop line: trajectories, problems, TC@b = the loop's own typecheck stopped the trajectory before
turn b (over trajectories without loop_error, so TC@1 should match E2's typecheck rate for that
seed), loop_error count, mean turns and generated tokens per trajectory, wall hours.
These are the loop's checks only; BEq+ comes from score.py.
"""

from __future__ import annotations

import glob
import json
import os
import sys
import time
from collections import Counter


def jsonl(path: str):
    with open(path, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line:
                try:
                    yield json.loads(line)
                except json.JSONDecodeError:  # a line cut off by a killed job
                    continue


def meta(path: str) -> dict:
    p = os.path.splitext(path)[0] + ".meta.json"
    try:
        with open(p, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, json.JSONDecodeError):
        return {}


def name(path: str) -> str:
    return os.path.basename(path).replace(".state.jsonl", "").replace(".jsonl", "")


def pct(k: int, n: int) -> str:
    return f"{100 * k / n:5.1f}" if n else "  -  "


def loop_line(path: str) -> str:
    n = err = turns = toks = trunc = 0
    probs, stop = set(), Counter()
    max_turns = 0
    for r in jsonl(path):
        n += 1
        probs.add(r.get("id"))
        max_turns = max(max_turns, r.get("max_turns") or 0)
        if r.get("loop_error"):
            err += 1
            continue
        stop[r.get("stop_turn")] += 1
        turns += r.get("n_turns") or 0
        toks += r.get("completion_tokens") or 0
        trunc += sum(bool(t.get("truncated")) for t in r.get("turns") or [])
    ok = n - err
    tc = []
    for b in range(1, (max_turns or 4) + 1):
        tc.append(pct(sum(c for t, c in stop.items() if t is not None and t < b), ok))
    m = meta(path)
    wall = f"{m['wall_seconds'] / 3600:.1f} h" if "wall_seconds" in m else "-"
    return (f"{name(path):42s} {n:5d} traj {len(probs):3d} probs  TC@1..{max_turns or 4}: {' '.join(tc)}  "
            f"loop_err {err}  turns {turns / max(ok, 1):.2f}  gen tok {toks / max(ok, 1):.0f}  "
            f"truncated {trunc}  wall {wall}")


def state_line(path: str) -> str:
    n = done = ok = err = 0
    deepest = 0
    for s in jsonl(path):
        n += 1
        done += bool(s.get("done"))
        ok += s.get("stop_turn") is not None
        err += bool(s.get("loop_error"))
        deepest = max(deepest, len(s.get("turns") or []))
    age = (time.time() - os.path.getmtime(path)) / 60
    return (f"{name(path):42s} RUNNING checkpoint: {done}/{n} trajectories done, typechecked {ok} "
            f"({pct(ok, n).strip()}%), loop_err {err}, up to turn {deepest}, updated {age:.0f} min ago")


def judge_line(path: str) -> str:
    v, trunc, n = Counter(), 0, 0
    for r in jsonl(path):
        n += 1
        v[r.get("judge_verdict")] += 1
        trunc += r.get("judge_finish_reason") == "length"
    return (f"{name(path):42s} judge: {n} rows, FAITHFUL {v['FAITHFUL']}, UNFAITHFUL {v['UNFAITHFUL']}, "
            f"no verdict {v[None]}, cut at max tokens {trunc}")


def sem_line(path: str) -> str:
    n = serr = 0
    for r in jsonl(path):
        n += 1
        serr += bool(r.get("semantic_error"))
    m = meta(path)
    stats = ", ".join(f"{k} {m[k]}" for k in ("unfaithful", "replaced", "kept_ill_typed", "lean_failures") if k in m)
    return f"{name(path):42s} sem repair: {n} rows, semantic_error {serr}; {stats or 'no meta'}"


def main() -> None:
    root = sys.argv[1] if len(sys.argv) > 1 else "results/e3"
    gen = sorted(glob.glob(os.path.join(root, "generated", "*.jsonl")))
    finished = [p for p in gen if not p.endswith(".state.jsonl")]
    loops = [p for p in finished if "+sem_s" not in p]
    sems = [p for p in finished if "+sem_s" in p]
    running = [p for p in gen if p.endswith(".state.jsonl") and p[: -len(".state.jsonl")] not in finished]
    print(f"== E3 loops finished: {len(loops)}, running (checkpoint only): {len(running)}  [{root}]")
    for p in loops:
        print(loop_line(p))
    for p in running:
        print(state_line(p))
    judges = sorted(glob.glob(os.path.join(root, "semantic", "judge", "*.jsonl")))
    print(f"== E3 judge outputs: {len(judges)}, semantic repairs: {len(sems)}")
    for p in judges:
        print(judge_line(p))
    for p in sems:
        print(sem_line(p))
    scored = sorted(glob.glob(os.path.join(root, "scored", "*.jsonl")))
    print(f"== E3 scored files: {len(scored)}")


if __name__ == "__main__":
    main()
