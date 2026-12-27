"""Universe retry: which rows need it, and how its verdicts travel with --reuse and the table (no Lean needed)."""
import json
import os
import sys
from types import SimpleNamespace

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import score  # noqa: E402
import universe_retry as ur  # noqa: E402
from beq_plus import universe_pair  # noqa: E402

POLY = "theorem X {G : Type*} [Group G] : True :="
ZERO = "theorem X {G : Type} [Group G] : True :="
PROBLEM = SimpleNamespace(references={"pnv": POLY}, src_header="import Mathlib")


def test_pair_is_symmetric_and_needs_both_kinds():
    assert universe_pair(POLY, ZERO) == universe_pair(ZERO, POLY) == (ZERO, ZERO)
    assert universe_pair(ZERO, ZERO) is None and universe_pair(POLY, POLY) is None
    assert universe_pair("theorem X {G : Type u_1} : True :=", ZERO)[0] == "theorem X {G : Type} : True :="


def test_table(monkeypatch, tmp_path):
    monkeypatch.setattr(ur, "problems", lambda: {"P": PROBLEM})
    row = {"id": "P", "prediction": ZERO, "typecheck": True, "beq_plus": False}
    key = ("P", ZERO)
    assert ur.needs_retry(row) == key
    assert ur.needs_retry({**row, "prediction": f"```lean4\n{ZERO}\n```"}) == key
    for change in ({"typecheck": False}, {"beq_plus": True}, {"prediction": POLY}, {"id": "other"}):
        assert ur.needs_retry({**row, **change}) is None
    path = tmp_path / "t.jsonl"
    path.write_text(json.dumps({"id": "P", "prediction": ZERO, "beq_plus_univ": True, "error": None}) + "\n")
    rows = ur.with_universes([row, {**row, "beq_plus": True, "prediction": POLY}, {**row, "typecheck": False}],
                             ur.load_table(str(path)))
    assert [r["beq_plus_univ"] for r in rows] == [True, True, False]
    assert rows[0]["beq_plus"] is False  # the plain verdict stays
    with pytest.raises(KeyError):
        ur.with_universes([row], {})


def test_reuse_needs_the_retry_only_where_it_matters():
    base = {"id": "P", "prediction": ZERO, "error": None, "scorer_rev": score.SCORER_REV, "beq_guard": "all"}

    def cur(**kw):
        return score.verdict_is_current({**base, **kw}, "all", [], ("beq_timeout", "univ_timeout"), True)

    assert not cur(typecheck=True, beq_plus=False)
    assert cur(typecheck=True, beq_plus=False, beq_plus_univ=True)
    assert cur(typecheck=True, beq_plus=True) and cur(typecheck=False, beq_plus=False, error="ill_typed")
    assert not cur(typecheck=True, beq_plus=False, beq_plus_univ=False, error="univ_timeout")


@pytest.mark.parametrize("plain,retry,expected", [(True, None, True), (False, True, True), (False, False, False)])
def test_score_row_keeps_both(monkeypatch, plain, retry, expected):
    calls = []

    def fake_beq(ref, pred, *a, **kw):
        calls.append((ref, pred))
        return plain if len(calls) == 1 else retry

    monkeypatch.setattr(score, "_problems", {"P": PROBLEM})
    monkeypatch.setattr(score, "typecheck", lambda *a: (True, [], None))
    monkeypatch.setattr(score, "beq_plus", fake_beq)
    task = {"row": {"id": "P", "prediction": ZERO}, "extra_refs": [], "timeout": 1, "universe_retry": True}
    out = score.score_row(SimpleNamespace(), task)
    assert (out["beq_plus"], out["beq_plus_univ"]) == (plain, expected)
    assert calls == [(POLY, ZERO)] + ([] if plain else [(ZERO, ZERO)])


def test_open_lines():
    got = score.open_lines(["open scoped BigOperators Topology", "open Polynomial Real in", "open A (b)", "open Real -- x"])
    assert got.split("\n") == ["open scoped BigOperators", "open scoped Topology", "open Polynomial", "open Real", "open A (b)"]
    assert score.open_lines(None) == ""


@pytest.mark.parametrize("ref_ok", [True, False])
def test_model_opens_only_where_needed(monkeypatch, ref_ok):
    """The second try uses the model's lines for both statements, and counts only if the reference survives them."""
    headers = []

    def fake_typecheck(server, header, statement, timeout):
        ok = "open Real" in header and (statement == ZERO or ref_ok)
        return ok, [] if ok else ["boom"], None if ok else "ill_typed"

    monkeypatch.setattr(score, "_problems", {"P": PROBLEM})
    monkeypatch.setattr(score, "typecheck", fake_typecheck)
    monkeypatch.setattr(score, "beq_plus", lambda ref, pred, header, *a, **kw: headers.append(header) or True)
    row = {"id": "P", "prediction": ZERO, "model_opens": ["open Real"]}
    out = score.score_row(SimpleNamespace(), {"row": row, "extra_refs": [], "timeout": 1, "model_opens": True})
    assert out["typecheck"] is out["used_model_opens"] is out["beq_plus"] is ref_ok
    assert headers == (["import Mathlib\nopen Real"] if ref_ok else [])
    assert out["error"] == (None if ref_ok else "ill_typed")
    out = score.score_row(SimpleNamespace(), {"row": row, "extra_refs": [], "timeout": 1})
    assert not out["typecheck"] and "used_model_opens" not in out
