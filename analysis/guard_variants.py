"""ProofNetVerif P/R for BEq+ guard variants.

A stricter guard can only turn a BEq+-true row into false, so the guard runs re-score only the rows that are true in the
base run (`run_proofnetverif.py --guard G --only-true-in BASE`). This script overlays them on the base run.

Usage: python analysis/guard_variants.py BASE.jsonl [VARIANT.jsonl ...]
"""
import json
import sys


def load(path):
    with open(path, encoding="utf-8") as f:
        return {r["row"]: r for r in map(json.loads, filter(str.strip, f))}


def prf(rows):
    tp = sum(r["correct"] and r["beq_plus"] for r in rows)
    fp = sum(not r["correct"] and r["beq_plus"] for r in rows)
    fn = sum(r["correct"] and not r["beq_plus"] for r in rows)
    p = tp / (tp + fp) if tp + fp else 0.0
    rec = tp / (tp + fn) if tp + fn else 0.0
    f1 = 2 * p * rec / (p + rec) if p + rec else 0.0
    return f"TP={tp:4d} FP={fp:2d} FN={fn:4d}  P={100*p:6.2f}  R={100*rec:6.2f}  F1={100*f1:6.2f}"


def main(base_path, *variant_paths):
    base = load(base_path)
    print(f"{'original (upstream)':28s} n={len(base)}  {prf(base.values())}")
    for vp in variant_paths:
        var = load(vp)
        missing = [k for k, r in base.items() if r["beq_plus"] and k not in var]
        merged = {**base, **{k: v for k, v in var.items() if k in base}}
        flips = [k for k in var if base[k]["beq_plus"] and not var[k]["beq_plus"]]
        print(f"{vp.rsplit('_', 1)[-1][:-6]:28s} n={len(merged)}  {prf(merged.values())}"
              f"  (true->false: {len(flips)}, of which labelled correct: {sum(base[k]['correct'] for k in flips)};"
              f" missing re-scores: {len(missing)})")


if __name__ == "__main__":
    main(*sys.argv[1:])
