"""Does the semantic round's gain carry over from Kimina's drafts to Goedel's?

Kimina was trained on ProofNet, Goedel shows no sign of it. For each semantic-round run: how often the judge
rejects a typechecked statement, how often BEq+ accepts the rejected ones before and after the revision, and the
gain. Then the gain on Kimina's drafts minus the gain on Goedel's, paired over problems and over the seeds both
have, also for the problems where no final Kimina statement copies the original ProofNet statement word for word
(near-copies are not caught). BEq+ misses many correct statements, so its rates are lower bounds. No Lean needed.

    python -m experiments.e3.critique_transfer results/e3/compact/*.jsonl.gz
"""

from __future__ import annotations

import argparse
from collections import defaultdict

import numpy as np

from pnv_data import load_problems, split_by_original

from ..e2.aggregate import bootstrap_ci, load_rows, sign_flip_test
from .analyze import flagged
from .critique_gain import body

PAIRS = [("kimina-7b>qwen3-8b+repair", "goedel-v2-8b>qwen3-8b+repair", "+sem"),
         ("kimina-7b+resample", "goedel-v2-8b+resample", "+sem")]


def correct(r: dict) -> bool:
    return bool(r.get("beq_plus"))


def gains(before: dict, after: dict, seeds: set) -> dict[str, float]:
    """Problem id -> mean change of BEq+ over its trajectories."""
    per = defaultdict(list)
    for key, b in before.items():
        a = after.get(key)
        if key[1] in seeds and a is not None and not flagged(a) and not flagged(b):
            per[key[0]].append(correct(a) - correct(b))
    return {i: float(np.mean(v)) for i, v in per.items()}


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("scored", nargs="+")
    args = ap.parse_args()

    split = split_by_original()
    subsets = {"all": set().union(*split.values()), **split}
    runs: dict = defaultdict(dict)
    for r in load_rows(args.scored):
        runs[r["model"]][r["id"], r["seed"], r["sample_idx"]] = r

    print("| run | problems | seeds | rejected, of typechecked | rejected: right before | rejected: right after | gain |\n"
          + "|" + "---|" * 7)
    for tag in sorted(t for t in runs if "+sem" in t):
        src = runs.get(tag.split("+sem")[0], {})
        for name, ids in subsets.items():
            keys = [k for k, a in runs[tag].items() if k[0] in ids and k in src and not flagged(a) and not flagged(src[k])]
            judged = [k for k in keys if runs[tag][k].get("judge_verdict") in ("FAITHFUL", "UNFAITHFUL")]
            rejected = [k for k in judged if runs[tag][k]["judge_verdict"] == "UNFAITHFUL"]
            if not rejected:
                continue
            pre = np.mean([correct(src[k]) for k in rejected])
            post = np.mean([correct(runs[tag][k]) for k in rejected])
            gain = np.mean([correct(runs[tag][k]) - correct(src[k]) for k in keys])
            print(f"| {tag} | {name} | {len({k[1] for k in keys})} | {len(rejected) / len(judged):.1%} "
                  f"| {pre:.1%} | {post:.1%} | {gain:+.1%} |")

    original = {k: body(p.references["proofnet"]) for k, p in load_problems().items()}
    copied = {k[0] for kim, _, _ in PAIRS for k, r in runs[kim].items() if body(r.get("prediction")) == original[k[0]]}
    subsets |= {"Kimina copies the original": subsets["all"] & copied, "Kimina never copies it": subsets["all"] - copied}
    print("\n| gain on Kimina's drafts minus gain on Goedel's | problems | seeds | Kimina | Goedel | difference "
          "| 95% CI | p |\n|" + "---|" * 8)
    for kim, goe, sem in PAIRS:
        if not all(t in runs for t in (kim, kim + sem, goe, goe + sem)):
            continue
        seeds = set.intersection(*({k[1] for k in runs[t]} for t in (kim, kim + sem, goe, goe + sem)))
        a, b = gains(runs[kim], runs[kim + sem], seeds), gains(runs[goe], runs[goe + sem], seeds)
        for name, ids in subsets.items():
            both = sorted(ids & a.keys() & b.keys())
            x, y = np.array([a[i] for i in both]), np.array([b[i] for i in both])
            lo, hi = bootstrap_ci(x - y)
            print(f"| {kim.split('kimina-7b')[1].lstrip('>+')}{sem} | {name} ({len(both)}) | {len(seeds)} | {x.mean():+.1%} "
                  f"| {y.mean():+.1%} | {(x - y).mean():+.1%} | [{lo:+.1%}, {hi:+.1%}] | {sign_flip_test(x - y):.2g} |")


if __name__ == "__main__":
    main()
