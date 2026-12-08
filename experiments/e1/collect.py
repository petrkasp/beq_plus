"""E1 step 1: stored predictions from the 2025-26 runs -> score.py input on ProofNet-Verified.

Reads the raw outputs that were copied from MetaCentrum to the `ace-and-results` branch of
rethinking_autoformalization (folder `results/`, see its README) and writes two files:

  <out>/predictions.jsonl  one row per stored sample:
      id            ProofNet-Verified name (ProofNet id with `.`/`-` -> `_`)
      proofnet_id   the original key, e.g. "Rudin.exercise_1_1a"
      model         E1 system name (see SYSTEMS), seed 0, sample_idx 0..k-1
      prediction    the stored statement (`formal_stmt_pred`)
      old_typecheck typecheck verdict of the original run (Lean 4.7.0-rc2 for RAutoformalizer, 4.8.0 for Apriel)
      old_beq_plus  BEq+ verdict of the original run against the original ProofNet reference (Lean 4.8.0);
                    null where it was not run (the sample did not typecheck then)
      pred_key      key of this prediction in unique.jsonl
  <out>/unique.jsonl       one row per distinct (id, normalized prediction): this is what gets scored.
      model="e1-unique", seed=0, sample_idx=pred_key. Many of the 8 samples per problem repeat, so this
      saves Lean time; analyze.py joins the verdicts back onto predictions.jsonl.

7 of the 374 ProofNet problems were dropped by ProofNet-Verified; their samples are skipped (and counted).

Control rows (in unique.jsonl and predictions.jsonl): the three reference sets themselves, scored as if
they were predictions (models `ref-proofnet`, `ref-proofnet_sharp`, `ref-pnv`). `ref-pnv` must score 100%
against pnv (harness sanity check); the other two measure how often BEq+ itself sees the reference
corrections, which is the ceiling a perfect formalizer would hit under each reference set.

Example:
    git -C ../rethinking_autoformalization show ...  # or a checkout of branch ace-and-results
    python -m experiments.e1.collect --results ../rethinking_autoformalization/results --out results/e1
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
from collections import Counter

from pnv_data import REFERENCE_SETS, load_problems
from score import normalize_prediction

# E1 system -> (folder under results/, how to get the prediction from a stored sample)
SYSTEMS: dict[str, tuple[str, str]] = {
    # RAutoformalizer (Liu et al., ICLR'25) runs, 8 samples per problem, generated for Lean 4.7.0-rc2
    "rautoformalizer-nora": ("v470/result_af_nora", "final"),  # InternLM2-Math-Plus-20B, no retrieval
    "rautoformalizer-ra": ("v470/result_af_ra", "final"),  # InternLM2-Math-Plus-20B, with retrieval
    "rautoformalizer-gtra": ("v470/result_af_gtra", "final"),  # DeepSeekMath, ground-truth retrieval
    # Apriel-1.6-15B-Thinker with RAutoformalizer retrieval, one sample per problem
    "apriel-local": ("results_af_test_apriel", "final"),
    "apriel-api": ("results_af_test_apriel_api", "final"),
    "apriel-header": ("result_apriel_header", "final"),  # Lean header in the prompt
    "apriel-loop": ("result_apriel_loop", "final"),  # compiler-feedback loop, up to 3 turns, last statement
    "apriel-loop-turn0": ("result_apriel_loop", "turn0"),  # the same loop's first attempt (no feedback yet)
}

CONTROL_MODELS = tuple(f"ref-{r}" for r in REFERENCE_SETS)


def pnv_name(proofnet_id: str) -> str:
    return re.sub(r"[.\-|]", "_", proofnet_id)


def pred_key(pnv_id: str, prediction: str | None) -> str:
    norm = normalize_prediction(prediction) if prediction else ""
    norm = re.sub(r"\s+", " ", norm).strip()
    return hashlib.sha1(f"{pnv_id}\n{norm}".encode()).hexdigest()[:16]


def _verdict(sample: dict, key: str):
    v = sample.get(key)
    if isinstance(v, dict):
        v = v.get("is_success")
    return None if v is None else bool(v)


def _load(results_dir: str, folder: str) -> dict:
    # beq_plus.json is a superset of autoformalization.json (same samples + BEq+ verdicts), when present.
    for name in ("beq_plus.json", "autoformalization_postprocessed.json", "autoformalization.json"):
        path = os.path.join(results_dir, folder, name)
        if os.path.exists(path):
            with open(path, encoding="utf-8") as f:
                return json.load(f)
    raise FileNotFoundError(os.path.join(results_dir, folder))


def _old_typecheck(results_dir: str, folder: str) -> dict:
    """{(proofnet_id, sample_idx): verdict} from typecheck.json or the samples' own typecheck_result."""
    out = {}
    for name in ("typecheck.json", "beq_plus.json", "autoformalization.json"):
        path = os.path.join(results_dir, folder, name)
        if not os.path.exists(path):
            continue
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
        for pid, samples in data.items():
            for i, s in enumerate(samples):
                v = _verdict(s, "typecheck_result")
                if v is not None:
                    out.setdefault((pid, i), v)
    return out


