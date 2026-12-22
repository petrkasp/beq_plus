"""Do the E2 models reproduce ProofNet's original reference statements word for word?

Compares each E2 sample with the original ProofNet statement (Lean 4.28 port) and the corrected one, ignoring
the theorem name, comments, whitespace and the `:= by sorry` ending. A match with a *flawed* original that
differs from the corrected statement is the telling case: the informal text does not lead there. Also splits
E2's BEq+@1 against ProofNet-Verified by whether the original reference was faithful. No Lean needed.

    python -m experiments.repro.contamination --compact DIR     # results/e2/compact of branch e2-results
"""

from __future__ import annotations

import argparse
import glob
import json
import os
import re
from collections import defaultdict

import numpy as np

from experiments.e2.aggregate import is_flagged, sign_flip_test
from pnv_data import load_problems


def body(statement: str) -> str:
    s = re.sub(r"--.*", "", statement or "")
    s = re.sub(r":=\s*(by)?\s*(sorry)?\s*$", "", s.strip())
    s = re.sub(r"^.*?\b(theorem|lemma|instance|def)\s+\S+", "", s, flags=re.S)
    return re.sub(r"\s+", "", s)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--compact", required=True)
    args = ap.parse_args()

    problems = load_problems()
    orig = {k: body(p.references["proofnet"]) for k, p in problems.items()}
    pnv = {k: body(p.references["pnv"]) for k, p in problems.items()}
    label = {k: p.audit["proofnet"]["q2_faithfulness"] for k, p in problems.items()}
    faithful = sorted(k for k in problems if label[k] == "faithful")
    flawed = sorted(k for k in problems if label[k] != "faithful")
    changed = {k for k in flawed if orig[k] != pnv[k]}

    rows = {}
    for path in sorted(glob.glob(os.path.join(args.compact, "*.jsonl"))):
        with open(path, encoding="utf-8") as f:
            for line in f:
                r = json.loads(line)
                rows[r["model"], r["seed"], r["id"], r["sample_idx"]] = r
    by_model = defaultdict(list)
    for r in rows.values():
        by_model[r["model"]].append((r, body(r["prediction"])))

    print(f"{len(problems)} problems: {len(faithful)} faithful, {len(flawed)} flawed originals "
          f"({len(changed)} of those with a different corrected text)\n")
    print("Word-for-word matches, as samples (problems)\n")
    print("| model | samples | = original, all problems | = original, flawed | = corrected, flawed |\n|---|---|---|---|---|")
    exact = {}
    for m, rs in by_model.items():
        def cell(ref, ids):
            hit = [r["id"] for r, b in rs if r["id"] in ids and b == ref[r["id"]]]
            n = sum(r["id"] in ids for r, _ in rs)
            return f"{len(hit)} = {100 * len(hit) / n:.1f}% ({len(set(hit))})"
        exact[m] = {r["id"] for r, b in rs if b == orig[r["id"]]}
        print(f"| {m} | {len(rs)} | {cell(orig, set(problems))} | {cell(orig, changed)} | {cell(pnv, changed)} |")

    score = {}
    for m, rs in by_model.items():
        per = defaultdict(list)
        for r, _ in rs:
            if not is_flagged(r):
                per[r["id"]].append(bool(r["beq_plus"]))
        score[m] = {k: np.mean(v) for k, v in per.items()}
    never = sorted(set(problems) - exact.get("kimina-7b", set()))
    subsets = {"all": sorted(problems), "faithful original": faithful, "flawed original": flawed,
               "Kimina never copies the original": never}
    models = list(by_model)
    print("\nBEq+@1 against ProofNet-Verified (E2 verdicts)\n")
    print("| problems | n | " + " | ".join(models) + " | kimina - goedel | p |\n" + "|---" * (len(models) + 4) + "|")
    for name, ids in subsets.items():
        d = np.array([score["kimina-7b"][k] - score["goedel-v2-8b"][k] for k in ids
                      if k in score["kimina-7b"] and k in score["goedel-v2-8b"]])
        cells = [f"{100 * np.mean([score[m][k] for k in ids if k in score[m]]):.1f}" for m in models]
        print(f"| {name} | {len(ids)} | " + " | ".join(cells) + f" | {100 * d.mean():+.1f} | {sign_flip_test(d):.4f} |")


if __name__ == "__main__":
    main()
