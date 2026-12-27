"""E5a training data: public informal -> Lean 4 statement pairs, decontaminated against ProofNet.

Sources (all Apache-2.0, on Hugging Face):
  * Herald statements (FrenzyMath/Herald_statements, 580K pairs): Mathlib 4 theorems with
    LLM-written informal statements. Closest public match to ProofNet's undergraduate
    textbook mathematics (algebra, analysis, topology, linear algebra).
  * NuminaMath-LEAN (project-numina/NuminaMath-LEAN), rows with author == "human" only
    (~20K): competition problems formalized by people. Rows written by their autoformalizer
    are skipped, since that model is Kimina-Autoformalizer, one of our E2 baselines.

Not used: Lean Workbook (autoformalized by an InternLM model, contest-only) and MMA
(fragments that mostly don't typecheck).

Steps (`build` subcommand):
  1. Parse each formal statement into header opens + one theorem; drop rows with
     `variable`, auxiliary definitions, or several theorems (the eval context is imports + opens).
  2. Decontaminate against every ProofNet version we evaluate on or that shares problems
     (ProofNet 374, ProofNet# 371, ProofNet-Verified 367 + its 4.28 port of the originals):
     informal word 5-gram containment >= 0.35 or any shared 13-gram, and formal token 5-gram
     containment >= 0.5 (theorem names removed). Flagged rows are written out for review.
  3. Dedupe on the normalized formal statement, sample Herald with a topic bias towards
     ProofNet's subjects, and write candidates.jsonl.
The typecheck filter on Lean 4.28 (`typecheck_filter.py`) then keeps rows that elaborate
with `autoImplicit false`, and `finalize` writes train.jsonl in chat format.

Usage:
  python -m experiments.e5.prepare_data build --raw-dir RAW --out-dir data/e5
  python -m experiments.e5.prepare_data finalize --in data/e5/candidates.tc.jsonl --out-dir data/e5
"""

from __future__ import annotations

import argparse
import json
import random
import re
from collections import Counter, defaultdict
from pathlib import Path

from experiments.e2.extract import _cut_at_proof

PROOFNET_FILES = [
    "data/proofnet/benchmark.jsonl",
    "data/proofnet_verified/proofnet-verified-4.28.jsonl",
    "data/proofnet_verified/proofnet-original-4.28.jsonl",
    "data/proofnet_verified/proofnet-sharp.jsonl",
]

# ProofNet subjects: abstract algebra, real/complex analysis, topology, linear algebra,
# elementary number theory. Used only to bias the Herald sample.
TOPIC_RE = re.compile(
    r"\b(Group|Subgroup|MonoidHom|orderOf|Ideal|Ring|Field|Polynomial|ZMod|Module|Submodule|"
    r"LinearMap|Matrix|FiniteDimensional|Module\.finrank|InnerProductSpace|Basis|Eigen|"
    r"TopologicalSpace|IsOpen|IsClosed|IsCompact|Continuous|Metric|CauchySeq|Tendsto|"
    r"Real|Complex|deriv|Differentiable|HasDerivAt|integral|Summable|HasSum|tsum|"
    r"Nat\.Prime|Prime|Int\.gcd|Nat\.gcd|Irreducible|Quotient|Sylow|Equiv\.Perm|Fintype\.card)\b"
)

DECL_RE = re.compile(r"^(?:@\[[^\]]*\]\s*)?(?:theorem|lemma)\s+(\S+)", re.MULTILINE)
WORD_RE = re.compile(r"[a-z0-9]+")
# Thresholds set after reading the near misses: at 0.5 / 0.6 a paraphrase of Artin 11.4.6a
# (x^2+x+1 irreducible over F_2) slipped through at 0.44. Over-excluding a few dozen rows is cheap.
INF_THRESH = 0.35
FRM_THRESH = 0.5
TOK_RE = re.compile(r"\w+|[^\w\s]", re.UNICODE)


# ----------------------------------------------------------------------------- parsing

def split_statement(formal: str) -> tuple[list[str], str] | None:
    """formal statement (header + one theorem) -> (open lines, theorem up to `:=`), or None."""
    formal = formal.replace("\r", "")
    m = DECL_RE.search(formal)
    if not m or len(DECL_RE.findall(formal)) != 1:
        return None
    # comment blocks before the theorem (NuminaMath puts the problem text there)
    pre = re.sub(r"/-.*?-/", "", formal[: m.start()], flags=re.S)
    opens = []
    for ln in pre.split("\n"):
        s = ln.strip()
        if not s or s.startswith(("import ", "--")):
            continue
        if s.startswith("open ") and not s.endswith(" in"):
            opens.append(s)
            continue
        return None  # variable, def, namespace, set_option, ...: not expressible as imports + opens
    decl = re.sub(r"^(@\[[^\]]*\]\s*)?lemma\b", r"\1theorem", formal[m.start():])
    stmt = _cut_at_proof(decl).rstrip()
    if stmt.endswith(":="):
        stmt = stmt[:-2].rstrip()
    if not stmt or "sorry" in stmt:
        return None
    return opens, stmt


