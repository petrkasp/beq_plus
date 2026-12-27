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
    assert len(clean) == 248 and clean <= set(load_fate())
