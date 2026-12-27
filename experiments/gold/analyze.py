"""Compare strict BEq+ and the LLM judge with the gold labels.

Estimates are weighted back from the strata (see sample.py), so they refer to all samples of a model that typecheck, or
to all samples. Intervals: stratified bootstrap over the labelled samples (95%), resampling within each stratum.

  python -m experiments.gold.analyze --scored <the e2 and e5 files given to sample.py> \\
      --judged results/e3/compact/{goedel-v2-8b,kimina-7b}+resample+sem_s?.jsonl.gz --out results/gold/summary
"""

from __future__ import annotations

import argparse
import gzip
import json
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np
from scipy.stats import binomtest

from experiments.e2.aggregate import is_flagged, load_rows
from experiments.gold.sample import SIZES, anonymise
from pnv_data import load_problems

N_BOOT = 10000


def read(path) -> list[dict]:
    with (gzip.open(path, "rt") if str(path).endswith(".gz") else open(path)) as f:
        return [json.loads(line) for line in f if line.strip()]


def ratio(num: np.ndarray, den: np.ndarray) -> np.ndarray:
    with np.errstate(divide="ignore", invalid="ignore"):
        return np.where(den > 0, num / den, np.nan)


class Strata:
    """Labelled samples of one model: arrays per BEq+ verdict, with the stratum's share of typechecking samples."""

    def __init__(self, draws: list[dict], rng: np.random.Generator):
        self.parts = {}
        total = sum({d["beq_plus"]: d["stratum_size"] for d in draws}.values())
        for v in (False, True):
            ds = [d for d in draws if d["beq_plus"] == v]
            boot = rng.integers(0, len(ds), (N_BOOT, len(ds)))
            self.parts[v] = (ds, ds[0]["stratum_size"] / total, boot)

    def share(self, cond) -> np.ndarray:
        """Weighted share of samples with `cond`; first entry is the estimate, the rest are bootstrap draws."""
        out = np.zeros(N_BOOT + 1)
        for ds, w, boot in self.parts.values():
            x = np.array([bool(cond(d)) for d in ds], float)
            out += w * np.concatenate([[x.mean()], x[boot].mean(1)])
        return out


