"""parallel.imap_restarting: a killed worker must not hang the run (no Lean needed)."""

import multiprocessing as mp
import os
import signal
import time

import parallel


def _setup(flag_dir):
    parallel._server, parallel._fn, parallel._init_error = object(), _score, None
    parallel._flag_dir = flag_dir


def _score(_server, task):
    r = task["row"]
    flag = os.path.join(parallel._flag_dir, str(r["id"]))
    if r["id"] == "kill_always" or (r["id"] == "kill_once" and not os.path.exists(flag)):
        open(flag, "w").close()
        time.sleep(0.2)
        os.kill(os.getpid(), signal.SIGKILL)   # what the cgroup OOM killer does
    return {**r, "typecheck": True}


def _run(tmp_path, ids, **kw):
    new_pool = lambda: mp.get_context("spawn").Pool(3, _setup, (str(tmp_path),))  # noqa: E731
    tasks = [{"row": {"id": i}} for i in ids]
    return {r["id"]: r for r in parallel.imap_restarting(new_pool, tasks, stall_dead=3, stall=60, poll=0.5, **kw)}


def test_killed_task_is_scored_after_a_restart(tmp_path):
    out = _run(tmp_path, [1, 2, "kill_once", 3, 4, 5, 6])
    assert len(out) == 7 and all(r.get("typecheck") for r in out.values())


def test_task_that_always_kills_is_flagged_not_zero(tmp_path):
    out = _run(tmp_path, [1, 2, "kill_always", 3], max_restarts=1)
    assert len(out) == 4 and all(out[i]["typecheck"] for i in (1, 2, 3))
    assert out["kill_always"]["error"].startswith("harness_exception") and "typecheck" not in out["kill_always"]
