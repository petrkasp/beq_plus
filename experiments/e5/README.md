# E5a: plain QLoRA fine-tune of Qwen3-8B

Question: how much does a small, plain supervised fine-tune on public informal → Lean 4
statement pairs move a general 8B model towards the trained formalizers (Kimina, Goedel)
on ProofNet-Verified, under the E2 protocol?

## Training data (`prepare_data.py`, `typecheck_filter.py`)

| source | what | used |
|---|---|---|
| Herald statements (FrenzyMath, Apache-2.0) | 580K pairs: Mathlib 4 lemmas (`*_extracted`) with LLM-written informal statements, plus augmented problems (`extract_aug_*`) | sample of 50K before the Lean filter, 75% from ProofNet's subjects (algebra, analysis, topology, linear algebra, number theory; `TOPIC_RE`) |
| NuminaMath-LEAN (project-numina, Apache-2.0) | 104K competition problems with Lean 4 statements | only the ~20K formalized by people (`author == "human"`); rows written by their autoformalizer (= Kimina, an E2 baseline) are skipped |

Not used: Lean Workbook (autoformalized by an InternLM model, contest-only), MMA (fragments
that mostly don't typecheck).

Pipeline:

1. **Parse**: header must be imports + `open` lines only, exactly one theorem; dropped otherwise.
   Herald's tactic-state lemmas (`*_tac_*`, 202K rows, often trivial like `¬False`) are dropped.
   Dedupe on the formal statement without its name.
2. **Decontaminate** against ProofNet (374), ProofNet# (371), ProofNet-Verified (367) and its
   4.28 port of the originals: informal word 5-gram containment ≥ 0.35 or any shared 13-gram;
   formal token 5-gram containment ≥ 0.5 (names removed). Herald's `extract_aug` part does
   contain ProofNet problems (e.g. Rudin 2.24, Artin 11.4.6c, Putnam 2000 A2); a paraphrase of
   Artin 11.4.6a scored 0.44, which set the thresholds. Removed rows: `contaminated.jsonl`.
   Training uses no benchmark data, so no cross-fitting is needed.
3. **Lean 4.28 filter**: every statement must elaborate on the ProofNet-Verified toolchain
   (Mathlib v4.28.0) with `autoImplicit false`. Herald's `*_extracted` lemmas lose Mathlib's
   `variable` binders; they are repaired by adding `{X : Type*}` for unbound type variables and
   `Type*` for unbound universe names, then re-checked. Unknown results (timeouts) are not
   counted as failures (none expected for statements alone).
4. **Finalize**: `train.jsonl.gz` rows `{id, source, name, header, informal_stmt, formal_stmt}`.

## Model and training (`train.py`, `run_train.pbs`)

- Prompt: E2's Qwen3 instruction (`QWEN_INSTRUCTION`: exact Lean context + theorem name +
  informal statement), non-thinking. Target: the theorem in a ```lean4 block ending
  `:= by sorry`. Loss on the target only.
- QLoRA: NF4 + double quantization, bf16 compute; LoRA r 64, alpha 128, dropout 0.05 on all
  attention + MLP projections; paged 8-bit AdamW, lr 2e-4 cosine, 3% warmup; effective batch 64;
  2 epochs; 1% held out for eval loss.

## Evaluation (E2 protocol)

ProofNet-Verified 4.28, 367 problems, seeds 0-2, n = 8, scored by `score.py` (strict-guard
BEq+ = thesis default; typecheck). Config `qwen3-8b-e5a` (vLLM LoRA, Qwen's non-thinking
sampling T 0.7 / top-p 0.8 / top-k 20, 2,048 tokens). Matched baseline: `qwen3-8b-nothink`
(same prompt and sampling, no adapter). Also compared with E2's Kimina, Goedel and Qwen3
(thinking).

```bash
# generate (one job per seed), then score with E2's scoring job
for s in 0 1 2; do
  qsub -v MODEL=qwen3-8b-e5a,SEED=$s,REPO=$PWD,EXTRA="--lora $PWD/results/e5/train/e5a/adapter" experiments/e2/run_generate.pbs
  qsub -v MODEL=qwen3-8b-nothink,SEED=$s,REPO=$PWD experiments/e2/run_generate.pbs
done
# outputs land in results/e2/generated/; score each with experiments/e2/run_score.pbs (OUT_DIR=results/e5/scored)
```

Flagged rows (Lean timeouts) are re-scored and never counted as 0 (`aggregate.py --flagged exclude`).

## Data built (2026-12-20)

`data/e5/train.jsonl.gz`: **53,370 pairs** = Herald 36,804 (of 50,000 sampled; 14,710 rows
repaired: unbound type variables, universes, `∑ x in s` syntax) + NuminaMath-LEAN human 16,566.
Decontamination removed 431 rows (`contaminated.jsonl`). Every statement elaborates on Lean
4.28 / Mathlib v4.28.0 with `autoImplicit false`; no check timed out. Counts:
`build_stats.json`, `finalize_stats.json`; per-row Lean results: `candidates.tc.jsonl.gz`.
Built in the cloud sandbox (3 Lean workers, ~1 h).
