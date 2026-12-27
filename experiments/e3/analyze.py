"""E3 analysis: typecheck and BEq+ as a function of the generation budget.

Input: `score.py` outputs of `loop.py` files (both strategies, all seeds). Because a
trajectory stops at its first typechecking turn, for a budget of b generations

    typechecks@b = typecheck and stop_turn < b
    correct@b    = beq_plus  and stop_turn < b

(the scorer's own typecheck and BEq+ are used; the loop's check only decides when to stop).

Flagged trajectories are left out, never counted as failures, and reported:
`loop_error` (Lean failed during the loop) and the harness's infrastructure errors
(timeouts, crashes; see experiments/e2/aggregate.INFRA_ERRORS).

Reported per (model+strategy, budget): TC@1, BEq+@1 (mean over trajectories, mean ± sd
over seeds), generated and prompt tokens per trajectory, and turns used. Paired tests,
over problems (per-problem BEq+@1 averaged over seeds): repair vs. resample at every
budget, and each strategy at budget b vs. budget 1; sign-flip p-values, Holm-corrected
within each family, with 95% bootstrap CIs.

    python -m experiments.e3.analyze results/e3/scored/*.jsonl --out results/e3/summary
"""

from __future__ import annotations

import argparse
import json
from collections import defaultdict

import numpy as np

from pnv_data import split_by_original

from ..e2.aggregate import bootstrap_ci, holm, is_flagged, load_rows, sign_flip_test


def flagged(r: dict) -> bool:
    return bool(r.get("loop_error")) or bool(r.get("semantic_error")) or is_flagged(r)


def judge_agreement(judgments: list[dict], scored: list[dict]) -> str:
    """The judge as a second opinion: its verdicts against BEq+ on the same (typechecked) statements."""
    by = {(r["id"], r["model"], r["seed"], r["sample_idx"]): r for r in scored}
    c = defaultdict(int)
    for j in judgments:
        r = by.get((j["id"], j["model"], j["seed"], j["sample_idx"]))
        if r is None or flagged(r) or not r.get("typecheck"):
            continue
        c[(j.get("judge_verdict"), bool(r.get("beq_plus")))] += 1
    tp, fp = c[("FAITHFUL", True)], c[("FAITHFUL", False)]
    fn, tn = c[("UNFAITHFUL", True)], c[("UNFAITHFUL", False)]
    none = c[(None, True)] + c[(None, False)]
    prec = tp / (tp + fp) if tp + fp else float("nan")
    rec = tp / (tp + fn) if tp + fn else float("nan")
    return ("| judge \\ BEq+ | equivalent | not proven |\n|---|---|---|\n"
            f"| FAITHFUL | {tp} | {fp} |\n| UNFAITHFUL | {fn} | {tn} |\n\n"
            f"No verdict: {none}. Judge precision w.r.t. BEq+ {prec:.1%}, recall {rec:.1%}. "
            "BEq+ misses many true equivalences (recall ~50% on ProofNetVerif), so FAITHFUL & not proven is not necessarily a judge error.")


def correct_at(r: dict, b: int, metric: str) -> bool:
    st = r.get("stop_turn")
    return bool(r.get(metric)) and st is not None and st < b


def tokens_at(r: dict, b: int, field: str) -> int:
    """Tokens of the first b generations; a semantic-round row (`+sem`) at its final budget also
    counts the semantic repair turn and the judge's tokens."""
    turns = r.get("turns") or []
    n = sum(int(t.get(field) or 0) for t in turns[:b])
    if r.get("semantic") and b >= int(r.get("max_turns") or 0):
        n += sum(int(t.get(field) or 0) for t in turns[b:])
        n += int(r.get(f"judge_{field}") or 0)
    return n


def is_sem(model: str) -> bool:
    return "+sem" in model   # +sem, its ablations +sem-blind / +sem-fresh, and +sem-<reviser>


def resample_base(model: str, models: set) -> str | None:
    """Budget-matched baseline of a repair variant: the same drafter's +resample run."""
    prefix = model[: model.rindex("+repair")]
    for cand in (prefix + "+resample", prefix.split(">")[0] + "+resample"):
        if cand in models:
            return cand
    return None


