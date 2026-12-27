# /// script
# requires-python = ">=3.10"
# dependencies = [
#     "datasets",
#     "lean-interact",
#     "rich",
#     "tqdm",
#     "scikit-learn",
# ]
# ///

# Version: Nov 18, 2025, c29cb73, Update example scripts to use incremental elaboration
# Checked 2026-12-08: the metric code is identical to examples/beq_plus.py in LeanInteract v0.11.6
# (the only difference is DEFAULT_TIMEOUT, 60 upstream vs 120 here, kept at 120 for comparability).

"""
MIT License

Copyright (c) 2025

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
"""

"""Module for verifying equivalence of Lean formalizations using BEqL and BEq+ metrics.

Citation:
```bibtex
@inproceedings{poiroux-etal-2025-reliable,
    title = "Reliable Evaluation and Benchmarks for Statement Autoformalization",
    author = "Poiroux, Auguste  and
      Weiss, Gail  and
      Kun{\v{c}}ak, Viktor  and
      Bosselut, Antoine",
    booktitle = "Proceedings of the 2025 Conference on Empirical Methods in Natural Language Processing",
    month = nov,
    year = "2025",
    publisher = "Association for Computational Linguistics",
    url = "https://aclanthology.org/2025.emnlp-main.907/",
    doi = "10.18653/v1/2025.emnlp-main.907",
    pages = "17958--17980",
    ISBN = "979-8-89176-332-6",
}
```
"""

import json
import re

from rich.console import Console
from rich.syntax import Syntax
from rich.table import Table
from tqdm import tqdm

from lean_interact import AutoLeanServer, Command, LeanREPLConfig
from lean_interact.interface import (
    CommandResponse,
    LeanError,
    Pos,
    message_intersects_code,
)
from lean_interact.utils import (
    clean_last_theorem_string,
    indent_code,
    split_conclusion,
)

console = Console()
DEFAULT_TIMEOUT = 120

# `simp_all_arith!` is deprecated *as an error* on recent Lean (seen on v4.28.0): it was a shorthand for
# `simp_all! +arith +decide`. Inside BEq+'s `try` blocks the error is swallowed, so the tactic silently never
# closes a goal and BEq+ loses recall. `configure_tactics` picks the spelling the running Lean accepts.
SIMP_ALL_ARITH = "simp_all_arith!"
SIMP_ALL_ARITH_NEW = "simp_all! +arith +decide"


def configure_tactics(server: AutoLeanServer, timeout: int = 600) -> str:
    """Probes the server once and sets `SIMP_ALL_ARITH` for this process. Returns the chosen tactic."""
    global SIMP_ALL_ARITH
    try:
        res = server.run(Command(cmd="example (n : Nat) (h : n + 1 = 3) : n = 2 := by simp_all_arith!"), timeout=timeout)
    except Exception as e:  # never kill a worker over the probe; recent Lean (the main target) needs the new spelling
        console.log(f"configure_tactics: probe failed ({type(e).__name__}: {e}); assuming {SIMP_ALL_ARITH_NEW!r}")
        SIMP_ALL_ARITH = SIMP_ALL_ARITH_NEW
        return SIMP_ALL_ARITH
    if isinstance(res, CommandResponse) and any(m.severity == "error" for m in res.messages):
        SIMP_ALL_ARITH = SIMP_ALL_ARITH_NEW
    return SIMP_ALL_ARITH


def extract_exact_proof(lean_output: CommandResponse, proof_start_line: int | None = None) -> str | None:
    # check only the messages intersecting the proof
    start = Pos(line=proof_start_line, column=0) if proof_start_line else None
    for message in lean_output.messages:
        if message_intersects_code(message, start, None):
            if message.severity == "error":
                return None
            if message.severity == "info" and message.data.startswith("Try this:"):
                return message.data.split("Try this:")[1].strip()
    return None


