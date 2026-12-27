"""Choosing one statement among B samples, at equal budget.

Every method sees the same B samples of a problem and submits one of them; the score is the share of problems
whose submitted statement is right (strict BEq+ against the reference, see --verdict). Samples that don't typecheck are never
submitted; if none typechecks the problem counts as failed.

All samples of a problem (all seeds) form one pool. For each budget B the script draws random subsets of the pool
(the same ones for every method; the whole pool once when B is its size) and averages. Ties are not broken: the expected
value over the tied samples counts. Confidence intervals and tests are paired over problems.

    python -m experiments.selection.evaluate --scored ../e2/goedel*.jsonl ../e5/qwen3-8b-e5a*.jsonl \
        --canonical results/selection/canonical.jsonl.gz --judge ../e3/goedel-v2-8b+resample+sem_s?.jsonl.gz \
        --pool Goedel=goedel-v2-8b --pool E5a=qwen3-8b-e5a --pool Mix=goedel-v2-8b,qwen3-8b-e5a \
        --out results/selection/summary

Works for any benchmark: rows need id, model, seed, sample_idx, prediction, typecheck, beq_plus. A pool with several
models takes the same number of samples from each. --judge and --canonical are optional; methods that need them
are left out when they are missing.
"""

from __future__ import annotations

import argparse
import gzip
import json
import zlib
from collections import Counter, defaultdict

import numpy as np

from experiments.e2.aggregate import bootstrap_ci, holm, is_flagged, sign_flip_test
from experiments.selection.data import opens_key, read_rows, statement_key

METHODS = {   # name -> what it needs besides the samples
    "first typechecked": (),
    "most similar text": (),
    "most common text": (),
    "most common statement": ("canonical",),
    "judge": ("judge",),
    "judge + most common": ("canonical", "judge"),
    "perfect choice": (),
}
BASELINE = "first typechecked"


def bigrams(statement: str) -> set:
    toks = statement.replace("(", " ( ").replace(")", " ) ").replace(":", " : ").replace(",", " , ").split()
    return set(zip(["<s>"] + toks, toks + ["</s>"]))


