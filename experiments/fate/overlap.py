"""Which FATE problems also occur in data the models were trained on? Writes data/fate/overlap.json.

FATE was published in July 2025, after Kimina-Autoformalizer (April 2025) and Qwen3 (April 2025), so its Lean references
cannot be in their training data. The problems themselves come from textbooks and may be. We therefore drop every
problem whose informal text matches
  * any ProofNet version (Kimina was trained on ProofNet),
  * NuminaMath-LEAN, all rows (Kimina's and part of E5a's data),
  * Herald statements, all rows (E5a's data was sampled from it),
  * FormalVerse, all rows (MathForm-8B's data; run check_formalverse.py first),
with the rule of experiments/e5/prepare_data.py: word 5-gram containment >= 0.35 or a shared 13-gram. Formal text is
not used here: short statements share boilerplate such as `{G : Type*} [Group G] (H : Subgroup G)`.

    python -m experiments.fate.overlap --raw-dir RAW     # parquet files are downloaded there (see prepare_data.download)
"""

from __future__ import annotations

import argparse
import json
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

from experiments.e5 import prepare_data as pd

REPO = Path(__file__).resolve().parents[2]
FATE = "data/fate/fate-4.28.jsonl"
CHUNKS = 12


def matches(dec: pd.Decontaminator, informal: str) -> tuple[str, float, bool] | None:
    c = dec.check(informal, "")
    if c and (c["informal_score"] >= pd.INF_THRESH or c["shared_13gram"]):
        return c["informal_match"], c["informal_score"], c["shared_13gram"]
    return None


def scan(job: tuple[str, str, int]) -> list[tuple[str, dict]]:
    """Rows of one chunk of a training source that match a FATE problem."""
    import pandas

    source, path, k = job
    text = {"herald": "informal_statement", "numina": "problem"}[source]
    df = pandas.read_parquet(path, columns=[text]).iloc[k::CHUNKS]
    pd.PROOFNET_FILES = [FATE]
    dec = pd.Decontaminator(REPO)
    hits = []
    for t in df[text]:
        if t and (m := matches(dec, t)):
            hits.append((m[0].split(":", 1)[1], {"source": source, "score": m[1], "shared_13gram": m[2], "text": t[:300]}))
    return hits


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--raw-dir", type=Path, required=True)
    ap.add_argument("--workers", type=int, default=4)
    args = ap.parse_args()
    pd.download(args.raw_dir)
    fate = [json.loads(l) for l in (REPO / FATE).read_text().splitlines()]
    found: dict[str, list[dict]] = defaultdict(list)

    dec = pd.Decontaminator(REPO)  # every ProofNet version
    for r in fate:
        if m := matches(dec, r["informal_stmt"]):
            found[r["name"]].append({"source": "proofnet", "score": m[1], "shared_13gram": m[2], "match": m[0]})
    files = {"herald": "herald_statements.parquet", "numina": "numinamath_lean.parquet"}
    jobs = [(s, str(args.raw_dir / f), k) for s, f in files.items() for k in range(CHUNKS)]
    with ProcessPoolExecutor(args.workers) as ex:
        for hits in ex.map(scan, jobs):
            for name, h in hits:
                found[name].append(h)

    fv = json.loads((REPO / "data/fate/formalverse_overlap.json").read_text())["matches"]["fate"]
    for name, h in fv.items():
        found[name].append({"source": "formalverse", "score": h["score"], "shared_13gram": h["shared_13gram"], "text": h["text"]})

    best = {}
    for name, hs in sorted(found.items()):
        top = {}
        for h in sorted(hs, key=lambda h: -h["score"]):
            top.setdefault(h["source"], h)  # the closest match per source
        best[name] = top
    clean = [r["name"] for r in fate if r["name"] not in best]
    lev = lambda names: dict(Counter(n.split("_")[1] for n in names))  # noqa: E731
    out = {"n_problems": len(fate), "n_clean": len(clean), "clean_by_level": lev(clean),
           "matched_by_source": dict(Counter(s for t in best.values() for s in t)), "matched": best}
    (REPO / "data/fate/overlap.json").write_text(json.dumps(out, indent=1, ensure_ascii=False) + "\n")
    print(json.dumps({k: v for k, v in out.items() if k != "matched"}, indent=1))


if __name__ == "__main__":
    main()