def check_proof_sub(
    server: AutoLeanServer,
    formal_code: str,
    formal_2_start_line: int,
    proof: str,
    timeout: int,
    indent_level: int = 2,
) -> str | None:
    """
    Runs Lean code appended with a given proof and checks its validity.

    Args:
        server: Instance of AutoLeanServer.
        formal_code: Concatenated Lean formalizations.
        context_env: Execution environment from the Lean server.
        formal_2_start_line: Starting line number of the second formalization.
        proof: Proof tactic string to run.
        timeout: Timeout in seconds for the Lean server execution.
        indent_level: Indentation level for the proof block.

    Returns:
        The proof string (or an extracted exact proof) if valid; None otherwise.
    """
    prepended = "\nintros\nsymm_saturate\n"
    try:
        lean_output = server.run(
            Command(
                cmd=formal_code + indent_code(prepended + proof, indent_level),
            ),
            timeout=timeout,
        )
        if isinstance(lean_output, LeanError):
            return None
        if proof == "sorry":
            if lean_output.lean_code_is_valid(start_pos=Pos(line=formal_2_start_line, column=0)):
                return proof
            return None

        if lean_output.lean_code_is_valid(start_pos=Pos(line=formal_2_start_line, column=0), allow_sorry=False):
            if proof == "exact?":
                return extract_exact_proof(lean_output, proof_start_line=formal_2_start_line)
            return proof
    except TimeoutError:
        pass
    except (ConnectionAbortedError, json.JSONDecodeError) as e:
        console.log(f"Error during proof checking: {e}")
    return None


def beql(
    formalization_1: str,
    formalization_2: str,
    src_header: str,
    server: AutoLeanServer,
    timeout_per_proof: int,
    verbose: bool = False,
) -> bool:
    """
    Checks equivalence of two formalizations using the BEq_L metric.

    Args:
        formalization_1: First Lean formalization as a string.
        formalization_2: Second Lean formalization as a string.
        src_header: Lean source header.
        repl_config: Configuration for the Lean REPL.
        timeout_per_proof: Timeout for each proof check in seconds.

    Returns:
        True if both directions of the equivalence hold; False otherwise.
    """
    base_thm_name = "base_theorem"
    reformulated_thm_name = "reformulated_theorem"

    res = [False, False]
    for i, (base_thm, reform_thm) in enumerate(
        [(formalization_1, formalization_2), (formalization_2, formalization_1)]
    ):
        if verbose:
            console.print(f"=====\nChecking {'1 -> 2' if i == 0 else '2 -> 1'}")
        try:
            formal_1_code = (
                src_header + "\n\n" + clean_last_theorem_string(base_thm, base_thm_name, add_sorry=True) + "\n\n"
            )
            formal_2_start_line = formal_1_code.count("\n") + 1
            formal_2_code = f"{clean_last_theorem_string(reform_thm, reformulated_thm_name, add_sorry=False)} := by"
        except ValueError:
            if verbose:
                console.print("Invalid theorems encountered, skipping this pair.")
            break

        formal_code = formal_1_code + formal_2_code
        # Preliminary check to ensure the formalization is well-typed.
        if check_proof_sub(server, formal_code, formal_2_start_line, "sorry", timeout_per_proof) is None:
            if verbose:
                console.print("Ill-typed formalization encountered, skipping this pair.")
            break

        proof_exact = check_proof_sub(server, formal_code, formal_2_start_line, "exact?", timeout_per_proof)
        if proof_exact and base_thm_name in proof_exact:
            res[i] = True
            if verbose:
                console.print("Proof exact")
                console.print(Syntax(proof_exact, "lean4"))
        else:
            break

    return res[0] and res[1]


GUARDS = ("original", "header", "all", "necessity")
# Default of the thesis harness CLIs (score.py, run_proofnetverif.py), chosen 2026-12-09 to keep false positives low.
# `beq_plus()` itself keeps the upstream default so the older reproduction scripts stay unchanged.
DEFAULT_GUARD = "all"


