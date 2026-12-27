"""Score autoformalization predictions on ProofNet-Verified (Lean 4.28) with typecheck and BEq+.

Input: JSONL, one row per sample, with at least
    id          ProofNet-Verified problem name, e.g. "Artin_exercise_2_2_9", or FATE name, e.g. "FATE_M_35"
    prediction  a single Lean `theorem` statement (proof optional, header-free) or null
Optional grouping fields used by the summary: model, seed, sample_idx. All other fields are passed through.

Output: the same rows plus
    typecheck           bool   prediction elaborates in the ProofNet-Verified header + helper
    beq_plus            bool   BEq+ equivalence with the ProofNet-Verified reference
    beq_plus_univ       bool   with --universe-retry: true also when only the retry with both statements at `Type`
                        succeeds (`{X : Type}` against `Type*`); beq_plus itself never includes the retry
    used_model_opens    bool   with --model-opens: the prediction typechecks only with the row's `model_opens` lines,
                        and both statements were compared with these lines after the header
    error               str|null  why scoring stopped early (no_prediction, no_theorem, ill_typed, ...)
    typecheck_errors    list[str]  Lean error messages of the typecheck (useful as repair feedback)
    beq_plus_<ref>      bool|null  with --references, BEq+ against the original ProofNet or ProofNet#
                        statement, checked in that reference's own header; null when that reference itself
                        does not typecheck on this Lean version
    lean_timeouts       int    Lean calls that timed out while scoring this row. A row that typechecks but is
                        not proven equivalent with a timeout in its ProofNet-Verified check gets error="beq_timeout"
    lean_crashes        int    Lean calls whose REPL died or answered garbage (e.g. OOM kill); flagged like timeouts
    flagged_refs        list[str]  with --references: reference sets whose verdict may be a timeout artifact
                        (their beq_plus_<ref> is then not a real 0); such rows get error="ref_timeout" if
                        nothing else went wrong, and are re-scored on resume
    score_time_s        float
    reused_from, reused_rev  with --reuse: the scored file a verdict was copied from (no Lean run), and the
                        scorer_rev of the row it was copied from

Rows are appended as they finish (completion order), so an interrupted run can be resumed with the same command.
Rows whose error is in --retry-errors (default: timeouts and harness exceptions) are scored again on resume;
the newest row per (id, model, seed, sample_idx) wins, so readers should keep the last row per key.

Example:
    python score.py --predictions preds.jsonl --out scored.jsonl --workers 4 --lean-project ~/lean428
"""

from __future__ import annotations

import argparse
import glob
import json
import os
import re
import sys
import time
from collections import defaultdict

from lean_interact import AutoLeanServer, Command
from lean_interact.interface import CommandResponse, LeanError, Pos
from lean_interact.utils import clean_last_theorem_string

import lean_fixes  # noqa: F401  (patches LeanInteract's proof splitting for typed `let`s)
from beq_plus import DEFAULT_GUARD, GUARDS, beq_plus, universe_pair
from lean_env import add_lean_args, make_repl_config
from parallel import latest_rows, open_append, read_done_keys, run_parallel
from pnv_data import REFERENCE_SETS, load_fate, load_problems

DEFAULT_TIMEOUT = 120  # seconds per Lean call; same value as the earlier ProofNetVerif reproduction
MAX_ERROR_CHARS = 1000
# Bumped when a scorer fix changes results. Rows carry it as `scorer_rev`; see --rescore-stale.
#   1: first E1/E2 runs.  2: typed `let` in statements no longer cut (lean_fixes.py).
#   3: BEq+ uses `simp_all! +arith +decide` where Lean rejects `simp_all_arith!` (beq_plus.configure_tactics).
#   4: a Lean REPL crash during BEq+ (e.g. an OOM-killed worker) is flagged like a timeout, not read as "not proven".
#   5: default BEq+ guard is "all" (strict; --beq-guard original = upstream). Only BEq+-true rows can change
#      (preset "beq_true"); rows record `beq_guard`.
SCORER_REV = 5
# Named --rescore-stale patterns, so job scripts need no backslashes (PBS `qsub -v` mangles them).
# A preset is a regex (matched against "id\nprediction") or a predicate on the stored row.
RESCORE_PRESETS = {
    "lets": r"\b(let|have|haveI|letI)\b|Munkres_exercise_13_3b",
    # rev 3 changes the BEq+ tactics (incl. the "provable without have" guard): any typechecked row can flip.
    "typechecked": lambda r: bool(r.get("typecheck")),
    "all": lambda r: True,
    # rev 5 (strict guard by default) can only turn BEq+-true rows into false.
    # Any BEq+ verdict counts, including beq_plus_<ref> from --references (E1): checking only the
    # ProofNet-Verified one left E1 rows that are true only against ProofNet/ProofNet# on the old guard.
    "beq_true": lambda r: any(v is True for k, v in r.items() if k == "beq_plus" or k.startswith("beq_plus_")),
}

