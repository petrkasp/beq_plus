"""Fixes for LeanInteract helpers, applied by importing this module (score.py does).

`lean_interact.utils.split_implementation` finds where a theorem's proof starts (its `:=`). It skips
the `:=` of `let x := v` but not of a typed `let x : T := v`, so a statement such as

    theorem t : let N : ℕ := 3; N = 3 := by sorry

was cut at the `let`'s `:=`. That made the statement unparsable: about 2.6% of Goedel-V2's samples on
ProofNet-Verified, and the reference Munkres_exercise_13_3b itself. Both the typecheck and BEq+ (via
`clean_last_theorem_string`) go through this function, so patching it fixes both.
"""

from __future__ import annotations

import re

import lean_interact.utils as _utils

_BINDER_KW = re.compile(r"(?<![\w.'])(let|have|haveI|letI)(?![\w'])")


def split_implementation(declaration: str, start: int = 0):
    """Index of the `:=` that starts the proof, or None. `:=` of let/have binders are skipped."""
    if ":=" not in declaration:
        return None
    depth = 0
    pending = 0  # binders (let/have) whose `:=` has not been seen yet
    i = start
    n = len(declaration)
    while i < n:
        m = _BINDER_KW.match(declaration, i)
        if m:
            pending += 1
            i = m.end()
            continue
        c = declaration[i]
        if c in "([{":
            depth += 1
        elif c in ")]}":
            depth -= 1
        elif declaration.startswith(":=", i):
            if pending:
                pending -= 1
            elif depth == 0:
                return i
            i += 2
            continue
        i += 1
    return None


_utils.split_implementation = split_implementation
