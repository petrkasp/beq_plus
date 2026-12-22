# Reproducing published numbers (plan, 2026-12-14)

Goal: check that our harness and model setups give the numbers other papers report,
or explain why not.

## 1. Lean / benchmark versions we use

| Setting | Lean / Mathlib | References | Why |
|---|---|---|---|
| E0 metric replication (BEq, BEq+ on ProofNetVerif, Human Equivalence) | 4.7.0-rc2 (BEq), 4.8.0 (BEq+) | Poiroux's ProofNetVerif, Liu's Human Equivalence | the versions those papers used; 4.8 BEq+ reproduces Poiroux exactly (551/7/591) |
| Thesis experiments E1-E4 | 4.28.0 (Mathlib 8f9d9cf) | ProofNet-Verified `data/archive/proofnet-verified-4.28.jsonl` | the snapshot the PNV authors verified with formal proofs (`proofnet-verified_gt-4.28.zip`) and ported the original ProofNet to |

- **4.28 vs 4.34.** PNV's repo root moved to Lean 4.34 (for grind, Canonical, Lean-SMT). The
  4.34 file differs from the 4.28 archive in exactly 4 of 367 statements, all Mathlib renames
  (`IsSolvable` -> `Group.IsSolvable` x3, `LocPathConnectedSpace` -> `LocallyPathConnectedSpace`);
  headers and helpers are identical. So it is the same benchmark. Our copy of the 4.28 file is
  byte-identical to upstream's archive. Staying on 4.28 is correct: the formal proofs are only
  published for 4.28, the original-ProofNet port exists only for 4.28, and all our scored data
  (E1-E3) is on 4.28. Moving to 4.34 would cost a full re-score and make the trained formalizers
  (Mathlib of early/mid 2025) lose even more to renames.
