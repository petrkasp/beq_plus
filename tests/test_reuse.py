"""Checks score.py --reuse without Lean: which stored verdicts count as current, copying, duplicates.

    python tests/test_reuse.py        (or: python -m pytest tests/test_reuse.py)
"""

import json
import os
import sys
import tempfile
from types import SimpleNamespace

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import score  # noqa: E402
from score import SCORER_REV, apply_reuse, fill_duplicates, row_key, verdict_is_current  # noqa: E402

RETRY = ("typecheck_timeout", "harness_exception", "beq_timeout", "ref_timeout", "lean_error")
STMT = "theorem X (n : ℕ) : n + 0 = n :="


def row(**kw):
    base = {"id": "P1", "model": "m", "seed": 0, "sample_idx": 0, "prediction": STMT}
    base.update(kw)
    return base


def test_current_by_revision():
    cur = lambda r, guard="all", refs=(): verdict_is_current(r, guard, list(refs), RETRY)  # noqa: E731
    strict_true = row(typecheck=True, beq_plus=True, error=None, scorer_rev=SCORER_REV, beq_guard="all")
    assert cur(strict_true) and not cur(strict_true, "original")
    # rev 4 = upstream guard: "not equivalent" holds under every guard, "equivalent" only under upstream
    assert cur(row(typecheck=True, beq_plus=False, error=None, scorer_rev=4))
    assert not cur(row(typecheck=True, beq_plus=True, error=None, scorer_rev=4))
    assert cur(row(typecheck=True, beq_plus=True, error=None, scorer_rev=4), "original")
    # revs 3-5 never changed the typecheck; rev 2 did for statements with let/have
    assert cur(row(typecheck=False, beq_plus=False, error="ill_typed", scorer_rev=None))
    assert not cur(row(typecheck=False, beq_plus=False, error="ill_typed", scorer_rev=None,
                       prediction="theorem X : let n : ℕ := 1; n = 1 :="))
    assert cur(row(typecheck=False, beq_plus=False, error="ill_typed", scorer_rev=2,
                   prediction="theorem X : let n : ℕ := 1; n = 1 :="))
    # typechecked rows before rev 4: BEq+ tactics or crash handling changed since
    assert not cur(row(typecheck=True, beq_plus=False, error=None, scorer_rev=3))
    # flagged rows and rows without a verdict are never copied
    assert not cur(row(typecheck=True, beq_plus=False, error="beq_timeout", scorer_rev=SCORER_REV, beq_guard="all"))
    assert not cur(row(error="harness_exception", scorer_rev=SCORER_REV, beq_guard="all"))
    assert not cur(row(typecheck=False, beq_plus=None, error="unknown_id", scorer_rev=SCORER_REV, beq_guard="all"))
    # --references: only same-revision rows that carry every requested reference and no flagged one
    with_ref = row(typecheck=True, beq_plus=True, error=None, scorer_rev=SCORER_REV, beq_guard="all",
                   beq_plus_proofnet=False, flagged_refs=[])
    assert cur(with_ref, refs=["proofnet"]) and not cur(with_ref, refs=["proofnet_sharp"])
    assert not cur(dict(with_ref, flagged_refs=["proofnet"]), refs=["proofnet"])


def write(path, rows):
    with open(path, "w", encoding="utf-8") as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")


def read(path):
    with open(path, encoding="utf-8") as f:
        return [json.loads(line) for line in f if line.strip()]


