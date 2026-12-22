"""Compact scored E3 files for the repo: what analyze.py needs plus the final statement, gzipped.

Drops prompts, raw outputs, Lean messages and the statements of earlier turns.

    python -m experiments.e3.compact results/e3/scored/*.jsonl --out-dir results/e3/compact
"""

from __future__ import annotations

import argparse
import gzip
import json
from pathlib import Path

from ..e2.aggregate import load_rows

KEEP = ["id", "model", "seed", "sample_idx", "prediction", "typecheck", "beq_plus", "error", "loop_error",
        "semantic_error", "max_turns", "n_turns", "stop_turn", "semantic", "semantic_changed", "judge_verdict",
        "judge_completion_tokens", "judge_prompt_tokens", "scorer_rev"]
KEEP_TURN = ["source", "completion_tokens", "prompt_tokens"]


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("scored", nargs="+")
    ap.add_argument("--out-dir", required=True)
    args = ap.parse_args()
    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    for p in map(Path, args.scored):
        rows = load_rows([p])
        with gzip.open(out_dir / (p.name + ".gz"), "wt", encoding="utf-8") as f:
            for r in rows:
                c = {k: r[k] for k in KEEP if r.get(k) is not None}
                c["turns"] = [{k: t[k] for k in KEEP_TURN if t.get(k) is not None} for t in r.get("turns") or []]
                f.write(json.dumps(c, ensure_ascii=False) + "\n")
        print(f"{p.name}: {len(rows)} rows")


if __name__ == "__main__":
    main()
