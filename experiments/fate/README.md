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
