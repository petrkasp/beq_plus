"""How much of the critique turn's BEq+ gain only undoes statements Kimina copied from ProofNet?

Kimina-Autoformalizer was trained on ProofNet's original statements. Counts, per semantic-round run and per
faithful/flawed original, the trajectories the round turned right or wrong, and how many of those started from
a word-for-word copy of the original statement (up to theorem name, comments and whitespace; near-copies are
not caught, so the copied share is a lower bound). No Lean needed.

    python -m experiments.e3.critique_gain results/e3/compact/*.jsonl.gz
"""

from __future__ import annotations

import argparse
import re
from collections import defaultdict

from pnv_data import load_problems, split_by_original

from ..e2.aggregate import load_rows
from .analyze import flagged


def body(statement: str | None) -> str:
    s = re.sub(r"--.*", "", statement or "")
    s = re.sub(r":=\s*(by)?\s*(sorry)?\s*$", "", s.strip())
    s = re.sub(r"^.*?\b(theorem|lemma|instance|def)\s+\S+", "", s, flags=re.S)
    return re.sub(r"\s+", "", s)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("scored", nargs="+")
    args = ap.parse_args()

    problems = load_problems()
    original = {k: body(p.references["proofnet"]) for k, p in problems.items()}
    subsets = {"all": set(problems), **split_by_original(problems)}
    runs: dict = defaultdict(dict)
    for r in load_rows(args.scored):
        runs[r["model"]][r["id"], r["seed"], r["sample_idx"]] = r

    print("| source of the critique turn | problems | trajectories | copies | wrong to right (from copies) "
          "| right to wrong (from copies) | net gain | net gain without copies |\n|" + "---|" * 8)
    for model in sorted(runs):
        if model + "+sem" not in runs:
            continue
        for name, ids in subsets.items():
            n = copies = 0
            up, down = [], []   # one bool per flipped trajectory: did it start from a copy?
            for key, before in runs[model].items():
                after = runs[model + "+sem"].get(key)
                if key[0] not in ids or after is None or flagged(before) or flagged(after):
                    continue
                copy = body(before.get("prediction")) == original[key[0]]
                n += 1
                copies += copy
                if bool(after.get("beq_plus")) != bool(before.get("beq_plus")):
                    (up if after.get("beq_plus") else down).append(copy)
            if n:
                net = (len(up) - len(down)) / n
                rest = (up.count(False) - down.count(False)) / n
                print(f"| {model} | {name} | {n} | {copies} | {len(up)} ({sum(up)}) | {len(down)} ({sum(down)}) "
                      f"| {net:+.1%} | {rest:+.1%} |")


if __name__ == "__main__":
    main()
