"""Tests that need no GPU and no Lean: prompts, extraction, aggregation.

Run from the repo root:  python -m pytest experiments/e2/test_e2.py
"""

import json

import numpy as np
import pytest

from experiments.e2.aggregate import holm, pass_at_k, sign_flip_test, summarize
from experiments.e2.extract import extract_statement
from experiments.e2.generate import is_thinking, postprocess, request_seed
from experiments.e2.models import CONFIGS, Problem

P = Problem(
    name="Rudin_exercise_1_1a",
    informal_stmt="If $r$ is rational $(r \\neq 0)$ and $x$ is irrational, prove that $r+x$ is irrational.",
    header="import Mathlib\n\nopen Topology Filter Real",
    helper="",
)
PH = Problem(name="X", informal_stmt="s", header="import Mathlib", helper="def foo : ℕ := 3")


# ---------------------------------------------------------------- prompts
def test_kimina_prompt():
    msgs = CONFIGS["kimina-7b"].build_messages(P, False)
    assert msgs[0] == {"role": "system", "content": "You are an expert in mathematics and Lean 4."}
    assert msgs[1]["content"].startswith("Please autoformalize the following problem in Lean 4 with a header.")
    assert "Rudin_exercise_1_1a" in msgs[1]["content"] and "```" not in msgs[1]["content"]


def test_helper_shown_only_when_present():
    assert "foo" in CONFIGS["kimina-7b"].build_messages(PH, False)[1]["content"]
    assert "foo" in CONFIGS["goedel-v2-8b"].build_messages(PH, False)[0]["content"]
    assert "available" not in CONFIGS["goedel-v2-8b"].build_messages(P, False)[0]["content"]


def test_goedel_prompt_ends_with_think():
    c = CONFIGS["goedel-v2-8b"].build_messages(P, False)[0]["content"]
    assert c.endswith("Think before you provide the lean statement.")


def test_qwen_prompt_has_context():
    c = CONFIGS["qwen3-8b"].build_messages(PH, False)[0]["content"]
    assert "import Mathlib" in c and "def foo" in c and "`X`" in c


def test_with_context_ablation():
    c = CONFIGS["kimina-7b"].build_messages(P, True)[1]["content"]
    assert "open Topology Filter Real" in c


# ---------------------------------------------------------------- extraction
KIMINA_OUT = """```lean4
import Mathlib

open Real

theorem Rudin_exercise_1_1a (r : ℚ) (x : ℝ) (hr : r ≠ 0) (hx : Irrational x) :
    Irrational (r + x) := by sorry
```"""


def test_extract_kimina():
    ex = extract_statement(KIMINA_OUT)
    assert ex.prediction == (
        "theorem Rudin_exercise_1_1a (r : ℚ) (x : ℝ) (hr : r ≠ 0) (hx : Irrational x) :\n    Irrational (r + x) :="
    )
    assert ex.model_opens == ["open Real"] and ex.used_fence


def test_extract_last_block_after_think():
    raw = ("<think>draft:\n```lean4\ntheorem bad : False := sorry\n```\n</think>\n"
           "Final:\n```lean4\nlemma good (n : ℕ) : n = n := by\n  rfl\n```")
    assert extract_statement(raw).prediction == "theorem good (n : ℕ) : n = n :="


def test_extract_default_arg_not_cut():
    raw = "theorem t (f : ℕ → ℕ := id) : f 0 = 0 := by simp"
    assert extract_statement(raw).prediction == "theorem t (f : ℕ → ℕ := id) : f 0 = 0 :="


def test_extract_no_theorem():
    assert extract_statement("I cannot do this.").prediction is None


def test_extract_counts_aux():
    raw = "```lean\ndef sq (n : ℕ) := n*n\n\ntheorem t : sq 2 = 4 := by rfl\n```"
    ex = extract_statement(raw)
    assert ex.n_aux_decls == 1 and ex.prediction == "theorem t : sq 2 = 4 :="


def test_truncated_thinking_gives_none():
    cfg = CONFIGS["goedel-v2-8b"]
    assert is_thinking(cfg) and not is_thinking(CONFIGS["kimina-7b"])
    r = postprocess(cfg, "<think>theorem draft : True := trivial ...", "length")
    assert r["prediction"] is None and r["truncated"]


def test_request_seed_distinct():
    assert len({request_seed(s, i) for s in range(3) for i in range(367)}) == 3 * 367


# ---------------------------------------------------------------- stats
def test_pass_at_k():
    assert pass_at_k(8, 0, 1) == 0 and pass_at_k(8, 8, 1) == 1
    assert pass_at_k(8, 2, 1) == pytest.approx(0.25)
    assert pass_at_k(8, 1, 8) == 1.0
    assert pass_at_k(8, 1, 4) == pytest.approx(0.5)


