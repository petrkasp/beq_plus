"""E4 results: playbook runs vs. the E2 baseline (same model, same prompt without a playbook).

Takes scored E4 files (one or both folds; rows carry `fold`) and the scored E2 files of the
baseline model, restricts the baseline to the problems the E4 rows cover, and runs E2's
aggregation (BEq+@1/@8 over seeds, paired bootstrap CI and sign-flip test over problems).
With both folds the comparison is over all 367 problems (cross-fitted: every problem is
scored with a playbook that never saw it).

    python -m experiments.e4.analyze results/e4/scored/*.jsonl \
        --baseline results/e2/compact/kimina-7b_s*.jsonl --out results/e4/summary
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from pnv_data import split_by_original

from ..e2.aggregate import load_rows, summarize, to_markdown


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("scored", nargs="+")
    ap.add_argument("--baseline", nargs="+", required=True, help="E2 scored files of the same model")
    ap.add_argument("--baseline-model", default=None, help="model field to keep from --baseline (default: all)")
    ap.add_argument("--ks", type=int, nargs="+", default=[1, 8])
    ap.add_argument("--flagged", choices=["exclude", "fail"], default="exclude")
    ap.add_argument("--out", required=True)
    a = ap.parse_args()

    rows = load_rows([p for p in a.scored if "_smoke" not in Path(p).name])
    ids = {r["id"] for r in rows}
    base = [r for r in load_rows(a.baseline) if r["id"] in ids
            and (a.baseline_model is None or r["model"] == a.baseline_model)]
    summary = summarize(rows + base, a.ks, len(ids), None, a.flagged)
    summary["folds"] = sorted({r.get("fold") for r in rows if r.get("fold") is not None})
    md = f"Problems: {len(ids)} (folds {summary['folds']})\n\n" + to_markdown(summary, a.ks)
    # Kimina was trained on ProofNet's original statements (see split_by_original), so also show both parts.
    summary["parts"] = {}
    parts = {f"Problems with a {name} ProofNet statement": keep & ids for name, keep in split_by_original().items()}
    for f in summary["folds"]:   # each fold has its own playbook
        parts[f"Fold {f}"] = {r["id"] for r in rows if r.get("fold") == f}
    for name, keep in parts.items():
        if keep:
            part = summarize([r for r in rows + base if r["id"] in keep], a.ks, len(keep), None, a.flagged)
            summary["parts"][name] = part
            md += f"\n## {name} ({len(keep)})\n\n" + to_markdown(part, a.ks)
    Path(a.out + ".json").write_text(json.dumps(summary, indent=2))
    Path(a.out + ".md").write_text(md)
    print(md)


if __name__ == "__main__":
    main()
