"""Re-run BEq+ (or BEqL) on ProofNetVerif, in parallel, with per-row output.

ProofNetVerif (Poiroux et al. 2025) holds 3,752 (reference, prediction, correct) triples written for Lean 4.8-era
Mathlib. Running it on another Lean version measures how much the toolchain moves the metric; rows whose
reference or prediction no longer typecheck are reported separately.

Examples:
    # exact reproduction setting of beq_results.txt (Lean 4.8)
    python run_proofnetverif.py --lean-version v4.8.0 --out results/pnverif_v4.8.0.jsonl --workers 4
    # same rows on the ProofNet-Verified toolchain
    python run_proofnetverif.py --lean-project ~/lean428 --out results/pnverif_v4.28.0.jsonl --workers 4
    # data from local files instead of the Hugging Face hub
    python run_proofnetverif.py --data valid.parquet test.parquet ...
"""

from __future__ import annotations

import argparse
import json
import time

from rich.console import Console
from rich.table import Table
from sklearn.metrics import accuracy_score, f1_score, precision_score, recall_score

from lean_interact import AutoLeanServer

from beq_plus import DEFAULT_GUARD, DEFAULT_TIMEOUT, GUARDS, beq_plus, beql
from lean_env import add_lean_args, make_repl_config
from parallel import read_done_keys, run_parallel
from score import typecheck

METRICS = {"beq_plus": beq_plus, "beql": beql}


def load_rows(data: list[str] | None, split: str) -> list[dict]:
    from datasets import concatenate_datasets, load_dataset

    if data:
        fmt = "parquet" if data[0].endswith(".parquet") else "json"
        ds = concatenate_datasets([load_dataset(fmt, data_files=p, split="train") for p in data])
    else:
        ds = load_dataset("PAug/ProofNetVerif", split=split)
    return [dict(r, row=i) for i, r in enumerate(ds)]


def score_one(server: AutoLeanServer, task: dict) -> dict:
    ex, metric, timeout = task["example"], task["metric"], task["timeout"]
    kwargs = {"guard": task["guard"]} if metric == "beq_plus" and task.get("guard") else {}
    if metric == "beq_plus" and task.get("extra_tactics"):
        kwargs["extra_tactics"] = tuple(task["extra_tactics"])
    if metric == "beq_plus" and task.get("normalize_universes"):
        kwargs["normalize_universes"] = True
    steps: list[str] = []
    if metric == "beq_plus":
        kwargs["trace"] = steps
    t0 = time.time()
    header = ex["lean4_src_header"]
    ref_ok, _, _ = typecheck(server, header, ex["lean4_formalization"], timeout)
    pred_ok, _, _ = typecheck(server, header, ex["lean4_prediction"], timeout)
    pred = METRICS[metric](ex["lean4_formalization"], ex["lean4_prediction"], header, server, timeout, **kwargs)
    return {
        "row": ex["row"],
        "id": ex["id"],
        "correct": bool(ex["correct"]),
        metric: bool(pred),
        "ref_typechecks": ref_ok,
        "pred_typechecks": pred_ok,
        "time_s": round(time.time() - t0, 2),
        **({"guard": task["guard"]} if task.get("guard") and metric == "beq_plus" else {}),
        **({"steps": steps} if metric == "beq_plus" else {}),
        **({"extra_tactics": task["extra_tactics"]} if task.get("extra_tactics") else {}),
        **({"normalize_universes": True} if task.get("normalize_universes") else {}),
    }


