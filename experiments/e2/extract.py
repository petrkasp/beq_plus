"""Model output -> single Lean theorem statement (shared post-processing for all E2 models).

Rules, in order:
1. Drop any reasoning before a closing ``</think>`` tag.
2. Take the last fenced ```lean4 / ```lean block; if there is none, use the whole text.
3. Take the last ``theorem``/``lemma`` declaration in that code (``lemma`` -> ``theorem``).
4. Cut it at the first top-level ``:=`` that does not belong to a ``let`` (the start of
   the proof) and end it with ``:=``. ``set_option ... in`` lines right above it are kept.

Anything the model wrote besides that theorem (imports, ``open`` lines, auxiliary
defs) is dropped, because the harness prepends the ProofNet-Verified header and
helper. ``open`` lines and auxiliary declarations are counted so their effect can
be reported (a statement that relies on a dropped ``open`` may then fail to typecheck).
"""

from __future__ import annotations

import re
from dataclasses import dataclass

FENCE_RE = re.compile(r"```(?:lean4|lean)?[ \t]*\n(.*?)```", re.DOTALL)
DECL_RE = re.compile(r"^[ \t]*(?:@\[[^\]]*\][ \t\n]*)?(?:private[ \t]+|protected[ \t]+)?(theorem|lemma)\b", re.MULTILINE)
AUX_RE = re.compile(r"^[ \t]*(?:noncomputable[ \t]+)?(def|abbrev|structure|inductive|class|instance)\b", re.MULTILINE)
LET_RE = re.compile(r"let\s")
SET_OPTION_IN_RE = re.compile(r"(?:^[ \t]*set_option[^\n]*\bin[ \t]*\n)+\Z", re.MULTILINE)
OPEN_RE = re.compile(r"^[ \t]*open\b[^\n]*", re.MULTILINE)


@dataclass
class Extraction:
    prediction: str | None  # None if no theorem found
    model_opens: list[str]
    n_aux_decls: int
    used_fence: bool


def _strip_think(text: str) -> str:
    if "</think>" in text:
        return text.rsplit("</think>", 1)[1]
    return text


def _cut_at_proof(decl: str) -> str:
    """Return `decl` up to (excluding) the first `:=` outside brackets."""
    depth = 0
    pending_lets = 0  # `let x := v` inside the statement: its `:=` is not the proof
    i = 0
    while i < len(decl):
        c = decl[i]
        if c in "([{⟨":
            depth += 1
        elif c in ")]}⟩":
            depth = max(0, depth - 1)
        elif depth == 0 and LET_RE.match(decl, i) and (i == 0 or not (decl[i - 1].isalnum() or decl[i - 1] in "_.'")):
            pending_lets += 1
        elif c == ":" and decl.startswith(":=", i) and depth == 0:
            if pending_lets:
                pending_lets -= 1
            else:
                return decl[:i]
        i += 1
    return decl


def extract_statement(raw: str) -> Extraction:
    text = _strip_think(raw)
    blocks = FENCE_RE.findall(text)
    code = blocks[-1] if blocks else text
    used_fence = bool(blocks)

    decls = list(DECL_RE.finditer(code))
    opens = [m.group(0).strip() for m in OPEN_RE.finditer(code)]
    n_aux = len(AUX_RE.findall(code))
    if not decls:
        return Extraction(None, opens, n_aux, used_fence)

    start = decls[-1].start()
    decl = code[start:].strip()
    # keep `set_option ... in` lines directly above the theorem (they scope to it)
    m = SET_OPTION_IN_RE.search(code[:start])
    prefix = m.group(0).strip() + "\n" if m else ""
    # drop attributes / visibility, normalise lemma -> theorem
    decl = re.sub(r"^(?:@\[[^\]]*\]\s*)?(?:private\s+|protected\s+)?", "", decl)
    decl = re.sub(r"^lemma\b", "theorem", decl)
    stmt = _cut_at_proof(decl).rstrip()
    # A statement without `:=` (truncated output) is kept; the harness normalises.
    return Extraction(prefix + stmt + " :=", opens, n_aux, used_fence)
