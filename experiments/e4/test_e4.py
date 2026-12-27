"""E4 tests without GPU or Lean (scripted generator / reflector, fake scoring pool).

    python -m pytest experiments/e4/test_e4.py
"""

import argparse
import json

from experiments.e2.models import CONFIGS
from experiments.e3.formalizers import Completion
from experiments.e4 import train
from experiments.e4.folds import load_folds, make_folds, split_train_val
from experiments.e4.playbook import Playbook
from experiments.e4.prompts import extract_json, inject_playbook


def test_playbook_ops_dedup_and_refine():
    pb = Playbook()
    log = pb.apply([
        {"op": "ADD", "section": "Mathlib names", "content": "Write `Module.finrank`, not `FiniteDimensional.finrank`."},
        {"op": "ADD", "section": "Lean syntax", "content": "write `Module.finrank` not `FiniteDimensional.finrank`"},
        {"op": "ADD", "section": "types", "content": "Cast naturals to ℝ explicitly with `(n : ℝ)`."},
    ], step=1)
    log += pb.apply([
        {"op": "EDIT", "id": "b0001", "content": "Use `Module.finrank` (Mathlib 4.28)."},
        {"op": "REMOVE", "id": "b0099"},
        {"op": "FOO"},
    ], step=2)
    assert [l["result"] for l in log] == ["ok", "duplicate_of:b0001", "ok", "ok", "unknown_id", "unknown_op"]
    assert pb.bullets[0].section == "Mathlib names and API (Lean 4.28)"
    assert pb.bullets[1].section == "Types, coercions and casts"
    assert "[b0001" in pb.render(with_ids=True) and "b0001" not in pb.render()
    pb.tag([{"id": "b0002", "tag": "harmful"}] * 3 + [{"id": "b0001", "tag": "helpful"}, {"id": "zz", "tag": "helpful"}])
    assert pb.refine(10_000) == ["b0002"]
    budget = pb.chars()
    pb.add("Lean syntax", "x" * 50)
    assert pb.refine(budget) == ["b0003"]  # lowest score goes first
    assert Playbook.from_dict(pb.to_dict()).render() == pb.render()


def test_edit_remove_only_reach_bullets_the_curator_saw():
    """Smoke job 26530927: the curator copied the prompt's example ops (EDIT b0003, REMOVE b0002); at step 2
    the REMOVE deleted the bullet its own ADD had just been given as b0002."""
    import re
    from types import SimpleNamespace
    from experiments.e4.prompts import curator_messages, reflector_messages

    pb = Playbook()
    pb.add("types", "Use {x | ...} for sets, not {x // ...} subtypes.", 1)   # b0001, shown to the curator
    log = pb.apply([
        {"op": "ADD", "section": "Faithfulness", "content": "Include typeclass instances such as [FiniteDimensional K V]."},
        {"op": "EDIT", "id": "b0001", "content": "Use {x | ...} for sets and Set.Infinite S for infinite sets."},
        {"op": "REMOVE", "id": "b0002"},
        {"op": "EDIT", "id": "b0002", "content": "something else"},
    ], step=2)
    assert [l["result"] for l in log] == ["ok", "ok", "unknown_id", "unknown_id"]
    assert [b.id for b in pb.bullets] == ["b0001", "b0002"]
    assert pb.get("b0001").content.endswith("Set.Infinite S for infinite sets.")
    assert pb.get("b0002").content.startswith("Include typeclass instances")
    assert pb.apply([{"op": "REMOVE", "id": "b0002"}], step=3)[0]["result"] == "ok"   # shown now

    ids = re.compile(r"\bb\d{4}\b")
    cur = curator_messages(Playbook(), [{"diagnosis": "d", "lessons": ["l"]}], 1, 2, 6000, 4, 400)[0]["content"]
    assert not ids.search(cur) and "use only ADD" in cur
    prob = SimpleNamespace(header="import Mathlib", helper="", informal_stmt="Prove 1 = 1.")
    ref = reflector_messages(prob, "theorem X : 1 = 1 := sorry", "", [{"prediction": "theorem X : 1 = 1"}])[0]["content"]
    assert not ids.search(ref) and "bullet_tags is []" in ref


