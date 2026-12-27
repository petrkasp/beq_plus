"""Canonical form of typechecked statements: which samples state the same thing in different words?

Lean elaborates each distinct statement once, and a hash is computed of the elaborated proposition after steps
that cannot change its meaning:

* names of variables and hypotheses, implicit/explicit binders and notation disappear in the elaborated term;
* `a > b`, `a ≥ b`, `a ≠ b` are unfolded to `b < a`, `b ≤ a`, `a = b → False`;
* binders before the colon and `∀` / `→` after it are one list, put into an order that does not depend on how
  the author ordered them (as far as dependencies allow; ties keep the author's order).

All universes are set to 0, so `Type`, `Type*` and `Type u` count as the same, as in BEq+ with the universe retry.
Statements with the same hash are the same statement; equivalent statements can still get different hashes
(BEq+ between samples would find more of them). No reference is used.

    python -m experiments.selection.canonical --scored ../e2/*.jsonl ../e5/*.jsonl \
        --out results/selection/canonical.jsonl --lean-project ~/lean428 --workers 3

Output: one row per (problem, distinct statement): id, statement (normalized text), hash (null: Lean failed, see error).
Resumable: finished problems are skipped.
"""

from __future__ import annotations

import argparse
import json
import os
from collections import defaultdict

from lean_interact import Command
from lean_interact.interface import LeanError
from lean_interact.utils import clean_last_theorem_string

import lean_fixes  # noqa: F401  (typed `let`s, as in score.py)
from experiments.e2.aggregate import is_flagged
from experiments.selection.data import read_rows, statement_key

LEAN_HELPER = r"""
namespace SelCanon
open Lean Meta

partial def eraseBinders : Expr → Expr
  | .forallE _ t b _ => .forallE `x (eraseBinders t) (eraseBinders b) .default
  | .lam _ t b _ => .lam `x (eraseBinders t) (eraseBinders b) .default
  | .letE _ t v b nd => .letE `x (eraseBinders t) (eraseBinders v) (eraseBinders b) nd
  | .app f a => .app (eraseBinders f) (eraseBinders a)
  | .mdata _ e => eraseBinders e
  | .proj n i e => .proj n i (eraseBinders e)
  | e => e

def unfoldOrder (e : Expr) : MetaM Expr :=
  Meta.transform e (pre := fun e => do
    if e.isAppOfArity ``GE.ge 4 || e.isAppOfArity ``GT.gt 4 || e.isAppOfArity ``Ne 3 then
      match (← Meta.delta? e) with
      | some e' => return .visit e'.headBeta
      | none => return .continue
    else return .continue)

/-- Hash of the proposition `∀ xs, C`, independent of the order of independent binders. -/
def hashProp (type : Expr) : MetaM UInt64 := do
  let type ← unfoldOrder (← instantiateMVars type)
  forallTelescope type fun xs concl => do
    let tys ← xs.mapM fun x => do instantiateMVars (← inferType x)
    let mut chosen : Array Expr := #[]
    let mut left := (Array.range xs.size).toList
    let mut h : UInt64 := 7
    let norm (chosen : Array Expr) (e : Expr) : UInt64 :=
      let e := e.replaceFVars chosen ((Array.range chosen.size).map fun i => mkConst (.num `selx i))
      (eraseBinders e).hash
    while !left.isEmpty do
      let mut best : Option (Nat × UInt64) := none
      for i in left do
        let free := left.any fun j => j != i && tys[i]!.containsFVar xs[j]!.fvarId!
        if !free then
          let k := norm chosen tys[i]!
          match best with
          | none => best := some (i, k)
          | some (_, k') => if k < k' then best := some (i, k)
      match best with
      | none => left := []
      | some (i, k) =>
        h := mixHash h k
        chosen := chosen.push xs[i]!
        left := left.filter (· != i)
    return mixHash h (norm chosen concl)

def run (n : Name) : Elab.Command.CommandElabM Unit := do
  let n ← Elab.Command.liftCoreM <| realizeGlobalConstNoOverload (mkIdent n)
  let some c := (← getEnv).find? n | throwError "no constant"
  let type := c.type.instantiateLevelParams c.levelParams (c.levelParams.map fun _ => .zero)
  let h ← Elab.Command.liftTermElabM (hashProp type)
  logInfo m!"SELHASH {h.toNat}"
end SelCanon
"""


RESTART_EVERY = 5   # problems per Lean process: the REPL keeps every environment it has made
_base: dict = {}     # this worker's current process: imports -> environment with the helper loaded, and a problem count


def problem_env(server, header: str) -> int:
    """Environment id of a problem's header, with the helper loaded.

    The helper goes right after the imports, before the header's `open`s, which would make its names ambiguous.
    """
    def run(cmd: str, env: int | None = None) -> int:
        res = server.run(Command(cmd=cmd, env=env), timeout=600)
        if isinstance(res, LeanError) or any(m.severity == "error" for m in res.messages):
            raise RuntimeError(f"header failed: {res}")
        return res.env

    imports = "\n".join(l for l in header.splitlines() if l.startswith("import "))
    if imports not in _base:
        _base[imports] = run(imports + LEAN_HELPER)
    return run("\n".join(l for l in header.splitlines() if not l.startswith("import ")), _base[imports])