_problems = None
_ref_ok_cache: dict[tuple[str, str], bool] = {}


def _cannot_read_mathlib(res) -> bool:
    """Whether Lean failed to load its own library files, so the statement or proof was never checked.

    Seen when a process is at --memory-limit-mb (E5a seed 0, 2026-12-22): the import fails with an ordinary
    error message, which would otherwise be recorded as ill-typed or as a failed BEq+ proof attempt."""
    texts = [res.message] if isinstance(res, LeanError) else [m.data for m in getattr(res, "messages", [])]
    return any("failed to read file" in t and ".olean" in t for t in texts)


class TimeoutCountingServer:
    """Wraps a server and counts Lean calls that time out.

    BEq+ treats a timed-out proof attempt as "not proven", which is the metric's definition when Lean
    is warm, but would silently turn an infrastructure problem (e.g. a cold Mathlib load) into a 0.
    Counting the timeouts lets such rows be flagged (`error="beq_timeout"`) and re-scored.
    """

    def __init__(self, server: AutoLeanServer, warmup_timeout: int = 3600):
        self._server = server
        self._warmup_timeout = warmup_timeout
        self.timeouts = 0
        self.crashes = 0

    def run(self, *args, **kwargs):
        # After a timeout the Lean process is restarted, and its first `import Mathlib` is slow
        # again (~75 s on MetaCentrum). Re-warm before the next call so that cost does not eat
        # into that call's timeout and cascade into more timeouts.
        if getattr(self._server, "_needs_warmup", False):
            self._server._needs_warmup = False
            try:
                self._server.run(Command(cmd="import Mathlib"), timeout=self._warmup_timeout)
            except Exception:
                pass
        try:
            res = self._server.run(*args, **kwargs)
            if _cannot_read_mathlib(res):
                self._server.kill()  # every later call on this process would fail too
                raise ConnectionAbortedError("Lean could not read its .olean files (process memory limit?)")
            return res
        except TimeoutError:
            self.timeouts += 1
            self._server._needs_warmup = True
            raise
        except Exception:
            # The REPL died mid-call (e.g. an OOM kill: BrokenPipe -> ConnectionAbortedError) or sent garbage.
            # BEq+'s check_proof_sub swallows these and reports "not proven", so count them like timeouts.
            self.crashes += 1
            self._server._needs_warmup = True
            raise

    @property
    def failures(self) -> int:
        """Lean calls whose answer is unknown (timed out or crashed): a 0 after one of these is not a real 0."""
        return self.timeouts + self.crashes

    def __getattr__(self, name):
        return getattr(self._server, name)


def row_key(row: dict) -> tuple:
    return (row.get("id"), row.get("model"), row.get("seed"), row.get("sample_idx"))


def normalize_prediction(pred: str) -> str:
    """Strips markdown fences and `import` lines; leaves everything else to `clean_last_theorem_string`."""
    pred = re.sub(r"^\s*```[a-zA-Z0-9]*\s*$", "", pred, flags=re.MULTILINE)
    pred = re.sub(r"^\s*import\s+\S+.*$", "", pred, flags=re.MULTILINE)
    return pred.strip()


# --reuse: rows with the same problem id and the same normalized statement get the same verdict, so a
# verdict that is already stored (an earlier run, another file, a duplicate sample) is copied instead of
# being computed again in Lean. Copied rows record `reused_from` (file name) and `reused_rev` (its scorer_rev).
VERDICT_FIELDS = ("typecheck", "beq_plus", "beq_plus_univ", "used_model_opens", "error", "typecheck_errors", "lean_timeouts", "lean_crashes")


def reuse_key(row: dict, model_opens: bool = False) -> tuple | None:
    pred = row.get("prediction")
    if not pred or not str(pred).strip():
        return None  # no Lean call to save
    key = (row.get("id"), normalize_prediction(str(pred)))
    return (*key, open_lines(row.get("model_opens"))) if model_opens else key


