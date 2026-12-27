"""E2 aggregation: scored JSONL files -> tables and paired tests.

Input: files written by the harness's `score.py` (rows of `generate.py` plus
`typecheck`, `beq_plus`, `error`) and the `.meta.json` files from generation.

Metrics per (model, seed), each over the 367 problems:
- TC@1     typecheck rate, mean over problems of (#typechecked / n)
- BEq+@1   unbiased pass@1, mean over problems of (#correct / n)
- BEq+@k   unbiased pass@k (Chen et al. 2021) for k in --ks, k <= n
- cost     generated tokens and GPU-seconds per BEq+-correct sample
Samples whose scoring failed for infrastructure reasons (Lean timeouts, crashes; see
INFRA_ERRORS) are never silently counted as wrong: by default they are left out and
counted in a `flagged` column, with a warning at the top of the table.
Reported as mean ± sd over seeds.

Pairwise model comparison (paired over problems): the per-problem score is
pass@1 (or pass@k) averaged over seeds; we report the mean difference, a 95%
bootstrap CI over problems, and a two-sided sign-flip permutation p-value,
Holm-corrected over all pairs.

Example:
    python -m experiments.e2.aggregate results/e2/scored/*.jsonl --ks 1 8 --out results/e2/summary
"""

from __future__ import annotations

import argparse
import itertools
import gzip
import json
from collections import defaultdict
from math import comb
from pathlib import Path

import numpy as np


def pass_at_k(n: int, c: int, k: int) -> float:
    if n - c < k:
        return 1.0
    return 1.0 - comb(n - c, k) / comb(n, k)


def load_rows(paths: list[str]) -> list[dict]:
    """All scored rows; score.py may append a retry of a row, so the last row per sample wins."""
    latest: dict = {}
    for p in paths:
        with (gzip.open(p, "rt", encoding="utf-8") if str(p).endswith(".gz") else open(p, encoding="utf-8")) as f:
            for line in f:
                if line.strip():
                    r = json.loads(line)
                    latest[(r["id"], r["model"], r["seed"], r["sample_idx"])] = r
    return list(latest.values())


def use_verdict(rows: list[dict], verdict: str) -> list[dict]:
    """Rows whose `beq_plus` is the chosen verdict, so that all the code below works on either."""
    if verdict == "beq_plus":
        return rows
    from universe_retry import TABLE, load_table, with_universes  # needs LeanInteract, which aggregation does not

    table = load_table() if Path(TABLE).exists() else {}
    return [{**r, "beq_plus": r[verdict]} for r in with_universes(rows, table)]


# Errors that come from the scoring infrastructure, not from the prediction. A sample with one of
# these was not really scored, so by default it is left out (never counted as a failure) and
# reported in the `flagged` column; re-run score.py to re-score it.
INFRA_ERRORS = ("typecheck_timeout", "harness_exception", "beq_timeout", "lean_error", "unknown_id")


def is_flagged(r: dict) -> bool:
    return bool(r.get("error")) and str(r["error"]).startswith(INFRA_ERRORS)


def per_problem_counts(rows: list[dict], flagged: str = "exclude") -> dict:
    """(model, seed) -> problem id -> dict(n, tc, ok, tokens, flagged).

    flagged="exclude": infrastructure-failed samples are dropped from n (default).
    flagged="fail": they count as failed samples (the pessimistic bound)."""
    out: dict = defaultdict(lambda: defaultdict(lambda: {"n": 0, "tc": 0, "ok": 0, "tokens": 0, "flagged": 0}))
    for r in rows:
        d = out[(r["model"], r["seed"])][r["id"]]
        d["tokens"] += int(r.get("completion_tokens") or 0)
        if is_flagged(r):
            d["flagged"] += 1
            if flagged == "exclude":
                continue
        d["n"] += 1
        d["tc"] += bool(r.get("typecheck"))
        d["ok"] += bool(r.get("beq_plus"))
    return out


def _pk(d: dict, k: int) -> float:
    """pass@k for one problem; with fewer than k scored samples (flagged ones excluded) use them all."""
    if d["n"] == 0:
        return 0.0
    return pass_at_k(d["n"], d["ok"], min(k, d["n"]))


