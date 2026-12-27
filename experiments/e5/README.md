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
# generate: PBS (one job per model and seed) ...
qsub -v MODEL=qwen3-8b-nothink,SEED=$s,REPO=$PWD experiments/e2/run_generate.pbs
qsub -v MODEL=qwen3-8b-e5a,SEED=$s,REPO=$PWD,EXTRA="--lora $PWD/results/e5/train/e5a/adapter" experiments/e2/run_generate.pbs
# ... or, without the PBS queue, in a CERIT-SC JupyterHub GPU notebook (used for the 3 reported E5a seeds):
#   experiments/e5/jupyter_generate.sh
# score with experiments/e2/run_score.pbs (OUT_DIR=results/e5/scored), then once more with TIMEOUT=600,MAX_ATTEMPTS=3
# tables (scored files: branches e2-results and e5-results):
python -m experiments.e5.analyze --out results/e5/summary --train data/e5/train.jsonl.gz \
    results/e2/compact/*.shard*.jsonl results/e5/compact/qwen3-8b-*_s?.jsonl results/e5/recheck_compact/*.jsonl
```

Flagged rows (Lean timeouts, crashes) are re-scored and never counted as 0 (`aggregate.py --flagged exclude`).

## Results (2026-12-22, with the universe retry since 2026-12-27)

BEq+ here is strict BEq+ with the universe retry (`Type` against `Type*`, `universe_retry.py`). Without it the
baselines lose up to 1.3 points at @1 and E5a none. Full tables: `results/e5/summary.md`. Per-sample data, generations and training logs: branch `e5-results`.

| model | TC@1 | BEq+@1 | BEq+@8 | BEq+@1, faithful / flawed originals |
|---|---|---|---|---|
| Qwen3-8B, non-thinking (matched baseline) | 11.9 | 2.3 | 4.2 | 4.2 / 0.8 |
| Qwen3-8B, thinking (E2) | 9.6 | 3.0 | 10.4 | 4.1 / 2.2 |
| **Qwen3-8B + E5a** | **52.6** | **17.9** | **29.1** | **24.7 / 12.6** |
| Goedel-Formalizer-V2-8B (E2) | 63.3 | 23.8 | 37.8 | 30.7 / 18.3 |
| Kimina-Autoformalizer-7B (E2), **trained on ProofNet** | 71.2 | 32.0 | 44.1 | 60.6 / 9.4 |

Mean over 3 seeds; per-seed sd of E5a is at most 0.4 points.

- The fine-tune adds 15.7 points BEq+@1 over the matched baseline (95% CI 12.6 to 18.9). Training
  took 6.4 h on one GPU; held-out loss 0.128.
- Goedel stays ahead by 5.8 points at @1 (CI 2.4 to 9.3, Holm p = 0.002) and 8.7 at @8. This is the
  main comparison. Goedel shows no sign of copying references, but its authors don't disclose where
  their informal problems come from, so overlap with ProofNet can't be ruled out.
- Kimina is not a fair comparison. Its training data includes the original ProofNet pairs (arXiv
  2504.11354, App. C.2.1), and 22.8% of its samples copy the original reference word for word. That
  inflates its score where the original is faithful and lowers it where the original is flawed (last
  column; flawed = the ProofNet-Verified audit says the original statement is not faithful). Neither
  subset shows which model is better.
- E5a itself: no training statement equals a ProofNet or ProofNet-Verified reference, and 1.2% of its
  samples match an original (10 problems, all short statements with one natural form; Goedel 1.0%).

Notes on the measurement:

- E5a's answer limit is 2,048 tokens, the baselines' is 4,096 (non-thinking) or 16,384 (thinking). 24 of
  8,808 E5a answers were cut; the 10 in seed 0 were read and all are endless repetition loops.
- The E5a seeds ran in a notebook on an A10, the matched baseline on an L40S, with the same vLLM version.
- Part of seed 0 was scored with a 24 GB cap per Lean process. At the cap Lean fails to read its library
  files, which was recorded as ill-typed (15 rows). 588 rows were re-scored without the cap: 5 changed
  (1 now passes BEq+). `score.py` now flags this case. 1 E5a row is still flagged and left out.

## Why the fine-tune helps (`why.py`, 2026-12-27)

Full tables: `results/e5/why.md`. Existing outputs only, no new generation.

- **Mostly Lean 4 and Mathlib, not mathematics.** Statements that typecheck went from 11.9% to 52.6%.
  Syntax errors fell from 26% to 4% of samples; statements with a name that doesn't exist in Mathlib fell
  from 52% to 16%. Only 8% of the base model's statements would be fixed by respelling Lean 3 names
  (`metric_space`); the rest use names it made up (`IsAbelian`, `Compact`).
- **Style accounts for a small part, and plain BEq+ counts it as skill.** The base model writes `{X : Type}`,
  the references `Type*`, and strict BEq+ rejects that even when nothing else differs. With the universe retry
  the base model scores 2.3% instead of 1.5% and thinking Qwen3 3.0% instead of 1.7%, while E5a stays at 17.9%.
  So the fine-tune is worth a factor of 8, not 12.
- **Meaning improves less.** Where both typecheck (81 problems), 28% of E5a's typechecked samples pass
  against 16% for the matched baseline (+12 points, CI 4 to 20). Against the *thinking* base model there is
  no clear difference (40% vs 34% on 108 problems, CI -1 to 14): it mostly understands the problems, but
  can't write them in valid Lean.
- **The gain follows the training data.** Split by how often the training set uses the rarest Mathlib name
  the reference needs: over 20 uses, E5a scores 21-23%; 1 to 20 uses, 13%; never, 0.9% (28 problems, where
  Goedel gets 11.5%). Difficulty explains part of it, since Goedel also drops, but less.
- **What is left.** Names that don't exist are still in 16% of E5a's samples. Reading 60 typechecked samples
  that fail BEq+ (30 per model, one per problem, labelled by Claude with the model hidden, though its style
  often shows): the baseline's are 9 correct, 2 close, 19 wrong; E5a's 12 correct, 7 close, 11 wrong.
  "Close" is one missing or extra side condition. BEq+ therefore understates both.

## Follow-up runs (`followup.sh`)

Same recipe, prompt and 533 held-out rows as E5a; each run then generates on ProofNet-Verified and FATE.

| run | training data | question |
|---|---|---|
| `full` | all usable Herald + human NuminaMath-LEAN: 170,945 pairs | does covering more of Mathlib help? |
| `noaug` | `full` without Herald's `extract_aug_*` rows: about 77,000 pairs | is it Mathlib coverage or volume? |
| `n3k`, `n13k` | nested subsets of E5a's data (3,300 and 13,200) | data-size curve |
| `herald16k`, `numina16k` | 16,000 pairs from one source | which kind of data |
| `leanonly` | E5a's Lean statements, informal text and theorem name hidden | does seeing Lean code alone give the gain? |

`train_full.jsonl.gz` (171K pairs: 60.5K Mathlib lemmas, 93.9K `extract_aug_*`, 16.6K human NuminaMath-LEAN) was
built like E5a's set from the whole pool (`build --herald 1000000 --topic-share 0.5`, Lean filter,
`finalize --also-exclude data/fate/fate-4.28.jsonl`), and is also filtered against FATE (36 rows removed, informal
test only). No statement equals a ProofNet, ProofNet-Verified or FATE reference. `extract_aug_*` are competition
problems formalized by a model and are noisier: 2.6% contain `^ (1 / 3)`-style integer division, against 0.01% of
the Mathlib lemmas. They make up 40% of E5a's data and 55% of the full set.

The rarest name a reference needs occurs over 200 times for 117 problems in `full` and 114 in `noaug`
(E5a: 82), 1 to 20 times for 81 and 77 (E5a: 116), and never for 25 and 31 (E5a: 28). Smaller sets also get fewer optimizer steps (2 epochs each).

Run on Kubernetes (`k8s_followup.yaml`) or PBS (`run_followup.pbs`), score with `run_score_followup.pbs`.

## Data built (2026-12-20)

`data/e5/train.jsonl.gz`: **53,370 pairs** = Herald 36,804 (of 50,000 sampled; 14,710 rows
repaired: unbound type variables, universes, `∑ x in s` syntax) + NuminaMath-LEAN human 16,566.
Decontamination removed 431 rows (`contaminated.jsonl`). Every statement elaborates on Lean
4.28 / Mathlib v4.28.0 with `autoImplicit false`; no check timed out. Counts:
`build_stats.json`, `finalize_stats.json`; per-row Lean results: `candidates.tc.jsonl.gz`.
Built in the cloud sandbox (3 Lean workers, ~1 h).
