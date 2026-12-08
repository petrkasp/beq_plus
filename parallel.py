"""Small multiprocessing helper: one AutoLeanServer per worker process, resumable JSONL output."""

from __future__ import annotations

import json
import multiprocessing as mp
import os
import traceback
from typing import Callable, Iterable

from lean_interact import AutoLeanServer, LeanREPLConfig
from tqdm import tqdm

_server: AutoLeanServer | None = None
_fn: Callable | None = None


def _init(config: LeanREPLConfig, fn: Callable) -> None:
    global _server, _fn
    _server = AutoLeanServer(config=config)
    _fn = fn


def _call(task: dict) -> dict:
    assert _server is not None and _fn is not None
    try:
        return _fn(_server, task)
    except Exception as e:  # never lose a row because of one crash
        out = dict(task)
        out["error"] = f"harness_exception: {type(e).__name__}: {e}"
        out["traceback"] = traceback.format_exc(limit=5)
        return out


def read_done_keys(path: str, key: Callable[[dict], object]) -> set:
    done = set()
    if os.path.exists(path):
        with open(path, encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if line:
                    done.add(key(json.loads(line)))
    return done


def run_parallel(
    config: LeanREPLConfig,
    fn: Callable[[AutoLeanServer, dict], dict],
    tasks: Iterable[dict],
    out_path: str,
    workers: int,
    desc: str = "",
    total: int | None = None,
) -> None:
    """Applies `fn(server, task)` to every task and appends each result to `out_path` as soon as it is ready.

    `fn` must be a module-level function (it is pickled to spawned workers). Results are written in
    completion order, not input order.
    """
    os.makedirs(os.path.dirname(os.path.abspath(out_path)), exist_ok=True)
    tasks = list(tasks)
    if not tasks:
        return
    ctx = mp.get_context("spawn")
    with open(out_path, "a", encoding="utf-8") as out:
        if workers <= 1:
            _init(config, fn)
            it = map(_call, tasks)
            for res in tqdm(it, total=total or len(tasks), desc=desc):
                out.write(json.dumps(res, ensure_ascii=False) + "\n")
                out.flush()
            return
        with ctx.Pool(processes=workers, initializer=_init, initargs=(config, fn), maxtasksperchild=None) as pool:
            for res in tqdm(pool.imap_unordered(_call, tasks), total=total or len(tasks), desc=desc):
                out.write(json.dumps(res, ensure_ascii=False) + "\n")
                out.flush()
