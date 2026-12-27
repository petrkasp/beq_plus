"""E3 tests that need no GPU and no Lean (fake Lean pool / server, scripted formalizer).

Run from the repo root:  python -m pytest experiments/e3/test_e3.py
"""

import argparse
import json
from pathlib import Path

import pytest

from experiments.e2.models import CONFIGS
from experiments.e3 import analyze, loop
from experiments.e3.feedback import answer_for_history, check_statement, feedback_message
from experiments.e3.formalizers import Completion

NAMES = ["Artin_exercise_2_2_9", "Artin_exercise_2_4_19"]


def args_for(tmp_path, strategy="repair", **kw):
    a = dict(model="qwen3-8b", strategy=strategy, seed=0, n=2, max_turns=3,
             dataset="data/proofnet_verified/proofnet-verified-4.28.jsonl", out=str(tmp_path / f"{strategy}.jsonl"),
             limit=2, ids=None, with_context=False, feedback_context="auto", init_from=None, init_model=None,
             backend="scripted", timeout=10, repair_format="chat")
    a.update(kw)
    return argparse.Namespace(**a)


class FakeFormalizer:
    """Answers `theorem X ... OK<turn>`; records every conversation it was given."""

    cfg = CONFIGS["qwen3-8b"]

    def __init__(self):
        self.calls = []

    def chat(self, convs, seeds):
        self.calls.append((convs, seeds))
        out = []
        for c in convs:
            turn = sum(m["role"] == "user" for m in c) - 1
            out.append(Completion(f"<think>t</think>```lean4\ntheorem x : True{turn} := by sorry\n```", "stop", 10, 5))
        return out


class FakePool:
    """ok iff the statement mentions True<k> with k >= ok_from; `timeouts` keys always time out."""

    def __init__(self, ok_from=1, timeouts=()):
        self.ok_from, self.timeouts, self.n_calls = ok_from, set(timeouts), 0

    def __call__(self, args):
        return self

    def check(self, tasks):
        self.n_calls += 1
        res = {}
        for t in tasks:
            if t["key"] in self.timeouts:
                res[t["key"]] = {"ok": False, "reason": "typecheck_timeout", "statement": None, "errors": []}
                continue
            ok = any(f"True{k}" in (t["prediction"] or "") for k in range(self.ok_from, 9))
            res[t["key"]] = {"ok": ok, "reason": None if ok else "ill_typed", "statement": t["prediction"],
                             "errors": [] if ok else [{"line": 1, "col": 4, "msg": "unknown identifier"}]}
        return res

    def close(self):
        pass


def read(path):
    return [json.loads(l) for l in open(path) if l.strip()]


def test_repair_appends_feedback_and_stops(tmp_path):
    f = FakeFormalizer()
    loop.run(args_for(tmp_path), pool_factory=FakePool(ok_from=1), formalizer=f)
    rows = read(tmp_path / "repair.jsonl")
    assert len(rows) == 4 and all(r["stop_turn"] == 1 and r["n_turns"] == 2 for r in rows)
    convs, _ = f.calls[1]
    assert [m["role"] for m in convs[0]][-2:] == ["assistant", "user"]
    assert "<think>" not in convs[0][-2]["content"] and "unknown identifier" in convs[0][-1]["content"]
    assert rows[0]["completion_tokens"] == 10 and rows[0]["model"] == "qwen3-8b+repair"


def test_resample_uses_fresh_prompt_and_same_turn0_seeds(tmp_path):
    fr, fs = FakeFormalizer(), FakeFormalizer()
    loop.run(args_for(tmp_path, "repair"), pool_factory=FakePool(ok_from=5), formalizer=fr)
    loop.run(args_for(tmp_path, "resample"), pool_factory=FakePool(ok_from=5), formalizer=fs)
    assert fr.calls[0][1] == fs.calls[0][1]  # turn 0 identical
    assert fr.calls[1][1] == fs.calls[1][1] and fr.calls[1][1] != fr.calls[0][1]
    assert all(len(c) == 1 for c in fs.calls[2][0])  # no history
    rows = read(tmp_path / "resample.jsonl")
    assert all(r["stop_turn"] is None and r["n_turns"] == 3 for r in rows)