def problem_scores(counts: dict, model: str, seeds: list[int], ids: list[str], k: int) -> np.ndarray:
    """Per-problem pass@k averaged over seeds; a missing problem counts as 0."""
    s = np.zeros(len(ids))
    for seed in seeds:
        c = counts.get((model, seed), {})
        for i, pid in enumerate(ids):
            d = c.get(pid)
            if d and d["n"]:
                s[i] += _pk(d, k)
    return s / max(1, len(seeds))


def sign_flip_test(diff: np.ndarray, n_perm: int = 20000, rng: np.random.Generator | None = None) -> float:
    rng = rng or np.random.default_rng(0)
    obs = abs(diff.mean())
    signs = rng.choice([-1.0, 1.0], size=(n_perm, len(diff)))
    null = np.abs((signs * diff).mean(axis=1))
    return float((1 + (null >= obs - 1e-12).sum()) / (n_perm + 1))


def bootstrap_ci(diff: np.ndarray, n_boot: int = 10000, rng: np.random.Generator | None = None) -> tuple[float, float]:
    rng = rng or np.random.default_rng(1)
    idx = rng.integers(0, len(diff), size=(n_boot, len(diff)))
    means = diff[idx].mean(axis=1)
    return float(np.percentile(means, 2.5)), float(np.percentile(means, 97.5))


def holm(pvals: list[float]) -> list[float]:
    m = len(pvals)
    order = sorted(range(m), key=lambda i: pvals[i])
    adj = [0.0] * m
    running = 0.0
    for rank, i in enumerate(order):
        running = max(running, min(1.0, (m - rank) * pvals[i]))
        adj[i] = running
    return adj


def summarize(
    rows: list[dict], ks: list[int], n_problems: int | None, meta: dict | None = None, flagged: str = "exclude"
) -> dict:
    counts = per_problem_counts(rows, flagged)
    ids = sorted({r["id"] for r in rows})
    n_prob = n_problems or len(ids)
    models = sorted({m for m, _ in counts})
    seeds_of = {m: sorted(s for mm, s in counts if mm == m) for m in models}
    meta = meta or {}

    per_seed = {}
    for (m, s), c in sorted(counts.items()):
        # problems with no properly scored sample at all leave the denominator
        n_eff = n_prob - sum(1 for d in c.values() if d["n"] == 0)
        rec = {
            "n_problems_scored": n_eff,
            "flagged_samples": sum(d["flagged"] for d in c.values()),
            "TC@1": sum(d["tc"] / d["n"] for d in c.values() if d["n"]) / n_eff,
            "tokens": sum(d["tokens"] for d in c.values()),
            "n_correct_samples": sum(d["ok"] for d in c.values()),
        }
        for k in ks:
            rec[f"BEq+@{k}"] = sum(_pk(d, k) for d in c.values() if d["n"]) / n_eff
        rec["tokens_per_correct"] = rec["tokens"] / rec["n_correct_samples"] if rec["n_correct_samples"] else None
        wall = meta.get((m, s), {}).get("wall_seconds")
        rec["gpu_seconds_per_correct"] = wall / rec["n_correct_samples"] if wall and rec["n_correct_samples"] else None
        per_seed[f"{m}|{s}"] = rec

    table = {}
    for m in models:
        recs = [per_seed[f"{m}|{s}"] for s in seeds_of[m]]
        table[m] = {"seeds": seeds_of[m]}
        for key in ["TC@1"] + [f"BEq+@{k}" for k in ks]:
            v = np.array([r[key] for r in recs])
            table[m][key] = {"mean": float(v.mean()), "sd": float(v.std(ddof=1)) if len(v) > 1 else 0.0}
        table[m]["flagged_samples"] = sum(r["flagged_samples"] for r in recs)
        tpc = [r["tokens_per_correct"] for r in recs if r["tokens_per_correct"]]
        table[m]["tokens_per_correct"] = float(np.mean(tpc)) if tpc else None

    comparisons = []
    for k in ks:
        pairs = list(itertools.combinations(models, 2))
        res = []
        for a, b in pairs:
            sa = problem_scores(counts, a, seeds_of[a], ids, k)
            sb = problem_scores(counts, b, seeds_of[b], ids, k)
            diff = sa - sb
            lo, hi = bootstrap_ci(diff)
            res.append({"metric": f"BEq+@{k}", "a": a, "b": b, "diff": float(diff.mean()), "ci95": [lo, hi],
                        "p": sign_flip_test(diff)})
        for r, padj in zip(res, holm([r["p"] for r in res])):
            r["p_holm"] = padj
        comparisons.extend(res)

    return {"n_problems": n_prob, "flagged_policy": flagged, "per_seed": per_seed, "table": table,
            "comparisons": comparisons}


