"""Why does the E5a fine-tune help? Analysis of existing outputs, no new generation.

1. Gain split into "typechecks more often" and "right more often when it typechecks", the second part also
   on the problems where both models produce typechecking statements (same problems, so not a selection effect).
2. What breaks the ill-typed samples: a Lean syntax error, a name that doesn't exist in Mathlib v4.28.0, or
   neither (types, instances, arguments). The first Lean message decides, but an unknown name anywhere counts
   as a name error unless the statement doesn't parse.
3. Names, checked against the environment independently of Lean's messages (syntax errors hide name errors):
   how many statements use a name that doesn't exist, and whether it is only Lean 3 spelling (`metric_space`).
4. Where the gain lands: E5a by how often the constants needed by the reference occur in the training set, with
   Goedel (other training data) on the same problems as the control for difficulty.

Constants list: `lake env lean experiments/e5/dump_constants.lean` in the Lean 4.28 project.

  python -m experiments.e5.why --constants constants.txt --train data/e5/train.jsonl.gz \\
      --out results/e5/why <the scored files given to analyze.py, in the same order>
"""

from __future__ import annotations

import argparse
import gzip
import json
import re
from collections import Counter, defaultdict

import numpy as np

from experiments.e2.aggregate import is_flagged, load_rows, sign_flip_test
from experiments.e5.type_star import generalize, key
from pnv_data import load_problems

BASE, E5A, GOEDEL, KIMINA = "qwen3-8b-nothink", "qwen3-8b-e5a", "goedel-v2-8b", "kimina-7b"
MODELS = [BASE, "qwen3-8b", E5A, GOEDEL, KIMINA]

OPENS = ["", "Function", "Fintype", "Subgroup", "Ideal", "Polynomial", "Submodule", "Zsqrtd", "BigOperators",
         "Nat", "Real", "Topology", "Filter", "Set", "Metric", "Complex", "MeasureTheory", "TopologicalSpace"]
SYNTAX_RE = re.compile(r"unexpected (token|identifier|end of input)|^expected |^<input>|unterminated|missing end")
UNKNOWN_RE = re.compile(r"is unknown, and Lean's|[Uu]nknown (constant|identifier|namespace)|The environment does not contain")
IDENT_RE = re.compile(r"(?<![\w.'₀-₉])[^\W\d][\w'₀-₉]*(?:\.[^\W\d][\w'₀-₉]*)*")
KEYWORDS = set("theorem lemma by sorry fun in let have if then else at with from show where def instance import open "
               "scoped noncomputable variable Type Prop Sort true false and or not mod is λ Σ Π forall exists do "
               "match end using calc deriving max min MOD ZMOD PMOD SMOD sSup sInf iSup iInf".split())
BINDER_RE = re.compile(r"[({\[⦃]\s*((?:[^\W\d][\w'₀-₉]*\s+)*[^\W\d][\w'₀-₉]*)\s*(?=:|∈|<|>|≤|≥|≠)")
QUANT_RE = re.compile(r"(?:∀ᶠ|∀|∃!|∃|λ|fun|∑'|∑|∏|∫|⋃|⋂|⨆|⨅|let|have)\s*[({\[⦃]?\s*((?:[^\W\d][\w'₀-₉]*[\s,]+)*[^\W\d][\w'₀-₉]*)")
SETBUILD_RE = re.compile(r"\{\s*([^\W\d][\w'₀-₉]*)\s*[:|∈]")


def error_class(r: dict) -> str:
    msgs = r.get("typecheck_errors") or [""]
    if SYNTAX_RE.search(msgs[0].split("\n")[0]):
        return "syntax"
    if any(UNKNOWN_RE.search(m) for m in msgs):
        return "unknown name"
    return "other"


def names(statement: str) -> set[str]:
    """Global-looking identifiers: not bound in the statement, not a keyword, at least 3 letters."""
    s = re.sub(r"--.*", "", statement or "")
    s = re.sub(r"^.*?\b(theorem|lemma)\s+\S+", "", s, flags=re.S)
    bound = set()
    for rx in (BINDER_RE, QUANT_RE, SETBUILD_RE):
        for m in rx.finditer(s):
            bound.update(re.split(r"[\s,]+", m.group(1)))
    out = set()
    for m in IDENT_RE.finditer(s):
        t = m.group(0)
        if t.split(".")[0] in bound or t in KEYWORDS or len(t) < 3 or s[m.end():m.end() + 4].lstrip().startswith(":="):
            continue
        if m.start() and s[m.start() - 1] in ")]}»⟩":  # `(e).field`: needs types, left to Lean
            continue
        out.add(t)
    return out