def test_timeout_freezes_and_resume_rechecks(tmp_path):
    key = (NAMES[0], 1)
    pool = FakePool(ok_from=0, timeouts={key})
    loop.run(args_for(tmp_path), pool_factory=pool, formalizer=FakeFormalizer())
    rows = {(r["id"], r["sample_idx"]): r for r in read(tmp_path / "repair.jsonl")}
    assert rows[key]["loop_error"] == "typecheck_timeout" and rows[key]["stop_turn"] is None
    assert rows[key]["n_turns"] == 1  # no feedback was generated from a timeout
    assert analyze.flagged(rows[key])
    # resume: the Lean problem is gone, the frozen trajectory is re-checked, nothing regenerated
    f2 = FakeFormalizer()
    loop.run(args_for(tmp_path), pool_factory=FakePool(ok_from=0), formalizer=f2)
    rows = {(r["id"], r["sample_idx"]): r for r in read(tmp_path / "repair.jsonl")}
    assert rows[key]["loop_error"] is None and rows[key]["stop_turn"] == 0 and not f2.calls


def test_init_from_e2(tmp_path):
    init = tmp_path / "e2.jsonl"
    with init.open("w") as f:
        for name in NAMES:
            for j in range(2):
                f.write(json.dumps({"id": name, "model": "qwen3-8b", "seed": 0, "sample_idx": j,
                                    "prediction": "theorem x : True0 := by sorry", "raw_output": "e2",
                                    "completion_tokens": 7}) + "\n")
    f = FakeFormalizer()
    loop.run(args_for(tmp_path, init_from=str(init)), pool_factory=FakePool(ok_from=1), formalizer=f)
    rows = read(tmp_path / "repair.jsonl")
    assert rows[0]["turns"][0]["source"] == "init" and rows[0]["stop_turn"] == 1
    assert len(f.calls) == 1  # only the repair turn was generated


class TimeoutServer:
    def run(self, *a, **k):
        raise TimeoutError


def test_check_timeout_is_infra():
    c = check_statement(TimeoutServer(), "import Mathlib", "theorem t : True := by trivial", "t", 1)
    assert c.reason == "typecheck_timeout" and c.infra and not c.ok
    assert check_statement(TimeoutServer(), "", None, "t", 1).reason == "no_prediction"


def test_feedback_message():
    msg = feedback_message({"reason": "ill_typed", "statement": "theorem t :\n  Foo := by sorry",
                            "errors": [{"line": 2, "col": 2, "msg": "unknown identifier 'Foo'"}]}, "import Mathlib")
    assert "  2 |   Foo" in msg and "line 2, column 2: unknown identifier" in msg and "import Mathlib" in msg
    assert "import Mathlib" not in feedback_message({"reason": "no_theorem", "statement": "x"}, None)


def test_history_and_context_rules():
    assert answer_for_history("<think>a</think> B ") == "B"
    assert "cut off" in answer_for_history("<think>never finished")
    assert loop.show_context("auto", CONFIGS["kimina-7b"], False)
    assert not loop.show_context("auto", CONFIGS["kimina-7b"], True)
    assert not loop.show_context("auto", CONFIGS["qwen3-8b"], False)


def test_budget_metrics():
    r = {"typecheck": True, "beq_plus": True, "stop_turn": 1, "turns": [{"completion_tokens": 3}, {"completion_tokens": 4}]}
    assert not analyze.correct_at(r, 1, "beq_plus") and analyze.correct_at(r, 2, "beq_plus")
    assert analyze.tokens_at(r, 1, "completion_tokens") == 3
    assert analyze.flagged({"error": "beq_timeout"}) and not analyze.flagged({"error": "ill_typed"})


