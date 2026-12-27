# FATE: second benchmark

Why, and what each file in `data/fate` is: `data/fate/README.md`.

**Which model on which benchmark.** A model appears only on a benchmark it was not knowingly trained on.
Kimina-Autoformalizer (trained on ProofNet) and MathForm-8B (its training set contains ProofNet problems) appear on
FATE only. Goedel-Formalizer-V2, Qwen3-8B and the fine-tuned Qwen3-8B (E5a) appear on both.

**Protocol.** As E2: model-card prompts, 3 seeds x 8 samples, strict BEq+, results on the 220 problems of `fate_clean()`.

**Run.** MetaCentrum frontend, in `~/beq_plus_fate` (a checkout of this branch): `DRY=1 experiments/fate/submit.sh`, then
without `DRY`. When PBS starts no jobs, `jupyter.sh` does the generation in a GPU notebook. `k8s_generate.yaml` does it as a
batch job on CERIT-SC Kubernetes (all models except the fine-tuned one, whose adapter is on MetaCentrum); copy the
files out with `k8s_fetch.yaml` into `results/fate/generated`, then score with
`MODELS="..." experiments/fate/submit.sh score`. It installs the same vLLM as E2 but not necessarily the same
transformers version; the versions used are written to `/work/fate/requirements.txt`.

**Known limit.** Only the last theorem of an answer is kept, checked under the reference's `open` lines (E2's rule). Most
FATE references open nothing, so a statement that relies on the model's own `open Polynomial` fails to compile. The
rows keep `model_opens`, so this can be measured.

**Scoring.** `run_score.pbs` calls `score.py` with two options that the first ProofNet-Verified runs did not have:

- `--universe-retry`: `beq_plus_univ` is the headline number, `beq_plus` is plain strict BEq+ (`results/universes`).
- `--model-opens`: an answer that does not typecheck in the problem's header is tried again with the `open` lines the
  model wrote itself, and then compared with the reference under the same lines. ProofNet-Verified's headers open the
  usual namespaces; 224 of the 309 FATE headers open nothing, and 80% of Kimina's answers bring their own lines. Without
  them, 25.3% of 659 Kimina answers on the clean problems (seed 0, samples 0-2) typecheck, with them 31.3%.
  ProofNet-Verified doesn't need the option: of 782 distinct Goedel statements that fail there (a random sample; all of
  them came with `open` lines), none typechecks with these lines added, and the prompts of the Qwen3-8B models show the
  header, so that they write no lines of their own (34 of 26,424 answers do).

`python -m experiments.fate.analyze results/fate/scored/*.jsonl --out results/fate/summary` writes the tables.

**Copying check** (27 Dec 2026; answers on the branch fate-results). Share of answers that equal the reference word for
word, without names, comments and spaces; 3 seeds x 8 samples:

| model | original ProofNet | FATE, clean 220 | problems | FATE, the 72 with a text match |
|---|---|---|---|---|
| Kimina-Autoformalizer-7B | 22.8% | 0.11% | 2 | 2.5% |
| Goedel-Formalizer-V2-8B | 1.0% | 0.45% | 3 | 2.1% |
| MathForm-8B | not run (trained on some of it) | 0.28% | 5 | 2.4% |
| Qwen3-8B fine-tuned (E5a) | 1.2% | 0.08% | 1 | 4.1% |
| Qwen3-8B, no thinking | 0.1% | 0.00% | 0 | 0.1% |
| Qwen3-8B, thinking | 0.3% | 0.09% | 1 | 0.4% |

Kimina does not stand out on FATE as it does on ProofNet. The check finds only literal copies: a model can have seen a
problem without reproducing its reference.

**For the error analysis: old Mathlib names.** Answers are scored on Lean 4.28 as written, also when they use a name that
Mathlib has since renamed. On the clean 220 problems this mostly hits Goedel: 2.4% of its samples (127 of 5,280) fail to
compile only because `FiniteDimensional.finrank` is now `Module.finrank`, against one sample of the fine-tuned Qwen3-8B
(measured in PR 40). We don't translate names: picking the ones to fix after seeing the answers would favour the models
whose errors we looked at. Report this as an upper bound on what the rename costs Goedel.