def beq_plus(
    formalization_1: str,
    formalization_2: str,
    src_header: str,
    server: AutoLeanServer,
    timeout_per_proof: int,
    verbose: bool = False,
    guard: str = "original",
    trace: list | None = None,
    extra_tactics: tuple[str, ...] = (),
    normalize_universes: bool = False,
) -> bool:
    """
    Checks equivalence of two formalizations using the BEq+ metric.

    `guard` selects the "provable without the base theorem" check (opt-in variants, default = upstream):
      * "original": upstream behaviour. The check runs without the header, and the tactics are glued to
        `:= by` (Lean reads `byall_goals`), so it never succeeds and never skips anything (Lean 4.8 and 4.28).
      * "header": the check as intended: run in the header, like the other steps; when the reformulated
        statement is provable by the `have` solver tactics alone, the `have` step is skipped.
      * "all": as "header", but a direction whose target is provable alone counts only through the
        BEqL step (`exact?` using the base theorem); apply/have/convert are skipped for it.
      * "necessity": as "all", but instead of skipping apply/have/convert outright, they are retried with only
        those solver tactics that cannot prove the target (nor, inside the `have`, the base theorem's statement)
        on their own. A step then counts only if the base theorem is needed for that very proof script
        (an ablation check per tactic). See `_necessity_steps`.

    Args:
        formalization_1: First Lean formalization as a string.
        formalization_2: Second Lean formalization as a string.
        src_header: Lean source header.
        repl_config: Configuration for the Lean REPL.
        timeout_per_proof: Timeout for each proof check in seconds.
        extra_tactics: solver tactics added to BEq+'s apply/have closers (e.g. ("grind",)); opt-in.
        normalize_universes: if the pair fails and one statement is stated at universe 0 (`{α : Type}`), retry with
            `Type*`, `Type _`, `Type u` rewritten to `Type` in both (see `_normalize_universes`); opt-in.
        trace: if a list is given, one entry per direction is appended: which step proved it ("beql", "apply",
            "have", "convert<k>", or "necessity:<step>:<tactics>") or why it failed.

    Returns:
        True if both directions of the equivalence hold; False otherwise.
    """
    base_thm_name = "base_theorem"
    reformulated_thm_name = "reformulated_theorem"

    def note(entry: str) -> None:
        if trace is not None:
            trace.append(entry)

    def prove_all(tactics: list[str]) -> str:
        prove_independent = " ; ".join([f"(all_goals try {t})" for t in tactics])
        prove_combined = "all_goals (" + " ; ".join([f"(try {t})" for t in tactics]) + ")"
        return "all_goals intros\nfirst | (" + prove_independent + ") | (" + prove_combined + ")"

    solver_tactics_apply = ["tauto", SIMP_ALL_ARITH, "noncomm_ring", "exact?", *extra_tactics]
    solver_tactics_have = ["tauto", SIMP_ALL_ARITH, "exact? using this", *extra_tactics]
    if normalize_universes:
        # Fallback only: auto-bound implicits (`[Group G]` without a binder for `G`) are universe-polymorphic without
        # any `Type*` in the text, so rewriting unconditionally can break pairs that worked. Retry with both statements
        # at `Type` only when one of them is stated at universe 0 and the plain attempt failed.
        kw = dict(verbose=verbose, guard=guard, trace=trace, extra_tactics=extra_tactics)
        if beq_plus(formalization_1, formalization_2, src_header, server, timeout_per_proof, **kw):
            return True
        pair = universe_pair(formalization_1, formalization_2)
        if pair is None:
            return False
        if trace is not None:
            trace.append("retry:universes")
        return beq_plus(*pair, src_header, server, timeout_per_proof, **kw)
    proof_all_apply = prove_all(solver_tactics_apply)
    proof_all_have = prove_all(solver_tactics_have)

    res = [False, False]
    for i, (base_thm, reform_thm) in enumerate(
        [(formalization_1, formalization_2), (formalization_2, formalization_1)]
    ):
        if verbose:
            console.print(f"=====\nChecking {'1 -> 2' if i == 0 else '2 -> 1'}")
        try:
            formal_1_code = (
                src_header + "\n\n" + clean_last_theorem_string(base_thm, base_thm_name, add_sorry=True) + "\n\n"
            )
            formal_2_start_line = formal_1_code.count("\n") + 1
            formal_2_code = f"{clean_last_theorem_string(reform_thm, reformulated_thm_name, add_sorry=False)} := by"
        except ValueError:
            if verbose:
                console.print("Invalid theorem encountered, skipping this pair.")
            break

        formal_code = formal_1_code + formal_2_code
        if check_proof_sub(server, formal_code, formal_2_start_line, "sorry", timeout_per_proof) is None:
            if verbose:
                console.print("Ill-typed formalization encountered, skipping this pair.")
            break

        # 1. Use BEqL
        proof_exact = check_proof_sub(server, formal_code, formal_2_start_line, "exact?", timeout_per_proof)
        if proof_exact and base_thm_name in proof_exact:
            res[i] = True
            note("beql")
            if verbose:
                console.print("Proof exact")
                console.print(Syntax(proof_exact, "lean4"))
            continue

        # If trivially provable by assumption, we skip
        if check_proof_sub(server, formal_code, formal_2_start_line, "assumption", timeout_per_proof):
            note("skip:assumption")
            if verbose:
                console.print("Skipping as provable by assumption")
            continue

        provable_without_have = False
        if guard != "original":
            assert guard in GUARDS, guard
            # same check, but with the header and the proof in a well-formed tactic block
            standalone_code = src_header + "\n\n" + formal_2_code
            standalone_start = (src_header + "\n\n").count("\n") + 1
            provable_without_have = (
                check_proof_sub(server, standalone_code, standalone_start, proof_all_have, timeout_per_proof) is not None
            )
            if verbose and provable_without_have:
                console.print("Target provable without the base theorem")
            if provable_without_have and guard == "all":
                note("guard:provable_alone")
                break
            if provable_without_have and guard == "necessity":
                step = _necessity_steps(
                    server, src_header, formal_code, formal_2_start_line, formal_1_code, base_thm,
                    solver_tactics_apply, timeout_per_proof, prove_all,
                )
                note(f"necessity:{step}" if step else "guard:no_necessary_proof")
                if step:
                    res[i] = True
                    continue
                break

        # 2. try to apply the base theorem directly
        proof_apply = check_proof_sub(
            server,
            formal_code,
            formal_2_start_line,
            f"apply {base_thm_name}\n" + proof_all_apply,
            timeout_per_proof,
        )
        if proof_apply:
            res[i] = True
            note("apply")
            if verbose:
                console.print("Proof apply")
                console.print(Syntax(proof_apply, "lean4"))
            continue

        # 3. try to add the conclusion of the base theorem as hypothesis
        # sanity check: if we can prove `reform_thm` using a tactic in `solver_tactics_have` without introducing the hypothesis,
        # then we should skip this `have` step as it may introduce a false positive
        # drawback of `have` strategy: variable names/types must match exactly
        if guard == "original":  # upstream check, kept verbatim (it never succeeds, see the docstring)
            try:
                res_without_have = server.run(Command(cmd=formal_2_code + proof_all_have), timeout=timeout_per_proof)
                if isinstance(res_without_have, CommandResponse):
                    provable_without_have = res_without_have.lean_code_is_valid(allow_sorry=False)
            except TimeoutError:
                pass
            except (ConnectionAbortedError, json.JSONDecodeError) as e:
                console.log(f"Error during proof checking: {e}")

        if not provable_without_have:
            idx_conclusion = split_conclusion(formal_1_code)
            if idx_conclusion:
                idx_end_conclusion = formal_1_code.rfind(":=")
                conclusion = formal_1_code[idx_conclusion:idx_end_conclusion].strip()
                have_stmt_proof = (
                    f"have {conclusion} := by\n"
                    + indent_code(f"apply_rules [{base_thm_name}]\n" + proof_all_apply, 2)
                    + "\n"
                )
                proof_have = check_proof_sub(
                    server,
                    formal_code,
                    formal_2_start_line,
                    have_stmt_proof + proof_all_have,
                    timeout_per_proof,
                )
                if proof_have:
                    res[i] = True
                    note("have")
                    if verbose:
                        console.print("Proof have")
                        console.print(Syntax(proof_have, "lean4"))
                    continue

        # 4. try to apply the base theorem with some tolerance on the differences in the conclusion
        for max_step in range(0, 5):
            proof_convert = check_proof_sub(
                server,
                formal_code,
                formal_2_start_line,
                f"convert (config := .unfoldSameFun) {base_thm_name} using {max_step}\n" + proof_all_apply,
                timeout_per_proof,
            )
            if proof_convert:
                res[i] = True
                note(f"convert{max_step}")
                if verbose:
                    console.print("Proof convert")
                    console.print(Syntax(proof_convert, "lean4"))
                break

        if not res[i]:
            note("fail")
            break

    return res[0] and res[1]