def theorem_name(stmt: str) -> str:
    m = DECL_RE.match(stmt)
    return m.group(1) if m else ""


def strip_name(stmt: str) -> str:
    return DECL_RE.sub("theorem _", stmt, count=1)


# ----------------------------------------------------------------------------- decontamination

def norm_words(text: str) -> list[str]:
    text = text.lower().replace("\\", " ")
    return WORD_RE.findall(text)


def ngrams(toks: list[str], n: int) -> set[tuple[str, ...]]:
    return {tuple(toks[i:i + n]) for i in range(len(toks) - n + 1)}


class Decontaminator:
    def __init__(self, repo: Path, files: list[str] = PROOFNET_FILES):
        self.inf5: dict[tuple, set[int]] = defaultdict(set)
        self.inf13: dict[tuple, set[int]] = defaultdict(set)
        self.frm5: dict[tuple, set[int]] = defaultdict(set)
        self.inf_len: dict[int, int] = {}
        self.frm_len: dict[int, int] = {}
        self.names: list[str] = []
        for f in files:
            for line in (repo / f).read_text().splitlines():
                if not line.strip():
                    continue
                r = json.loads(line)
                i = len(self.names)
                self.names.append(f"{Path(f).stem}:{r.get('name') or r.get('id')}")
                w = norm_words(r.get("informal_stmt") or r.get("nl_statement") or "")
                g5 = ngrams(w, 5)
                self.inf_len[i] = max(1, len(g5))
                for g in g5:
                    self.inf5[g].add(i)
                for g in ngrams(w, 13):
                    self.inf13[g].add(i)
                fs = r.get("formal_stmt") or r.get("lean4_formalization") or r.get("formal_statement") or ""
                t = TOK_RE.findall(strip_name(fs).replace("sorry", ""))
                f5 = ngrams(t, 5)
                self.frm_len[i] = max(1, len(f5))
                for g in f5:
                    self.frm5[g].add(i)

    def check(self, informal: str, stmt: str) -> dict | None:
        w = norm_words(informal)
        g5 = ngrams(w, 5)
        hits: Counter = Counter()
        for g in g5:
            for i in self.inf5.get(g, ()):
                hits[i] += 1
        best_inf, best_i = 0.0, None
        for i, c in hits.items():
            score = c / min(len(g5) or 1, self.inf_len[i])
            if score > best_inf:
                best_inf, best_i = score, i
        has13 = any(g in self.inf13 for g in ngrams(w, 13))
        t = TOK_RE.findall(strip_name(stmt))
        f5 = ngrams(t, 5)
        fh: Counter = Counter()
        for g in f5:
            for i in self.frm5.get(g, ()):
                fh[i] += 1
        best_frm, best_j = 0.0, None
        for i, c in fh.items():
            score = c / min(len(f5) or 1, self.frm_len[i])
            if score > best_frm:
                best_frm, best_j = score, i
        if best_inf >= INF_THRESH or has13 or best_frm >= FRM_THRESH:
            return {
                "informal_score": round(best_inf, 3),
                "informal_match": self.names[best_i] if best_i is not None else None,
                "shared_13gram": has13,
                "formal_score": round(best_frm, 3),
                "formal_match": self.names[best_j] if best_j is not None else None,
            }
        return None


# ----------------------------------------------------------------------------- sources

def load_herald(raw: Path):
    import pandas as pd

    df = pd.read_parquet(raw / "herald_statements.parquet")
    for r in df.itertuples():
        yield {"source": "herald", "source_id": str(r.id), "informal": r.informal_statement,
               "formal": r.formal_statement}


def load_numina(raw: Path):
    import pandas as pd

    df = pd.read_parquet(raw / "numinamath_lean.parquet")
    df = df[df.author == "human"]
    for r in df.itertuples():
        yield {"source": "numina_human", "source_id": r.uuid, "informal": r.problem,
               "formal": r.formal_statement, "question_type": r.question_type}


def download(raw: Path) -> None:
    from huggingface_hub import hf_hub_download

    raw.mkdir(parents=True, exist_ok=True)
    for repo, fn, dst in [
        ("FrenzyMath/Herald_statements", "data/train-00000-of-00001.parquet", "herald_statements.parquet"),
        ("project-numina/NuminaMath-LEAN", "data/train-00000-of-00001.parquet", "numinamath_lean.parquet"),
    ]:
        if not (raw / dst).exists():
            p = hf_hub_download(repo, fn, repo_type="dataset")
            (raw / dst).symlink_to(p)


