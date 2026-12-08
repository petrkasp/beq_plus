"""A scripted 'formalizer' for the Lean-side smoke test of the E3 loop (no GPU, no model).

For each problem it answers, by turn:
* problem 1: turn 0 a statement with a misspelt identifier, turn 1+ the reference
  -> repair should stop at turn 1, and score.py should give BEq+ = True
* problem 2: the reference straight away -> stop at turn 0
* problem 3: prose without any Lean -> no_theorem / no_prediction until the budget runs out
* others:   the reference with its conclusion replaced by `True` -> typechecks, BEq+ = False

    python -m experiments.e3.loop --backend scripted --model qwen3-8b --strategy repair \
        --seed 0 --n 1 --limit 4 --max-turns 3 --workers 2 --lean-project ~/lean428 \
        --out results/e3/smoke/repair.jsonl
"""

from __future__ import annotations

import re

from pnv_data import load_problems

_PROBS = None


def _problem_for(conv: list[dict]):
    global _PROBS
    if _PROBS is None:
        _PROBS = sorted(load_problems().values(), key=lambda p: p.index)
    first = conv[0]["content"] if conv[0]["role"] == "user" else conv[1]["content"]
    for rank, p in enumerate(_PROBS):
        if re.search(rf"\b{re.escape(p.name)}\b", first):
            return rank, p
    raise KeyError("no problem name in prompt")


def scripted_answer(conv: list[dict], seed: int) -> str:
    rank, p = _problem_for(conv)
    turn = sum(m["role"] == "user" for m in conv) - 1
    ref = p.formal_stmt
    if rank == 0:
        stmt = ref if turn >= 1 else re.sub(r"\bGroup\b|\bReal\b|\bSet\b|\bℝ\b", "Groupp", ref, count=1)
        if stmt == ref and turn == 0:
            stmt = ref.replace(":", ": UndefinedThing →", 1)
    elif rank == 1:
        stmt = ref
    elif rank == 2:
        return "I am not sure how to formalize this."
    else:
        head = ref.split(":=")[0]
        stmt = head[: head.rfind(":")] + ": True := by sorry"
    return f"<think>scripted</think>Here is the statement.\n```lean4\n{stmt}\n```"
