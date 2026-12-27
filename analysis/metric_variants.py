"""Compare a BEq+ variant run on ProofNetVerif with the strict-guard baseline, row by row.

The baseline is the upstream run overlaid with the strict-guard ("all") re-score of its true rows. Rows missing from the
variant file (e.g. rows whose statements do not typecheck, which no variant can accept) keep the baseline verdict.

Usage: python analysis/metric_variants.py BASE.jsonl GUARD_ALL.jsonl VARIANT.jsonl
"""
import json
import sys
from collections import Counter


def load(path):
    with open(path, encoding="utf-8") as f:
        return {r["row"]: r for r in map(json.loads, filter(str.strip, f))}


def prf(rows, key="beq_plus"):
    tp = sum(r["correct"] and r[key] for r in rows)
    fp = sum(not r["correct"] and r[key] for r in rows)
    fn = sum(r["correct"] and not r[key] for r in rows)
    p = tp / (tp + fp) if tp + fp else 0.0
    rec = tp / (tp + fn) if tp + fn else 0.0
    f1 = 2 * p * rec / (p + rec) if p + rec else 0.0
    return f"TP={tp:4d} FP={fp:2d} FN={fn:4d}  P={100*p:6.2f}  R={100*rec:6.2f}  F1={100*f1:6.2f}"


def main(base_path, guard_path, var_path):
    base, guard, var = load(base_path), load(guard_path), load(var_path)
    strict = {k: {**r, **({"beq_plus": guard[k]["beq_plus"]} if k in guard else {})} for k, r in base.items()}
    merged = {k: {**r, **({"beq_plus": var[k]["beq_plus"]} if k in var else {})} for k, r in strict.items()}
    print(f"variant rows scored: {len(var)} of {len(base)}")
    print(f"{'upstream':10s} {prf(base.values())}")
    print(f"{'strict':10s} {prf(strict.values())}")
    print(f"{'variant':10s} {prf(merged.values())}")
    sub = [k for k in var]
    print(f"on the {len(sub)} scored rows: strict {prf([strict[k] for k in sub])}")
    print(f"{'':{len(str(len(sub)))+18}s}variant {prf([merged[k] for k in sub])}")
    flips = [k for k in sub if strict[k]["beq_plus"] != merged[k]["beq_plus"]]
    c = Counter((strict[k]["beq_plus"], merged[k]["beq_plus"], merged[k]["correct"]) for k in flips)
    print("flips (strict -> variant, label):", dict(c))
    for k in sorted(flips, key=lambda k: base[k]["id"]):
        print(f"  {k:5d} {base[k]['id']:34s} correct={base[k]['correct']!s:5s} upstream={base[k]['beq_plus']!s:5s} "
              f"strict={strict[k]['beq_plus']!s:5s} -> {merged[k]['beq_plus']!s:5s} {var[k].get('steps')}")


if __name__ == "__main__":
    main(*sys.argv[1:])
