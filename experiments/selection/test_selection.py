"""python -m pytest experiments/selection/test_selection.py  (set LEAN_PROJECT to also test the Lean hash)"""

import os

import numpy as np
import pytest

from experiments.selection.data import statement_key
from experiments.selection.evaluate import Problem, draw_subsets, load_verdicts


def row(i, pred, tc=True, ok=False, model="m"):
    return {"id": "p", "model": model, "seed": 0, "sample_idx": i, "prediction": pred, "typecheck": tc, "beq_plus": ok}


def test_statement_key_ignores_names_comments_proof_and_spacing():
    a = "theorem foo (n : ℕ) :\n  n = n := by sorry"
    b = "theorem  bar (n: ℕ) : n = n -- trivial\n :="
    assert statement_key(a) == statement_key(b)
    assert statement_key(a) != statement_key("theorem foo (n : ℤ) : n = n := by sorry")
    assert statement_key("theorem foo {n : ℕ} : n = n :=") != statement_key(a)
    assert statement_key("theorem foo: 1 = 1 :=") == statement_key("theorem x : 1 = 1 := by sorry")


def test_scores_and_ties():
    rows = [row(0, "theorem a : 1 = 1 :=", ok=True), row(1, "theorem b : 1 = 1 :=", ok=True), row(2, "theorem c : 2 = 2 :="),
            row(3, "theorem d : bad :=", tc=False)]
    p = Problem(rows, {}, {})
    sub = np.array([[0, 1, 2, 3]])
    assert p.expected("first typechecked", sub) == pytest.approx(2 / 3)
    assert p.expected("most common text", sub) == 1.0
    assert p.expected("perfect choice", np.array([[2, 3], [0, 3]])) == 0.5
    assert p.expected("most common text", np.array([[0, 2]])) == 0.5   # tie: expected value
    assert p.expected("perfect choice", np.array([[3]])) == 0.0


def test_failed_samples_do_not_vote():
    rows = [row(0, "theorem a : 1 = 1 :=", ok=True)] + [row(i, "theorem b : bad :=", tc=False) for i in (1, 2, 3)]
    assert Problem(rows, {}, {}).expected("most common text", np.array([[0, 1, 2, 3]])) == 1.0


def test_canonical_classes_and_judge():
    rows = [row(0, "theorem a : 1 < 2 :=", ok=True), row(1, "theorem b : 2 > 1 :=", ok=True), row(2, "theorem c : 3 = 3 :="),
            row(3, "theorem d : 3 = 3 :=")]
    canon = {("p", statement_key(rows[0]["prediction"]), ""): "#1", ("p", statement_key(rows[1]["prediction"]), "open X"): "#1"}
    rows[1]["model_opens"] = ["open X"]   # needed its own `open` line to elaborate
    sub = np.array([[0, 1, 2]])
    assert Problem(rows, {}, {}).expected("most common text", sub) == pytest.approx(2 / 3)
    assert Problem(rows, canon, {}).expected("most common statement", sub) == 1.0
    verdicts = {("p", "m", 0, i): ("FAITHFUL" if i < 2 else "UNFAITHFUL", 10) for i in range(4)}
    assert Problem(rows, canon, verdicts).expected("judge", np.array([[0, 2, 3]])) == 1.0


def test_subsets_are_balanced_and_use_every_sample():
    model = np.array(["a"] * 8 + ["b"] * 8)
    rng = np.random.default_rng(0)
    sub = draw_subsets(model, ["a", "b"], 4, 5, rng)
    assert sub.shape == (20, 4)
    assert all((model[s] == "a").sum() == 2 and len(set(s)) == 4 for s in sub)
    assert (np.bincount(sub.ravel()) == 5).all()
    assert len(draw_subsets(model, ["a", "b"], 16, 5, rng)) == 1


def test_verdict_only_for_the_original_sample(tmp_path):
    f = tmp_path / "j.jsonl"
    base = {"id": "p", "model": "m+resample+sem", "seed": 0, "judge_verdict": "FAITHFUL", "judge_completion_tokens": 5}
    rows = [base | {"sample_idx": 0, "stop_turn": 0, "turns": [{"source": "init"}]},
            base | {"sample_idx": 1, "stop_turn": 1, "turns": [{"source": "init"}, {"source": "resample"}]}]
    import json
    f.write_text("\n".join(map(json.dumps, rows)))
    assert load_verdicts([str(f)], "+resample+sem") == {("p", "m", 0, 0): ("FAITHFUL", 5)}


@pytest.mark.skipif(not os.environ.get("LEAN_PROJECT"), reason="needs LEAN_PROJECT")
def test_lean_hash():
    from lean_interact import AutoLeanServer

    from experiments.selection.canonical import hash_problem
    from lean_env import make_repl_config

    st = {
        "base": "theorem t (a b : ℝ) (h : a > b) (hb : b ≠ 0) : a - b > 0 :=",
        "renamed": "theorem t (x y : ℝ) (h1 : y < x) (h2 : y ≠ 0) : 0 < x - y :=",
        "reordered": "theorem t (a b : ℝ) (hb : b ≠ 0) : b < a → a - b > 0 :=",
        "other_type": "theorem t (a b : ℚ) (h : a > b) (hb : b ≠ 0) : a - b > 0 :=",
        "swapped": "theorem t (a b : ℝ) (h : a < b) (hb : b ≠ 0) : a - b > 0 :=",
        "dropped": "theorem t (a b : ℝ) (h : a > b) : a - b > 0 :=",
        "type0": "theorem t {X : Type} [Group X] (a : X) : a * 1 = a :=",
        "type_star": "theorem t (Y : Type*) [Group Y] (b : Y) : b * 1 = b :=",
        "le": "theorem t (a b : ℝ) (h : a > b) (hb : b ≠ 0) : a - b ≥ 0 :=",
    }
    server = AutoLeanServer(config=make_repl_config(lean_project=os.environ["LEAN_PROJECT"]))
    out = hash_problem(server, {"id": "p", "header": "import Mathlib\n\nopen Real Set", "timeout": 120,
                                "statements": [(k, v + " by sorry", []) for k, v in st.items()]})
    h = {r["statement"]: r["hash"] for r in out["rows"]}
    assert all(h.values()), out
    assert h["base"] == h["renamed"] == h["reordered"]
    assert h["type0"] == h["type_star"] != h["base"]
    assert len({h[k] for k in ("base", "other_type", "swapped", "dropped", "le")}) == 5

    out = hash_problem(server, {"id": "p", "header": "import Mathlib", "timeout": 120, "statements": [
        ("plain", "theorem t : Nat.Prime 2 := by sorry", [("o", "open Nat")]),
        ("short", "theorem t : Prime' 2 := by sorry", [("o", "open Nat")]),
        ("needs_open", "theorem t : ∀ p, Nat.Prime p → p ≤ p ! := by sorry",
         [("bad", "open Real"), ("good", "open NoSuchName\nopen Nat")])]})
    got = {(r["statement"], r["opens"]): r["hash"] for r in out["rows"]}
    assert got["plain", ""] and ("plain", "o") not in got
    assert not got["short", ""] and not got["short", "o"]
    assert not got["needs_open", ""] and not got["needs_open", "bad"] and got["needs_open", "good"]
