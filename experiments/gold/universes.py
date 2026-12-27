"""Statements over `Type` against `Type*`: what strict BEq+ does, and what two fixes do, on the gold labels.

Variants, always with the strict guard:
  strict  the pair as it is
  star    `Type` binders rewritten to `Type*` in both statements
  zero    `Type*`, `Type _`, `Type u` rewritten to `Type` in both (the retry of PR 36 is strict or zero)

Pairs (data/gold):
  real      every labelled model output with a `Type` binder, against its reference
  ref_type  accepted outputs over `Type*`, with the reference changed to `Type` (the common case on FATE)
  out_type  the same outputs changed to `Type`, with the reference over `Type*`
  wrong     rejected outputs over `Type*` with label U: does `zero` accept any of them?
For the last three groups `star` gives back the original pair, so its verdict is known and not run again.

  python -m experiments.gold.universes --out results/gold/universes.jsonl --lean-project ~/lean428 --workers 2
"""

from __future__ import annotations

import argparse
import json
import random
import re
from collections import defaultdict
from pathlib import Path

from beq_plus import DEFAULT_TIMEOUT, beq_plus
from lean_env import add_lean_args, make_repl_config
from parallel import run_parallel
from pnv_data import load_problems

N_ACCEPTED, N_WRONG = 15, 20
TYPE0 = re.compile(r":\s*Type(?=\s*[)}\]])")
POLY = re.compile(r"\bType(\s*\*|\s+_|\s+[uvw](_?\d+)?\b)")


def star(s: str) -> str:
    return TYPE0.sub(": Type*", s)


def zero(s: str) -> str:
    return POLY.sub("Type", s)


def build(data: Path) -> list[dict]:
    def read(name):
        return [json.loads(line) for line in open(data / name)]

    labels = {r["item"]: r["label"] for r in read("labels.jsonl")}
    verdict = {k["item"]: d["beq_plus"] for k in read("key.jsonl") for d in k["draws"] if d["model"] != "pnverif"}
    problems, rng, tasks = load_problems(), random.Random(0), []
    groups = defaultdict(list)
    for r in read("items.jsonl"):
        if r["item"] not in verdict:
            continue
        p, out = problems[r["problem"]], r["statement"].replace("theorem X", "theorem pred", 1) + " := by sorry"
        pair = {"item": r["item"], "label": labels[r["item"]], "header": p.src_header, "ref": p.formal_stmt, "out": out}
        if TYPE0.search(out):
            groups["real"].append(pair)
        elif POLY.search(out) and POLY.search(p.formal_stmt):
            if verdict[r["item"]]:
                groups["accepted"].append(pair)
            elif labels[r["item"]] == "U":
                groups["wrong"].append(pair)

    def add(group, variant, x, ref, out):
        tasks.append({"key": f"{group}/{variant}/{x['item']}", "group": group, "variant": variant, "item": x["item"],
                      "label": x["label"], "header": x["header"], "ref": ref, "out": out})

    for x in groups["real"]:
        add("real", "strict", x, x["ref"], x["out"])
        add("real", "star", x, star(x["ref"]), star(x["out"]))
        add("real", "zero", x, zero(x["ref"]), zero(x["out"]))
    for x in rng.sample(groups["accepted"], N_ACCEPTED):
        add("ref_type", "strict", x, zero(x["ref"]), x["out"])
        add("out_type", "strict", x, x["ref"], zero(x["out"]))
        add("both_type", "zero", x, zero(x["ref"]), zero(x["out"]))
    for x in rng.sample(groups["wrong"], N_WRONG):
        add("wrong", "zero", x, zero(x["ref"]), zero(x["out"]))
    return tasks


def score(server, t: dict) -> dict:
    ok = beq_plus(t["ref"], t["out"], t["header"], server, DEFAULT_TIMEOUT, guard="all")
    return {k: t[k] for k in ("key", "group", "variant", "item", "label")} | {"beq_plus": bool(ok)}


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--data", default="data/gold")
    ap.add_argument("--out", required=True)
    ap.add_argument("--workers", type=int, default=2)
    add_lean_args(ap)
    args = ap.parse_args()
    out = Path(args.out)
    done = {json.loads(line)["key"] for line in open(out)} if out.exists() else set()
    tasks = [t for t in build(Path(args.data)) if t["key"] not in done]
    print(len(done), "done,", len(tasks), "to do")
    config = make_repl_config(args.lean_version, args.lean_project, args.memory_limit_mb)
    run_parallel(config, score, tasks, args.out, args.workers, desc="universes", warmup_cmd="import Mathlib")
    counts = defaultdict(lambda: [0, 0])
    for r in map(json.loads, open(out)):
        c = counts[(r["group"], r["variant"], "right" if r["label"] in "FG" else "wrong")]
        c[0] += r["beq_plus"]
        c[1] += 1
    for k, (a, n) in sorted(counts.items()):
        print(*k, f"accepted {a} of {n}")


if __name__ == "__main__":
    main()