def build(args) -> None:
    repo = Path(__file__).resolve().parents[2]
    raw = Path(args.raw_dir)
    download(raw)
    out = Path(args.out_dir)
    out.mkdir(parents=True, exist_ok=True)
    dec = Decontaminator(repo)
    stats: Counter = Counter()
    kept: dict[str, list[dict]] = defaultdict(list)
    seen: set[str] = set()
    with (out / "contaminated.jsonl").open("w") as fc:
        for loader in (load_numina, load_herald):
            for r in loader(raw):
                src = r["source"]
                stats[f"{src}:in"] += 1
                if not r["informal"] or not r["formal"] or len(r["informal"]) > args.max_informal_chars:
                    stats[f"{src}:drop_len"] += 1
                    continue
                sp = split_statement(r["formal"])
                if sp is None:
                    stats[f"{src}:drop_parse"] += 1
                    continue
                opens, stmt = sp
                if "_tac_" in theorem_name(stmt):
                    # Herald's tactic-state lemmas: often trivial (`¬False`), and their informal
                    # text says so ("trivially true", "placeholder")
                    stats[f"{src}:drop_tactic_state"] += 1
                    continue
                if len(stmt) > args.max_stmt_chars:
                    stats[f"{src}:drop_len"] += 1
                    continue
                key = " ".join(TOK_RE.findall(strip_name(stmt)))
                if key in seen:
                    stats[f"{src}:drop_dup"] += 1
                    continue
                seen.add(key)
                c = dec.check(r["informal"], stmt)
                if c:
                    stats[f"{src}:drop_contaminated"] += 1
                    fc.write(json.dumps({**r, **c}, ensure_ascii=False) + "\n")
                    continue
                kept[src].append({**r, "opens": opens, "stmt": stmt, "name": theorem_name(stmt),
                                  "topic": bool(TOPIC_RE.search(stmt))})
    rng = random.Random(args.seed)
    rows = list(kept["numina_human"])
    herald = kept["herald"]
    rng.shuffle(herald)
    topical = [r for r in herald if r["topic"]]
    other = [r for r in herald if not r["topic"]]
    n_top = int(args.herald * args.topic_share)
    rows += topical[:n_top] + other[: args.herald - n_top]
    stats["herald:topical_available"] = len(topical)
    stats["out"] = len(rows)
    rng.shuffle(rows)
    with (out / "candidates.jsonl").open("w") as f:
        for i, r in enumerate(rows):
            r.pop("formal", None)
            f.write(json.dumps({"cid": i, **r}, ensure_ascii=False) + "\n")
    (out / "build_stats.json").write_text(json.dumps(dict(sorted(stats.items())), indent=1))
    print(json.dumps(dict(sorted(stats.items())), indent=1))


# ----------------------------------------------------------------------------- final format

def header_of(opens: list[str]) -> str:
    return "import Mathlib\n" + ("\n" + "\n".join(opens) if opens else "")


def finalize(args) -> None:
    repo = Path(__file__).resolve().parents[2]
    # Benchmarks added after `build`: only the informal test. The formal 5-grams of FATE's short algebra
    # statements are mostly shared binders (`{G : Type*} [Group G] (H : Subgroup G)`), not overlap.
    dec = Decontaminator(repo, args.also_exclude) if args.also_exclude else None
    rows = [json.loads(l) for l in Path(args.inp).read_text().splitlines() if l.strip()]
    stats: Counter = Counter()
    out = Path(args.out_dir)
    seen: set[str] = set()
    with (out / "train.jsonl").open("w") as f:
        for r in rows:
            rid = f"{r['source']}:{r['source_id']}"
            if rid in seen:  # a few NuminaMath uuids repeat
                stats[f"{r['source']}:drop_dup_id"] += 1
                continue
            seen.add(rid)
            stats[f"{r['source']}:in"] += 1
            if not r.get("typecheck"):
                stats[f"{r['source']}:drop_tc"] += 1
                continue
            if dec and (c := dec.check(r["informal"], r["stmt"])) and (c["informal_score"] >= INF_THRESH or c["shared_13gram"]):
                stats[f"{r['source']}:drop_contaminated"] += 1
                continue
            stats[f"{r['source']}:out"] += 1
            f.write(json.dumps({
                "id": rid,
                "repaired": bool(r.get("repaired")),
                "source": r["source"],
                "name": r["name"],
                "header": header_of(r["opens"]),
                "informal_stmt": r["informal"],
                "formal_stmt": r["stmt"] + " := by\n  sorry",
            }, ensure_ascii=False) + "\n")
    (out / "finalize_stats.json").write_text(json.dumps(dict(sorted(stats.items())), indent=1))
    print(json.dumps(dict(sorted(stats.items())), indent=1))


def main() -> None:
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    b = sub.add_parser("build")
    b.add_argument("--raw-dir", required=True)
    b.add_argument("--out-dir", default="data/e5")
    b.add_argument("--herald", type=int, default=50000, help="Herald rows before the typecheck filter")
    b.add_argument("--topic-share", type=float, default=0.75)
    b.add_argument("--max-informal-chars", type=int, default=2000)
    b.add_argument("--max-stmt-chars", type=int, default=1200)
    b.add_argument("--seed", type=int, default=0)
    fz = sub.add_parser("finalize")
    fz.add_argument("--in", dest="inp", required=True)
    fz.add_argument("--out-dir", default="data/e5")
    fz.add_argument("--also-exclude", nargs="*", default=[], help="benchmark files to filter out by informal text")
    args = ap.parse_args()
    {"build": build, "finalize": finalize}[args.cmd](args)


if __name__ == "__main__":
    main()
