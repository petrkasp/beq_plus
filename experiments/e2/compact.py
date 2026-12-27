"""Compact scored E2 files for the repo: drops raw_output and prompts, truncates Lean errors.

Keeps everything aggregate.py and error analysis need (~1-2 MB per file instead of tens of MB).
With --raw-sample N, also writes N random rows per model *with* raw_output to <out-dir>/raw_sample.jsonl,
for checking extraction by hand.

Example (on MetaCentrum, from the repo root):
    python -m experiments.e2.compact results/e2/scored/*.jsonl --out-dir results/e2/compact --raw-sample 40
"""

from __future__ import annotations

import argparse
import json
import random
from collections import defaultdict
from pathlib import Path

KEEP = ["id", "model", "seed", "sample_idx", "prediction", "typecheck", "beq_plus", "error", "lean_timeouts",
        "completion_tokens", "prompt_tokens", "finish_reason", "truncated", "model_opens", "n_aux_decls",
        "used_fence", "score_time_s", "scorer_rev"]
OPTIONAL = ["fold", "beq_plus_univ", "used_model_opens"]   # E4 rows; score.py options


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("scored", nargs="+")
    ap.add_argument("--out-dir", required=True)
    ap.add_argument("--raw-sample", type=int, default=0)
    ap.add_argument("--max-error-chars", type=int, default=400)
    args = ap.parse_args()

    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    pool = defaultdict(list)
    for p in args.scored:
        p = Path(p)
        if "_smoke" in p.name:
            continue
        latest = {}
        for line in p.read_text().splitlines():
            if line.strip():
                r = json.loads(line)
                latest[(r["id"], r["model"], r["seed"], r["sample_idx"])] = r
        with (out_dir / p.name).open("w") as f:
            for r in latest.values():
                c = {k: r.get(k) for k in KEEP} | {k: r[k] for k in OPTIONAL if k in r}
                c["typecheck_errors"] = [e[: args.max_error_chars] for e in (r.get("typecheck_errors") or [])[:3]]
                f.write(json.dumps(c, ensure_ascii=False) + "\n")
                pool[r["model"]].append(r)
        print(f"{p.name}: {len(latest)} rows")

    if args.raw_sample:
        rng = random.Random(0)
        with (out_dir / "raw_sample.jsonl").open("w") as f:
            for model, rows in sorted(pool.items()):
                for r in rng.sample(rows, min(args.raw_sample, len(rows))):
                    keep = {k: r.get(k) for k in KEEP + ["raw_output", "typecheck_errors"]}
                    f.write(json.dumps(keep, ensure_ascii=False) + "\n")


if __name__ == "__main__":
    main()