def per_problem(rows: list[dict], b: int, metric: str) -> dict:
    """(model, seed) -> id -> fraction of unflagged trajectories correct@b."""
    acc: dict = defaultdict(lambda: defaultdict(list))
    for r in rows:
        if not flagged(r):
            acc[(r["model"], r["seed"])][r["id"]].append(correct_at(r, b, metric))
    return {k: {i: float(np.mean(v)) for i, v in d.items()} for k, d in acc.items()}


def problem_vector(pp: dict, model: str, seeds: list, ids: list[str]) -> np.ndarray:
    s = np.zeros(len(ids))
    for seed in seeds:
        d = pp.get((model, seed), {})
        s += np.array([d.get(i, 0.0) for i in ids])
    return s / max(1, len(seeds))


def summarize(rows: list[dict], budgets: list[int]) -> dict:
    models = sorted({r["model"] for r in rows})
    seeds = {m: sorted({r["seed"] for r in rows if r["model"] == m}) for m in models}
    ids = sorted({r["id"] for r in rows})
    table = []
    for m in models:
        for b in budgets:
            if is_sem(m) and b != budgets[-1]:
                continue  # the semantic round runs after the full compile budget
            per_seed = defaultdict(lambda: defaultdict(list))
            for r in rows:
                if r["model"] != m:
                    continue
                d = per_seed[r["seed"]]
                if flagged(r):
                    d["flagged"].append(1)
                    continue
                d["tc"].append(correct_at(r, b, "typecheck"))
                d["ok"].append(correct_at(r, b, "beq_plus"))
                d["gen_tok"].append(tokens_at(r, b, "completion_tokens"))
                d["prompt_tok"].append(tokens_at(r, b, "prompt_tokens"))
                d["turns"].append(min(b, r.get("n_turns") or 0))

            def stat(key):
                v = [float(np.mean(d[key])) for d in per_seed.values() if d[key]]
                return (float(np.mean(v)), float(np.std(v)) if len(v) > 1 else 0.0) if v else (float("nan"), 0.0)

            table.append({
                "model": m, "budget": b, "seeds": seeds[m],
                "tc@1": stat("tc"), "beq@1": stat("ok"), "gen_tokens": stat("gen_tok"),
                "prompt_tokens": stat("prompt_tok"), "turns": stat("turns"),
                "flagged": sum(len(d["flagged"]) for d in per_seed.values()),
            })

    tests = {"repair_vs_resample": [], "vs_budget1": [], "semantic_vs_source": []}
    rng = np.random.default_rng(0)
    pps = {b: per_problem(rows, b, "beq_plus") for b in budgets}
    mset = set(models)
    for b in budgets:
        for m in models:
            if "+repair" not in m or is_sem(m):
                continue
            base = resample_base(m, mset)
            if base is None:
                continue
            common = sorted(set(seeds[m]) & set(seeds[base]))
            diff = problem_vector(pps[b], m, common, ids) - problem_vector(pps[b], base, common, ids)
            tests["repair_vs_resample"].append({"a": m, "b": base, "budget": b, "diff": float(diff.mean()),
                                                 "ci": bootstrap_ci(diff, rng=rng), "p": sign_flip_test(diff, rng=rng)})
    bmax = budgets[-1]
    for m in models:
        src = m[: m.rindex("+sem")] if is_sem(m) else None
        if src in mset:
            common = sorted(set(seeds[m]) & set(seeds[src]))
            diff = problem_vector(pps[bmax], m, common, ids) - problem_vector(pps[bmax], src, common, ids)
            tests["semantic_vs_source"].append({"a": m, "b": src, "budget": bmax, "diff": float(diff.mean()),
                                                "ci": bootstrap_ci(diff, rng=rng), "p": sign_flip_test(diff, rng=rng)})
    controls = ("+sem-blind", "+sem-fresh")
    if any(m.endswith(controls) for m in models):
        tests["critique_vs_control"] = []
    if any("+sem-" in m and not m.endswith(controls) for m in models):
        tests["own_vs_other_reviser"] = []   # e.g. Goedel vs Qwen3 (+sem-qwen3) revising Goedel's statements
    for m in models:
        full = m[: m.rindex("+sem")] + "+sem" if "+sem-" in m else None
        if full in mset:
            common = sorted(set(seeds[m]) & set(seeds[full]))
            diff = problem_vector(pps[bmax], full, common, ids) - problem_vector(pps[bmax], m, common, ids)
            tests["critique_vs_control" if m.endswith(controls) else "own_vs_other_reviser"].append({"a": full, "b": m, "budget": bmax, "diff": float(diff.mean()),
                                                 "ci": bootstrap_ci(diff, rng=rng), "p": sign_flip_test(diff, rng=rng)})
    for m in models:
        if is_sem(m):
            continue
        for b in budgets[1:]:
            diff = problem_vector(pps[b], m, seeds[m], ids) - problem_vector(pps[budgets[0]], m, seeds[m], ids)
            tests["vs_budget1"].append({"a": m, "budget": b, "diff": float(diff.mean()),
                                        "ci": bootstrap_ci(diff, rng=rng), "p": sign_flip_test(diff, rng=rng)})
    for fam in tests.values():
        for t, p in zip(fam, holm([t["p"] for t in fam])):
            t["p_holm"] = p
    return {"n_problems": len(ids), "budgets": budgets, "table": table, "tests": tests}