def open_lines(model_opens: list[str] | None) -> str:
    """The model's `open` lines, one namespace per line, so that a name that no longer exists in this Mathlib does not
    take the others on its line with it."""
    lines = []
    for text in model_opens or []:
        text = re.sub(r"--.*", "", text)
        text = re.sub(r"\s+in\s*$", "", text).strip()
        m = re.match(r"open(\s+scoped)?\s+(.+)$", text)
        if not m:
            continue
        if re.search(r"[(]|\b(hiding|renaming)\b", m.group(2)):
            lines.append(text)
        else:
            lines += [f"open{' scoped' if m.group(1) else ''} {name}" for name in m.group(2).split()]
    return "\n".join(dict.fromkeys(lines))


def verdict_is_current(row: dict, guard: str, extra_refs: list[str], retry_errors: tuple[str, ...],
                       universe_retry: bool = False, model_opens: bool = False) -> bool:
    """Whether a stored row holds the verdict this scorer (SCORER_REV, `guard`) would compute.

    Follows the revision notes at SCORER_REV: rev 2 changed what is extracted from statements with
    `let`/`have` (preset "lets"); revs 3-5 changed only BEq+, never the typecheck. Every guard only skips
    proof routes of upstream BEq+, so "not equivalent" under the upstream guard (rev 4) holds under all of
    them. Flagged rows (timeouts, crashes) hold no verdict.
    """
    if "typecheck" not in row or row.get("beq_plus") is None:
        return False
    if universe_retry and row["typecheck"] and not row["beq_plus"] and "beq_plus_univ" not in row:
        return False
    if model_opens and not row["typecheck"] and row.get("model_opens") and "used_model_opens" not in row:
        return False
    if not model_opens and row.get("used_model_opens"):
        return False
    error = row.get("error")
    if error and str(error).startswith(retry_errors):
        return False
    if extra_refs and (row.get("flagged_refs") or any(f"beq_plus_{r}" not in row for r in extra_refs)):
        return False
    rev = row.get("scorer_rev") or 1
    if rev == SCORER_REV:
        return row.get("beq_guard") == guard
    if rev > SCORER_REV or extra_refs:
        return False
    if rev < 2 and re.search(RESCORE_PRESETS["lets"], f"{row.get('id')}\n{row.get('prediction') or ''}"):
        return False
    if not row["typecheck"]:
        return True
    if rev < 4:
        return False
    return not row["beq_plus"] or guard == "original"


def verdict_fields(row: dict, extra_refs: list[str]) -> dict:
    fields = {k: row[k] for k in VERDICT_FIELDS if k in row}
    for ref in extra_refs:
        fields[f"beq_plus_{ref}"] = row.get(f"beq_plus_{ref}")
    if extra_refs:
        fields["flagged_refs"] = list(row.get("flagged_refs") or [])
    return fields


def copied_row(row: dict, fields: dict, rev: int, source: str, guard: str) -> dict:
    out = dict(row)
    out.update(fields)
    out.update(scorer_rev=SCORER_REV, beq_guard=guard, score_time_s=0.0, reused_from=source, reused_rev=rev)
    return out


def expand_reuse_paths(specs: list[str]) -> list[str]:
    """--reuse arguments -> scored JSONL files: files, directories (their *.jsonl) or globs; ':' separates
    several in one argument (for `qsub -v`, where commas separate variables)."""
    paths = []
    for spec in specs:
        for part in filter(None, spec.split(":")):
            found = sorted(glob.glob(os.path.join(part, "*.jsonl") if os.path.isdir(part) else part))
            if not found:
                print(f"--reuse: nothing found at {part}")
            paths += found
    return list(dict.fromkeys(os.path.abspath(p) for p in paths))


def build_reuse_table(
    paths: list[str], guard: str, extra_refs: list[str], retry_errors: tuple[str, ...], universe_retry: bool = False,
    model_opens: bool = False,
) -> tuple[dict, int]:
    """reuse_key -> (verdict fields, scorer_rev, file name), from the latest row per sample of each file, plus
    the number of statements whose stored verdicts disagree (expected 0: scoring is deterministic)."""
    table: dict = {}
    conflicts = 0
    for path in paths:
        name = os.path.basename(path)
        for row in latest_rows(path, row_key):
            key = reuse_key(row, model_opens)
            if key is None or not verdict_is_current(row, guard, extra_refs, retry_errors, universe_retry, model_opens):
                continue
            if key not in table:
                table[key] = (verdict_fields(row, extra_refs), row.get("scorer_rev") or 1, name)
            elif (table[key][0]["typecheck"], table[key][0]["beq_plus"]) != (row["typecheck"], row["beq_plus"]):
                conflicts += 1
    return table, conflicts