_UNIVERSE0_RE = re.compile(r":\s*Type\s*[)}\]]")  # a binder stated at universe 0, e.g. `{α : Type}`
_UNIVERSE_RE = re.compile(r"\b(Type|Sort)(\s*\*|\s+_|\s+u(_?\d+)?\b|\s+v(_?\d+)?\b|\s+w(_?\d+)?\b)")


def _normalize_universes(statement: str) -> str:
    """`Type*`/`Type _`/`Type u` -> `Type`, and `Sort*`/`Sort u` -> `Type` (not `Sort`, which would be `Prop`).

    A reference over `{α : Type}` and a prediction over `{α : Type*}` say the same thing informally, but BEq+ cannot
    prove the universe-polymorphic one from the `Type`-only one, so such pairs always fail one direction.
    Instantiating both at `Type` removes this purely technical mismatch."""
    return _UNIVERSE_RE.sub("Type", statement)


def universe_pair(formalization_1: str, formalization_2: str) -> tuple[str, str] | None:
    """Both statements at `Type`, if one of them is stated at universe 0 and that changes the pair; else None."""
    if not (_UNIVERSE0_RE.search(formalization_1) or _UNIVERSE0_RE.search(formalization_2)):
        return None
    pair = (_normalize_universes(formalization_1), _normalize_universes(formalization_2))
    return None if pair == (formalization_1, formalization_2) else pair


