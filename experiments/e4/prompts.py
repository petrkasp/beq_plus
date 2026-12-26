"""Prompts for the three ACE roles, adapted to statement autoformalization in Lean 4.28.

* Generator: the formalizer's *native* E2 prompt (``experiments/e2/models.py``), with the
  playbook appended to its last user message. With an empty playbook the prompt is exactly
  the E2 prompt, so the E2 runs are the "no playbook" baseline.
* Reflector: sees one problem, the playbook (with ids), the formalizer's attempts with their
  Lean / BEq+ verdicts, and the ProofNet-Verified reference (offline ACE uses ground truth;
  the reference never reaches the formalizer, and cross-fitting keeps test problems out).
* Curator: sees the playbook (ids + counters) and a batch of reflections, and returns delta
  operations. Adapted from ACE's curator prompt (which only allows ADD) with EDIT/REMOVE.

The answer formats name no real-looking bullet ids and list the operation forms instead of one
example answer: in smoke job 26530927 Qwen3-8B copied the old example (ADD, "EDIT b0003",
"REMOVE b0002") into its answers at both steps, and at step 2 that REMOVE deleted the bullet its
own ADD had just been given as b0002. Lessons and bullets that mention the reference (3 of the
smoke's 29 lessons, e.g. "Cross-check the hypotheses ... against the reference") are kept out:
the formalizer never sees one.
"""

from __future__ import annotations

import json
import re

from .playbook import SECTIONS, mentions_reference

PLAYBOOK_INTRO = (
    "Follow these guidelines for writing Lean 4 (Mathlib, Lean 4.28) statements; they were "
    "learned from earlier formalization mistakes:"
)


def inject_playbook(messages: list[dict], playbook_text: str) -> list[dict]:
    """Native prompt + playbook appended to the last user message (unchanged if the playbook is empty)."""
    msgs = [dict(m) for m in messages]
    if playbook_text.strip():
        msgs[-1]["content"] = msgs[-1]["content"].rstrip() + "\n\n" + PLAYBOOK_INTRO + "\n\n" + playbook_text.strip()
    return msgs


# ------------------------------------------------------------------ reflector

REFLECTOR_PROMPT = """You are an expert in Lean 4, Mathlib and the formalization of mathematics. A formalizer model translated an informal statement into a Lean 4 theorem statement (Lean 4.28, current Mathlib). Its statements were checked by Lean and compared with a verified reference formalization using BEq+, which proves both statements from each other. Your job is to diagnose its mistakes and extract lessons that will help it on *other* problems.

The formalizer was given a playbook of guidelines (bullet ids in brackets):
<playbook>
{playbook}
</playbook>

The statement is checked after this Lean context (the formalizer did not see it unless shown in its prompt):
```lean4
{context}
```

Informal statement:
{informal}

Verified reference formalization (the formalizer never sees references):
```lean4
{reference}
```

The formalizer's attempts:
{attempts}

Instructions:
- Diagnose the root cause of each failed attempt: a Lean or Mathlib error (wrong or outdated name, missing coercion, wrong syntax, ...) or an unfaithful formalization (missing or extra hypothesis, wrong quantifier, wrong type, wrong encoding of a notion). Compare with the reference and, if there is one, the successful attempt.
- Note that the reference is one of many correct formalizations: different but equivalent phrasings are fine.
- Write at most {max_lessons} lessons. Each lesson must be general, actionable advice that applies to other problems too (e.g. "In Mathlib 4.28 write `Module.finrank`, not `FiniteDimensional.finrank`"). Never mention this problem's name or its specific objects. The formalizer will never see a reference: a lesson must be usable from the informal statement alone, so never tell it to compare with, match or check against the reference. If the mistake is a one-off with nothing general to learn, return no lessons.
- Tag playbook bullets by their ids in the playbook above: "helpful" if the attempts followed the bullet and it helped; "harmful" if following it caused a mistake or the bullet is wrong. Leave out bullets that were not relevant. If the playbook is empty, bullet_tags is [].

Answer with a single JSON object (no other text after it):
{{"diagnosis": "<what went wrong and why>", "lessons": ["<lesson>", ...], "bullet_tags": [{{"id": "<id of a bullet above>", "tag": "<helpful or harmful>"}}, ...]}}"""


def format_attempts(attempts: list[dict]) -> str:
    """attempts: {prediction, typecheck, beq_plus, errors} -> numbered text blocks."""
    out = []
    for i, a in enumerate(attempts, 1):
        if a.get("beq_plus"):
            verdict = "CORRECT (typechecks and is BEq+-equivalent to the reference)"
        elif a.get("typecheck"):
            verdict = "WRONG: typechecks, but is NOT equivalent to the reference (unfaithful formalization)"
        elif not a.get("prediction"):
            verdict = "WRONG: no Lean theorem statement in the output"
        else:
            verdict = "WRONG: does not typecheck"
        block = f"Attempt {i}: {verdict}\n```lean4\n{(a.get('prediction') or '').strip()}\n```"
        errs = [e for e in (a.get("errors") or []) if e][:3]
        if errs:
            block += "\nLean errors:\n" + "\n".join("- " + e.strip()[:400] for e in errs)
        out.append(block)
    return "\n\n".join(out)


