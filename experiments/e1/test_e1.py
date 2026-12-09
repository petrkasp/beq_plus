"""Unit tests for E1 (no Lean needed): python -m pytest experiments/e1/test_e1.py"""

from experiments.e1.analyze import flip_counts, join, latest_by_key, per_problem, ref_ok_by_problem, verdicts
from experiments.e1.collect import pnv_name, pred_key, unique_rows
from pnv_data import load_problems


def test_pnv_name_maps_all_proofnet_ids():
    assert pnv_name("Rudin.exercise_1_1a") == "Rudin_exercise_1_1a"
    assert pnv_name("Cambridge-Tripos.exercise_2022_IA_1") == "Cambridge_Tripos_exercise_2022_IA_1"


def test_pred_key_ignores_whitespace_fences_and_imports():
    a = pred_key("X", "theorem t : 1 = 1 := by sorry")
    b = pred_key("X", "```lean4\nimport Mathlib\ntheorem   t :\n 1 = 1 := by sorry\n```")
    assert a == b
    assert pred_key("Y", "theorem t : 1 = 1 := by sorry") != a


def test_unique_rows_dedups_and_keys():
    rows = [
        {"id": "A", "prediction": "p", "pred_key": "k1"},
        {"id": "A", "prediction": "p", "pred_key": "k1"},
        {"id": "B", "prediction": "q", "pred_key": "k2"},
    ]
    u = unique_rows(rows)
    assert [x["sample_idx"] for x in u] == ["k1", "k2"]
    assert all(x["model"] == "e1-unique" and x["seed"] == 0 for x in u)


def test_timeouts_and_crashes_are_never_zeros():
    assert set(verdicts(None).values()) == {"unscored"}
    assert set(verdicts({"error": "harness_exception: X"}).values()) == {"flagged"}
    v = verdicts(
        {
            "typecheck": True,
            "beq_plus": False,
            "error": "beq_timeout",
            "beq_plus_proofnet": False,
            "beq_plus_proofnet_sharp": None,
            "flagged_refs": ["proofnet"],
        }
    )
    assert v == {"typecheck": True, "pnv": "flagged", "proofnet": "flagged", "proofnet_sharp": "ref_ill_typed"}
    v = verdicts({"typecheck": False, "beq_plus": False, "error": "ill_typed", "beq_plus_proofnet": True,
                  "beq_plus_proofnet_sharp": False, "flagged_refs": []})
    assert v == {"typecheck": False, "pnv": False, "proofnet": True, "proofnet_sharp": False}


def test_join_flip_and_pass_at_k():
    problems = load_problems()
    pid = next(iter(problems))
    preds = [
        {"id": pid, "model": "m", "sample_idx": i, "prediction": "x", "pred_key": f"k{i}", "old_beq_plus": None,
         "old_typecheck": None}
        for i in range(3)
    ]
    scored = {
        "k0": {"typecheck": True, "beq_plus": True, "beq_plus_proofnet": False, "beq_plus_proofnet_sharp": True},
        "k1": {"typecheck": True, "beq_plus": False, "beq_plus_proofnet": True, "beq_plus_proofnet_sharp": False},
        "k2": {"typecheck": True, "beq_plus": False, "error": "beq_timeout", "beq_plus_proofnet": False,
               "beq_plus_proofnet_sharp": False, "flagged_refs": []},
    }
    rows = join(preds, scored)
    assert per_problem(rows, "pnv", 1) == {pid: 0.5}  # the timed-out sample is left out, not a 0
    assert abs(per_problem(rows, "proofnet", 1)[pid] - 1 / 3) < 1e-9
    assert per_problem(rows, "pnv", 8) == {pid: 1.0}
    _, flips = flip_counts(rows, "proofnet", problems)
    assert sorted(f["kind"] for f in flips) == ["penalized", "rewarded"]
    assert ref_ok_by_problem(rows)[pid]["proofnet"] is True


def test_newest_scorer_revision_wins():
    rows = [
        {"sample_idx": "k", "scorer_rev": 3, "beq_plus": True},
        {"sample_idx": "k", "scorer_rev": 2, "beq_plus": False},  # appended late by an older job
        {"sample_idx": "j", "beq_plus": False},
        {"sample_idx": "j", "beq_plus": True},
    ]
    got = latest_by_key(rows)
    assert got["k"]["beq_plus"] is True and got["j"]["beq_plus"] is True


def test_repl_crash_is_counted_as_failure():
    import pytest

    from score import TimeoutCountingServer

    class Dead:
        def run(self, *a, **k):
            raise ConnectionAbortedError("REPL died")

    s = TimeoutCountingServer(Dead())
    with pytest.raises(ConnectionAbortedError):
        s.run("x")
    assert (s.timeouts, s.crashes, s.failures) == (0, 1, 1)