def to_markdown(s: dict) -> str:
    f = lambda ms, pct=True: f"{ms[0]:.1%} ± {ms[1]:.1%}" if pct else f"{ms[0]:.0f} ± {ms[1]:.0f}"
    lines = [f"Problems: {s['n_problems']}. Flagged trajectories are excluded (never counted as wrong).", "",
             "| model+strategy | budget | TC@1 | BEq+@1 | gen tokens | prompt tokens | turns | flagged |",
             "|---|---|---|---|---|---|---|---|"]
    for t in s["table"]:
        lines.append(f"| {t['model']} | {t['budget']} | {f(t['tc@1'])} | {f(t['beq@1'])} | {f(t['gen_tokens'], False)} "
                     f"| {f(t['prompt_tokens'], False)} | {t['turns'][0]:.2f} | {t['flagged']} |")
    for name, fam in s["tests"].items():
        if not fam:
            continue
        lines += ["", f"### {name} (BEq+@1, paired over problems)", "",
                  "| comparison | budget | diff | 95% CI | p | p (Holm) |", "|---|---|---|---|---|---|"]
        for t in fam:
            comp = f"{t['a']} vs {t.get('b', 'budget 1')}"
            lines.append(f"| {comp} | {t['budget']} | {t['diff']:+.1%} | [{t['ci'][0]:+.1%}, {t['ci'][1]:+.1%}] "
                         f"| {t['p']:.3g} | {t['p_holm']:.3g} |")
    return "\n".join(lines)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("scored", nargs="+")
    ap.add_argument("--budgets", type=int, nargs="+", default=None, help="default 1..max_turns")
    ap.add_argument("--out", default=None, help="writes OUT.md and OUT.json")
    ap.add_argument("--judgments", nargs="*", default=None, help="semantic.py judge outputs: add judge-vs-BEq+ agreement")
    args = ap.parse_args()
    rows = load_rows(args.scored)
    budgets = args.budgets or list(range(1, max(int(r.get("max_turns") or 1) for r in rows) + 1))
    s = summarize(rows, budgets)
    md = to_markdown(s)
    # Kimina was trained on ProofNet's original statements (see split_by_original), so also show both parts.
    s["by_original"] = {}
    for name, keep in split_by_original().items():
        sub = [r for r in rows if r["id"] in keep]
        if sub:
            part = s["by_original"][name] = summarize(sub, sorted({budgets[0], budgets[-1]}))
            md += f"\n\n## Problems with a {name} ProofNet statement\n\n" + to_markdown(part)
    if args.judgments:
        js = [json.loads(l) for p in args.judgments for l in open(p) if l.strip()]
        md += "\n\n### Judge vs BEq+ (typechecked final statements)\n\n" + judge_agreement(js, rows)
    print(md)
    if args.out:
        open(args.out + ".md", "w").write(md + "\n")
        open(args.out + ".json", "w").write(json.dumps(s, indent=2))


if __name__ == "__main__":
    main()