def test_single_turn_repair(tmp_path):
    f = FakeFormalizer()
    loop.run(args_for(tmp_path, repair_format="single", max_turns=3), pool_factory=FakePool(ok_from=5), formalizer=f)
    convs = f.calls[2][0]
    assert all(sum(m["role"] == "user" for m in c) == 1 for c in convs)  # never a chat history
    last = convs[0][-1]["content"]
    assert "previous attempt" in last and last.count("previous attempt") == 1 and "unknown identifier" in last
    assert read(tmp_path / "repair.jsonl")[0]["model"] == "qwen3-8b+repair-single"


def test_diagnose_build_and_summary():
    from experiments.e2.generate import load_problems
    from experiments.e3 import diagnose_repair as dg

    p = load_problems("data/proofnet_verified/proofnet-verified-4.28.jsonl", 1)[0]
    chk = {"ok": False, "reason": "ill_typed", "statement": "theorem t : Foo := by sorry",
           "errors": [{"line": 1, "col": 12, "msg": "unknown identifier 'Foo'"}]}
    att = {"id": p.name, "sample_idx": 0, "check": chk,
           "turn": {"prediction": "theorem t : Foo :=", "raw_output": "```lean4\ntheorem t : Foo := by sorry\n```"}}
    cfg = CONFIGS["kimina-7b"]
    chat = dg.build("chat", cfg, p, att)
    assert [m["role"] for m in chat] == ["system", "user", "assistant", "user"] and "unknown identifier" in chat[-1]["content"]
    assert "unknown identifier" not in dg.build("chat-noerr", cfg, p, att)[-1]["content"]
    assert len(dg.build("fresh", cfg, p, att)) == 2 and "previous attempt" in dg.build("single", cfg, p, att)[-1]["content"]
    assert dg.norm("theorem X : Foo := by sorry") == dg.norm("theorem  t :\n Foo :=")
    rows = [{"model": "m", "format": "chat", "temperature": 0.6,
             "samples": [{"prediction": "a", "copy": True, "raw_identical": True, "typecheck": False},
                         {"prediction": "b", "copy": False, "raw_identical": False, "typecheck": True}]}]
    s = dg.summarize(rows)[0]
    assert s["copy_rate"] == 0.5 and s["fixed_attempts"] == 1.0


def test_parse_verdict():
    from experiments.e3.semantic import parse_verdict

    v, issues = parse_verdict("<think>VERDICT: FAITHFUL</think>Hmm.\nISSUES:\n- wrong domain\n- missing hyp\nVERDICT: UNFAITHFUL")
    assert v == "UNFAITHFUL" and issues == ["wrong domain", "missing hyp"]
    assert parse_verdict("ok\n**VERDICT: FAITHFUL**")[0] == "FAITHFUL"
    assert parse_verdict("<think>never ends") == (None, [])