def apply_reuse(todo: list[dict], args, extra_refs: list[str], retry_errors: tuple[str, ...]) -> tuple[list, dict]:
    """Appends the verdicts that can be copied to --out. Returns the rows Lean must still score, one per
    statement, and {row_key of such a row: rows with the same statement}, which get its verdict afterwards."""
    paths = expand_reuse_paths(args.reuse)
    out_path = os.path.abspath(args.out)
    if os.path.exists(out_path) and out_path not in paths:
        paths.append(out_path)
    table, conflicts = build_reuse_table(paths, args.beq_guard, extra_refs, retry_errors, args.universe_retry,
                                         args.model_opens)
    copied, unique, first, dups = [], [], {}, defaultdict(list)
    for r in todo:
        key = reuse_key(r, args.model_opens)
        hit = table.get(key) if key is not None else None
        if hit is not None:
            if args.universe_retry:  # missing only where the retry could not change the verdict
                hit[0].setdefault("beq_plus_univ", hit[0]["beq_plus"])
            copied.append(copied_row(r, *hit, args.beq_guard))
        elif key is not None and key in first:
            dups[first[key]].append(r)
        else:
            if key is not None:
                first[key] = row_key(r)
            unique.append(r)
    if copied:
        with open_append(args.out) as f:
            for r in copied:
                f.write(json.dumps(r, ensure_ascii=False) + "\n")
    print(
        f"--reuse: {len(table)} reusable verdicts in {len(paths)} file(s) ({conflicts} conflicting); "
        f"copied {len(copied)}, {len(unique)} to score, {sum(map(len, dups.values()))} duplicates of those"
    )
    return unique, dups


def fill_duplicates(dups: dict, out: str, extra_refs: list[str], guard: str) -> None:
    """Gives each duplicate the verdict its first copy got in this run; a flagged verdict too, so that it is
    retried on resume like any flagged row."""
    latest = {row_key(r): r for r in latest_rows(out, row_key)}
    name, n = os.path.basename(out), 0
    with open_append(out) as f:
        for first_key, rows in dups.items():
            first = latest.get(first_key)
            if first is None:
                continue  # no row at all (interrupted run): scored on resume
            if "typecheck" not in first:  # harness error: no verdict to copy, so flag these rows too
                for r in rows:
                    f.write(json.dumps({**r, "error": first.get("error"), "reused_from": name}, ensure_ascii=False) + "\n")
                    n += 1
                continue
            fields = verdict_fields(first, extra_refs)
            for r in rows:
                f.write(json.dumps(copied_row(r, fields, first.get("scorer_rev") or 1, name, guard), ensure_ascii=False) + "\n")
                n += 1
    print(f"--reuse: {n} duplicates got the verdict (or the error flag) of their first copy")


def typecheck(server: AutoLeanServer, header: str, statement: str, timeout: int) -> tuple[bool, list[str], str | None]:
    """Elaborates `statement` (with its proof replaced by `sorry`) after `header`.

    Returns (ok, error messages, failure reason)."""
    try:
        theorem = clean_last_theorem_string(statement, "candidate", add_sorry=True)
    except ValueError:
        return False, [], "no_theorem"
    prefix = header.rstrip() + "\n\n"
    start = Pos(line=prefix.count("\n") + 1, column=0)
    try:
        res = server.run(Command(cmd=prefix + theorem), timeout=timeout)
    except TimeoutError:
        return False, [], "typecheck_timeout"
    if isinstance(res, LeanError):
        return False, [res.message[:MAX_ERROR_CHARS]], "lean_error"
    assert isinstance(res, CommandResponse)
    errors = [m.data[:MAX_ERROR_CHARS] for m in res.messages if m.severity == "error"]
    if res.lean_code_is_valid(start_pos=start):
        return True, errors, None
    return False, errors, "ill_typed"


