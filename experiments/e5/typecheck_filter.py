"""Typecheck E5 candidate statements on Lean 4.28 + Mathlib (the ProofNet-Verified toolchain).

Public datasets were written against older Mathlib versions; a statement that no longer
elaborates teaches the model names that are gone (E2: Goedel loses many problems to Mathlib
renames). We keep only statements that elaborate today, with `autoImplicit false` so that
every variable is bound explicitly, as in ProofNet-Verified.

Statements are checked in batches: each one in its own `section` with its own `open`s and a
fresh theorem name, all in one REPL command on top of a shared `import Mathlib` environment.
A statement passes when its section has no error and exactly one "declaration uses 'sorry'"
warning. Batches whose REPL call times out or crashes are split and retried; a single
statement that still times out is recorded as `typecheck=None` (unknown), never as a failure.

Herald's `*_extracted` statements are Mathlib lemmas cut out of their file, so the type
variables Mathlib declared with `variable` (`R`, `α`, `𝕜`, index types `m n`) and universe
names (`u_3`) are unbound. Those rows are repaired, not dropped: for an "Unknown identifier `X`"
error on a type-variable-like name we add `{X : Type*}` after the theorem name, and universe
names become `Type*`/`Sort*`; then the row is checked again (up to --repair-rounds times).
In every source, the old big-operator syntax `∑ x in s, f x` becomes `∑ x ∈ s, f x`.
Repaired rows carry `repaired: true` and the new `stmt`.

Resumable: rows already in --out are skipped.

  python -m experiments.e5.typecheck_filter --in data/e5/candidates.jsonl \
      --out data/e5/candidates.tc.jsonl --lean-project ~/lean428 --workers 3
"""

from __future__ import annotations

import argparse
import json
import multiprocessing as mp
import re
import time
from functools import partial
from pathlib import Path

from lean_env import add_lean_args, make_repl_config

DECL_NAME_RE = re.compile(r"^((?:@\[[^\]]*\]\s*)?theorem\s+)(\S+)")

_server = None
_env = None
_timeout = 300
_n_batches = 0
# The REPL keeps every command's environment in memory (~100 MB per batch of 40 here), which
# filled 15 GB after ~100 batches per worker; start a fresh REPL every RESTART_EVERY batches.
RESTART_EVERY = 25


TYPEVAR_RE = re.compile(r"^(?:[A-Za-z]|[α-ωΑ-Ω]|𝕜|𝕂|𝔸|𝔽)[₀-₉ₗᵢ'ᵒ]*$")
UNKNOWN_ID_RE = re.compile(r"Unknown identifier `([^`]+)`")


BIGOP_IN_RE = re.compile(r"([∑∏]\s*(?:\([^()]*\)|[^,∈()]+?))\s+in\s+")


def repair(r: dict) -> dict | None:
    """One repair step for a row that failed; None if nothing to repair."""
    if not r.get("tc_errors"):
        return None
    stmt = r["stmt"]
    err = r["tc_errors"][0]
    if "unexpected token 'in'" in err and BIGOP_IN_RE.search(stmt):
        # `∑ x in s, f x` was replaced by `∑ x ∈ s, f x` in Mathlib (2024); same meaning
        new = BIGOP_IN_RE.sub(r"\1 ∈ ", stmt)
    elif not r["name"].endswith("_extracted"):
        return None
    elif "unknown universe level" in err:
        new = re.sub(r"\bType\s+u(?:_\d+)?\b|\bType\s+[uvw]\b", "Type*", stmt)
        new = re.sub(r"\bSort\s+(?:u(?:_\d+)?|[uvw])\b", "Sort*", new)
        new = re.sub(r"\.\{[uvw](?:_\d+)?(?:,\s*[uvw](?:_\d+)?)*\}", "", new)
    else:
        m = UNKNOWN_ID_RE.search(err)
        if not m or not TYPEVAR_RE.match(m.group(1)):
            return None
        # after the name and any binders added in earlier rounds, so they keep first-use order
        new = re.sub(r"^((?:@\[[^\]]*\]\s*)?theorem\s+\S+(?: \{\S+ : Type\*\})*)",
                     lambda mm: f"{mm.group(1)} {{{m.group(1)} : Type*}}", stmt, count=1)
    if new == stmt:
        return None
    return {**r, "stmt": new, "repaired": True}