def test_semantic_repair_and_analysis(tmp_path):
    from experiments.e3 import semantic

    f = FakeFormalizer()
    loop.run(args_for(tmp_path, max_turns=2), pool_factory=FakePool(ok_from=0), formalizer=f)
    src = tmp_path / "repair.jsonl"
    rows = read(src)
    judg = tmp_path / "j.jsonl"
    with judg.open("w") as fh:
        for i, r in enumerate(rows):
            fh.write(json.dumps({"id": r["id"], "model": r["model"], "seed": r["seed"], "sample_idx": r["sample_idx"],
                                 "judge_verdict": "UNFAITHFUL" if i % 2 == 0 else "FAITHFUL",
                                 "judge_issues": ["conclusion too weak"], "judge_completion_tokens": 3}) + "\n")
    out = tmp_path / "sem.jsonl"
    a = argparse.Namespace(model="qwen3-8b", source=str(src), judgments=[str(judg)], out=str(out), repair_format="chat",
                           with_context=False, dataset="data/proofnet_verified/proofnet-verified-4.28.jsonl",
                           seed_engine=0, timeout=10)
    f2 = FakeFormalizer()
    semantic.cmd_repair(a, pool_factory=FakePool(ok_from=0), formalizer=f2)
    sem = read(out)
    assert all(r["model"] == "qwen3-8b+repair+sem" for r in sem)
    changed = [r for r in sem if r["semantic_changed"]]
    assert len(changed) == 2 and all(r["turns"][-1]["source"] == "semantic" for r in changed)
    conv = f2.calls[0][0][0]
    assert conv[-1]["role"] == "user" and "conclusion too weak" in conv[-1]["content"]
    # the two ablations: same flagged rows, no critique shown / the native prompt again
    for control, seen in (("blind", "no details given"), ("fresh", None)):
        a.control, a.out = control, str(tmp_path / f"{control}.jsonl")
        f3 = FakeFormalizer()
        semantic.cmd_repair(a, pool_factory=FakePool(ok_from=0), formalizer=f3)
        ctl, conv = read(a.out), f3.calls[0][0][0]
        assert {r["model"] for r in ctl} == {f"qwen3-8b+repair+sem-{control}"}
        assert [r["semantic_changed"] for r in ctl] == [r["semantic_changed"] for r in sem]
        assert "conclusion too weak" not in json.dumps(conv)
        assert (seen in conv[-1]["content"]) if seen else (len(conv) == len(f2.calls[0][0][0]) - 2)
        both = [dict(r, typecheck=True, beq_plus=r is not None and "blind" not in r["model"]) for r in sem + ctl]
        t = analyze.summarize(both, [1, 2])["tests"]["critique_vs_control"]
        assert len(t) == 1 and t[0]["b"].endswith(control)
    # generation and typecheck on two machines give the same rows as one run
    direct = Path(a.out).read_text()
    a.completions, a.generate_only, a.out = str(tmp_path / "answers.jsonl"), True, str(tmp_path / "split.jsonl")
    semantic.cmd_repair(a, pool_factory=None, formalizer=FakeFormalizer())
    assert not Path(a.out).exists()
    a.generate_only = False
    semantic.cmd_repair(a, pool_factory=FakePool(ok_from=0), formalizer=None)
    assert Path(a.out).read_text() == direct
    # analysis: +sem only at the final budget, compared with its source
    for r in rows + sem:
        r.update(typecheck=True, beq_plus=r.get("semantic_changed", False))
    s = analyze.summarize(rows + sem, [1, 2])
    assert [t["budget"] for t in s["table"] if t["model"].endswith("+sem")] == [2]
    assert s["tests"]["semantic_vs_source"][0]["diff"] > 0
    t = [t for t in s["table"] if t["model"].endswith("+sem")][0]
    assert t["gen_tokens"][0] > [t for t in s["table"] if t["model"] == "qwen3-8b+repair" and t["budget"] == 2][0]["gen_tokens"][0]
    assert "precision" in analyze.judge_agreement(read(judg), rows)


