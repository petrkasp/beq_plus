import json

from experiments.e2.generate import load_problems as load_for_generation
from pnv_data import fate_clean, load_fate, load_problems


def test_fate_loads_and_ids_are_new():
    fate = load_fate()
    assert len(fate) == 309
    assert not set(fate) & set(load_problems())
    assert all(p.references["pnv"].startswith("theorem") and p.src_header.startswith("import Mathlib") for p in fate.values())
    assert [p.name for p in load_for_generation("data/fate/fate-4.28.jsonl")] == list(fate)


def test_clean_subset():
    clean = fate_clean()
    assert len(clean) == 220 and clean <= set(load_fate())


def test_mathform_prompt():
    from experiments.e2.generate import is_thinking
    from experiments.e2.models import CONFIGS, Problem

    cfg = CONFIGS["mathform-8b"]
    m = cfg.build_messages(Problem("t1", "Show that 1 = 1.", "import Mathlib", ""), False)
    assert m == [{"role": "user", "content": "Please convert the following informal math problem to a formal one in "
                  "Lean 4 with a header. Use the following theorem names: t1.\n\nShow that 1 = 1."}]
    assert is_thinking(cfg)


def test_analyze_on_made_up_scores(tmp_path, monkeypatch, capsys):
    """Copies are found, the retry column makes the headline table, and only clean problems count."""
    from experiments.fate import analyze

    probs, ids = load_fate(), sorted(fate_clean())
    dropped = sorted(set(probs) - set(ids))[0]
    rows = []
    for m in ("copier", "other"):
        for i in ids + [dropped]:
            pred = probs[i].references["pnv"].replace("theorem ", "theorem my_", 1) if m == "copier" else "theorem x : True :="
            rows.append({"id": i, "model": m, "seed": 0, "sample_idx": 0, "prediction": pred, "typecheck": m == "copier",
                         "beq_plus": False, "beq_plus_univ": m == "copier", "error": None, "used_model_opens": m == "copier"})
    f = tmp_path / "s.jsonl"
    f.write_text("\n".join(map(json.dumps, rows)))
    monkeypatch.setattr("sys.argv", ["x", str(f), "--out", str(tmp_path / "o"), "--ks", "1"])
    analyze.main()
    out = capsys.readouterr().out
    head, plain = out.split("## Plain strict BEq+")
    assert "| copier | 1 | 100.0 ± 0.0 | 100.0 ± 0.0 |" in head and "| copier | 1 | 100.0 ± 0.0 | 0.0 ± 0.0 |" in plain
    assert "| copier | 100.0% | 220 | 0.0% | 100.0% |" in out and "| other | 0.0% | 0 | 100.0% | 0.0% |" in out
    assert "INCOMPLETE" not in out