def reference_ok(server: AutoLeanServer, problem, ref_set: str, timeout: int) -> bool | None:
    """Whether the reference typechecks in its own header; None if that check timed out (not cached)."""
    key = (problem.name, ref_set)
    if key not in _ref_ok_cache:
        ok, _, reason = typecheck(server, problem.ref_headers[ref_set], problem.references[ref_set], timeout)
        if reason == "typecheck_timeout":
            return None
        _ref_ok_cache[key] = ok
    return _ref_ok_cache[key]


def score_row(server: AutoLeanServer, task: dict) -> dict:
    global _problems
    if _problems is None:
        _problems = {**load_problems(), **load_fate()}  # ids don't overlap
    row, extra_refs, timeout = task["row"], task["extra_refs"], task["timeout"]
    guard = task.get("beq_guard", DEFAULT_GUARD)
    bkw = {"guard": guard} if guard != "original" else {}
    server = TimeoutCountingServer(server, task.get("warmup_timeout", 3600))
    t0 = time.time()
    out = dict(row)
    out.update(typecheck=False, beq_plus=False, error=None, typecheck_errors=[], scorer_rev=SCORER_REV)
    out["beq_guard"] = guard
    for ref in extra_refs:
        out[f"beq_plus_{ref}"] = False

    problem = _problems.get(row.get("id"))
    if problem is None:
        out["error"] = "unknown_id"
        out["beq_plus"] = None
        return out
    pred = row.get("prediction")
    if not pred or not str(pred).strip():
        out["error"] = "no_prediction"
        out["score_time_s"] = round(time.time() - t0, 2)
        return out
    pred = normalize_prediction(str(pred))

    header = problem.src_header
    ok, errors, reason = typecheck(server, header, pred, timeout)
    if task.get("model_opens"):
        out["used_model_opens"] = False
        opens = open_lines(row.get("model_opens"))
        if reason == "ill_typed" and opens:
            with_opens = header.rstrip() + "\n" + opens
            ok2, errors2, reason2 = typecheck(server, with_opens, pred, timeout)
            if ok2:  # the reference has to survive these lines too, or the two can't be compared
                ok2, _, reason2 = typecheck(server, with_opens, problem.references["pnv"], timeout)
            if ok2:
                header, ok, errors, reason, out["used_model_opens"] = with_opens, True, errors2, None, True
            elif reason2 == "typecheck_timeout":
                reason = reason2  # unknown, so flag the row instead of calling it ill-typed
    out["typecheck"], out["typecheck_errors"], out["error"] = ok, errors, reason
    pnv_timeouts = 0
    if ok:
        before = server.failures
        out["beq_plus"] = bool(beq_plus(problem.references["pnv"], pred, header, server, timeout, **bkw))
        pnv_timeouts = server.failures - before
        if task.get("universe_retry"):
            pair = None if out["beq_plus"] else universe_pair(problem.references["pnv"], pred)
            before = server.failures
            out["beq_plus_univ"] = out["beq_plus"] or bool(
                pair and beq_plus(*pair, header, server, timeout, **bkw))
            if not out["beq_plus_univ"] and server.failures > before:
                out["error"] = "univ_timeout"  # the plain verdict stands unless the row is flagged below
    elif task.get("universe_retry"):
        out["beq_plus_univ"] = False

    # Extra reference sets (E1). Each is scored in its own header, independently of the ProofNet-Verified
    # typecheck: a prediction can be ill-typed in one header and fine in another (e.g. `noncomputable section`).
    # A verdict that may be an artifact of a timeout is listed in `flagged_refs` and must not be read as a 0.
    flagged_refs = []
    for ref in extra_refs:
        if ref not in problem.references:
            out[f"beq_plus_{ref}"] = None
            continue
        ref_ok = reference_ok(server, problem, ref, timeout)
        if ref_ok is None:
            out[f"beq_plus_{ref}"] = None
            flagged_refs.append(ref)
        elif not ref_ok:
            out[f"beq_plus_{ref}"] = None  # the reference itself is ill-typed on this Lean version
        else:
            before = server.failures
            verdict = bool(beq_plus(problem.references[ref], pred, problem.ref_headers[ref], server, timeout, **bkw))
            out[f"beq_plus_{ref}"] = verdict
            if not verdict and server.failures > before:
                flagged_refs.append(ref)
    if extra_refs:
        out["flagged_refs"] = flagged_refs
    out["lean_timeouts"] = server.timeouts
    out["lean_crashes"] = server.crashes
    if ok and not out["beq_plus"] and pnv_timeouts:
        # Not proven, but at least one proof attempt timed out: flag rather than report a clean 0.
        out["error"] = "beq_timeout"
    elif flagged_refs and out["error"] is None:
        out["error"] = "ref_timeout"
    out["score_time_s"] = round(time.time() - t0, 2)
    return out


