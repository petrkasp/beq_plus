"""Draw the blind sample for the gold labels and write it as a sheet without model names or verdicts.

Strata are (model, strict BEq+ verdict) over the samples that typecheck. Each stratum is sampled systematically
after sorting by problem, so every sample in it has the same chance and problems are spread out. Rows of
ProofNetVerif with human labels are mixed in as a check of the labeller.

Outputs: data/gold/items.jsonl (what the labeller sees) and data/gold/key.jsonl (models and verdicts; not to be
opened before the labels are committed).

  python -m experiments.gold.sample --scored <e2 and e5 compact files> --pnverif test.parquet \\
      --pnverif-scored results/pnverif_v4.28.0_simpfix.jsonl
"""

from __future__ import annotations

import argparse
import json
import random
import re
from collections import Counter, defaultdict
from pathlib import Path

from experiments.e2.aggregate import is_flagged, load_rows
from pnv_data import load_problems

# model -> (samples rejected by strict BEq+, samples accepted)
SIZES = {
    "goedel-v2-8b": (60, 30),
    "qwen3-8b-e5a": (60, 30),
    "kimina-7b": (40, 20),
    "qwen3-8b-nothink": (25, 10),
}
N_HUMAN = 20  # per human label


def anonymise(statement: str) -> str:
    """Neutral theorem name, no comments, no proof stub: nothing that tells models apart except the statement."""
    s = re.sub(r"/-.*?-/", "", statement, flags=re.S)
    s = re.sub(r"--.*", "", s)
    s = re.sub(r":=\s*(by)?\s*(sorry)?\s*$", "", s.strip()).strip()
    s = re.sub(r"\b(theorem|lemma)\s+\S+", "theorem X", s, count=1)
    return "\n".join(line.rstrip() for line in s.splitlines() if line.strip())


def systematic(rows: list, n: int, rng: random.Random) -> list:
    step = len(rows) / n
    start = rng.random() * step
    return [rows[int(start + i * step)] for i in range(n)]


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--scored", nargs="+", required=True)
    ap.add_argument("--pnverif", required=True, help="ProofNetVerif parquet file (test split)")
    ap.add_argument("--pnverif-scored", required=True, help="to keep only pairs that typecheck on Lean 4.28")
    ap.add_argument("--seed", type=int, default=20261227)
    ap.add_argument("--out", default="data/gold")
    args = ap.parse_args()
    rng = random.Random(args.seed)
    problems = load_problems()

    strata = defaultdict(list)
    for r in load_rows(args.scored):
        if r["model"] in SIZES and r["typecheck"] and not is_flagged(r):
            strata[(r["model"], bool(r["beq_plus"]))].append(r)

    items: dict = {}
    for (model, verdict), rows in sorted(strata.items()):
        rng.shuffle(rows)
        rows.sort(key=lambda r: r["id"])  # stable: random order within a problem
        n = SIZES[model][verdict]
        for r in systematic(rows, n, rng):
            p = problems[r["id"]]
            context = re.sub(r"^import .*\n?", "", p.src_header, flags=re.M).strip()
            statement = anonymise(r["prediction"])
            item = items.setdefault(
                (r["id"], " ".join(statement.split())),
                {"problem": r["id"], "informal": p.informal_stmt, "context": context, "statement": statement, "draws": []},
            )
            item["draws"].append({"model": model, "seed": r["seed"], "sample_idx": r["sample_idx"], "beq_plus": verdict,
                                  "stratum_size": len(rows), "stratum_n": n})

    import pandas as pd

    human = pd.read_parquet(args.pnverif).to_dict("records")
    scored = [json.loads(line) for line in open(args.pnverif_scored)]
    scored = {(r["id"], r["row"]): r for r in scored}
    offset = max(row for _, row in scored) + 1 - len(human)  # rows are numbered over valid + test
    pools = defaultdict(list)
    for i, h in enumerate(human):
        s = scored.get((h["id"], i + offset))
        if s and s["pred_typechecks"] and s["ref_typechecks"]:
            assert s["correct"] == bool(h["correct"])
            pools[bool(h["correct"])].append((i + offset, h, s))
    for label, pool in sorted(pools.items()):
        for row, h, s in rng.sample(pool, N_HUMAN):
            statement = anonymise(h["lean4_prediction"])
            context = re.sub(r"^import .*\n?", "", h["lean4_src_header"], flags=re.M).strip()
            item = items.setdefault(
                (h["id"], " ".join(statement.split())),
                {"problem": h["id"], "informal": h["nl_statement"], "context": context, "statement": statement, "draws": []},
            )
            item["draws"].append({"model": "pnverif", "row": row, "human_correct": label, "beq_plus": s["beq_plus"]})

    # Random problem order; statements of one problem stay together so that they get the same standard.
    by_problem = defaultdict(list)
    for item in items.values():
        by_problem[re.sub(r"\W", "_", item["problem"])].append(item)
    order = sorted(by_problem)
    rng.shuffle(order)
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    n = 0
    with open(out / "items.jsonl", "w") as fi, open(out / "key.jsonl", "w") as fk:
        for name in order:
            rng.shuffle(by_problem[name])
            for item in by_problem[name]:
                n += 1
                draws = item.pop("draws")
                fi.write(json.dumps({"item": n, **item}, ensure_ascii=False) + "\n")
                fk.write(json.dumps({"item": n, "problem": item["problem"], "draws": draws}) + "\n")
    print(f"{n} items on {len(order)} problems;", dict(Counter({k: len(v) for k, v in strata.items()})))


if __name__ == "__main__":
    main()