def to_markdown(summary: dict, ks: list[int]) -> str:
    cols = ["TC@1"] + [f"BEq+@{k}" for k in ks]
    lines = []
    n_flag = sum(t["flagged_samples"] for t in summary["table"].values())
    if n_flag:
        lines += [f"**WARNING: {n_flag} samples failed in the scoring infrastructure (timeouts, crashes) and are "
                  f"{'left out' if summary['flagged_policy'] == 'exclude' else 'counted as failures'}. "
                  "Re-run score.py on the same files to re-score them.**", ""]
    lines += ["| model | seeds | " + " | ".join(cols) + " | tokens / correct | flagged |",
              "|---|---|" + "---|" * len(cols) + "---|---|"]
    for m, t in summary["table"].items():
        cells = [f"{100*t[c]['mean']:.1f} ± {100*t[c]['sd']:.1f}" for c in cols]
        tpc = f"{t['tokens_per_correct']:.0f}" if t["tokens_per_correct"] else "–"
        lines.append(f"| {m} | {len(t['seeds'])} | " + " | ".join(cells) + f" | {tpc} | {t['flagged_samples']} |")
    lines += ["", "| metric | A | B | A − B (pp) | 95% CI | p (Holm) |", "|---|---|---|---|---|---|"]
    for c in summary["comparisons"]:
        lines.append(f"| {c['metric']} | {c['a']} | {c['b']} | {100*c['diff']:+.1f} | "
                     f"[{100*c['ci95'][0]:+.1f}, {100*c['ci95'][1]:+.1f}] | {c['p_holm']:.4f} |")
    return "\n".join(lines) + "\n"


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("scored", nargs="+")
    ap.add_argument("--ks", type=int, nargs="+", default=[1, 8])
    ap.add_argument("--n-problems", type=int, default=367)
    ap.add_argument("--meta-dir", default=None, help="dir with generation *.meta.json (for GPU-seconds)")
    ap.add_argument("--out", required=True, help="output prefix")
    ap.add_argument("--verdict", choices=["beq_plus", "beq_plus_univ"], default="beq_plus",
                    help="beq_plus_univ: with the universe retry (Type vs Type*), from the rows or universe_retry.py's table")
    ap.add_argument("--flagged", choices=["exclude", "fail"], default="exclude",
                    help="samples with infrastructure errors: leave out (default) or count as failures")
    args = ap.parse_args()

    # Smoke-test files reuse the real model and seed names, so they would overwrite real rows.
    scored = [p for p in args.scored if "_smoke" not in Path(p).name]
    if len(scored) < len(args.scored):
        print(f"ignoring {len(args.scored) - len(scored)} smoke-test file(s)")
    meta = {}
    if args.meta_dir:
        for p in Path(args.meta_dir).glob("*.meta.json"):
            if "_smoke" in p.name:
                continue
            d = json.loads(p.read_text())
            meta[(d["model"], d["seed"])] = d

    summary = summarize(use_verdict(load_rows(scored), args.verdict), args.ks, args.n_problems, meta, args.flagged)
    Path(args.out + ".json").write_text(json.dumps(summary, indent=2))
    md = to_markdown(summary, args.ks)
    Path(args.out + ".md").write_text(md)
    print(md)


if __name__ == "__main__":
    main()