def _necessity_steps(
    server: AutoLeanServer,
    src_header: str,
    formal_code: str,
    formal_2_start_line: int,
    formal_1_code: str,
    base_thm: str,
    solver_tactics: list[str],
    timeout: int,
    prove_all,
) -> str | None:
    """BEq+'s apply/have/convert steps for a target that is provable on its own, with an ablation check.

    Each solver tactic is first run alone on the target (after the header, without the base theorem). Only the
    tactics that fail there may close the goals left after `apply`/`convert base_theorem`, so a successful script
    would fail with the base theorem removed. For the `have` step, the tactics proving the base theorem's
    conclusion must also fail to prove the base statement alone (otherwise `this` is just a known fact), and the
    final `exact? using this` is allowed only when plain `exact?` cannot prove the target.
    Returns a description of the step that succeeded, or None.
    """
    base_thm_name = "base_theorem"
    header = src_header + "\n\n"
    start = header.count("\n") + 1
    target_code = formal_code[len(formal_1_code):]  # "theorem reformulated_theorem ... := by"
    base_code = clean_last_theorem_string(base_thm, "base_alone", add_sorry=False) + " := by"

    def alone(code: str, tactics: list[str]) -> bool:
        return check_proof_sub(server, header + code, start, prove_all(tactics), timeout) is not None

    light = "all_goals intros\nall_goals (first | assumption | rfl | ac_rfl)"
    allowed = [t for t in solver_tactics if not alone(target_code, [t])]
    # closer candidates, strongest first: all allowed tactics together (if that combination still fails alone),
    # then each allowed tactic on its own, then assumption/rfl (also only if it fails alone)
    closers: list[tuple[str, str]] = []
    if len(allowed) > 1 and not alone(target_code, allowed):
        closers.append(("+".join(allowed), prove_all(allowed)))
    closers += [(t, prove_all([t])) for t in allowed]
    if check_proof_sub(server, header + target_code, start, light, timeout) is None:
        closers.append(("light", light))

    for name, closer in closers:
        if check_proof_sub(server, formal_code, formal_2_start_line, f"apply {base_thm_name}\n" + closer, timeout):
            return f"apply:{name}"
        for max_step in range(0, 5):
            proof = f"convert (config := .unfoldSameFun) {base_thm_name} using {max_step}\n" + closer
            if check_proof_sub(server, formal_code, formal_2_start_line, proof, timeout):
                return f"convert{max_step}:{name}"

    # The weak closers cannot reorder sums and products (`x + ↑y` vs `↑r + x`), which the strong ones did for free.
    # So also try with both statements in AC normal form (`ac_nf`), again only with closers that fail alone after it.
    ac = "ac_nf at *\n"
    have_base = f"have hb := @{base_thm_name}\nac_nf at hb ⊢\n"
    for name, closer in closers:
        if check_proof_sub(server, header + target_code, start, ac + closer, timeout) is not None:
            continue
        if check_proof_sub(server, formal_code, formal_2_start_line, have_base + "apply hb\n" + closer, timeout):
            return f"ac_apply:{name}"
        for max_step in range(0, 3):
            proof = have_base + f"convert (config := .unfoldSameFun) hb using {max_step}\n" + closer
            if check_proof_sub(server, formal_code, formal_2_start_line, proof, timeout):
                return f"ac_convert{max_step}:{name}"

    # have step: `this` must come from the base theorem, and the final closer must need `this`
    idx_conclusion = split_conclusion(formal_1_code)
    if not idx_conclusion:
        return None
    conclusion = formal_1_code[idx_conclusion:formal_1_code.rfind(":=")].strip()
    inner = [t for t in allowed if not alone(base_code, [t])]
    inner_closer = prove_all(inner) if inner else "all_goals intros\nall_goals assumption"
    outer = [t for t in allowed if t != "exact?"]
    if "exact?" in allowed:
        outer.append("exact? using this")
    if not outer:
        return None
    have_proof = (
        f"have {conclusion} := by\n"
        + indent_code(f"apply_rules [{base_thm_name}]\n" + inner_closer, 2)
        + "\n"
        + prove_all(outer)
    )
    if check_proof_sub(server, formal_code, formal_2_start_line, have_proof, timeout):
        return "have:" + "+".join(outer)
    return None


