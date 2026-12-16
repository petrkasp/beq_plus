"""Small multiprocessing helper: one AutoLeanServer per worker process, resumable JSONL output."""

from __future__ import annotations

import json
import multiprocessing as mp
import os
import sys
import traceback
from collections import defaultdict
from typing import Callable, Iterable, Iterator

import time

from lean_interact import AutoLeanServer, Command, LeanREPLConfig
from tqdm import tqdm

_server: AutoLeanServer | None = None
_fn: Callable | None = None
_init_error: str | None = None


class WorkerInitError(RuntimeError):
    """A worker could not start (e.g. a missing module). Fatal: raised in the parent, never retried.

    multiprocessing.Pool respawns workers whose initializer raises, forever and silently
    (E3 full run, 2026-12-09: 17-21 h of jobs doing nothing). So `_init` records the error
    instead, and the first task on that worker re-raises it through imap to the parent."""


def _init(config: LeanREPLConfig, fn: Callable, warmup_cmd: str | None = None, warmup_timeout: int = 900) -> None:
    """Starts this worker's Lean server and, optionally, warms it up.

    The first `import Mathlib` in a fresh process can take minutes when the oleans sit on network
    storage (seen on MetaCentrum: 400 s cold vs. seconds warm). Running it once here, with its own
    long timeout, keeps that cost out of the per-call timeout of the first real task.
    """
    global _server, _fn, _init_error
    try:
        _server = AutoLeanServer(config=config)
        _fn = fn
        from beq_plus import configure_tactics  # Lean-version-dependent tactic spelling (simp_all_arith!)

        print(f"[worker {os.getpid()}] simp_all_arith tactic: {configure_tactics(_server)}", flush=True)
    except BaseException as e:  # see WorkerInitError
        _init_error = f"{type(e).__name__}: {e}\n{traceback.format_exc(limit=8)}"
        print(f"[worker {os.getpid()}] INIT FAILED: {_init_error}", flush=True)
        return
    if warmup_cmd:
        t0 = time.time()
        try:
            _server.run(Command(cmd=warmup_cmd), timeout=warmup_timeout)
            print(f"[worker {os.getpid()}] warm-up done in {time.time() - t0:.0f} s", flush=True)
        except Exception as e:  # a failed warm-up only costs time later
            print(f"[worker {os.getpid()}] warm-up failed after {time.time() - t0:.0f} s: {e}", flush=True)


def make_pool(config: LeanREPLConfig, fn: Callable, workers: int, warmup_cmd: str | None = None,
              warmup_timeout: int = 900):
    """The one way to start a pool of Lean workers (score.py, E3, E4).

    Imports what the workers import first, so a broken environment fails at once in the parent;
    a worker that still fails to start makes the first task raise WorkerInitError (see there)."""
    import beq_plus  # noqa: F401  # workers import it in _init

    return mp.get_context("spawn").Pool(
        processes=workers, initializer=_init, initargs=(config, fn, warmup_cmd, warmup_timeout)
    )


def _call(task: dict) -> dict:
    if _init_error is not None:
        raise WorkerInitError(f"Lean worker failed to start: {_init_error}")
    assert _server is not None and _fn is not None
    try:
        return _fn(_server, task)
    except Exception as e:  # never lose a row because of one crash
        # Keep the input row's fields (not the task wrapper), so the row keeps its key and can be retried.
        out = dict(task["row"]) if isinstance(task.get("row"), dict) else dict(task)
        out["error"] = f"harness_exception: {type(e).__name__}: {e}"
        out["traceback"] = traceback.format_exc(limit=5)
        return out


def read_done_keys(
    path: str,
    key: Callable[[dict], object],
    retry: Callable[[dict], bool] | None = None,
    max_attempts: int = 2,
) -> set:
    """Keys of rows already in `path`.

    With `retry`, a key whose latest row satisfies it is scored again, but only until it has
    `max_attempts` rows in the file: samples that keep crashing or timing out stay flagged instead
    of being retried forever.
    """
    latest: dict = {}
    attempts: dict = defaultdict(int)
    if os.path.exists(path):
        for row in iter_jsonl(path):
            latest[key(row)] = row
            attempts[key(row)] += 1
    return {k for k, row in latest.items() if not (retry and retry(row) and attempts[k] < max_attempts)}


def latest_rows(path: str, key: Callable[[dict], object]) -> list[dict]:
    """Rows of `path`, keeping only the last row per key (later retries replace earlier attempts)."""
    latest: dict = {}
    for row in iter_jsonl(path):
        latest[key(row)] = row
    return list(latest.values())


def iter_jsonl(path: str) -> Iterator[dict]:
    """Rows of a JSONL file. Lines that don't parse are skipped (and counted on stderr): the cut-off last
    line of a job killed while writing, or of a file another job is still writing. Their samples are
    simply scored again."""
    bad = 0
    with open(path, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            try:
                row = json.loads(line)
            except json.JSONDecodeError:
                bad += 1
                continue
            yield row
    if bad:
        print(f"{path}: skipped {bad} line(s) that are not complete JSON", file=sys.stderr, flush=True)


def open_append(path: str):
    """Opens a JSONL file for appending. A cut-off last line (killed job) is ended first, so the next row
    starts on its own line instead of being glued to the fragment."""
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    if os.path.exists(path) and os.path.getsize(path) > 0:
        with open(path, "rb") as f:
            f.seek(-1, os.SEEK_END)
            ended = f.read(1) == b"\n"
        if not ended:
            with open(path, "ab") as f:
                f.write(b"\n")
    return open(path, "a", encoding="utf-8")


def run_parallel(
    config: LeanREPLConfig,
    fn: Callable[[AutoLeanServer, dict], dict],
    tasks: Iterable[dict],
    out_path: str,
    workers: int,
    desc: str = "",
    total: int | None = None,
    warmup_cmd: str | None = None,
    warmup_timeout: int = 900,
) -> None:
    """Applies `fn(server, task)` to every task and appends each result to `out_path` as soon as it is ready.

    `fn` must be a module-level function (it is pickled to spawned workers). Results are written in
    completion order, not input order.
    """
    tasks = list(tasks)
    if not tasks:
        return
    with open_append(out_path) as out:
        if workers <= 1:
            _init(config, fn, warmup_cmd, warmup_timeout)
            it = map(_call, tasks)
            for res in tqdm(it, total=total or len(tasks), desc=desc):
                out.write(json.dumps(res, ensure_ascii=False) + "\n")
                out.flush()
            return
        if warmup_cmd:
            # Load Mathlib once in a single process first: on network storage 16 workers doing a cold
            # `import Mathlib` at the same time took ~1100 s each (MetaCentrum E1 smoke); afterwards the
            # oleans are in the node's page cache and every worker's own warm-up is quick.
            t0 = time.time()
            try:
                server = AutoLeanServer(config=config)
                server.run(Command(cmd=warmup_cmd), timeout=warmup_timeout)
                print(f"[main] page-cache warm-up done in {time.time() - t0:.0f} s", flush=True)
                server.kill()
            except Exception as e:  # only costs time later
                print(f"[main] page-cache warm-up failed after {time.time() - t0:.0f} s: {e}", flush=True)
        with make_pool(config, fn, workers, warmup_cmd, warmup_timeout) as pool:
            for res in tqdm(pool.imap_unordered(_call, tasks), total=total or len(tasks), desc=desc):
                out.write(json.dumps(res, ensure_ascii=False) + "\n")
                out.flush()
