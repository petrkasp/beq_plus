"""BEq+ variants on the Human Equivalence benchmark (Liu et al. 2025; 200 RAutoformalizer/o1 predictions on ProofNet).

Per-row, resumable output, same BEq+ options as run_proofnetverif.py. Run it on Lean 4.8 (the statements are written for
Lean 4.7-era Mathlib; many no longer typecheck on 4.28):

    ./setup_lean_project.sh ~/lean48 v4.8.0
    python -m experiments.metric.human_equivalence --lean-project ~/lean48 --guard all --out results/metric/he_v4.8.0_all.jsonl
    python -m experiments.metric.human_equivalence --lean-project ~/lean48 --guard necessity --normalize-universes \
        --out results/metric/he_v4.8.0_necessity_univ.jsonl
"""

from __future__ import annotations

import argparse
import json
import os
import time

from beq_plus import DEFAULT_GUARD, DEFAULT_TIMEOUT, GUARDS, beq_plus
from lean_env import add_lean_args, make_repl_config
from parallel import read_done_keys, run_parallel
from score import typecheck

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
SETS = ("rautoformalizer-generated", "o1-generated")


def load_rows() -> list[dict]:
    with open(os.path.join(ROOT, "data", "proofnet", "benchmark.jsonl"), encoding="utf-8") as f:
        proofnet = {p["full_name"]: p for p in map(json.loads, f)}
    rows = []
    for s in SETS:
        d = os.path.join(ROOT, "data", "human_equivalence", s)
        with open(os.path.join(d, "autoformalization.json"), encoding="utf-8") as f:
            preds = json.load(f)
        with open(os.path.join(d, "labels.json"), encoding="utf-8") as f:
            labels = json.load(f)
        for name, cands in preds.items():
            pred = cands[0]["formal_stmt_pred"]
            rows.append({
                "key": f"{s}/{name}", "set": s, "name": name, "header": proofnet[name]["header"],
                "reference": proofnet[name]["formal_stmt"], "prediction": pred, "correct": bool(labels[pred]),
            })
    return rows


def score_one(server, task: dict) -> dict:
    r, t = task["row"], task["timeout"]
    steps: list[str] = []
    t0 = time.time()
    ref_ok, _, _ = typecheck(server, r["header"], r["reference"], t)
    pred_ok, _, _ = typecheck(server, r["header"], r["prediction"], t)
    ok = beq_plus(r["reference"], r["prediction"], r["header"], server, t, guard=task["guard"], trace=steps,
                  extra_tactics=tuple(task["extra_tactics"]), normalize_universes=task["normalize_universes"])
    return {"key": r["key"], "set": r["set"], "name": r["name"], "correct": r["correct"], "beq_plus": bool(ok),
            "ref_typechecks": ref_ok, "pred_typechecks": pred_ok, "steps": steps, "guard": task["guard"],
            "extra_tactics": task["extra_tactics"], "normalize_universes": task["normalize_universes"],
            "time_s": round(time.time() - t0, 2)}


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", required=True)
    ap.add_argument("--workers", type=int, default=3)
    ap.add_argument("--timeout", type=int, default=DEFAULT_TIMEOUT)
    ap.add_argument("--guard", choices=GUARDS, default=DEFAULT_GUARD)
    ap.add_argument("--extra-tactics", nargs="*", default=[])
    ap.add_argument("--normalize-universes", action="store_true")
    add_lean_args(ap)
    args = ap.parse_args()

    rows = load_rows()
    done = read_done_keys(args.out, lambda r: r["key"])
    todo = [r for r in rows if r["key"] not in done]
    print(f"{len(rows)} rows, {len(todo)} to score")
    if todo:
        config = make_repl_config(args.lean_version, args.lean_project, args.memory_limit_mb)
        tasks = [{"row": r, "timeout": args.timeout, "guard": args.guard, "extra_tactics": args.extra_tactics,
                  "normalize_universes": args.normalize_universes} for r in todo]
        run_parallel(config, score_one, tasks, args.out, args.workers, desc="HumanEquivalence")
    with open(args.out, encoding="utf-8") as f:
        scored = [json.loads(line) for line in f if line.strip()]
    for s in (*SETS, None):
        sub = [r for r in scored if s is None or r["set"] == s]
        tp = sum(r["correct"] and r["beq_plus"] for r in sub)
        fp = sum(not r["correct"] and r["beq_plus"] for r in sub)
        fn = sum(r["correct"] and not r["beq_plus"] for r in sub)
        p = tp / (tp + fp) if tp + fp else 0.0
        rec = tp / (tp + fn) if tp + fn else 0.0
        print(f"{s or 'all':28s} n={len(sub):3d} TP={tp} FP={fp} FN={fn} P={100*p:.2f} R={100*rec:.2f}")


if __name__ == "__main__":
    main()