def report(rows: list[dict], metric: str, title: str) -> None:
    console = Console()

    def table(sub: list[dict], name: str) -> None:
        y_true = [r["correct"] for r in sub]
        y_pred = [r[metric] for r in sub]
        t = Table("Metric", "Value", title=f"{metric} on {name} (n={len(sub)})")
        t.add_row("Accuracy", f"{accuracy_score(y_true, y_pred):.2%}")
        t.add_row("Precision", f"{precision_score(y_true, y_pred, zero_division=0):.2%}")
        t.add_row("Recall", f"{recall_score(y_true, y_pred, zero_division=0):.2%}")
        t.add_row("F1 Score", f"{f1_score(y_true, y_pred, zero_division=0):.2%}")
        tp = sum(a and b for a, b in zip(y_true, y_pred))
        fp = sum((not a) and b for a, b in zip(y_true, y_pred))
        fn = sum(a and (not b) for a, b in zip(y_true, y_pred))
        t.add_row("TP / FP / FN", f"{tp} / {fp} / {fn}")
        console.print(t)

    table(rows, title)
    both = [r for r in rows if r["ref_typechecks"] and r["pred_typechecks"]]
    if len(both) != len(rows):
        table(both, f"{title}, rows where reference and prediction typecheck")
        console.print(
            f"reference fails to typecheck: {sum(not r['ref_typechecks'] for r in rows)}, "
            f"prediction fails: {sum(not r['pred_typechecks'] for r in rows)}"
        )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--out", required=True)
    parser.add_argument("--workers", type=int, default=1)
    parser.add_argument("--metric", choices=list(METRICS), default="beq_plus")
    parser.add_argument("--timeout", type=int, default=DEFAULT_TIMEOUT)
    parser.add_argument("--split", default="valid+test", help="Hugging Face split (default %(default)s)")
    parser.add_argument("--data", nargs="*", help="Local parquet/jsonl files instead of the Hugging Face hub")
    parser.add_argument("--limit", type=int, default=None)
    parser.add_argument(
        "--guard",
        choices=GUARDS,
        default=DEFAULT_GUARD,
        help="BEq+ 'provable without the base theorem' guard (default %(default)s, strict; 'original' = upstream, which "
        "never fires); see beq_plus.beq_plus",
    )
    parser.add_argument(
        "--only-true-in",
        default=None,
        metavar="FILE",
        help="Only score rows that are BEq+-true in this earlier output (a stricter guard can only turn true into false)",
    )
    parser.add_argument("--extra-tactics", nargs="*", default=[], help="Extra BEq+ solver tactics, e.g. grind")
    parser.add_argument("--normalize-universes", action="store_true", help="Type*/Type u -> Type in both statements")
    parser.add_argument("--rows", default=None, metavar="FILE", help="Only score these rows (JSON list of row indices)")
    add_lean_args(parser)
    args = parser.parse_args()

    rows = load_rows(args.data, args.split)
    if args.limit:
        rows = rows[: args.limit]
    if args.only_true_in:
        with open(args.only_true_in, encoding="utf-8") as f:
            true_rows = {r["row"] for r in map(json.loads, filter(str.strip, f)) if r.get(args.metric)}
        rows = [r for r in rows if r["row"] in true_rows]
    if args.rows:
        with open(args.rows, encoding="utf-8") as f:
            wanted = set(json.load(f))
        rows = [r for r in rows if r["row"] in wanted]
    done = read_done_keys(args.out, lambda r: r["row"])
    todo = [r for r in rows if r["row"] not in done]
    print(f"{len(rows)} rows, {len(todo)} to score")
    if todo:
        config = make_repl_config(args.lean_version, args.lean_project, args.memory_limit_mb)
        tasks = [
            {"example": r, "metric": args.metric, "timeout": args.timeout, "guard": args.guard,
             "extra_tactics": args.extra_tactics, "normalize_universes": args.normalize_universes}
            for r in todo
        ]
        run_parallel(config, score_one, tasks, args.out, args.workers, desc="ProofNetVerif")

    with open(args.out, encoding="utf-8") as f:
        scored = [json.loads(line) for line in f if line.strip()]
    report(scored, args.metric, f"ProofNetVerif ({args.lean_project or args.lean_version})")


if __name__ == "__main__":
    main()
