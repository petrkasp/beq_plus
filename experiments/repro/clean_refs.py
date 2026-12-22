"""Do corrected references raise every model's score and widen the gap between models?

Tests the claim of the ProofNet-Verified paper (Table 4) on E2's samples, scored against both the original
ProofNet and ProofNet-Verified (files `<model>_s<seed>.jsonl[.gz]` of branch e1-refs-results).

Only problems whose original reference can be scored count (353; 14 are `instance`s), and only samples with a
clean verdict against both references, so both columns rest on the same samples. @1 is the mean over a problem's
samples; @8 is "any of the 8 samples of a seed", averaged over seeds. Intervals: 95% bootstrap over problems.

    python -m experiments.repro.clean_refs --scored DIR [--out summary.md]
"""

from __future__ import annotations

import argparse
import glob
import gzip
import json
import os
from collections import Counter, defaultdict
from itertools import combinations

import numpy as np

from experiments.e1.analyze import verdicts
from pnv_data import load_problems

REFS = ("proofnet", "pnv")


def load(scored: str) -> dict[tuple, dict]:
    rows = {}
    for path in sorted(glob.glob(os.path.join(scored, "*.jsonl*"))):
        with (gzip.open if path.endswith(".gz") else open)(path, "rt", encoding="utf-8") as f:
            for line in f:
                r = json.loads(line)
                rows[r["model"], r["seed"], r["id"], r["sample_idx"]] = r  # the last row per sample wins
    return rows


def ci(x: np.ndarray, boot: np.ndarray) -> str:
    """Mean of x over problems (NaN = no usable sample) with a bootstrap interval, in points."""
    lo, hi = np.percentile(np.nanmean(x[boot], axis=1), [2.5, 97.5])
    return f"{100 * np.nanmean(x):+.1f} [{100 * lo:+.1f}, {100 * hi:+.1f}]"


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--scored", required=True)
    ap.add_argument("--out")
    args = ap.parse_args()

    problems = load_problems()
    rows = load(args.scored)
    # A sample without a prediction gets False without its reference being checked, so it says nothing here.
    checked = [r for r in rows.values() if r.get("error") != "no_prediction"]
    scorable = sorted({r["id"] for r in checked if r.get("beq_plus_proofnet") is not None})
    mixed = {r["id"] for r in checked if r.get("typecheck") is not None and r.get("beq_plus_proofnet") is None
             and "proofnet" not in (r.get("flagged_refs") or [])} & set(scorable)
    if mixed:
        print(f"WARNING: reference scorable in some rows only: {sorted(mixed)}")
    index = {p: i for i, p in enumerate(scorable)}
    faithful = np.array([problems[p].audit["proofnet"]["q2_faithfulness"] == "faithful" for p in scorable])

    cells: dict = defaultdict(lambda: defaultdict(list))  # (model, ref) -> (problem, seed) -> verdicts
    dropped, used = Counter(), Counter()
    seeds = defaultdict(set)
    for (model, seed, pid, _), r in rows.items():
        seeds[model].add(seed)
        if pid not in index:
            continue
        v = verdicts(r)
        if not all(isinstance(v[ref], bool) for ref in REFS):  # "flagged" etc. are strings
            dropped[model] += 1
            continue
        used[model] += 1
        for ref in REFS:
            cells[model, ref][index[pid], seed].append(v[ref])

    def score(model: str, ref: str, k: str) -> np.ndarray:
        per = defaultdict(list)
        for (i, _), vals in cells[model, ref].items():
            per[i].extend([any(vals)] if k == "@8" else vals)
        return np.array([np.mean(per[i]) if i in per else np.nan for i in range(len(scorable))])

    models = sorted(seeds, key=lambda m: -np.nanmean(score(m, "pnv", "@1")))
    out = [f"{len(scorable)} problems, {int(faithful.sum())} with a faithful original reference.", ""]
    out += ["| model | seeds | samples used | dropped (no clean verdict) |", "|---|---|---|---|"]
    out += [f"| {m} | {sorted(seeds[m])} | {used[m]} | {dropped[m]} |" for m in models]
    rng = np.random.default_rng(0)
    subsets = {"all": np.ones(len(scorable), bool), "faithful reference": faithful, "flawed reference": ~faithful}
    for k in ("@1", "@8"):
        for name, mask in subsets.items():
            n = int(mask.sum())
            boot = rng.integers(0, n, size=(10000, n))
            s = {(m, ref): score(m, ref, k)[mask] for m in models for ref in REFS}
            out += ["", f"### BEq+{k}, {name} ({n} problems)", "",
                    "| | ProofNet | ProofNet-Verified | change |", "|---|---|---|---|"]
            for m in models:
                a, b = s[m, "proofnet"], s[m, "pnv"]
                out.append(f"| {m} | {100 * np.nanmean(a):.1f} | {100 * np.nanmean(b):.1f} | {ci(b - a, boot)} |")
            for x, y in combinations(models, 2):
                a, b = (s[x, ref] - s[y, ref] for ref in REFS)
                out.append(f"| gap {x} - {y} | {100 * np.nanmean(a):+.1f} | {100 * np.nanmean(b):+.1f} | {ci(b - a, boot)} |")
    text = "\n".join(out) + "\n"
    print(text)
    if args.out:
        with open(args.out, "w", encoding="utf-8") as f:
            f.write(text)


if __name__ == "__main__":
    main()
