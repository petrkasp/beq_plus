# E2: stronger formalizers under one protocol

Question: how far do released 7-8B formalizers and a general open model of the
same size get on ProofNet-Verified when they are all scored the same way with
BEq+? This fixes the baselines that E3 (repair loop), E4 (playbook) and E5
(fine-tune) are compared against.

## Protocol

| | |
|---|---|
| Benchmark | ProofNet-Verified, Lean 4.28 snapshot (`data/proofnet_verified/proofnet-verified-4.28.jsonl`, shipped with the harness), 367 statements |
| Models | `kimina-7b` (AI-MO/Kimina-Autoformalizer-7B), `goedel-v2-8b` (Goedel-LM/Goedel-Formalizer-V2-8B), `qwen3-8b` (Qwen/Qwen3-8B, thinking) |
| Seeds | 0, 1, 2 (vLLM engine seed and a per-request seed derived from it) |
| Samples | n = 8 per problem per seed, so 24 per problem per model |
| Prompts | each trained formalizer gets its model-card prompt; Qwen3 gets our prompt, which shows the exact Lean header + helper. Rows with helper defs (21) also show the helper to the trained formalizers (see `models.py`) |
| Sampling | model-card recommendations: Kimina T 0.6 / top-p 0.95 / 2k tokens; Goedel T 0.9 / top-p 0.95 / top-k 20 / 16k tokens; Qwen3 T 0.6 / top-p 0.95 / top-k 20 / 16k tokens |
| Post-processing | identical for all models (`extract.py`): last `lean4` block after `</think>`, last `theorem`, cut at the proof. Model-written imports, `open`s and auxiliary defs are dropped and counted |
| Scoring | the Lean 4.28 harness (`score.py`): typecheck in header + helper, then BEq+ against the verified reference |
| Metrics | TC@1, BEq+@1 (unbiased, over the 8 samples), BEq+@8; mean ± sd over seeds. Cost: generated tokens per correct sample (primary, hardware-independent). GPU-seconds per correct sample is secondary only: jobs land on different GPUs (2-3x speed difference seen), and the GPU is recorded in each `.meta.json` |
| Tests | pairwise, paired over problems: mean difference, 95% bootstrap CI, sign-flip permutation test, Holm over all pairs (`aggregate.py`) |

Optional ablations: `--with-context` (show the header to the trained
formalizers too) and `qwen3-8b-nothink`. Further models from the plan (ReForm-8B,
MathForm-8B, Qwen3.6-27B, RAutoformalizer) need only a new entry in `models.py`.

## Running

```bash
# 0. tests (no GPU, no Lean)
python -m pytest experiments/e2/test_e2.py

# 1. smoke test on 5 problems
qsub -v MODEL=kimina-7b,SEED=0,REPO=$PWD,DATASET=...,EXTRA="--limit 5",TAG=_smoke experiments/e2/run_generate.pbs

# 2. the 9 real jobs: see the header of run_generate.pbs

# 3. score + aggregate -> results/e2/summary.md (Lean project from ./setup_lean_project.sh)
LEAN_PROJECT=~/lean428 WORKERS=3 experiments/e2/run_all.sh   # after `elan default leanprover/lean4:v4.28.0`
```

Rough cost: 367 x 8 x 3 = 8,808 samples per model. Kimina answers in a few
hundred tokens (minutes per seed); the two thinking models likely average a few
thousand tokens, i.e. tens of millions of tokens per model, roughly 1-3 GPU-hours
per seed on one 40 GB A100. Measure on the smoke test before submitting all jobs.

## Things to check before the real run

- Diff the prompts in `models.py` against the current model cards (the run stores every prompt).
- Kimina writes its own header; statements that rely on an `open` it wrote but ProofNet-Verified's header lacks will fail to typecheck. `model_opens` records these, so the size of the effect can be reported.
- Fraction of thinking-model samples cut at the token limit (`truncated`); raise `max_tokens` if it is above a few percent.

## Scoring failures

Rows whose scoring failed for infrastructure reasons (`typecheck_timeout`, `beq_timeout`,
`lean_error`, `harness_exception`) are never counted as wrong. They are re-scored on resume, at
most `--max-attempts` times. Rows still flagged after two attempts at 120 s are re-scored once
with `TIMEOUT=600`. Rows that only resolved at 600 s must be reported, since BEq+'s
per-call timeout is part of the metric's definition. Rows that never resolve are left out
(`aggregate.py --flagged exclude`), and the pessimistic bound is `--flagged fail`.

## Results (2026-12-09, strict BEq+ guard, scorer rev 5)

> **Contamination (2026-12-22).** Kimina was trained on ProofNet and copies 22.8% of its samples from the
> original references word for word, including flawed ones. Its scores below, and its lead over Goedel, are
> not evidence of better formalization. See `experiments/repro/README.md`, section 5.

Full tables with the significance tests: `results/e2/summary.md`. Per-sample data on branch
`e2-results`, `results/e2/compact/` (strict at 7f298ac, upstream guard at a3f05be).

| model | TC@1 | BEq+@1 | BEq+@8 | BEq+@1 / @8, upstream guard | tokens / correct |
|---|---|---|---|---|---|
| Kimina-Autoformalizer-7B | 71.2 ± 1.0 | 31.1 ± 0.1 | 43.8 ± 0.2 | 32.0 / 44.6 | 311 |
| Goedel-Formalizer-V2-8B | 63.3 ± 0.4 | 23.5 ± 0.3 | 37.5 ± 1.0 | 24.8 / 38.4 | 2,743 |
| Qwen3-8B (thinking) | 9.6 ± 0.6 | 1.7 ± 0.1 | 6.7 ± 0.6 | 2.2 / 7.4 | 198,045 |

Mean ± sd over 3 seeds, 8 samples per problem, 367 problems. All pairwise
differences are significant after Holm (largest p: Kimina vs Goedel at @8, 0.045).
42 samples still time out at typecheck even at 600 s and are left out; counting
them as wrong lowers no number by more than 0.2 points. Kimina and Goedel together
solve 234 distinct problems at least once across 24 samples (Kimina 175, Goedel
153, 59 only by Goedel).

Observations:
- Qwen3-8B mostly writes Lean 3 / invented Mathlib names (`[group G]`, `isOpen`,
  `IsAbelian`); extraction was checked by hand on 40 raw outputs.
- Goedel-V2 loses 4.7% of samples to `Unknown constant` errors, largely names
  renamed or removed by Mathlib 4.28 (`Complex.abs`, `FiniteDimensional.finrank`):
  Mathlib version drift penalises models trained on older Mathlib.
- Kimina writes exactly the `open` lines of ProofNet's headers, i.e. it has seen
  this benchmark's format.
- Scoring fixes made along the way (all affected rows re-scored): typed `let`
  statements were cut as proofs (`lean_fixes.py`, rev 2), `simp_all_arith!`
  silently failed on Lean 4.28 inside BEq+ (rev 3), OOM-killed Lean workers read
  as "not proven" (rev 4), and the strict guard (rev 5) blocks proofs of targets
  that are provable on their own, which turned 228 upstream-correct samples into
  not proven without changing the ranking.