def test_copy_and_duplicates():
    with tempfile.TemporaryDirectory() as d:
        src = os.path.join(d, "e2.jsonl")
        # an earlier run: one verdict for STMT (a retry replaced a flagged first attempt), and a cut-off line
        write(src, [
            row(model="e2", typecheck=True, beq_plus=False, error="beq_timeout", scorer_rev=4),
            row(model="e2", typecheck=True, beq_plus=False, error=None, scorer_rev=4),
            row(model="e2", sample_idx=1, prediction="```lean\ntheorem Y : True :=\n```",
                typecheck=False, beq_plus=False, error="ill_typed", typecheck_errors=["boom"], scorer_rev=None),
        ])
        with open(src, "a", encoding="utf-8") as f:
            f.write('{"id": "P1", "model": "e2", "sample_i')  # a job killed mid-write
        out = os.path.join(d, "out.jsonl")
        todo = [
            row(sample_idx=0),                                    # same statement as e2 sample 0 -> copied
            row(sample_idx=1, prediction="theorem Y : True :="),  # same after normalization -> copied
            row(sample_idx=2, prediction="theorem Z : 1 = 1 :="),  # new: scored by Lean
            row(sample_idx=3, prediction="  theorem Z : 1 = 1 :=  "),  # duplicate of sample 2
            row(sample_idx=4, prediction=None),                   # nothing to reuse: scored (instantly)
        ]
        args = SimpleNamespace(reuse=[d + "/e2*.jsonl"], out=out, beq_guard="all", universe_retry=False, model_opens=False)
        left, dups = apply_reuse(todo, args, [], RETRY)
        assert [r["sample_idx"] for r in left] == [2, 4]
        assert {k: [r["sample_idx"] for r in v] for k, v in dups.items()} == {row_key(todo[2]): [3]}
        copied = {r["sample_idx"]: r for r in read(out)}
        assert set(copied) == {0, 1}
        assert copied[0]["typecheck"] and copied[0]["beq_plus"] is False and copied[0]["error"] is None
        assert copied[0]["reused_from"] == "e2.jsonl" and copied[0]["reused_rev"] == 4
        assert copied[0]["scorer_rev"] == SCORER_REV and copied[0]["beq_guard"] == "all"
        assert copied[1]["typecheck_errors"] == ["boom"] and copied[1]["prediction"] == "theorem Y : True :="
        # Lean scores sample 2 (as run_parallel would append it), then its duplicate gets the same verdict
        with open(out, "a", encoding="utf-8") as f:
            f.write(json.dumps(dict(todo[2], typecheck=True, beq_plus=True, error=None, scorer_rev=SCORER_REV,
                                    beq_guard="all", score_time_s=9.5)) + "\n")
        fill_duplicates(dups, out, [], "all")
        rows = {r["sample_idx"]: r for r in read(out)}
        assert rows[3]["beq_plus"] is True and rows[3]["reused_from"] == "out.jsonl"
        assert rows[3]["prediction"] == todo[3]["prediction"]
        # a resumed run copies nothing twice and finds nothing left but the row without prediction
        left, dups = apply_reuse([r for r in todo if r["sample_idx"] == 4], args, [], RETRY)
        assert [r["sample_idx"] for r in left] == [4] and not dups


def test_duplicates_of_a_harness_error_are_flagged_not_dropped():
    """E1 kimina s1 (2026-12-22): 8 of 2,936 rows were missing after exit 0."""
    with tempfile.TemporaryDirectory() as d:
        out = os.path.join(d, "out.jsonl")
        write(out, [row(error="harness_exception: ConnectionAbortedError: x")])   # as parallel._call writes it
        dup = [row(sample_idx=1), row(sample_idx=2)]
        fill_duplicates({row_key(row()): dup}, out, ["proofnet"], "all")
        got = {r["sample_idx"]: r for r in read(out)}
        assert sorted(got) == [0, 1, 2]
        assert all(got[i]["error"].startswith("harness_exception") and "typecheck" not in got[i] for i in (1, 2))


def test_open_append_ends_cut_line():
    with tempfile.TemporaryDirectory() as d:
        p = os.path.join(d, "x.jsonl")
        with open(p, "w", encoding="utf-8") as f:
            f.write('{"a": 1}\n{"a": 2')
        with score.open_append(p) as f:
            f.write('{"a": 3}\n')
        assert [r["a"] for r in score.latest_rows(p, lambda r: r["a"])] == [1, 3]


if __name__ == "__main__":
    test_current_by_revision()
    test_copy_and_duplicates()
    test_open_append_ends_cut_line()
    print("ok")