def norm(name: str) -> str:
    return name.replace("_", "").lower()


class Env:
    def __init__(self, path: str):
        self.consts = {line.rstrip("\n") for line in open(path)}
        self.by_norm = defaultdict(set)
        for c in self.consts:
            self.by_norm[norm(c)].add(c)

    def resolve(self, name: str) -> str | None:
        for ns in OPENS:
            full = f"{ns}.{name}" if ns else name
            if full in self.consts:
                return full
        return None

    def respelled(self, name: str) -> bool:
        """The name exists up to case and underscores (Lean 3 / Mathlib 3 spelling)."""
        return any(norm(f"{ns}.{name}" if ns else name) in self.by_norm for ns in OPENS)


def boot(d: np.ndarray, rng) -> str:
    lo, hi = np.percentile(d[rng.integers(0, len(d), (10000, len(d)))].mean(1), [2.5, 97.5]) * 100
    return f"{100 * d.mean():+.1f} [{lo:+.1f}, {hi:+.1f}]"


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("scored", nargs="+")
    ap.add_argument("--constants", required=True)
    ap.add_argument("--train", required=True)
    ap.add_argument("--type-star", default=None, help="scored output of type_star.py")
    ap.add_argument("--out", required=True)
    args = ap.parse_args()
    env = Env(args.constants)
    problems = load_problems()
    rng = np.random.default_rng(0)
    rows = defaultdict(list)
    for r in load_rows(args.scored):
        if not is_flagged(r):
            rows[r["model"]].append(r)
    L = ["# Why the fine-tune helps (E5a)", "", "All rates are over samples (367 problems, 3 seeds, 8 samples each).", ""]

    # 1. decomposition
    L += ["## 1. Typechecks more often, and right more often when it does", "",
          "| model | typechecks | BEq+ among typechecked | BEq+ |", "|---|---|---|---|"]
    rate = {}
    for m in MODELS:
        tc = [r for r in rows[m] if r["typecheck"]]
        b = sum(r["beq_plus"] for r in rows[m])
        rate[m] = (len(tc) / len(rows[m]), b / len(tc))
        L.append(f"| {m} | {100 * rate[m][0]:.1f}% | {100 * rate[m][1]:.1f}% | {100 * b / len(rows[m]):.1f}% |")
    lt, lb = (np.log(rate[E5A][i] / rate[BASE][i]) for i in (0, 1))
    L += ["", f"Base to E5a is a factor of {np.exp(lt + lb):.1f} = {np.exp(lt):.1f} (typechecks) x {np.exp(lb):.1f} (right when "
              f"typechecked); on a log scale {100 * lt / (lt + lb):.0f}% and {100 * lb / (lt + lb):.0f}%.", ""]
    if args.type_star:
        with open(args.type_star) as f:
            again = {key(r["id"], r["prediction"]): r for r in map(json.loads, f)}
        assert not any(is_flagged(r) for r in again.values())
        L += ["### `Type` read as `Type*`", "",
              "General models write `{X : Type}` where Mathlib and the references write `Type*`. Strict BEq+ rejects that "
              "(the statement covers only the lowest universe), even when the rest is word for word the reference. The same "
              "statements with `Type*` instead:", "",
              "| model | typechecked statements with `Type` | BEq+ | BEq+ with `Type*` | BEq+ among typechecked, with `Type*` |", "|---|---|---|---|---|"]
        for m in MODELS:
            tc = [r for r in rows[m] if r["typecheck"]]
            old = sum(r["beq_plus"] for r in tc)
            changed = [r for r in tc if generalize(r["prediction"]) != r["prediction"]]
            for r in changed:
                if not r["beq_plus"]:
                    r["beq_plus"] = bool(again[key(r["id"], generalize(r["prediction"]))]["beq_plus"])
            new, n = sum(r["beq_plus"] for r in tc), len(rows[m])
            L.append(f"| {m} | {100 * len(changed) / len(tc):.0f}% | {100 * old / n:.1f}% | {100 * new / n:.1f}% | {100 * new / len(tc):.1f}% |")
        L += ["", "The numbers below this point count these as correct.", ""]
    cond = {m: defaultdict(list) for m in MODELS}
    for m in MODELS:
        for r in rows[m]:
            if r["typecheck"]:
                cond[m][r["id"]].append(bool(r["beq_plus"]))
    for a, b in ((E5A, BASE), (E5A, "qwen3-8b"), (E5A, GOEDEL)):
        both = sorted(set(cond[a]) & set(cond[b]))
        d = np.array([np.mean(cond[a][k]) - np.mean(cond[b][k]) for k in both])
        L.append(f"- On the {len(both)} problems where both {a} and {b} typecheck at least once: "
                 f"{100 * np.mean([np.mean(cond[a][k]) for k in both]):.1f}% vs {100 * np.mean([np.mean(cond[b][k]) for k in both]):.1f}% "
                 f"of typechecked samples pass BEq+ (mean over problems), {boot(d, rng)}, p = {sign_flip_test(d):.4f}.")

    # 2. error classes
    L += ["", "## 2. What breaks the statements that don't typecheck", "", "Share of all samples.", "",
          "| model | syntax error | name that doesn't exist | other (types, instances, arguments) |", "|---|---|---|---|"]
    for m in MODELS:
        c = Counter(error_class(r) for r in rows[m] if not r["typecheck"])
        L.append(f"| {m} | " + " | ".join(f"{100 * c[k] / len(rows[m]):.1f}%" for k in ("syntax", "unknown name", "other")) + " |")

    # 3. names against the environment
    L += ["", "## 3. Names that don't exist in Mathlib v4.28.0", "",
          "Checked against the list of constants, also in statements that don't parse. `x.field` on a variable is not checked.", "",
          "| model | statements with a missing name | only Lean 3 spelling | at least one invented | most common missing names |", "|---|---|---|---|---|"]
    for m in MODELS:
        miss_n = spell = 0
        top = Counter()
        for r in rows[m]:
            missing = {n for n in names(r["prediction"]) if env.resolve(n) is None}
            if missing:
                miss_n += 1
                spell += all(env.respelled(n) for n in missing)
                top.update(missing)
        n = len(rows[m])
        L.append(f"| {m} | {100 * miss_n / n:.1f}% | {100 * spell / n:.1f}% | {100 * (miss_n - spell) / n:.1f}% | "
                 + ", ".join(f"`{k}`" for k, _ in top.most_common(8)) + " |")
    false_alarm = np.mean([any(env.resolve(n) is None for n in names(r["prediction"])) for m in MODELS for r in rows[m] if r["typecheck"]])
    L += ["", f"False alarms of this check, on statements that do typecheck: {100 * false_alarm:.1f}%.", ""]

    # 4. coverage of the reference's constants by the training set
    with gzip.open(args.train, "rt") as f:
        train = [json.loads(line) for line in f]
    freq = Counter()
    for t in train:
        freq.update({c for c in (env.resolve(n) for n in names(t["formal_stmt"])) if c})
    score = {m: defaultdict(list) for m in MODELS}
    for m in MODELS:
        for r in rows[m]:
            score[m][r["id"]].append(bool(r["beq_plus"]))
    groups = defaultdict(list)
    for k, p in problems.items():
        need = {c for c in (env.resolve(n) for n in names(p.references["pnv"])) if c}
        low = min((freq[c] for c in need), default=None)
        g = "no named constants" if low is None else "rarest: never in training" if low == 0 else \
            "rarest: 1-20 statements" if low <= 20 else "rarest: 21-200 statements" if low <= 200 else "rarest: over 200 statements"
        groups[g].append(k)
    L += ["## 4. BEq+@1 by how often the training set uses the reference's rarest constant", "",
          "| training statements using it | problems | " + " | ".join((BASE, E5A, GOEDEL)) + " | E5a - base | E5a - Goedel |", "|---|" + "---|" * 6]
    for g in ("no named constants", "rarest: over 200 statements", "rarest: 21-200 statements", "rarest: 1-20 statements", "rarest: never in training"):
        ids = groups[g]
        if not ids:
            continue
        v = {m: np.array([np.mean(score[m][k]) for k in ids]) for m in (BASE, E5A, GOEDEL)}
        L.append(f"| {g} | {len(ids)} | " + " | ".join(f"{100 * v[m].mean():.1f}" for m in v)
                 + f" | {boot(v[E5A] - v[BASE], rng)} | {boot(v[E5A] - v[GOEDEL], rng)} |")
    with open(args.out + ".md", "w") as f:
        f.write("\n".join(L) + "\n")
    print("\n".join(L))


if __name__ == "__main__":
    main()
