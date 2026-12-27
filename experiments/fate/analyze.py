"""Results on FATE: every model on the 220 problems of `fate_clean()`.

    python -m experiments.fate.analyze results/fate/scored/*.jsonl --out results/fate/summary

Writes <out>.md with
- the E2 table (TC@1, BEq+@1, BEq+@8, pairwise tests) twice: BEq+ with the universe retry, which is the headline number,
  and plain strict BEq+;
- BEq+@1 by FATE level (M textbook exercises, H harder ones, X research level);
- the copying check: how many samples equal the reference word for word (names, comments and spaces ignored). A model
  that saw FATE in training should stand out from the others, as Kimina does on ProofNet (22.8% against Goedel's 1.0%);
- samples that do not compile although the model wrote its own `open` lines. The benchmark's fixed header has no
  `open` for most problems and the protocol drops the model's own ones, so this is an upper bound on what that costs.
"""

from __future__ import annotations

import argparse
import re
from collections import defaultdict
from pathlib import Path

import numpy as np

from experiments.e2.aggregate import is_flagged, load_rows, summarize, to_markdown, use_verdict
from pnv_data import fate_clean, load_fate


def body(statement: str) -> str:
    """Statement without name, comments, whitespace and the `:= by sorry` ending (as in experiments/e5/analyze.py)."""
    s = re.sub(r"--.*", "", statement or "")
    s = re.sub(r":=\s*(by)?\s*(sorry)?\s*$", "", s.strip())
    s = re.sub(r"^.*?\b(theorem|lemma|instance|def)\s+\S+", "", s, flags=re.S)
    return re.sub(r"\s+", "", s)


def by_level(rows: list[dict], ids: set[str]) -> list[str]:
    score: dict = defaultdict(lambda: defaultdict(list))
    for r in rows:
        if not is_flagged(r):
            score[r["model"]][r["id"]].append(bool(r["beq_plus"]))
    levels = {lv: sorted(i for i in ids if i.startswith(f"FATE_{lv}_")) for lv in "MHX"}
    lines = ["| model | " + " | ".join(f"{lv} ({len(v)})" for lv, v in levels.items()) + " |", "|---|---|---|---|"]
    for m in sorted(score):
        cells = []
        for v in levels.values():
            x = [np.mean(score[m][i]) for i in v if i in score[m]]
            cells.append(f"{100 * np.mean(x):.1f}" if x else "–")
        lines.append(f"| {m} | " + " | ".join(cells) + " |")
    return lines


def copies_and_opens(rows: list[dict]) -> list[str]:
    ref = {k: body(p.references["pnv"]) for k, p in load_fate().items()}
    n, failed, opens = defaultdict(int), defaultdict(int), defaultdict(int)
    copied = defaultdict(list)
    for r in rows:
        m = r["model"]
        n[m] += 1
        if r.get("prediction") and body(r["prediction"]) == ref[r["id"]]:
            copied[m].append(r["id"])
        if not r.get("typecheck") and not is_flagged(r):
            failed[m] += 1
            opens[m] += bool(r.get("model_opens"))
    lines = ["| model | samples equal to the reference | problems | samples that don't compile | of these with own `open` |",
             "|---|---|---|---|---|"]
    for m in sorted(n):
        lines.append(f"| {m} | {100 * len(copied[m]) / n[m]:.1f}% | {len(set(copied[m]))} | "
                     f"{100 * failed[m] / n[m]:.1f}% | {100 * opens[m] / n[m]:.1f}% |")
    return lines


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("scored", nargs="+")
    ap.add_argument("--out", required=True, help="output prefix")
    ap.add_argument("--ks", type=int, nargs="+", default=[1, 8])
    ap.add_argument("--all", action="store_true", help="all 309 problems instead of the clean 220")
    args = ap.parse_args()

    ids = set(load_fate()) if args.all else fate_clean()
    plain = [r for r in load_rows(args.scored) if r["id"] in ids]
    univ = use_verdict(plain, "beq_plus_univ")
    got = defaultdict(set)
    for r in plain:
        got[(r["model"], r["seed"])].add(r["id"])
    lines = [f"# FATE, {len(ids)} problems", ""]
    lines += [f"**INCOMPLETE: {m} seed {s} has {len(v)} of {len(ids)} problems.**\n" for (m, s), v in sorted(got.items())
              if len(v) < len(ids)]
    for title, rows in (("BEq+ with the universe retry (headline)", univ), ("Plain strict BEq+", plain)):
        lines += [f"## {title}", "", to_markdown(summarize(rows, args.ks, len(ids)), args.ks)]
    lines += ["## BEq+@1 by level, with the universe retry", "", *by_level(univ, ids), "",
              "## Copying and `open` lines", "", *copies_and_opens(plain), ""]
    Path(args.out).parent.mkdir(parents=True, exist_ok=True)
    Path(args.out + ".md").write_text("\n".join(lines))
    print("\n".join(lines))


if __name__ == "__main__":
    main()
