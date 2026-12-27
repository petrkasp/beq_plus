"""Does MathForm-8B's training data (openbmb/FormalVerse) contain ProofNet or FATE problems?

Counts benchmark problems whose informal text matches a FormalVerse row: shared 13-gram (MathForm's own rule), and
word 5-gram containment >= 0.35 / >= 0.8 (experiments/e5/prepare_data.py). Writes data/fate/formalverse_overlap.json.

    python -m experiments.fate.check_formalverse --data FormalVerse.jsonl
"""

from __future__ import annotations

import argparse
import json
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

from experiments.e5 import prepare_data as pd

REPO = Path(__file__).resolve().parents[2]
BENCH = {"proofnet-verified": "data/proofnet_verified/proofnet-verified-4.28.jsonl", "fate": "data/fate/fate-4.28.jsonl"}


def scan(job: tuple[str, int, int]) -> tuple[int, Counter, dict]:
    path, k, n = job
    decs = {}
    for b, f in BENCH.items():
        pd.PROOFNET_FILES = [f]
        decs[b] = pd.Decontaminator(REPO)
    rows, src, best = 0, Counter(), {b: {} for b in BENCH}
    with open(path, encoding="utf-8") as fh:
        for i, line in enumerate(fh):
            if i % n != k:
                continue
            r = json.loads(line)
            rows += 1
            src[r["source"]] += 1
            for b, d in decs.items():
                words = pd.norm_words(r["informal_statement"])
                shared = {j for g in pd.ngrams(words, 13) for j in d.inf13.get(g, ())}
                g5 = pd.ngrams(words, 5)
                hits = Counter(j for g in g5 for j in d.inf5.get(g, ()))
                for j in shared | set(hits):
                    s = hits[j] / min(len(g5) or 1, d.inf_len[j])
                    if j not in shared and s < pd.INF_THRESH:
                        continue
                    name = d.names[j].split(":", 1)[1]
                    old = best[b].get(name)
                    if old is None or (j in shared, s) > (old["shared_13gram"], old["score"]):
                        best[b][name] = {"score": round(s, 3), "shared_13gram": j in shared, "source": r["source"],
                                         "id": r["id"], "text": r["informal_statement"][:300]}
    return rows, src, best


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--data", required=True)
    ap.add_argument("--workers", type=int, default=4)
    args = ap.parse_args()
    rows, src, best = 0, Counter(), {b: {} for b in BENCH}
    with ProcessPoolExecutor(args.workers) as ex:
        for n, s, part in ex.map(scan, [(args.data, k, args.workers) for k in range(args.workers)]):
            rows, src = rows + n, src + s
            for b in BENCH:
                for name, h in part[b].items():
                    old = best[b].get(name)
                    if old is None or (h["shared_13gram"], h["score"]) > (old["shared_13gram"], old["score"]):
                        best[b][name] = h
    summary = {}
    for b, f in BENCH.items():
        hs = best[b].values()
        summary[b] = {"problems": sum(1 for _ in open(REPO / f)), "shared_13gram": sum(h["shared_13gram"] for h in hs),
                      "containment>=0.35": sum(h["score"] >= 0.35 for h in hs),
                      "containment>=0.8": sum(h["score"] >= 0.8 for h in hs)}
    out = {"rows": rows, "sources": dict(src), "summary": summary, "matches": best}
    (REPO / "data/fate/formalverse_overlap.json").write_text(json.dumps(out, indent=1, ensure_ascii=False) + "\n")
    print(json.dumps({k: v for k, v in out.items() if k != "matches"}, indent=1))


if __name__ == "__main__":
    main()