def test_reference_lessons_never_reach_the_playbook():
    """Smoke job 26530927: 3 of 29 lessons only made sense next to the reference, which Kimina never sees."""
    from experiments.e4.prompts import CURATOR_PROMPT, REFLECTOR_PROMPT, format_reflections

    text = format_reflections([{"diagnosis": "Compared with the reference, the hypothesis is missing.", "lessons": [
        "Match the conclusion structure of the reference formalization to ensure equivalence.",
        "Include [FiniteDimensional K V] when using Module.finrank."]},
        {"diagnosis": "d", "lessons": ["Cross-check the hypotheses against the Reference."]}])
    assert "Match the conclusion" not in text and "Cross-check" not in text
    assert "FiniteDimensional K V" in text and "  (none)" in text
    pb = Playbook()
    assert pb.apply([{"op": "ADD", "section": "Faithfulness", "content": "Verify that quantifiers match the reference's structure."}],
                    step=1)[0]["result"] == "mentions_reference"
    pb.add("types", "Use {x | ...} for sets.", 1)   # add() itself (hand-written playbooks) is not filtered
    log = pb.apply([{"op": "EDIT", "id": "b0001", "content": "Use {x | ...} for sets, as in the reference."},
                    {"op": "ADD", "section": "types", "content": "Check the reference formalization first."}], step=2)
    assert [l["result"] for l in log] == ["mentions_reference", "mentions_reference"]
    assert pb.get("b0001").content == "Use {x | ...} for sets." and len(pb) == 1
    assert "never see a reference" in REFLECTOR_PROMPT and "never refer to a reference formalization" in CURATOR_PROMPT


def test_playbook_add_limit_and_md(tmp_path):
    pb = Playbook()
    log = pb.apply([{"op": "ADD", "section": "s", "content": f"lesson number {i} about topic{i}"} for i in range(5)], max_adds=2)
    assert sum(l["result"] == "ok" for l in log) == 2
    md = tmp_path / "pb.md"
    md.write_text("## Lean syntax\n- [b0007 +1/-0] Use `∀ x ∈ S, p x`.\n- Another one.\n")
    loaded = Playbook.load(md)
    assert [b.content for b in loaded.bullets] == ["Use `∀ x ∈ S, p x`.", "Another one."]


def test_inject_playbook_keeps_native_prompt_when_empty():
    from experiments.e2.models import Problem

    p = Problem("X", "Prove 1 = 1.", "import Mathlib", "")
    native = CONFIGS["kimina-7b"].build_messages(p, False)
    assert inject_playbook(native, "") == native
    withpb = inject_playbook(native, "## Lean syntax\n- tip")
    assert withpb[-1]["content"].startswith(native[-1]["content"]) and withpb[-1]["content"].endswith("- tip")
    assert native[-1]["content"] != withpb[-1]["content"]  # original not mutated


def test_extract_json():
    assert extract_json('<think>{"lessons": ["no"]}</think>\nOK {"diagnosis": "d", "lessons": ["a"]}')["lessons"] == ["a"]
    assert extract_json('```json\n{"operations": []}\n```') == {"operations": []}
    assert extract_json("<think>never finished") is None
    assert extract_json('e.g. {"diagnosis": "x"} then {"diagnosis": "y", "lessons": []}')["diagnosis"] == "y"


def test_folds_balanced_and_disjoint():
    rows = [json.loads(l) for l in open("data/proofnet_verified/proofnet-verified-4.28.jsonl")]
    f = make_folds(rows, 2, 0)
    assert len(f) == 367 and abs(sum(f.values()) - 367 / 2) <= 1
    assert load_folds("experiments/e4/folds.json") == f
    tr, va = split_train_val([n for n, k in f.items() if k == 1], 0.25)
    assert not set(tr) & set(va) and abs(len(va) - 0.25 * (len(tr) + len(va))) <= 2


def test_pick_attempts():
    rows = [
        {"prediction": "theorem a : 1 = 2 :=", "typecheck": True, "beq_plus": False},
        {"prediction": "theorem a :  1 = 2 :=", "typecheck": True, "beq_plus": False},
        {"prediction": "theorem a : foo :=", "typecheck": False, "beq_plus": False, "typecheck_errors": ["unknown"]},
        {"prediction": "theorem a : 1 = 1 :=", "typecheck": True, "beq_plus": True},
        {"prediction": "theorem a : bar :=", "typecheck": False, "beq_plus": False, "error": "typecheck_timeout"},
    ]
    a = train.pick_attempts(rows)
    assert [x["prediction"] for x in a] == ["theorem a : 1 = 2 :=", "theorem a : foo :=", "theorem a : 1 = 1 :="]
    assert train.pick_attempts(rows[3:4]) is None
    assert train.pick_attempts(rows[4:]) is None  # only a flagged sample: nothing to learn