def _init(lean_project, lean_version, mem_mb, timeout):
    global _server, _env, _timeout
    from lean_interact import AutoLeanServer, Command

    _timeout = timeout
    cfg = make_repl_config(lean_version=lean_version, lean_project=lean_project, memory_hard_limit_mb=mem_mb)
    _server = AutoLeanServer(cfg)
    res = _server.run(Command(cmd="import Mathlib"), timeout=3600)
    _env = res.env


def _block(r: dict) -> str:
    stmt = DECL_NAME_RE.sub(lambda m: m.group(1) + f"e5_tc_{r['cid']}", r["stmt"], count=1)
    opens = "\n".join(r["opens"])
    return f"section\n{opens}\nset_option autoImplicit false in\n{stmt} := by sorry\nend\n"


def _fresh_repl() -> None:
    global _env
    from lean_interact import Command

    try:
        _server.restart()
    except Exception:
        pass
    _env = _server.run(Command(cmd="import Mathlib"), timeout=3600).env


def _run_batch(rows: list[dict]) -> list[dict]:
    global _server, _env, _n_batches
    from lean_interact import Command
    from lean_interact.interface import CommandResponse

    _n_batches += 1
    if _n_batches % RESTART_EVERY == 0:
        _fresh_repl()

    code, spans, line = "", [], 1
    for r in rows:
        b = _block(r)
        n = b.count("\n")
        spans.append((line, line + n - 1))
        code += b
        line += n
    try:
        res = _server.run(Command(cmd=code, env=_env), timeout=_timeout * max(1, len(rows) // 10))
        ok_resp = isinstance(res, CommandResponse)
    except Exception as e:  # timeout or REPL crash
        res, ok_resp = e, False
    if not ok_resp:
        try:  # make sure the next call has a live REPL with Mathlib loaded
            _fresh_repl()
        except Exception:
            pass
        if len(rows) == 1:
            return [{**rows[0], "typecheck": None, "tc_errors": [f"unknown: {type(res).__name__}"]}]
        mid = len(rows) // 2
        return _run_batch(rows[:mid]) + _run_batch(rows[mid:])
    out = []
    for r, (a, b) in zip(rows, spans):
        msgs = [m for m in res.messages if a <= m.start_pos.line <= b]
        errs = [m.data[:300] for m in msgs if m.severity == "error"]
        sorries = sum(1 for m in msgs if m.severity == "warning" and "sorry" in m.data)
        out.append({**r, "typecheck": not errs and sorries == 1, "tc_errors": errs[:3]})
    return out


def check_with_repairs(rows: list[dict], rounds: int) -> list[dict]:
    res = _run_batch(rows)
    for _ in range(rounds):
        idx = {i: rep for i, r in enumerate(res) if r["typecheck"] is False and (rep := repair(r))}
        if not idx:
            break
        again = _run_batch(list(idx.values()))
        for i, r in zip(idx, again):
            res[i] = r
    return res


def key(r: dict) -> tuple[str, str]:
    return r["source"], r["source_id"]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--in", dest="inp", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--workers", type=int, default=3)
    ap.add_argument("--batch", type=int, default=40)
    ap.add_argument("--timeout", type=int, default=60, help="seconds per 10 statements in a batch")
    ap.add_argument("--limit", type=int, default=None)
    ap.add_argument("--repair-rounds", type=int, default=6)
    add_lean_args(ap)
    args = ap.parse_args()

    rows = [json.loads(l) for l in Path(args.inp).read_text().splitlines() if l.strip()]
    out = Path(args.out)
    done = set()
    if out.exists():
        done = {key(json.loads(l)) for l in out.read_text().splitlines() if l.strip()}
    todo = [r for r in rows if key(r) not in done][: args.limit]
    batches = [todo[i:i + args.batch] for i in range(0, len(todo), args.batch)]
    print(f"{len(done)} done, {len(todo)} to check in {len(batches)} batches", flush=True)
    t0, n = time.time(), 0
    ctx = mp.get_context("spawn")
    with ctx.Pool(args.workers, initializer=_init,
                  initargs=(args.lean_project, args.lean_version, args.memory_limit_mb, args.timeout)) as pool, \
            out.open("a") as f:
        fn = partial(check_with_repairs, rounds=args.repair_rounds)
        for res in pool.imap_unordered(fn, batches):
            for r in res:
                f.write(json.dumps(r, ensure_ascii=False) + "\n")
            f.flush()
            n += len(res)
            if n % (args.batch * 10) < args.batch:
                ok = sum(1 for r in res if r["typecheck"])
                print(f"{n}/{len(todo)} rows, {n / (time.time() - t0):.1f} rows/s, last batch {ok}/{len(res)} ok", flush=True)


if __name__ == "__main__":
    main()