- **Original ProofNet on 4.28: we do run it.** E1 scores every prediction against PNV, the
  original ProofNet (4.28 port by the PNV authors, `proofnet-original-4.28.jsonl`) and ProofNet#
  (only the statements that still typecheck on 4.28; ProofNet# targets 4.7-4.16).
- **PNV on 4.8: possible but not worth it.** Nobody has ported PNV back to the Mathlib of May 2024.
  We would have to hand-port 367 statements (and helper defs) across ~2 years of Mathlib
  renames, and the port would be ours and unverified (no proofs), which defeats the point of a
  verified reference. The one thing 4.8 buys is the original BEq+ behaviour; we measured that
  on ProofNetVerif instead (4.8 vs 4.28+simp fix: recall 49.0 vs 49.2 on comparable rows).

## 2. Published model numbers we can compare to

| Source | What | Reproducible? |
|---|---|---|
| Kimina-Prover Preview (arXiv 2504.11354, App. C.2.3) | Kimina-Autoformalizer: ~90% compile, 66% accuracy (LLM judge), greedy, internal human-curated ~1,000-problem set | No: test set and tuned judge prompt not released |
| Goedel-Prover-V2 (arXiv 2508.03613, Table 1) | 300 Omni-MATH problems, compile + LLM judge: Goedel-Formalizer-V2 228 pass (the 32B model, per the 8B model card), Kimina 161 | Only approximately: the 300 problems are not listed; judge prompt in App. C; Lean 4.9.0-rc1 |
| Qwen3 tech report | no autoformalization numbers | n/a |
| **ReForm (ICLR 2026, arXiv 2510.24592, Tables 1 and 4)** | **all three E2 models on ProofNet test (186)**: syn (compiles) / sem (compiles + judged faithful by Qwen3-235B-A22B; Table 4 uses CriticLean-14B) | **Yes, best target.** Test set released (`Chen-GX/ReForm` `data/test/proofnet_testset.jsonl`), CriticLean prompt released (`lean_plugins/critic_lean_prompt.py`); Lean checked via a Kimina Lean server (version not stated); baseline prompts not released |
| Poiroux et al. (EMNLP 2025, arXiv 2406.07222, Tables 8-9) | BEq+ on ProofNet# test, 12-shot Llemma-7B/34B, Llama3-8B, GPT-4o, Lean 4.8 | Yes for the open models (1 GPU, greedy, short); needs their 12-shot prompt |
| ProofNet-Verified paper (Ground False, NeurIPS 2026 D&B) | BEq+ of six Claude Opus 4.6 / Qwen 3.5 configurations on 353 items, against original and corrected references (Table 4) | **No, not exactly**: predictions, prompts and scorer are not released (see section 4). The cleaning effect can be tested on our own predictions |

### ReForm vs our E2 on the same 184 ProofNet-test problems (existing data, no new runs)

| Model | ReForm syn | ReForm sem (Qwen3-235B) | ReForm sem (CriticLean) | our TC@1 | our BEq+@1 (strict, PNV refs) |
|---|---|---|---|---|---|
| Kimina-Autoformalizer-7B | 53.2 | 23.6 | 22.0 | 71.3 | 29.7 |
| Goedel-Formalizer-V2-8B | 70.4 | 47.3 | 54.8 | 64.8 | 22.7 |
| Qwen3-8B | 7.5 | 5.9 | 7.0 | 10.5 | 1.8 |

184 = the 186 ProofNet# test ids minus the 2 PNV dropped. Ours averages all 24 samples per
problem (3 seeds x 8), infrastructure timeouts excluded.

The ranking of Kimina and Goedel flips. Candidate reasons, each testable:
1. **Metric.** Strict BEq+ has ~43-46% recall on 4.28, so it undercounts both models; a
   reference-free LLM judge may be lenient, and more so towards Goedel's output style. Test: run
   CriticLean-14B on our E2 samples and compare with BEq+ per sample. This also feeds the BEq+
   false-negative work.
2. **Lean version.** On 4.28 Goedel loses samples to removed names: `Complex.abs` (261 failed
   samples) and `FiniteDimensional.finrank` (83) alone are ~3.9 TC points; Kimina has no
   comparable cluster. Not enough to flip the ranking by itself.
3. **Kimina setup.** ReForm's Kimina compile rate (53%) is far below ours (71%), which suggests a
   different prompt or post-processing (Kimina writes its own header; we drop it and use the
   PNV header).

## 3. Proposed runs (none started yet)

| # | Run | Compute | Status |
|---|---|---|---|
| R1 | ReForm Table 4 ProofNet column: CriticLean-14B judge over our E2 samples (test split, all seeds), plus ReForm's own test file | 1 GPU, a few hours | ready to write |
| R2 | ReForm syn: typecheck E2 Kimina/Goedel predictions on an older Lean (4.15 / 4.19) | CPU only, cloud sandbox | ready to write |
| R3 | Poiroux Table 8: 12-shot Llemma-7B greedy on ProofNet# test, BEq+ on 4.8 (target 6.5 test / 6.0 valid) | 1 GPU, < 1 h | need their 12-shot prompt |
| R4 | PNV paper's claim (corrected references raise scores and widen the model gap) on E2 predictions: `score.py --references` against the original ProofNet | CPU only | supported by the harness |

## 4. ProofNet-Verified paper, Table 4 (checked 2026-12-22)

BEq+ pass rates on 353 items (367 minus 14 whose original reference is an `instance`; E1 found the
same 14 unscorable):

| Autoformalizer | ProofNet | ProofNet-Verified |
|---|---|---|
| Claude Opus 4.6, high / low effort | 22.4 / 21.0 | 35.7 / 35.1 |
| Qwen 3.5 397B, thinking / no thinking | 18.4 / 19.3 | 30.6 / 27.2 |
| Qwen 3.5 27B, thinking / no thinking | 18.7 / 18.4 | 25.8 / 25.8 |

Not released, as far as we could find: we checked the full git history, all tags and the releases
page of `marcusm117/ProofNet-Verified`, the Hugging Face dataset, and the author's public repo list.
There are only statements, proofs, audit labels and two dataset scripts. The paper does not give:

- the predictions, or per-item BEq+ verdicts;
- the autoformalization prompt, temperature, or whether compile feedback was used;
- the BEq+ version, timeout, or any handling of `simp_all_arith!`, which is an error on Lean 4.28 and
  silently disables a BEq+ step in the upstream code. If they ran upstream BEq+ unchanged, their
  rates are too low.

Two more obstacles: every configuration is a single run (at 26% on 353 items the binomial standard
error is about 2.3 points), and the references changed after the first release (10 of the 366
statements present in both differ between tag v4.28.0 and the current 4.28 archive; one was added).

`marcusm117/DNA` (their ICLR 2026 paper) does contain a prompt and a BEq+ copy, but for Lean 4.7 and
ProofNet-Hard (19 problems), with no sign that Table 4 used them.

## 5. Kimina was trained on ProofNet (found 2026-12-22)

The Kimina-Prover Preview report says so (arXiv 2504.11354, App. C.2.1): the autoformalizer's supervised
fine-tuning data "aggregates formal problem pairs from multiple sources: PutnamBench, miniF2F, ProofNet, and
Compfiles". Our samples show it (`python -m experiments.repro.contamination --compact results/e2/compact`,
data on branch `e2-results`; same text up to theorem name, comments and whitespace):

