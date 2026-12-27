"""E5a result tables: E2-style comparison plus the split by quality of the original ProofNet reference.

Kimina-Autoformalizer was trained on the original ProofNet pairs (arXiv 2504.11354, App. C.2.1), so its scores
are inflated where the original reference is faithful and deflated where it is flawed. The split and the
word-for-word match rate make that visible, and check that E5a itself does not reproduce references.

Scored files are read in the given order and a later row for the same sample replaces an earlier one, so give
re-check files last:

  python -m experiments.e5.analyze --out results/e5/summary --train data/e5/train.jsonl.gz \\
      e2/compact/*.shard*.jsonl e5/compact/qwen3-8b-*_s?.jsonl e5/recheck_compact/*.jsonl
"""

from __future__ import annotations

import argparse
import gzip
import json
import re
import subprocess
import sys
from collections import defaultdict

import numpy as np

from experiments.e2.aggregate import is_flagged, load_rows, sign_flip_test, use_verdict
from pnv_data import load_problems

E5A = "qwen3-8b-e5a"


def body(statement: str) -> str:
    """Statement without theorem name, comments, whitespace and the `:= by sorry` ending."""
    s = re.sub(r"--.*", "", statement or "")
    s = re.sub(r":=\s*(by)?\s*(sorry)?\s*$", "", s.strip())
    s = re.sub(r"^.*?\b(theorem|lemma|instance|def)\s+\S+", "", s, flags=re.S)
    return re.sub(r"\s+", "", s)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("scored", nargs="+")
    ap.add_argument("--out", required=True, help="output prefix")
    ap.add_argument("--verdict", choices=["beq_plus", "beq_plus_univ"], default="beq_plus_univ", help="as in aggregate.py")
    ap.add_argument("--train", default=None, help="training file, to check for exact reference statements")
    args = ap.parse_args()

    subprocess.run([sys.executable, "-m", "experiments.e2.aggregate", *args.scored, "--ks", "1", "8", "--verdict", args.verdict, "--out", args.out],
                   check=True, stdout=subprocess.DEVNULL)
    problems = load_problems()
    orig = {k: body(p.references["proofnet"]) for k, p in problems.items()}
    pnv = {k: body(p.references["pnv"]) for k, p in problems.items()}
    faithful = [k for k, p in problems.items() if p.audit["proofnet"]["q2_faithfulness"] == "faithful"]
    flawed = [k for k in problems if k not in set(faithful)]

    verdicts: dict = defaultdict(lambda: defaultdict(list))
    n, copies, solved = defaultdict(int), defaultdict(list), defaultdict(set)
    for r in use_verdict(load_rows(args.scored), args.verdict):
        n[r["model"]] += 1
        if body(r["prediction"]) == orig[r["id"]]:
            copies[r["model"]].append(r["id"])
        if not is_flagged(r):
            verdicts[r["model"]][r["id"]].append(bool(r["beq_plus"]))
            if r["beq_plus"]:
                solved[r["model"]].add(r["id"])
    score = {m: {k: float(np.mean(v)) for k, v in d.items()} for m, d in verdicts.items()}
    models = sorted(score)

    lines = ["", "## By quality of the original ProofNet reference (BEq+@1)", "",
             f"Faithful: {len(faithful)} problems, flawed: {len(flawed)}. Difference = model - {E5A} [95% CI], "
             "paired sign-flip p (uncorrected).", "",
             "| model | faithful | flawed | difference, faithful | difference, flawed |", "|---|---|---|---|---|"]
    rng = np.random.default_rng(0)
    for m in models:
        means, diffs = [], []
        for ids in (faithful, flawed):
            means.append(f"{100 * np.mean([score[m][k] for k in ids if k in score[m]]):.1f}")
            d = np.array([score[m][k] - score[E5A][k] for k in ids if k in score[m] and k in score[E5A]])
            lo, hi = np.percentile(d[rng.integers(0, len(d), (10000, len(d)))].mean(1), [2.5, 97.5]) * 100
            diffs.append("" if m == E5A else f"{100 * d.mean():+.1f} [{lo:+.1f}, {hi:+.1f}], p = {sign_flip_test(d):.4f}")
        lines.append(f"| {m} | {means[0]} | {means[1]} | {diffs[0]} | {diffs[1]} |")
    lines += ["", "## Word-for-word copies of the original reference, and problems solved", "",
              "| model | samples equal to the original | problems | solved at least once in 24 samples |", "|---|---|---|---|"]
    for m in models:
        lines.append(f"| {m} | {100 * len(copies[m]) / n[m]:.1f}% | {len(set(copies[m]))} | {len(solved[m])} |")
    if args.train:
        with gzip.open(args.train, "rt") as f:
            train = {body(json.loads(line)["formal_stmt"]) for line in f}
        lines += ["", f"Training statements equal to a reference (same normalization): ProofNet "
                      f"{sum(v in train for v in orig.values())}, ProofNet-Verified {sum(v in train for v in pnv.values())}."]
    with open(args.out + ".md", "a") as f:
        f.write("\n".join(lines) + "\n")
    print(open(args.out + ".md").read())


if __name__ == "__main__":
    main()