def test_holm():
    assert holm([0.01, 0.04, 0.03]) == pytest.approx([0.03, 0.06, 0.06])


def test_sign_flip():
    assert sign_flip_test(np.ones(30)) < 0.001
    assert sign_flip_test(np.array([1.0, -1.0] * 15)) > 0.9


def _fake_rows(rng, model, p_ok, seeds=(0, 1, 2), n=8, n_prob=50):
    rows = []
    for s in seeds:
        for i in range(n_prob):
            for j in range(n):
                ok = rng.random() < p_ok[i]
                rows.append({"id": f"p{i}", "model": model, "seed": s, "sample_idx": j,
                             "typecheck": ok or rng.random() < 0.5, "beq_plus": ok, "completion_tokens": 100})
    return rows


def test_summarize_end_to_end():
    rng = np.random.default_rng(0)
    base = rng.random(50) * 0.3
    rows = _fake_rows(rng, "strong", base + 0.3) + _fake_rows(rng, "weak", base)
    s = summarize(rows, [1, 8], 50)
    assert s["table"]["strong"]["BEq+@1"]["mean"] > s["table"]["weak"]["BEq+@1"]["mean"]
    assert s["table"]["strong"]["BEq+@8"]["mean"] >= s["table"]["strong"]["BEq+@1"]["mean"]
    c = [c for c in s["comparisons"] if c["metric"] == "BEq+@1"][0]
    assert c["a"] == "strong" and c["diff"] > 0.2 and c["p_holm"] < 0.001
    assert c["ci95"][0] < c["diff"] < c["ci95"][1]


def test_extract_let_in_statement():
    raw = "theorem m : ∃ X : Type,\n    let T : Set (Set X) := {t | t = ∅}\n    T = T := by\n  sorry"
    assert extract_statement(raw).prediction == "theorem m : ∃ X : Type,\n    let T : Set (Set X) := {t | t = ∅}\n    T = T :="


def test_extract_keeps_set_option_in():
    raw = "set_option maxRecDepth 2048 in\ntheorem h : True := by trivial"
    assert extract_statement(raw).prediction == "set_option maxRecDepth 2048 in\ntheorem h : True :="


def test_extract_ignores_words_containing_let():
    raw = "theorem t (complet : ℕ) : complet = complet := rfl"
    assert extract_statement(raw).prediction == "theorem t (complet : ℕ) : complet = complet :="


def test_flagged_samples_not_counted_as_failures():
    rows = []
    for j in range(8):
        # problem p0: 4 correct, 4 timed out in BEq+; problem p1: all typecheck timeouts
        rows.append({"id": "p0", "model": "m", "seed": 0, "sample_idx": j, "typecheck": True,
                     "beq_plus": j < 4, "error": None if j < 4 else "beq_timeout"})
        rows.append({"id": "p1", "model": "m", "seed": 0, "sample_idx": j, "typecheck": False,
                     "beq_plus": False, "error": "typecheck_timeout"})
    s = summarize(rows, [1, 8], 2)
    rec = s["per_seed"]["m|0"]
    assert rec["flagged_samples"] == 12 and rec["n_problems_scored"] == 1
    assert rec["BEq+@1"] == pytest.approx(1.0) and rec["BEq+@8"] == pytest.approx(1.0)
    pess = summarize(rows, [1, 8], 2, flagged="fail")["per_seed"]["m|0"]
    assert pess["BEq+@1"] == pytest.approx(0.25) and pess["BEq+@8"] == pytest.approx(0.5)
    from experiments.e2.aggregate import to_markdown
    assert "WARNING: 12 samples" in to_markdown(s, [1, 8])


def test_load_rows_keeps_last_attempt(tmp_path):
    from experiments.e2.aggregate import load_rows
    f = tmp_path / "s.jsonl"
    base = {"id": "p", "model": "m", "seed": 0, "sample_idx": 0}
    f.write_text(json.dumps({**base, "error": "typecheck_timeout"}) + "\n" + json.dumps({**base, "error": None, "beq_plus": True}) + "\n")
    assert load_rows([str(f)]) == [{**base, "error": None, "beq_plus": True}]


def test_lean_fixes_typed_let():
    pytest.importorskip("lean_interact")
    import lean_fixes  # noqa: F401
    from lean_interact.utils import clean_last_theorem_string

    s = "theorem a : let N : ℕ := 3\n  N = 3 := by\n  sorry"
    assert clean_last_theorem_string(s, "t", add_sorry=True) == "theorem t : let N : ℕ := 3\n  N = 3 := by sorry"
    s = "theorem a (f : ℕ → ℕ := id) (letter : ℕ) : f letter = letter := by simp"
    assert clean_last_theorem_string(s, "t", add_sorry=True) == "theorem t (f : ℕ → ℕ := id) (letter : ℕ) : f letter = letter := by sorry"