def test_compact_gives_the_same_analysis_and_split(tmp_path, monkeypatch):
    from experiments.e3 import compact
    from pnv_data import split_by_original

    split = split_by_original()
    assert {k: len(v) for k, v in split.items()} == {"faithful original": 162, "flawed original": 205}
    ids = [min(split["faithful original"]), min(split["flawed original"])]
    rows = [{"id": i, "model": m, "seed": s, "sample_idx": 0, "prediction": "theorem X : True :=", "raw_output": "x",
             "typecheck": True, "beq_plus": i == ids[0] or m.endswith("resample"), "error": None, "max_turns": 2,
             "n_turns": 1, "stop_turn": s, "turns": [{"source": "sample", "completion_tokens": 5, "prompt_tokens": 7,
                                                      "raw_output": "x"}]}
            for i in ids for m in ("q+repair", "q+resample") for s in (0, 1)]
    src = tmp_path / "a.jsonl"
    src.write_text("".join(json.dumps(r) + "\n" for r in rows))
    monkeypatch.setattr("sys.argv", ["compact", str(src), "--out-dir", str(tmp_path / "c")])
    compact.main()
    results = []
    for p in (src, tmp_path / "c" / "a.jsonl.gz"):
        monkeypatch.setattr("sys.argv", ["analyze", str(p), "--out", str(tmp_path / "s")])
        analyze.main()
        results.append((tmp_path / "s.md").read_text())
    assert results[0] == results[1] and "flawed original" in results[0]
    parts = json.loads((tmp_path / "s.json").read_text())["by_original"]
    diff = {k: v["tests"]["repair_vs_resample"][-1]["diff"] for k, v in parts.items()}
    assert diff == {"faithful original": 0.0, "flawed original": -1.0}


def test_stopped_generation_continues(tmp_path):
    from experiments.e3.gencache import cached

    path, calls = str(tmp_path / "c.jsonl"), []

    def gen(items):
        calls.append(len(items))
        if len(calls) == 2:
            raise RuntimeError("server stopped")
        return [{"a": i[0] * 2} for i in items]

    items = [[i, 7] for i in range(10)]
    with pytest.raises(RuntimeError):
        cached(items, gen, path, chunk=4)
    with open(path, "a") as f:
        f.write('{"request": "cut')
    assert cached(items, gen, path, chunk=4) == [{"a": 2 * i} for i in range(10)]
    assert calls == [4, 4, 4, 2]
    assert cached(items, gen, path, chunk=4)[9] == {"a": 18} and len(calls) == 4


def test_turn0_checks_are_reused(tmp_path):
    """Another model repairs the drafts of a finished run: same result as checking the drafts again."""
    drafts = tmp_path / "e2.jsonl"
    first = args_for(tmp_path, max_turns=2)
    loop.run(first, pool_factory=FakePool(ok_from=1), formalizer=FakeFormalizer())
    done = read(tmp_path / "repair.jsonl")
    drafts.write_text("".join(json.dumps({"id": r["id"], "seed": r["seed"], "sample_idx": r["sample_idx"], "model": "d",
                                          **{k: r["turns"][0][k] for k in ("prediction", "raw_output")}}) + "\n" for r in done))
    checked, outs = [], []

    class Counting(FakePool):
        def check(self, tasks):
            checked[-1] += len(tasks)
            return super().check(tasks)

    for name, checks in (("a", None), ("b", str(tmp_path / "repair.jsonl"))):
        checked.append(0)
        a = args_for(tmp_path, max_turns=2)
        a.out, a.init_from, a.init_model, a.init_checks = str(tmp_path / f"{name}.jsonl"), str(drafts), "d", checks
        a.gen_cache = str(tmp_path / f"{name}.cache")
        loop.run(a, pool_factory=Counting(ok_from=1), formalizer=FakeFormalizer())
        outs.append(Path(a.out).read_text())
    assert outs[0] == outs[1] and checked[1] == checked[0] - len(done)


def test_model_opens_rescue_a_statement(monkeypatch):
    from experiments.e3 import feedback

    def check(server, header, prediction, name, timeout):
        ok = "open Polynomial" in header
        return feedback.Check(ok, None if ok else "ill_typed", prediction)

    monkeypatch.setattr(feedback, "check_statement", check)
    task = {"key": 1, "name": "x", "header": "import Mathlib", "prediction": "theorem x : True :=", "timeout": 1}
    assert not feedback.check_task(None, task)["check"]["ok"]
    assert feedback.check_task(None, {**task, "opens": "open Polynomial"})["check"]["ok"]
    assert feedback.check_task(None, {**task, "opens": "open Real"})["check"]["reason"] == "ill_typed"