def examples_limitations(metric, repl_config: LeanREPLConfig):
    server = AutoLeanServer(config=repl_config)

    src_header = """import Mathlib

open Fintype Group Monoid
open Set Real Ideal Polynomial
open scoped BigOperators"""

    formalization_pairs = [
        (  # negative example -- not semantically equivalent
            "theorem prediction (a b : ℤ) (ha : a ∣ b) : a ∣ (b : ℤ) :=",
            "theorem ground_truth (a b : ℤ) : (Zsqrtd.ofInt a : GaussianInt) ∣ Zsqrtd.ofInt b → a ∣ b :=",
        ),
        (
            "theorem random_name_1 {G : Type*} [Group G] [Fintype G] (h : Fintype.card G % 2 = 0) :\n  ∃ a : G, a ≠ 1 ∧ a = a⁻¹ :=",
            "theorem random_name_2 {G : Type*} [Group G] [Fintype G] (hG2 : Even (card G)) :\n  ∃ (a : G), a ≠ 1 ∧ a = a⁻¹ :=",
        ),
        (
            "theorem sPpp {G : Type*} [Group G] [Fintype G] {p q : ℕ} (hp : Prime p) (hq : Prime q) (hG : card G = p*q) :  IsSimpleGroup G → False :=",
            "theorem sQqq (p q : ℕ) (hp : Nat.Prime p) (hq : Nat.Prime q) (G : Type _) [Group G] [Fintype G] (hG : Fintype.card G = p * q) : ¬ IsSimpleGroup G :=",
        ),
        (
            "theorem sPppp {f : ℝ → ℝ} (hf : ∀ x y, |f x - f y| ≤ |x - y| ^ 2) : ∃ c, f = λ x => c :=",
            "theorem sQqqq (f : ℝ → ℝ) (h : ∀ (t x : ℝ), |f t - f x| ≤ |t - x| ^ 2) (x : ℝ) (y : ℝ) : f x = f y :=",
        ),
        (
            "theorem dummy (n : ℕ) (hn : n % 2 = 1) : 8 ∣ n^2 - 1 :=",
            "theorem dummy {n : ℕ} (hn : Odd n) : 8 ∣ (n^2 - 1) :=",
        ),
        (
            "theorem dumssmy {G : Type*} [Group G] (x : G) : x ^ 2 = 1 ↔ orderOf x = 1 ∨ orderOf x = 2 :=",
            "theorem dumssfmy {G : Type*} [Group G] : ∀ (x : G), orderOf x = 1 ∨ orderOf x = 2 ↔ x ^ 2 = 1 :=",
        ),
        (
            "theorem sP : Infinite {p : Nat.Primes // p ≡ -1 [ZMOD 6]} :=",
            "theorem sQ : Set.Infinite {p : ℕ | Nat.Prime p ∧ p % 6 = 5} :=",
        ),
        (
            "theorem dummy83 : Irreducible (Polynomial.C (12 : ℚ) + Polynomial.C (6 : ℚ) * Polynomial.X + Polynomial.X ^ 3) :=",
            "theorem dummy84 : Irreducible (12 + 6 * X + X ^ 3 : Polynomial ℚ) :=",
        ),
        (
            "theorem dummy90 {p : ℕ} (hp : Nat.Prime p) (n : ℕ) (hn : 0 < n) : Irreducible (Polynomial.C (1 : ℚ) * Polynomial.X ^ n - Polynomial.C (p : ℚ)) :=",
            "theorem dummy91 (p : ℕ) (hp : Prime p) (n : ℕ) (hn : n > 0) : Irreducible (X ^ n - (p : Polynomial ℚ) : Polynomial ℚ) :=",
        ),
        (
            "theorem dummy64 {X X' : Type*} [TopologicalSpace X] [TopologicalSpace X'] (π₁ : X × X' → X) (π₂ : X × X' → X') (h₁ : π₁ = Prod.fst) (h₂ : π₂ = Prod.snd) : IsOpenMap π₁ ∧ IsOpenMap π₂ :=",
            "theorem dummy63 {X X' : Type*} [TopologicalSpace X] [TopologicalSpace X'] : (∀ U : Set (X × X'), IsOpen U → IsOpen (Prod.fst '' U)) ∧ (∀ U : Set (X × X'), IsOpen U → IsOpen (Prod.snd '' U)) :=",
        ),
        (
            "theorem sP {R : Type u_1} [Ring R] (h : ∀ (x : R), x ^ 3 = x) (x : R) (y : R) : x * y = y * x :=",
            "theorem sQ {R : Type*} [Ring R] (h : ∀ x : R, x ^ 3 = x) : Nonempty (CommRing R) :=",
        ),
        (
            "theorem dummy {x : ℝ} (r : ℚ) (hr : r ≠ 0) (hx : Irrational x) : Irrational (r + x) :=",
            "theorem dummy (x : ℝ) (y : ℚ) (hy : y ≠ 0) : ( Irrational x ) -> Irrational ( x + y ) :=",
        ),
    ]

    console.print(f"{metric.__name__} metric on examples:")
    counter_equivalent = 0
    for formalization_1, formalization_2 in formalization_pairs:
        console.print()
        console.rule()
        console.print("Comparing formalizations:")
        console.print(Syntax(formalization_1, "lean4"))
        console.print(Syntax(formalization_2, "lean4"))
        equivalent = metric(
            formalization_1,
            formalization_2,
            src_header,
            server,
            timeout_per_proof=DEFAULT_TIMEOUT,
            verbose=True,
        )
        counter_equivalent += equivalent
        if equivalent:
            console.print("[green]Proved equivalent[/]")
        else:
            console.print("[red]Equivalence not proven[/]")
    console.print()
    console.print(f"Total proved equivalent: {counter_equivalent}/{len(formalization_pairs)}")


