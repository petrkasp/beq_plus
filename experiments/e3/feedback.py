"""Lean typecheck with positioned errors, and the repair message built from it.

The check is the harness's (`score.py`): the statement, with its proof replaced by
`sorry`, elaborated after the ProofNet-Verified header + helper. So "typechecks in
the loop" means exactly "typecheck=True in score.py". What is added here is the
error *positions* relative to the statement, which the repair prompt shows.

Infrastructure failures (timeouts, REPL crashes) are reported as `infra=True` and
must never be shown to the model as "your statement is wrong".
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from lean_interact import Command
from lean_interact.interface import CommandResponse, LeanError, Pos
from lean_interact.utils import clean_last_theorem_string

import lean_fixes  # noqa: F401  (same typed-`let` proof-splitting fix as score.py)

MAX_ERRORS_SHOWN = 5
MAX_ERROR_CHARS = 600
INFRA_REASONS = ("typecheck_timeout", "lean_error", "harness_exception")


@dataclass
class Check:
    ok: bool
    reason: str | None  # None | no_prediction | no_theorem | ill_typed | typecheck_timeout | lean_error
    statement: str | None = None  # the statement exactly as checked (proof -> sorry)
    errors: list[dict] = field(default_factory=list)  # {line, col, msg}; line is 1-based within `statement`

    @property
    def infra(self) -> bool:
        return bool(self.reason) and self.reason.startswith(INFRA_REASONS)

    def to_dict(self) -> dict:
        return {"ok": self.ok, "reason": self.reason, "statement": self.statement, "errors": self.errors}


def normalize_prediction(pred: str) -> str:
    """Same normalisation as score.py (fences and imports removed)."""
    pred = re.sub(r"^\s*```[a-zA-Z0-9]*\s*$", "", pred, flags=re.MULTILINE)
    pred = re.sub(r"^\s*import\s+\S+.*$", "", pred, flags=re.MULTILINE)
    return pred.strip()


def check_statement(server, header: str, prediction: str | None, name: str, timeout: int) -> Check:
    if not prediction or not prediction.strip():
        return Check(False, "no_prediction")
    try:
        stmt = clean_last_theorem_string(normalize_prediction(prediction), name, add_sorry=True)
    except ValueError:
        return Check(False, "no_theorem", prediction)
    prefix = header.rstrip() + "\n\n"
    first_line = prefix.count("\n") + 1
    try:
        res = server.run(Command(cmd=prefix + stmt), timeout=timeout)
    except TimeoutError:
        return Check(False, "typecheck_timeout", stmt)
    if isinstance(res, LeanError):
        return Check(False, "lean_error", stmt, [{"line": 0, "col": 0, "msg": res.message[:MAX_ERROR_CHARS]}])
    assert isinstance(res, CommandResponse)
    errors = [
        {"line": m.start_pos.line - first_line + 1, "col": m.start_pos.column, "msg": m.data[:MAX_ERROR_CHARS]}
        for m in res.messages
        if m.severity == "error"
    ]
    if any("failed to read file" in e["msg"] and ".olean" in e["msg"] for e in errors):   # out of memory
        return Check(False, "lean_error", stmt, errors)
    if res.lean_code_is_valid(start_pos=Pos(line=first_line, column=0)):
        return Check(True, None, stmt, errors)
    return Check(False, "ill_typed", stmt, errors)


def check_task(server, task: dict) -> dict:
    """Worker entry point for `parallel` pools (module-level so it pickles)."""
    check = lambda header: check_statement(server, header, task["prediction"], task["name"], task["timeout"])  # noqa: E731
    c = check(task["header"])
    if c.reason == "ill_typed" and task.get("opens"):  # as score.py --model-opens
        again = check(task["header"].rstrip() + "\n" + task["opens"])
        if again.ok or again.infra:  # otherwise report the errors in the header that the model was shown
            c = again
    return {"key": task["key"], "check": c.to_dict()}


# --------------------------------------------------------------------------- messages

FIX_INSTRUCTION = (
    "Fix the statement so that it typechecks while still faithfully formalizing the original "
    "problem; do not weaken or change its meaning just to make it compile. Do not prove it: end "
    "with `:= by sorry`. Give the full corrected theorem in a single ```lean4 code block at the end "
    "of your answer."
)


def _numbered(code: str) -> str:
    return "\n".join(f"{i:>3} | {line}" for i, line in enumerate(code.splitlines(), 1))


def feedback_message(check: dict, context: str | None) -> str:
    """User turn sent after a failed check. `context` = header + helper, shown when not None."""
    parts = []
    reason = check["reason"]
    if reason == "no_prediction":
        parts.append("Your answer did not contain a Lean theorem statement (or it was cut off).")
    elif reason == "no_theorem":
        parts.append("I could not find a `theorem` declaration in your Lean code.")
    else:
        parts.append("Lean 4 (Mathlib) rejected your statement.")
    if context is not None:
        parts.append(f"It is checked after exactly this context, which is added automatically:\n```lean4\n{context.strip()}\n```")
    if reason == "ill_typed" and check.get("statement"):
        parts.append(f"The statement as checked (line numbers added):\n```\n{_numbered(check['statement'])}\n```")
        errs = check.get("errors") or []
        shown = "\n".join(f"- line {e['line']}, column {e['col']}: {e['msg']}" for e in errs[:MAX_ERRORS_SHOWN])
        more = f"\n({len(errs) - MAX_ERRORS_SHOWN} more errors not shown)" if len(errs) > MAX_ERRORS_SHOWN else ""
        parts.append(f"Lean errors:\n{shown or '- (no error message; the statement did not elaborate)'}{more}")
    parts.append(FIX_INSTRUCTION)
    return "\n\n".join(parts)


def answer_for_history(text: str) -> str:
    """Assistant turn kept in the conversation: the answer without its reasoning.

    Qwen3-style chat templates drop earlier reasoning anyway; doing it here keeps
    every backend's history identical and short."""
    if "</think>" in text:
        text = text.rsplit("</think>", 1)[1]
    elif "<think>" in text:  # cut off while thinking: no answer was given
        text = ""
    return text.strip() or "(no answer: the output was cut off at the token limit)"
