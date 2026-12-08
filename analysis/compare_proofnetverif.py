"""Compares per-row BEq+ results of run_proofnetverif.py on two Lean versions.

Usage: python analysis/compare_proofnetverif.py results/pnverif_v4.8.0.jsonl results/pnverif_v4.28.0.jsonl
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
    return f"n={len(rows):5d}  TP={tp:4d} FP={fp:2d} FN={fn:4d}  P={100*p:6.2f}  R={100*rec:6.2f}  F1={100*f1:6.2f}"


def main(old_path, new_path):
    old, new = load(old_path), load(new_path)
    keys = sorted(old.keys() & new.keys())
    print(f"{old_path}\n  all:            {prf([old[k] for k in keys])}")
    print(f"{new_path}\n  all:            {prf([new[k] for k in keys])}")
    ok_new = [k for k in keys if new[k]["ref_typechecks"] and new[k]["pred_typechecks"]]
    ok_both = [k for k in ok_new if old[k]["ref_typechecks"] and old[k]["pred_typechecks"]]
    print(f"rows typechecking on both versions ({len(ok_both)}):")
    print(f"  old:            {prf([old[k] for k in ok_both])}")
    print(f"  new:            {prf([new[k] for k in ok_both])}")
    lost = [k for k in keys if old[k]["beq_plus"] and not new[k]["beq_plus"]]
    gained = [k for k in keys if new[k]["beq_plus"] and not old[k]["beq_plus"]]
    print(f"BEq+ true on old only: {len(lost)}  (of which typecheck fails on new: "
          f"{sum(not (new[k]['ref_typechecks'] and new[k]['pred_typechecks']) for k in lost)})")
    print(f"BEq+ true on new only: {len(gained)}  (of which label correct=False: {sum(not new[k]['correct'] for k in gained)})")
    fps = [k for k in keys if new[k]["beq_plus"] and not new[k]["correct"]]
    print("false positives on new:", [new[k]["id"] for k in fps])


if __name__ == "__main__":
    main(*sys.argv[1:3])