def summarize(rows: list[dict], extra_refs: list[str]) -> str:
    groups: dict[tuple, list[dict]] = defaultdict(list)
    for r in rows:
        groups[(r.get("model"), r.get("seed"))].append(r)
    metrics = ["typecheck", "beq_plus"] + [f"beq_plus_{r}" for r in extra_refs]
    if any("beq_plus_univ" in r for r in rows):
        metrics.insert(2, "beq_plus_univ")
    lines = []
    head = f"{'model':40s} {'seed':>5s} {'n_prob':>6s} {'k':>3s} " + " ".join(f"{m + '@1':>22s} {m + '@k':>22s}" for m in metrics)
    lines.append(head)
    for (model, seed), rs in sorted(groups.items(), key=lambda kv: (str(kv[0][0]), str(kv[0][1]))):
        by_id: dict[str, list[dict]] = defaultdict(list)
        for r in rs:
            by_id[r.get("id")].append(r)
        k = max(len(v) for v in by_id.values())
        cells = []
        for m in metrics:
            # @1: mean over all samples (unbiased pass@1); @k: problem solved by any sample.
            # Rows with a null value (reference ill-typed) are excluded from that metric.
            vals = [r.get(m) for r in rs if r.get(m) is not None]
            ids = [i for i, v in by_id.items() if any(r.get(m) is not None for r in v)]
            at1 = sum(bool(v) for v in vals) / len(vals) if vals else float("nan")
            atk_n = sum(any(bool(r.get(m)) for r in by_id[i]) for i in ids)
            cells.append(f"{at1:22.2%} {f'{atk_n}/{len(ids)}':>22s}")
        lines.append(f"{str(model):40s} {str(seed):>5s} {len(by_id):6d} {k:3d} " + " ".join(cells))
    return "\n".join(lines)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--predictions", required=True, help="Input JSONL")
    parser.add_argument("--out", required=True, help="Output JSONL (appended to; finished rows are skipped)")
    parser.add_argument("--workers", type=int, default=1, help="Parallel Lean REPL processes")
    parser.add_argument("--timeout", type=int, default=DEFAULT_TIMEOUT, help="Seconds per Lean call")
    parser.add_argument(
        "--references",
        default="",
        help=f"Comma-separated extra reference sets to score against, from {REFERENCE_SETS[1:]}",
    )
    parser.add_argument(
        "--warmup-timeout",
        type=int,
        default=3600,
        help="Seconds for each worker's initial `import Mathlib` (slow on network storage); 0 disables the warm-up",
    )
    parser.add_argument(
        "--retry-errors",
        default="typecheck_timeout,harness_exception,beq_timeout,univ_timeout,ref_timeout,lean_error",
        help="Comma-separated error values whose rows in --out are scored again on resume ('' to disable)",
    )
    parser.add_argument(
        "--max-attempts",
        type=int,
        default=2,
        help="Total scoring attempts per sample before a flagged row is left as it is (default %(default)s)",
    )
    parser.add_argument(
        "--shard",
        default=None,
        help="I/N: score only input rows with index %% N == I (for splitting one file over several jobs; "
        "give each shard its own --out)",
    )
    parser.add_argument(
        "--rescore-stale",
        default=None,
        metavar="REGEX",
        help="Also re-score rows scored by an older scorer revision (scorer_rev < %d) whose id or prediction "
        "matches REGEX, or a preset name: 'lets' (rows affected by the rev-2 typed-let fix), 'typechecked' (every row that "
        "typechecked; for rev 3, the simp_all_arith! fix in BEq+), 'all'. "
        "Not limited by --max-attempts." % SCORER_REV,
    )
    parser.add_argument("--limit", type=int, default=None, help="Only score the first N input rows")
    parser.add_argument(
        "--beq-guard",
        choices=GUARDS,
        default=DEFAULT_GUARD,
        help="BEq+ guard variant (default %(default)s, strict: apply/have/convert are skipped when the target is provable "
        "without the base theorem; ProofNetVerif 4.28: P 96.8 -> 99.2, R 45.1 -> 42.7). 'original' = upstream BEq+, "
        "for comparison with published numbers. Rows record it as beq_guard. "
        "Write each variant to its own --out.",
    )
    parser.add_argument(
        "--reuse",
        nargs="*",
        default=None,
        metavar="PATH",
        help="Copy verdicts instead of running Lean for statements (same id, same normalized prediction) that "
        "already have a verdict this scorer would give (see verdict_is_current), in scored JSONL files, "
        "directories (*.jsonl) or globs (':' separates several in one argument) and in --out itself. "
        "Identical statements within this run are scored once. Copied rows record reused_from and reused_rev. "
        "Without PATHs it only deduplicates.",
    )
    parser.add_argument(
        "--universe-retry",
        action="store_true",
        help="Also record beq_plus_univ: BEq+, and if it fails while one statement is stated at `Type`, BEq+ again with "
        "`Type*`/`Type u` replaced by `Type` in both. For files scored without it, see universe_retry.py.",
    )
    parser.add_argument(
        "--model-opens",
        action="store_true",
        help="If a prediction does not typecheck in the benchmark's header, try again with the `open` lines the model wrote "
        "itself (`model_opens`). For FATE, whose headers mostly open nothing.",
    )
    parser.add_argument("--summary-only", action="store_true", help="Print the summary of --out and exit")
    add_lean_args(parser)
    args = parser.parse_args()

    extra_refs = [r for r in args.references.split(",") if r]
    for r in extra_refs:
        if r not in REFERENCE_SETS[1:]:
            parser.error(f"unknown reference set {r!r}")

    if not args.summary_only:
        with open(args.predictions, encoding="utf-8") as f:
            rows = [json.loads(line) for line in f if line.strip()]
        if args.limit:
            rows = rows[: args.limit]
        if args.shard:
            i, n = (int(x) for x in args.shard.split("/"))
            if not 0 <= i < n:
                parser.error("--shard must be I/N with 0 <= I < N")
            rows = rows[i::n]
        retry_errors = tuple(e for e in args.retry_errors.split(",") if e)
        done = read_done_keys(
            args.out,
            row_key,
            retry=lambda r: bool(r.get("error")) and str(r["error"]).startswith(retry_errors),
            max_attempts=args.max_attempts,
        )
        if args.rescore_stale and done:
            preset = RESCORE_PRESETS.get(args.rescore_stale, args.rescore_stale)
            if callable(preset):
                matches = preset
            else:
                pat = re.compile(preset)
                matches = lambda r: bool(pat.search(f"{r.get('id')}\n{r.get('prediction') or ''}"))  # noqa: E731
            stale = {
                row_key(r)
                for r in latest_rows(args.out, row_key)
                if (r.get("scorer_rev") or 1) < SCORER_REV and matches(r)
            }
            print(f"{len(stale & done)} rows from an older scorer revision match --rescore-stale; re-scoring them")
            done -= stale
        todo = [r for r in rows if row_key(r) not in done]
        print(f"{len(rows)} rows, {len(rows) - len(todo)} already scored, {len(todo)} to score")
        dups: dict = {}
        if args.reuse is not None and todo:
            todo, dups = apply_reuse(todo, args, extra_refs, retry_errors)
        if todo:
            config = make_repl_config(args.lean_version, args.lean_project, args.memory_limit_mb, verbose=False)
            tasks = [
                {"row": r, "extra_refs": extra_refs, "timeout": args.timeout, "warmup_timeout": args.warmup_timeout or 3600,
                 "beq_guard": args.beq_guard, "universe_retry": args.universe_retry,
                 "model_opens": args.model_opens}
                for r in todo
            ]
            run_parallel(
                config,
                score_row,
                tasks,
                args.out,
                args.workers,
                desc="scoring",
                warmup_cmd="import Mathlib" if args.warmup_timeout > 0 else None,
                warmup_timeout=args.warmup_timeout,
            )
        if dups:
            fill_duplicates(dups, args.out, extra_refs, args.beq_guard)

    scored = latest_rows(args.out, row_key)
    print(summarize(scored, extra_refs))
    if not args.summary_only:
        missing = {row_key(r) for r in rows} - {row_key(r) for r in scored}
        if missing:
            sys.exit(f"{len(missing)} of {len(rows)} rows have no result in {args.out}; run the same command again")


if __name__ == "__main__":
    main()