| model | samples | = original statement (problems) | = original, where it is flawed | = corrected, where original is flawed |
|---|---|---|---|---|
| Kimina-Autoformalizer-7B | 8,808 | 22.8% (177) | 14.0% (73) | 2.0% (16) |
| Goedel-Formalizer-V2-8B | 8,808 | 1.0% (14) | 0.0% (1) | 0.2% (4) |
| Qwen3-8B | 8,808 | 0.3% (7) | 0 | 0 |

Kimina even copies arbitrary mistakes: a self-referential set in Rudin 2.27b (22 of 24 samples) and
`finrank U` with U in the scalar slot in Axler 5.24 (15 of 24).

Effect on E2 (BEq+@1 against ProofNet-Verified, all three seeds):

| problems | n | Kimina | Goedel | Qwen3 | Kimina - Goedel |
|---|---|---|---|---|---|
| all | 367 | 31.1 | 23.5 | 1.7 | +7.6 (p = 0.002) |
| original reference faithful | 162 | 59.1 | 30.1 | 2.4 | +29.0 (p < 0.001) |
| original reference flawed | 205 | 9.0 | 18.3 | 1.2 | -9.3 (p < 0.001) |

Neither subset is a fair comparison: memorised statements count as right in the first and wrong in the
second. So E2 does not show which of the two formalizes better.

Is Goedel clean? No sign of copying, but it cannot be confirmed. Its report (arXiv 2508.03613, Sec. 2.2) says
the formalizer started from 50K statements written by Claude Sonnet 4 and then trained on its own filtered
outputs, but not where the informal problems came from; the model card doesn't say either. Statements written
by a model would not carry ProofNet's own wording or mistakes, and we see one such match in 8,808 samples.
Its overall match rate is what a clean model shows: our E5a fine-tune, whose training data was
decontaminated against ProofNet, matches 1.2% of its samples (10 problems, all short statements with one
natural form; preliminary, reported by the E5a thread).

Effect on the paper's claim (`clean_refs.py` on branch `e1-refs-results`; 353 problems; Kimina and Qwen3 three
seeds, **Goedel one seed, preliminary**; full tables in `results/clean_refs_preliminary.md`), BEq+@1:

| | ProofNet | ProofNet-Verified | change [95% CI] |
|---|---|---|---|
| Goedel-Formalizer-V2-8B | 15.4 | 22.7 | +7.3 [+4.8, +10.0] |
| Qwen3-8B (thinking) | 1.1 | 1.7 | +0.6 [+0.2, +1.1] |
| Kimina-Autoformalizer-7B (trained on ProofNet) | 42.3 | 32.3 | -10.0 [-13.9, -6.2] |
| gap Goedel - Qwen3 | +14.3 | +21.0 | +6.7 [+4.3, +9.2] |

The claim holds for the two models that show no copying: both gain, and the gap between them widens. It fails
for the model trained on the original references. All changes come from the 191 scorable problems with flawed
originals (Goedel 2.8 -> 15.9, Kimina 28.2 -> 9.6); on the 162 faithful ones every model stays within 0.5
points. On the flawed problems the order of Kimina and Goedel even reverses with the references.