def collect(results_dir: str, systems: list[str]) -> tuple[list[dict], Counter]:
    problems = load_problems()
    rows, stats = [], Counter()
    for model in systems:
        folder, mode = SYSTEMS[model]
        data = _load(results_dir, folder)
        old_tc = _old_typecheck(results_dir, folder) if mode == "final" else {}
        for pid, samples in data.items():
            name = pnv_name(pid)
            if name not in problems:
                stats[f"{model}: dropped (not in ProofNet-Verified)"] += len(samples)
                continue
            for i, s in enumerate(samples):
                if mode == "turn0":
                    turns = s.get("turns") or []
                    pred = turns[0].get("lean") if turns else None
                    old_beq = None
                else:
                    pred = s.get("formal_stmt_pred")
                    old_beq = _verdict(s, "beq_plus")
                pred = pred if pred and str(pred).strip() else None
                stats[f"{model}: kept"] += 1
                if pred is None:
                    stats[f"{model}: empty prediction"] += 1
                rows.append(
                    {
                        "id": name,
                        "proofnet_id": pid,
                        "model": model,
                        "seed": 0,
                        "sample_idx": i,
                        "prediction": pred,
                        "old_typecheck": old_tc.get((pid, i)),
                        "old_beq_plus": old_beq,
                        "pred_key": pred_key(name, pred),
                    }
                )
    for ref in REFERENCE_SETS:
        for p in problems.values():
            if ref not in p.references:
                continue
            pred = p.references[ref]
            rows.append(
                {
                    "id": p.name,
                    "proofnet_id": None,
                    "model": f"ref-{ref}",
                    "seed": 0,
                    "sample_idx": 0,
                    "prediction": pred,
                    "old_typecheck": None,
                    "old_beq_plus": None,
                    "pred_key": pred_key(p.name, pred),
                }
            )
            stats[f"ref-{ref}: kept"] += 1
    return rows, stats


def unique_rows(rows: list[dict]) -> list[dict]:
    seen: dict[str, dict] = {}
    for r in rows:
        if r["pred_key"] not in seen:
            seen[r["pred_key"]] = {
                "id": r["id"],
                "model": "e1-unique",
                "seed": 0,
                "sample_idx": r["pred_key"],
                "prediction": r["prediction"],
            }
    # Put control rows and frequent predictions first, so a partial run already covers the most samples.
    freq = Counter(r["pred_key"] for r in rows)
    return sorted(seen.values(), key=lambda u: (-freq[u["sample_idx"]], u["id"], u["sample_idx"]))


def write_jsonl(path: str, rows: list[dict]) -> None:
    with open(path, "w", encoding="utf-8") as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--results", required=True, help="results/ folder of rethinking_autoformalization@ace-and-results")
    parser.add_argument("--out", default="results/e1", help="Output folder")
    parser.add_argument("--systems", default=",".join(SYSTEMS), help="Comma-separated subset of SYSTEMS")
    args = parser.parse_args()

    rows, stats = collect(args.results, [s for s in args.systems.split(",") if s])
    uniq = unique_rows(rows)
    os.makedirs(args.out, exist_ok=True)
    write_jsonl(os.path.join(args.out, "predictions.jsonl"), rows)
    write_jsonl(os.path.join(args.out, "unique.jsonl"), uniq)
    for k, v in sorted(stats.items()):
        print(f"{k:60s} {v:6d}")
    print(f"{len(rows)} samples, {len(uniq)} distinct (id, prediction) pairs to score")


if __name__ == "__main__":
    main()