def reflector_messages(problem, reference: str, playbook_text: str, attempts: list[dict], max_lessons: int = 2) -> list[dict]:
    ctx = problem.header.strip() + ("\n\n" + problem.helper.strip() if problem.helper.strip() else "")
    return [{"role": "user", "content": REFLECTOR_PROMPT.format(
        playbook=playbook_text or "(empty)", context=ctx, informal=problem.informal_stmt.strip(),
        reference=reference.strip(), attempts=format_attempts(attempts), max_lessons=max_lessons)}]


# ------------------------------------------------------------------ curator

CURATOR_PROMPT = """You are the curator of a playbook of guidelines for a model that translates informal mathematical statements into Lean 4 theorem statements (Lean 4.28, current Mathlib). The playbook is pasted into the model's prompt, so it must be short, correct and general. The model never sees reference formalizations or Lean feedback when the playbook is used.

Current playbook (id, times tagged helpful/harmful):
<playbook>
{playbook}
</playbook>
Statistics: {stats}. Budget: about {budget} characters in total.
Training progress: step {step} of {total_steps}.

Reflections on the model's latest attempts (each from a different problem):
{reflections}

Update the playbook with delta operations:
- ADD a bullet for an important lesson that the playbook does not cover yet (at most {max_adds} ADDs). Sections: {sections}.
- EDIT a bullet (by its id in the playbook above) to correct or sharpen it, e.g. to fold a new lesson into a related bullet.
- REMOVE a bullet (by its id in the playbook above) that is wrong, harmful, or redundant.
EDIT and REMOVE only bullets listed in the current playbook; new bullets get their ids after your answer. If the playbook is empty, use only ADD.
Rules: one concrete, actionable sentence per bullet (under {max_chars} characters); general advice only, never about one specific problem; Lean/Mathlib names must be exact; never refer to a reference formalization (the model has none); prefer lessons seen in several reflections; do not add what is already covered. Returning no operations is fine.

Answer with a single JSON object (no other text after it):
{{"reasoning": "<short>", "operations": [<operation>, ...]}}
where the list may be empty and each <operation> is one of
{{"op": "ADD", "section": "<section>", "content": "<bullet>"}}
{{"op": "EDIT", "id": "<id of a bullet above>", "content": "<new text>"}}
{{"op": "REMOVE", "id": "<id of a bullet above>"}}"""


def format_reflections(refls: list[dict]) -> str:
    """Lessons that tell the formalizer to compare with the reference never reach the curator (the
    formalizer has no reference); playbook.Playbook also refuses such bullets."""
    out = []
    for i, r in enumerate(refls, 1):
        lessons = "\n".join(f"  - {l}" for l in r.get("lessons", [])
                             if isinstance(l, str) and not mentions_reference(l)) or "  (none)"
        out.append(f"{i}. Diagnosis: {str(r.get('diagnosis', '')).strip()[:800]}\n  Lessons:\n{lessons}")
    return "\n".join(out)


def curator_messages(playbook, reflections: list[dict], step: int, total_steps: int, budget: int,
                     max_adds: int, max_chars: int) -> list[dict]:
    return [{"role": "user", "content": CURATOR_PROMPT.format(
        playbook=playbook.render(with_ids=True, with_counts=True) or "(empty)",
        stats=json.dumps({"bullets": len(playbook), "chars": playbook.chars()}), budget=budget,
        step=step, total_steps=total_steps, reflections=format_reflections(reflections),
        max_adds=max_adds, sections="; ".join(SECTIONS), max_chars=max_chars)}]


# ------------------------------------------------------------------ JSON from model output

def _strip_think(text: str) -> str:
    if "</think>" in text:
        return text.rsplit("</think>", 1)[1]
    if "<think>" in text:  # cut off while thinking
        return ""
    return text


def extract_json(text: str) -> dict | None:
    """The last JSON object in the answer (after any reasoning); None if there is none."""
    text = _strip_think(text or "")
    fences = re.findall(r"```(?:json)?\s*\n(.*?)```", text, re.DOTALL)
    for cand in reversed(fences):
        try:
            obj = json.loads(cand)
            if isinstance(obj, dict):
                return obj
        except json.JSONDecodeError:
            pass
    # top-level {...} spans, left to right; keep the last one that looks like an answer
    dec = json.JSONDecoder()
    found, pos = None, 0
    while True:
        s = text.find("{", pos)
        if s < 0:
            break
        try:
            obj, end = dec.raw_decode(text, s)
        except json.JSONDecodeError:
            pos = s + 1
            continue
        if isinstance(obj, dict) and ("operations" in obj or "lessons" in obj or "diagnosis" in obj):
            found = obj
        pos = end
    return found