def restart(server) -> None:
    server.restart()
    _base.clear()


def hash_problem(server, task: dict) -> dict:
    """Hashes of all statements of one problem (runs in a Lean worker)."""
    _base["n"] = _base.get("n", 0) + 1
    if _base["n"] > RESTART_EVERY:
        restart(server)
    try:
        env = problem_env(server, task["header"])
    except Exception:   # a process that died earlier: one more try with a fresh one
        restart(server)
        env = problem_env(server, task["header"])
    out = []
    for key, statement in task["statements"]:
        row = {"id": task["id"], "statement": key, "hash": None, "error": None}
        out.append(row)
        try:
            theorem = clean_last_theorem_string(statement, "sel_candidate", add_sorry=True)
        except ValueError as e:
            row["error"] = f"no theorem: {e}"
            continue
        try:
            res = server.run(Command(cmd=theorem + "\n\nrun_cmd SelCanon.run `sel_candidate", env=env),
                             timeout=task["timeout"])
        except (TimeoutError, ConnectionAbortedError) as e:
            row["error"] = "timeout" if isinstance(e, TimeoutError) else "crash"
            restart(server)
            env = problem_env(server, task["header"])
            continue
        if isinstance(res, LeanError) and "Unknown environment" in res.message:
            # LeanInteract restarted the process (memory limit), which loses the header
            row["error"] = "crash"
            restart(server)
            env = problem_env(server, task["header"])
            continue
        msgs = [] if isinstance(res, LeanError) else res.messages
        found = [m.data.split()[1] for m in msgs if m.data.startswith("SELHASH ")]
        if found and not any(m.severity == "error" for m in msgs):
            row["hash"] = found[0]
        else:
            row["error"] = (res.message if isinstance(res, LeanError) else
                            " | ".join(m.data for m in msgs if m.severity == "error"))[:400]
    return {"id": task["id"], "rows": out}


def flatten(raw: str, out: str) -> tuple[int, int]:
    """Moves the per-problem results in `raw` to one row per statement in `out`: (hashes, failed problems)."""
    n = bad = 0
    if not os.path.exists(raw):
        return n, bad
    with open(out, "a") as f:
        for t in map(json.loads, open(raw)):
            if "rows" not in t:
                print(f"{t['id']}: {t.get('error')}")
                bad += 1
            for r in t.get("rows", []):
                f.write(json.dumps(r, ensure_ascii=False) + "\n")
                n += r["hash"] is not None
    os.remove(raw)
    return n, bad


def main() -> None:
    from lean_env import add_lean_args, make_repl_config
    from parallel import run_parallel
    import pnv_data
    from score import normalize_prediction

    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--scored", nargs="+", required=True, help="rows with id and prediction. Statements known not to typecheck "
                    "are skipped; unscored rows are all tried, and an ill-typed one gets hash null and Lean's error")
    ap.add_argument("--out", required=True)
    ap.add_argument("--workers", type=int, default=3)
    ap.add_argument("--timeout", type=int, default=120)
    ap.add_argument("--limit", type=int, default=None, help="only the first N problems (smoke test)")
    add_lean_args(ap)
    args = ap.parse_args()

    problems = pnv_data.load_problems()
    if hasattr(pnv_data, "load_fate"):   # second benchmark; its problem names don't clash
        problems |= pnv_data.load_fate()
    todo: dict = defaultdict(dict)
    for r in read_rows(args.scored):
        if r.get("typecheck", True) and r.get("prediction") and not is_flagged(r):
            todo[r["id"]].setdefault(statement_key(r["prediction"]), normalize_prediction(r["prediction"]))
    raw = args.out + ".partial"
    flatten(raw, args.out)   # left by an interrupted run
    done = set()
    if os.path.exists(args.out):
        done = {(r["id"], r["statement"]) for r in map(json.loads, open(args.out)) if r["error"] not in ("timeout", "crash")}
    tasks = []
    for pid, st in sorted(todo.items()):
        st = [(k, v) for k, v in st.items() if (pid, k) not in done]
        if st:
            tasks.append({"id": pid, "header": problems[pid].src_header, "statements": st, "timeout": args.timeout})
    tasks = tasks[: args.limit]
    print(f"{sum(len(t['statements']) for t in tasks)} statements in {len(tasks)} problems to hash")
    config = make_repl_config(args.lean_version, args.lean_project, args.memory_limit_mb)
    run_parallel(config, hash_problem, tasks, raw, args.workers, desc="hash")
    n, bad = flatten(raw, args.out)
    print(f"{n} hashes, {bad} problems failed (run again to retry them, and timeouts and crashes)")


if __name__ == "__main__":
    main()