def proofnetverif(metric, repl_config: LeanREPLConfig, n_samples=100):
    server = AutoLeanServer(config=repl_config)

    # only needed here: score.py and E3 also run in environments without them
    from datasets import load_dataset
    from sklearn.metrics import accuracy_score, f1_score, precision_score, recall_score

    dataset = load_dataset("PAug/ProofNetVerif", split="valid")
    dataset = dataset.shuffle(seed=42).select(range(n_samples))

    metric_results = []
    for example in tqdm(dataset, desc=f"`{metric.__name__}` metric on ProofNetVerif dataset"):
        metric_results.append(
            metric(
                example["lean4_formalization"],
                example["lean4_prediction"],
                example["lean4_src_header"],
                server,
                timeout_per_proof=DEFAULT_TIMEOUT,
                verbose=False,
            )
        )

    # Compute metrics
    y_true = dataset["correct"]
    y_pred = metric_results
    table = Table("Metric", "Value", title=f"`{metric.__name__}` metric results on ProofNetVerif")
    table.add_row("Accuracy", f"{accuracy_score(y_true, y_pred):.2%}")
    table.add_row("Precision", f"{precision_score(y_true, y_pred):.2%}")
    table.add_row("Recall", f"{recall_score(y_true, y_pred):.2%}")
    table.add_row("F1 Score", f"{f1_score(y_true, y_pred):.2%}")
    console.print(table)


if __name__ == "__main__":
    import argparse

    from lean_env import add_lean_args, make_repl_config

    parser = argparse.ArgumentParser(description="BEq+ / BEqL on the limitation examples or a ProofNetVerif sample.")
    parser.add_argument("--metric", choices=["beq_plus", "beql"], default="beq_plus")
    parser.add_argument("--proofnetverif", action="store_true", help="Run on 100 ProofNetVerif rows instead")
    add_lean_args(parser)
    args = parser.parse_args()
    metric_fun = {"beq_plus": beq_plus, "beql": beql}[args.metric]
    config = make_repl_config(args.lean_version, args.lean_project, args.memory_limit_mb, verbose=True)

    if args.proofnetverif:
        # For the full dataset in parallel, use run_proofnetverif.py.
        proofnetverif(metric_fun, config)
    else:
        examples_limitations(metric_fun, config)
