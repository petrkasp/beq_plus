"""Second batch for the labeller check: 60 more ProofNetVerif pairs (30 per human label), problems shuffled.

Adds data/gold/items_human.jsonl and data/gold/key_human.jsonl, in the format of sample.py. Pairs of the first batch are
left out. Same rule as before: the key is opened only after the labels are committed.

  python -m experiments.gold.sample_human --pnverif test.parquet --pnverif-scored results/pnverif_v4.28.0_simpfix.jsonl
"""

from __future__ import annotations

import argparse
import json
import random
import re
from collections import defaultdict
from pathlib import Path

import pandas as pd

from experiments.gold.sample import anonymise

N = 30  # per human label


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--pnverif", required=True)
    ap.add_argument("--pnverif-scored", required=True)
    ap.add_argument("--seed", type=int, default=20261228)
    ap.add_argument("--data", default="data/gold")
    args = ap.parse_args()
    data, rng = Path(args.data), random.Random(args.seed)
    first = [json.loads(line) for line in open(data / "items.jsonl")]
    seen = {(re.sub(r"\W", "_", r["problem"]), " ".join(r["statement"].split())) for r in first}

    human = pd.read_parquet(args.pnverif).to_dict("records")
    scored = {r["row"]: r for r in map(json.loads, open(args.pnverif_scored))}
    offset = max(scored) + 1 - len(human)  # rows are numbered over valid + test
    pools = defaultdict(list)
    for i, h in enumerate(human):
        s = scored[i + offset]
        assert s["id"] == h["id"]
        statement = anonymise(h["lean4_prediction"])
        if s["pred_typechecks"] and s["ref_typechecks"] and (re.sub(r"\W", "_", h["id"]), " ".join(statement.split())) not in seen:
            pools[bool(h["correct"])].append((i + offset, h, s, statement))
    batch = [x for label in (False, True) for x in rng.sample(pools[label], N)]
    rng.shuffle(batch)
    with open(data / "items_human.jsonl", "w") as fi, open(data / "key_human.jsonl", "w") as fk:
        for n, (row, h, s, statement) in enumerate(batch, 1001):
            context = re.sub(r"^import .*\n?", "", h["lean4_src_header"], flags=re.M).strip()
            fi.write(json.dumps({"item": n, "problem": h["id"], "informal": h["nl_statement"], "context": context,
                                 "statement": statement}, ensure_ascii=False) + "\n")
            draw = {"model": "pnverif", "row": row, "human_correct": bool(h["correct"]), "beq_plus": s["beq_plus"]}
            fk.write(json.dumps({"item": n, "problem": h["id"], "draws": [draw]}) + "\n")


if __name__ == "__main__":
    main()
