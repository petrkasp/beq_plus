"""lean_env waits for LeanInteract's shared cache lock (no Lean needed)."""

import pytest
from filelock import Timeout

import lean_env


def _patch(monkeypatch, failures):
    calls = []

    def fake(**kw):
        calls.append(kw)
        if len(calls) <= failures:
            raise Timeout("repl_clean_copy.lock")
        return "config"

    monkeypatch.setattr(lean_env, "LeanREPLConfig", fake)
    monkeypatch.setattr(lean_env, "LocalProject", lambda **kw: kw)
    monkeypatch.delenv("SCRATCHDIR", raising=False)
    return calls


def test_retries_until_the_lock_is_free(monkeypatch):
    calls = _patch(monkeypatch, 3)
    assert lean_env.make_repl_config(lean_project="/p") == "config" and len(calls) == 4


def test_gives_up_after_max_wait(monkeypatch):
    _patch(monkeypatch, 99)
    with pytest.raises(Timeout):
        lean_env._repl_config(max_wait=0)
