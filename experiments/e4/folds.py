"""Cross-fitting splits of ProofNet-Verified, stratified by textbook.

Fold k's playbook is learned on the other folds' problems (split again into train / val, val
picks the best playbook snapshot) and evaluated on fold k only. Concatenating the folds' test
predictions gives one score on all 367 problems in which no problem was seen while learning.

Writes/reads a JSON file {name: fold} so the split is fixed once and stored with the results.

    python -m experiments.e4.folds --out experiments/e4/folds.json
"""

from __future__ import annotations

import argparse
import json
import random
from collections import defaultdict
from pathlib import Path

DATASET = "data/proofnet_verified/proofnet-verified-4.28.jsonl"


def make_folds(rows: list[dict], n_folds: int = 2, seed: int = 0) -> dict[str, int]:
    by_book = defaultdict(list)
    for r in rows:
        by_book[r.get("textbook") or r["name"].split("_")[0]].append(r["name"])
    rng = random.Random(seed)
    folds, offset = {}, 0
    for book in sorted(by_book):
        names = sorted(by_book[book])
        rng.shuffle(names)
        for i, n in enumerate(names):
            folds[n] = (i + offset) % n_folds
        offset += len(names)  # alternate which fold gets the odd one out
    return folds


def split_train_val(names: list[str], val_frac: float, seed: int = 0) -> tuple[list[str], list[str]]:
    """Stratified by textbook prefix; deterministic."""
    by_book = defaultdict(list)
    for n in sorted(names):
        by_book[n.split("_")[0]].append(n)
    rng = random.Random(seed + 1)
    train, val = [], []
    carry = 0.0
    for book in sorted(by_book):
        xs = by_book[book]
        rng.shuffle(xs)
        carry += len(xs) * val_frac
        k = int(round(carry))
        carry -= k
        val += xs[:k]
        train += xs[k:]
    return train, val


def load_folds(path: str | Path) -> dict[str, int]:
    return {k: int(v) for k, v in json.loads(Path(path).read_text()).items()}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dataset", default=DATASET)
    ap.add_argument("--n-folds", type=int, default=2)
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    rows = [json.loads(l) for l in Path(a.dataset).read_text().splitlines() if l.strip()]
    folds = make_folds(rows, a.n_folds, a.seed)
    Path(a.out).write_text(json.dumps(dict(sorted(folds.items())), indent=1))
    sizes = defaultdict(int)
    for f in folds.values():
        sizes[f] += 1
    print(dict(sizes))


if __name__ == "__main__":
    main()