def fmt(x: np.ndarray, scale: float = 100) -> str:
    lo, hi = np.nanpercentile(x[1:], [2.5, 97.5]) * scale
    return f"{scale * x[0]:.1f} [{lo:.1f}, {hi:.1f}]"


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--scored", nargs="+", required=True)
    ap.add_argument("--judged", nargs="+", default=[])
    ap.add_argument("--data", default="data/gold")
    ap.add_argument("--labels", default="labels.jsonl")
    ap.add_argument("--out", required=True)
    args = ap.parse_args()
    data = Path(args.data)
    labels = {r["item"]: r for r in read(data / args.labels)}
    items = {r["item"]: r for r in read(data / "items.jsonl")}
    rng = np.random.default_rng(0)

    # Judge verdicts. In `<model>+resample` a sample that typechecks at once is judged unchanged, so (model, seed, sample)
    # identifies it; other models' samples get a verdict only if the same statement was judged.
    judge_by_sample, judge_by_text = {}, {}
    for path in args.judged:
        for r in read(path):
            if r.get("judge_verdict") and r["stop_turn"] == 0:
                judge_by_sample[(r["model"].split("+")[0], r["id"], r["seed"], r["sample_idx"])] = r["judge_verdict"]
                if not r["semantic_changed"]:
                    judge_by_text[(r["id"], " ".join(anonymise(r["prediction"]).split()))] = r["judge_verdict"]

    draws = defaultdict(list)
    for k in read(data / "key.jsonl"):
        text = " ".join(items[k["item"]]["statement"].split())
        for d in k["draws"]:
            verdict = judge_by_sample.get((d["model"], k["problem"], d.get("seed"), d.get("sample_idx")))
            d.update(item=k["item"], problem=k["problem"], label=labels[k["item"]]["label"],
                     borderline=labels[k["item"]]["borderline"], judge=verdict or judge_by_text.get((k["problem"], text)))
            draws[d["model"]].append(d)

    rows = [r for r in load_rows(args.scored) if r["model"] in SIZES and not is_flagged(r)]
    tc = {m: np.mean([bool(r["typecheck"]) for r in rows if r["model"] == m]) for m in SIZES}
    faithful = {k for k, p in load_problems().items() if p.audit["proofnet"]["q2_faithfulness"] == "faithful"}

    lines = ["# Gold labels against strict BEq+ and the LLM judge", ""]
    strata = {m: Strata(draws[m], rng) for m in SIZES}
    readings = (
        ("F counts as right (main)", lambda d: d["label"] == "F"),
        ("F and G count as right", lambda d: d["label"] in "FG"),
        ("Strictest reading: F without borderline items", lambda d: d["label"] == "F" and not d["borderline"]),
        ("Most lenient reading: F, G and all borderline items", lambda d: d["label"] in "FG" or d["borderline"]),
    )
    for title, right in readings:
        lines += [f"## {title}", "",
                  "| model | labelled | typechecks | BEq+@1 | right@1 by the labels | BEq+ precision | BEq+ recall | "
                  "right among rejected |", "|---|---|---|---|---|---|---|---|"]
        for m, s in strata.items():
            ok = s.share(right)
            acc = s.share(lambda d: d["beq_plus"])
            both = s.share(lambda d: d["beq_plus"] and right(d))
            lines.append(f"| {m} | {len(draws[m])} | {100 * tc[m]:.1f} | {100 * tc[m] * acc[0]:.1f} | {fmt(tc[m] * ok)} | "
                         f"{fmt(ratio(both, acc))} | {fmt(ratio(both, ok))} | {fmt(ratio(ok - both, 1 - acc))} |")
        lines.append("")
        base = "goedel-v2-8b"
        lines += ["Differences to Goedel in right@1 and in recall (points):", ""]
        for m, s in strata.items():
            if m == base:
                continue
            g = strata[base]
            acc_diff = tc[m] * s.share(right) - tc[base] * g.share(right)
            rec = lambda t: ratio(t.share(lambda d: d["beq_plus"] and right(d)), t.share(right))
            lines.append(f"- {m}: right@1 {fmt(acc_diff)}, recall {fmt(rec(s) - rec(g))}")
        lines.append("")

    lines += ["## LLM judge (Qwen3-8B)", "",
              "| model | labelled with verdict | judge accepts | precision | recall | false acceptance rate |", "|---|---|---|---|---|---|"]
    for m in ("goedel-v2-8b", "kimina-7b"):
        ds = [d for d in draws[m] if d["judge"]]
        if len({d["beq_plus"] for d in ds}) < 2:
            continue
        s = Strata(ds, rng)
        yes = s.share(lambda d: d["judge"] == "FAITHFUL")
        ok = s.share(lambda d: d["label"] == "F")
        both = s.share(lambda d: d["judge"] == "FAITHFUL" and d["label"] == "F")
        lines.append(f"| {m} | {len(ds)} of {len(draws[m])} | {fmt(yes)} | {fmt(ratio(both, yes))} | {fmt(ratio(both, ok))} | "
                     f"{fmt(ratio(yes - both, 1 - ok))} |")

    lines += ["", "## Strict BEq+ precision, all models", "",
              "Bootstrap intervals are empty when no error was seen, so this is the exact binomial interval.", ""]
    accepted = {d["item"]: d["label"] for m in SIZES for d in draws[m] if d["beq_plus"]}
    wrong = sum(v == "U" for v in accepted.values())
    interval = binomtest(len(accepted) - wrong, len(accepted)).proportion_ci(method="exact")
    lines.append(f"{len(accepted) - wrong} of {len(accepted)} accepted statements are F or G "
                 f"({100 * interval.low:.1f} to {100 * interval.high:.1f}%).")

    # Labeller check: the pairs mixed into the first batch and the second batch.
    human = {d["item"]: (d["human_correct"], d["label"]) for d in draws["pnverif"]}
    human_labels = {r["item"]: r for r in read(data / "labels_human.jsonl")}
    for k in read(data / "key_human.jsonl"):
        human[k["item"]] = (k["draws"][0]["human_correct"], human_labels[k["item"]]["label"])
    settled = {r["item"]: r["right"] for r in read(data / "adjudication.jsonl")}
    disagree = [i for i, (h, label) in human.items() if h != (label == "F")]
    assert set(disagree) == set(settled), set(disagree) ^ set(settled)
    a = np.array([[sum(h == x and (label == "F") == y for h, label in human.values()) for y in (True, False)] for x in (True, False)])
    n = a.sum()
    chance = (a.sum(0) * a.sum(1)).sum() / n**2
    lines += ["", "## Labeller check: human labels of ProofNetVerif", "", "| human label | F | G | U |", "|---|---|---|---|"]
    for h in (True, False):
        c = Counter(label for x, label in human.values() if x == h)
        lines.append(f"| {'correct' if h else 'incorrect'} | {c['F']} | {c['G']} | {c['U']} |")
    agree = a.trace() / n
    ci = binomtest(int(a.trace()), int(n)).proportion_ci(method="exact")
    lines += ["", f"Agreement (F = correct): {a.trace()} of {n} ({100 * ci.low:.0f} to {100 * ci.high:.0f}%), "
              f"Cohen's kappa {(agree - chance) / (1 - chance):.2f}. The {len(disagree)} disagreements, checked again "
              f"(adjudication.jsonl, disputed.lean): " + ", ".join(f"{k} {v}" for k, v in sorted(Counter(settled.values()).items())) + "."]

    lines += ["", "## Counts (labelled samples, unweighted)", "", "| model | BEq+ | F | G | U | borderline |", "|---|---|---|---|---|---|"]
    for m in (*SIZES, "pnverif"):
        for v in (True, False):
            ds = [d for d in draws[m] if d["beq_plus"] == v]
            c = Counter(d["label"] for d in ds)
            lines.append(f"| {m} | {'accepts' if v else 'rejects'} | {c['F']} | {c['G']} | {c['U']} | {sum(d['borderline'] for d in ds)} |")

    lines += ["", "## By quality of the original ProofNet reference (F among BEq+-rejected samples)", ""]
    for m in SIZES:
        for name, keep in (("faithful", True), ("flawed", False)):
            ds = [d for d in draws[m] if not d["beq_plus"] and (d["problem"] in faithful) == keep]
            lines.append(f"- {m}, {name} original: {sum(d['label'] == 'F' for d in ds)} of {len(ds)}")

    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.with_suffix(".md").write_text("\n".join(lines) + "\n")
    with open(f"{out}_disagreements.jsonl", "w") as f:
        for m, ds in draws.items():
            for d in ds:
                if m != "pnverif" and d["beq_plus"] != (d["label"] == "F"):
                    row = {k: d.get(k) for k in ("item", "problem", "model", "beq_plus", "judge", "label")}
                    f.write(json.dumps({**row, "reason": labels[d["item"]]["reason"]}, ensure_ascii=False) + "\n")


if __name__ == "__main__":
    main()