# ------------------------------------------------------------------ end-to-end with fakes

class FakeGen:
    """Answers `theorem t : GOOD` iff the prompt contains the magic tip, else `theorem t : BAD`."""

    def chat(self, convs, seeds):
        return [Completion("```lean4\ntheorem t : " + ("GOOD" if "MAGIC" in c[-1]["content"] else "BAD")
                           + " := by sorry\n```", "stop", 10, 5) for c in convs]


class FakeRefl:
    def __init__(self):
        self.calls = 0

    def chat(self, convs, seeds):
        self.calls += 1
        out = []
        for c in convs:
            text = c[-1]["content"]
            if "curator" in text:
                out.append(Completion('<think>hm</think>{"operations": [{"op": "ADD", "section": "Lean syntax", '
                                      '"content": "MAGIC: write GOOD."}]}', "stop"))
            elif self.calls == 1:
                out.append(Completion("not json", "stop"))  # forces one retry
            else:
                out.append(Completion('{"diagnosis": "bad", "lessons": ["write GOOD"], "bullet_tags": []}', "stop"))
        return out


class FakePool:
    def __init__(self, timeout_ids=()):
        self.timeout_ids = set(timeout_ids)

    def score(self, rows, timeout):
        out = []
        for r in rows:
            o = dict(r)
            if r["id"] in self.timeout_ids:
                o.update(typecheck=False, beq_plus=False, error="typecheck_timeout")
            else:
                good = "GOOD" in (r["prediction"] or "")
                o.update(typecheck=True, beq_plus=good, error=None, typecheck_errors=[])
            out.append(o)
        return out

    def close(self):
        pass


def _args(tmp_path, **kw):
    a = dict(model="kimina-7b", refl_model="qwen3-8b", fold=0, folds="experiments/e4/folds.json",
             dataset="data/proofnet_verified/proofnet-verified-4.28.jsonl", out_dir=str(tmp_path / "run"),
             initial_playbook=None, seed=0, split_seed=0, val_frac=0.25, epochs=2, batch=4, n_train=2, n_val=2,
             eval_every=0, max_lessons=2, max_adds=4, budget_chars=6000, limit=8, refl_max_tokens=100, timeout=10)
    a.update(kw)
    return argparse.Namespace(**a)


def test_train_end_to_end(tmp_path):
    args = _args(tmp_path)
    s = train.run(args, gen=FakeGen(), refl=FakeRefl(), pool=FakePool())
    evals = s["evals"]
    assert [e["step"] for e in evals] == [0, 2, 4]
    assert evals[0]["beq1"] == 0.0 and evals[1]["beq1"] == 1.0
    assert s["best"]["step"] == 2  # ties keep the earlier snapshot
    best = Playbook.load(tmp_path / "run" / "best_playbook.json")
    assert any("MAGIC" in b.content for b in best.bullets)
    steps = [json.loads(l) for l in (tmp_path / "run" / "steps.jsonl").read_text().splitlines()]
    assert len(steps) == 4 and steps[0]["curator"]["ops"][0]["result"] == "ok"
    assert all(not r["parsed"] or r["lessons"] for r in steps[0]["reflections"])
    # test-fold problems never used
    folds = load_folds(args.folds)
    used = {n for st in steps for n in st["batch"]} | set(json.loads((tmp_path / "run" / "state.json").read_text())["val"])
    assert all(folds[n] == 1 for n in used)
    # resume is a no-op once finished
    s2 = train.run(args, gen=FakeGen(), refl=FakeRefl(), pool=FakePool())
    assert s2["evals"] == evals


def test_flagged_samples_never_reach_reflector(tmp_path):
    args = _args(tmp_path, epochs=1, limit=4)
    st = json.loads(json.dumps({}))  # noqa: F841
    # every training problem times out: no reflections, no curator call, eval metrics exclude them
    rows = [json.loads(l) for l in open(args.dataset)]
    pool = FakePool(timeout_ids={r["name"] for r in rows})
    s = train.run(args, gen=FakeGen(), refl=FakeRefl(), pool=pool)
    steps = [json.loads(l) for l in (tmp_path / "run" / "steps.jsonl").read_text().splitlines()]
    assert all(not st["reflections"] and not st["curator"]["called"] for st in steps)
    assert s["evals"][0]["flagged"] > 0 and s["evals"][0]["problems"] == 0
