"""BEq+ verdicts with the universe retry for rows that are already scored, without scoring everything again.

Strict BEq+ rejects every pair in which one statement is stated at universe 0 (`{X : Type}`) and the other one is
universe-polymorphic (`Type*`), in either direction. The retry (`normalize_universes` in beq_plus.py) states both at
`Type` when the plain attempt failed, so it can only add matches. The plain verdict stays in `beq_plus`, the one with
the retry goes to `beq_plus_univ`. New runs get both from `score.py --universe-retry`.

Only rows that typecheck, failed BEq+ and have such a pair need Lean; each distinct (id, statement) is checked once and
kept in a table (JSONL). For analyses:

    from universe_retry import load_table, with_universes
    rows = with_universes(rows, load_table())      # adds beq_plus_univ to each row

Fill the table (resumable; inputs are files, directories or globs of scored .jsonl / .jsonl.gz):

    python universe_retry.py RESULTS_DIR ... --workers 3 --lean-project ~/lean428
"""

from __future__ import annotations

import argparse
import glob
import gzip
import json
import os
import sys
import time
from collections import defaultdict

from beq_plus import DEFAULT_GUARD, beq_plus, universe_pair
from lean_env import add_lean_args, make_repl_config
from parallel import latest_rows, read_done_keys, run_parallel
from pnv_data import load_fate, load_problems
from score import DEFAULT_TIMEOUT, TimeoutCountingServer, normalize_prediction, row_key

TABLE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "results", "universes", "table.jsonl")
_problems = None


def problems() -> dict:
    global _problems
    if _problems is None:
        _problems = {**load_problems(), **load_fate()}
    return _problems


def needs_retry(row: dict) -> tuple[str, str] | None:
    """The table key (id, normalized statement) of a row whose verdict the retry could change, else None."""
    if not row.get("typecheck") or row.get("beq_plus") is not False or not row.get("prediction"):
        return None
    problem = problems().get(row["id"])
    if problem is None:
        return None
    pred = normalize_prediction(str(row["prediction"]))
    return (row["id"], pred) if universe_pair(problem.references["pnv"], pred) else None


def load_table(path: str = TABLE) -> dict[tuple[str, str], bool | None]:
    """(id, statement) -> verdict of the retry; None if it could not be decided (timeout or crash)."""
    return {
        (r["id"], r["prediction"]): None if r.get("error") else r["beq_plus_univ"]
        for r in latest_rows(path, lambda r: (r["id"], r["prediction"]))
    }


def with_universes(rows: list[dict], table: dict) -> list[dict]:
    """Rows with `beq_plus_univ` added (kept where score.py --universe-retry wrote it). Undecided retries count as not equivalent, as timeouts do in `beq_plus`.

    Raises KeyError if a row that needs the retry is not in the table: fill it first."""
    out = []
    for r in rows:
        if r.get("beq_plus_univ") is None:
            key = needs_retry(r)
            r = {**r, "beq_plus_univ": r.get("beq_plus") if key is None else bool(table[key])}
        out.append(r)
    return out


def retry_row(server, task: dict) -> dict:
    row = task["row"]
    problem = problems()[row["id"]]
    server = TimeoutCountingServer(server)
    t0 = time.time()
    ref, pred = universe_pair(problem.references["pnv"], row["prediction"])
    steps: list[str] = []
    ok = bool(beq_plus(ref, pred, problem.src_header, server, task["timeout"], guard=DEFAULT_GUARD, trace=steps))
    return {**row, "beq_plus_univ": ok, "error": "univ_timeout" if not ok and server.failures else None,
            "steps": steps, "beq_guard": DEFAULT_GUARD, "score_time_s": round(time.time() - t0, 2)}


def scored_files(specs: list[str]) -> list[str]:
    files = []
    for s in specs:
        found = [s] if os.path.isfile(s) else (
            [f for ext in ("jsonl", "jsonl.gz") for f in glob.glob(f"{s}/**/*.{ext}", recursive=True)]
            if os.path.isdir(s) else glob.glob(s, recursive=True))
        if not found:
            sys.exit(f"nothing found at {s}")
        files += found
    return sorted(set(files))


def read_scored(path: str) -> list[dict]:
    """Latest row per sample of a scored file; [] for JSONL files that hold no scores."""
    with (gzip.open if path.endswith(".gz") else open)(path, "rt", encoding="utf-8") as f:
        rows = {row_key(r): r for r in map(json.loads, filter(str.strip, f)) if "id" in r and "beq_plus" in r}
    return list(rows.values())


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("scored", nargs="+")
    ap.add_argument("--table", default=TABLE)
    ap.add_argument("--workers", type=int, default=3)
    ap.add_argument("--timeout", type=int, default=DEFAULT_TIMEOUT)
    ap.add_argument("--dry-run", action="store_true", help="only count what is missing")
    ap.add_argument("--summary", action="store_true", help="print plain and retry scores per model and seed")
    add_lean_args(ap)
    args = ap.parse_args()

    data = {p: rows for p in scored_files(args.scored) if (rows := read_scored(p))}
    keys = sorted({k for rows in data.values() for r in rows if (k := needs_retry(r))})
    done = set()
    if os.path.exists(args.table):
        done = read_done_keys(args.table, lambda r: (r["id"], r["prediction"]), retry=lambda r: bool(r.get("error")),
                              max_attempts=2)
    todo = [{"id": i, "prediction": p} for i, p in keys if (i, p) not in done]
    print(f"{len(data)} scored files, {len(keys)} distinct statements to retry, {len(todo)} not in the table")
    if todo and not args.dry_run:
        os.makedirs(os.path.dirname(os.path.abspath(args.table)), exist_ok=True)
        config = make_repl_config(args.lean_version, args.lean_project, args.memory_limit_mb, verbose=False)
        run_parallel(config, retry_row, [{"row": r, "timeout": args.timeout} for r in todo], args.table, args.workers,
                     desc="universe retry", warmup_cmd="import Mathlib", warmup_timeout=3600)
    if args.summary:
        table = load_table(args.table)
        groups = defaultdict(list)
        for rows in data.values():
            for r in with_universes(rows, table):
                groups[(str(r.get("model")), str(r.get("seed")))].append(r)
        for (model, seed), rows in sorted(groups.items()):
            a, b = (100 * sum(bool(r[k]) for r in rows) / len(rows) for k in ("beq_plus", "beq_plus_univ"))
            print(f"{model:45s} {seed:>5s} n={len(rows):5d}  BEq+@1 {a:6.2f}  with retry {b:6.2f}  {b - a:+.2f}")


if __name__ == "__main__":
    main()