class Problem:
    """The scored samples of one problem as arrays."""

    def __init__(self, rows: list[dict], canonical: dict, verdicts: dict, verdict: str = "beq_plus"):
        self.model = np.array([r["model"] for r in rows])
        self.tc = np.array([bool(r["typecheck"]) for r in rows])
        self.ok = np.array([bool(r["typecheck"] and r[verdict]) for r in rows])
        self.tokens = np.array([r.get("completion_tokens") or 0 for r in rows], float)
        keys = [statement_key(r["prediction"]) if t else None for r, t in zip(rows, self.tc)]
        self.text = self._ids(keys)
        # A statement Lean could not hash is its own class.
        self.form = self._ids([None if k is None else canonical.get((r["id"], k, "")) or
                               canonical.get((r["id"], k, opens_key(r))) or k for r, k in zip(rows, keys)])
        v = [verdicts.get((r["id"], r["model"], r["seed"], r["sample_idx"])) for r in rows]
        self.approved = np.array([x is not None and x[0] == "FAITHFUL" for x in v])
        self.judged = np.array([x is not None for x in v])
        self.judge_tokens = np.array([x[1] if x else 0 for x in v], float)
        sets = [bigrams(k) if k else set() for k in keys]
        self.sim = np.array([[len(a & b) / len(a | b) if a and b else 0.0 for b in sets] for a in sets])

    @staticmethod
    def _ids(keys: list) -> np.ndarray:
        ids: dict = {}
        return np.array([-1 if k is None else ids.setdefault(k, len(ids)) for k in keys])

    def scores(self, method: str, sub: np.ndarray) -> np.ndarray:
        """Score of every sample in every subset (rows of `sub` are sample indices); the highest is submitted."""
        def votes(ids: np.ndarray) -> np.ndarray:
            x = ids[sub]
            return (x[:, :, None] == x[:, None, :]).sum(2).astype(float)

        if method == "first typechecked":
            return np.zeros(sub.shape)
        if method == "most common text":
            return votes(self.text)
        if method == "most common statement":
            return votes(self.form)
        if method == "most similar text":
            return np.round(self.sim[sub[:, :, None], sub[:, None, :]].sum(2), 9)
        if method == "judge":
            return self.approved[sub].astype(float)
        if method == "judge + most common":
            return votes(self.form) + 1000 * self.approved[sub]
        if method == "perfect choice":
            return self.ok[sub].astype(float)
        raise ValueError(method)

    def expected(self, method: str, sub: np.ndarray) -> float:
        s = np.where(self.tc[sub], self.scores(method, sub), -np.inf)
        best = self.tc[sub] & (s == s.max(1, keepdims=True))
        n = best.sum(1)
        return float(((best & self.ok[sub]).sum(1) / np.maximum(n, 1)).mean())


    def tokens_until_first(self, sub: np.ndarray, rng: np.random.Generator) -> float:
        """Mean tokens when samples are drawn one by one, in random order, until one typechecks."""
        order = rng.permuted(np.repeat(sub, max(1, 200 // len(sub)), axis=0), axis=1)
        tc = self.tc[order]
        before = np.cumsum(tc, axis=1) - tc == 0   # up to and including the first typechecked one
        return float((self.tokens[order] * before).sum(1).mean())


def draw_subsets(model: np.ndarray, models: list[str], b: int, n_draws: int, rng: np.random.Generator) -> np.ndarray:
    """Random subsets of size b, with b / len(models) samples of each model (fewer if some were flagged).

    Each of the `n_draws` shufflings of the pool is cut into disjoint subsets, so every sample is used equally often
    (as far as b divides the pool): B=1 is exactly the mean over all samples.
    """
    k = b // len(models)
    pools = [np.flatnonzero(model == m) for m in models]
    n = max(1, min(len(idx) // k for idx in pools))
    whole = all(len(idx) <= k for idx in pools)
    subs = []
    for _ in range(1 if whole or b == len(models) == 1 else n_draws):
        parts = [rng.permutation(idx)[: n * k].reshape(n, -1) for idx in pools]
        subs.append(np.concatenate(parts, axis=1))
    return np.concatenate(subs)


def load_canonical(path: str | None) -> dict:
    if not path:
        return {}
    with (gzip.open(path, "rt") if path.endswith(".gz") else open(path)) as f:
        return {(r["id"], r["statement"], r.get("opens", "")): "#" + r["hash"] for r in map(json.loads, f) if r["hash"]}


def load_verdicts(paths: list[str], strip: str) -> dict:
    """(id, model, seed, sample_idx) -> (verdict on the sample itself, tokens the judge generated).

    Reads E3 rows with a semantic round. There the judge saw the final statement of a trajectory: that is the original
    sample when the first statement typechecked, i.e. when no compile-repair or resample turn was needed.
    """
    out = {}
    for r in read_rows(paths):
        loop_turns = sum(t["source"] != "semantic" for t in r["turns"])
        if loop_turns == 1 and r.get("stop_turn") == 0:
            key = (r["id"], r["model"].replace(strip, ""), r["seed"], r["sample_idx"])
            out[key] = (r.get("judge_verdict"), r.get("judge_completion_tokens") or 0)
    return out


def evaluate(problems: dict, models: list[str], budgets: list[int], methods: list[str], draws: int) -> tuple[dict, dict]:
    """((budget, method) -> per-problem score, budget -> mean tokens per problem: all samples, judge, stopping at the first typechecked)."""
    scores, tokens = defaultdict(list), defaultdict(list)
    for pid in sorted(problems):
        p = problems[pid]
        for b in budgets:
            rng = np.random.default_rng([zlib.crc32(pid.encode()), b])
            sub = draw_subsets(p.model, models, b, draws, rng)
            for m in methods:
                scores[b, m].append(p.expected(m, sub))
            # Identical texts are judged once.
            judge = []
            if "judge" in methods:
                for s in sub[:20]:
                    _, first = np.unique(p.text[s], return_index=True)
                    judge.append(p.judge_tokens[s][first][p.tc[s][first]].sum())
            tokens[b].append((p.tokens[sub].sum(1).mean(), np.mean(judge) if judge else 0.0, p.tokens_until_first(sub, rng)))
    return {k: np.array(v) for k, v in scores.items()}, {b: np.mean(v, axis=0) for b, v in tokens.items()}


def agreement(problems: dict) -> list[tuple[str, int, float]]:
    """How often the most common statement of the whole pool is right, by its share of all samples of the problem."""
    bins = defaultdict(list)
    for p in problems.values():
        n = Counter(p.form[p.tc].tolist())
        share = max(n.values(), default=0) / len(p.tc)
        label = "none typechecks" if not n else next(l for t, l in ((.75, "75-100%"), (.5, "50-75%"), (.25, "25-50%"), (0, "under 25%"))
                                                     if share >= t)
        bins[label].append(p.expected("most common statement", np.arange(len(p.tc))[None]))
    order = ["none typechecks", "under 25%", "25-50%", "50-75%", "75-100%"]
    return [(l, len(bins[l]), float(np.mean(bins[l]))) for l in order if l in bins]


def compare(a: np.ndarray, b: np.ndarray) -> dict:
    d = a - b
    lo, hi = bootstrap_ci(d)
    return {"diff": float(d.mean()), "ci95": [lo, hi], "p": sign_flip_test(d)}


def fmt(c: dict) -> str:
    return f"{100 * c['diff']:+.1f} [{100 * c['ci95'][0]:+.1f}, {100 * c['ci95'][1]:+.1f}]"


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--scored", nargs="+", required=True)
    ap.add_argument("--canonical", default=None)
    ap.add_argument("--judge", nargs="*", default=[])
    ap.add_argument("--judge-suffix", default="+resample+sem", help="removed from the model name of --judge rows")
    ap.add_argument("--verdict", default="beq_plus_univ", choices=("beq_plus_univ", "beq_plus"),
                    help="beq_plus_univ (default): strict BEq+ with the universe retry (Type = Type*); beq_plus: without")
    ap.add_argument("--pool", action="append", required=True, help="NAME=model[,model...]")
    ap.add_argument("--budgets", type=int, nargs="+", default=[1, 2, 4, 8, 16, 24])
    ap.add_argument("--main-budget", type=int, default=8, help="budget of the tests between pools")
    ap.add_argument("--draws", type=int, default=50, help="shufflings of each pool")
    ap.add_argument("--ids", default=None, help="file with the problem ids to use, one per line (default: all)")
    ap.add_argument("--n-problems", type=int, default=None, help="check that this many problems have samples")
    ap.add_argument("--out", required=True, help="output prefix (.md, .json)")
    args = ap.parse_args()

    pools = {n: ms.split(",") for n, ms in (p.split("=", 1) for p in args.pool)}
    wanted = {m for ms in pools.values() for m in ms}
    canonical, verdicts = load_canonical(args.canonical), load_verdicts(args.judge, args.judge_suffix)
    ids = set(open(args.ids).read().split()) if args.ids else None
    rows = [r for r in read_rows(args.scored) if r["model"] in wanted]
    if args.verdict == "beq_plus_univ":
        from universe_retry import load_table, with_universes

        rows = with_universes(rows, load_table())   # KeyError: fill the table first (universe_retry.py)
    by_id, flagged = defaultdict(list), Counter()
    for r in sorted(rows, key=lambda r: (r["id"], r["model"], r["seed"], r["sample_idx"])):
        if ids is None or r["id"] in ids:
            flagged[r["model"]] += is_flagged(r)
            by_id[r["id"]] += [] if is_flagged(r) else [r]
    if args.n_problems and len(by_id) != args.n_problems:
        raise SystemExit(f"{len(by_id)} problems with samples, expected {args.n_problems}")

    lines = ["# Choosing one statement among B samples", "",
             f"{len(by_id)} problems, BEq+ ({'strict, with the universe retry' if args.verdict == 'beq_plus_univ' else 'strict'}) in % of problems. Same samples for every method. Left out because Lean timed out: "
             + ", ".join(f"{m} {n}" for m, n in sorted(flagged.items())) + ".", ""]
    result, all_scores, tests = {}, {}, []
    for name, models in pools.items():
        problems = {pid: Problem([r for r in rows if r["model"] in models], canonical, verdicts, args.verdict)
                    for pid, rows in by_id.items()}
        have = set()
        if canonical:
            have.add("canonical")
        tc = np.concatenate([p.tc for p in problems.values()])
        judged = np.concatenate([p.judged for p in problems.values()])
        if judged[tc].mean() > 0.98:
            have.add("judge")
        methods = [m for m, need in METHODS.items() if have.issuperset(need)]
        size = max(len(p.tc) for p in problems.values())
        budgets = [b for b in args.budgets if b <= size and b % len(models) == 0]
        scores, tokens = evaluate(problems, models, budgets, methods, args.draws)
        all_scores[name] = scores
        lines += [f"## {name} ({' + '.join(models)})", "", "| method | " + " | ".join(f"B={b}" for b in budgets) + " |",
                  "|---|" + "---|" * len(budgets)]
        for m in methods:
            lines.append(f"| {m} | " + " | ".join(f"{100 * scores[b, m].mean():.1f}" for b in budgets) + " |")
        lines.append(f"| tokens per problem, {BASELINE} (stops early) | " + " | ".join(f"{tokens[b][2]:.0f}" for b in budgets) + " |")
        lines.append("| tokens per problem, all B samples | " + " | ".join(f"{tokens[b][0]:.0f}" for b in budgets) + " |")
        if "judge" in have:
            lines.append("| tokens per problem, judge (in addition) | " + " | ".join(f"{tokens[b][1]:.0f}" for b in budgets) + " |")
        lines += ["", f"Difference to \"{BASELINE}\" [95% CI]:", "",
                  "| method | " + " | ".join(f"B={b}" for b in budgets[1:]) + " |", "|---|" + "---|" * (len(budgets) - 1)]
        for m in methods:
            if m not in (BASELINE, "perfect choice"):
                cs = {b: compare(scores[b, m], scores[b, BASELINE]) for b in budgets[1:]}
                lines.append(f"| {m} | " + " | ".join(fmt(cs[b]) for b in budgets[1:]) + " |")
                if args.main_budget in cs:
                    tests.append((f"{name}: {m} vs {BASELINE}", cs[args.main_budget]))
        lines += ["", f"How far the samples agree and how often the most common {'statement' if canonical else 'text'} is right "
                      f"(all {size} samples):", "", "| share of samples stating it | problems | right |", "|---|---|---|"]
        bins = agreement(problems)
        lines += [f"| {l} | {n} | {100 * v:.0f}% |" for l, n, v in bins] + [""]
        result[name] = {"agreement": bins, "models": models, "beq_plus": {f"{m}@{b}": float(s.mean()) for (b, m), s in scores.items()},
                        "tokens": {b: list(map(float, t)) for b, t in tokens.items()}}
    names = list(pools)
    shared = "most common statement" if canonical else "most common text"
    for i, a in enumerate(names):
        for b in names[:i]:
            if (args.main_budget, shared) in all_scores[a] and (args.main_budget, shared) in all_scores[b]:
                tests.append((f"{a} vs {b}: {shared}", compare(all_scores[a][args.main_budget, shared],
                                                              all_scores[b][args.main_budget, shared])))
    lines += [f"## Tests at B={args.main_budget}", "", "Paired sign-flip test over problems, Holm-corrected over this table.", "",
              "| comparison | difference | p | p (Holm) |", "|---|---|---|---|"]
    for (label, c), ph in zip(tests, holm([c["p"] for _, c in tests])):
        c["p_holm"] = ph
        lines.append(f"| {label} | {fmt(c)} | {c['p']:.4f} | {ph:.4f} |")
    result["tests"] = {label: c for label, c in tests}
    with open(args.out + ".md", "w") as f:
        f.write("\n".join(lines) + "\n")
    with open(args.out + ".json", "w") as f:
        json.dump(result, f, indent=1)
    print("\n".join(lines))


if __name__ == "__main__":
    main()
