# E1 results: reference errors and stored predictions (2026-12-09)

Internal working notes, not thesis text. Numbers come from `results/e1/summary.md` (strict BEq+ guard, scorer
rev 5 on every row with a BEq+ success; 2 verdicts still flagged and left out). Main tables use the 330
problems where all three references are scorable on Lean 4.28.

## Headline

1. **On 4.28, per-sample verdicts disagree on 1.4-9.2% of samples, and almost only where the audit calls the
   old reference unfaithful.** On problems whose ProofNet reference is audited *faithful*, the ProofNet and
   ProofNet-Verified verdicts disagree on at most 0.6% of samples. On *unfaithful* ones they disagree on
   8.4% (NoRA), 9.0% (RA) and 16.5% (GT-RA) of the RAutoformalizer samples. So nearly all flips are on problems
   whose reference the audit marks as wrong.

2. **The direction depends on the system, so reference errors do not simply "deflate" scores.**

   | system | BEq+@1 PNV | BEq+@1 ProofNet | @8 PNV | @8 ProofNet | @8 diff (Holm p) |
   |---|---|---|---|---|---|
   | RAutoformalizer NoRA | 10.0 | 8.9 | 21.8 | 18.5 | +3.3 (0.12) |
   | RAutoformalizer RA | 11.6 | 10.0 | 23.9 | 20.6 | +3.3 (0.12) |
   | GT-RA (DeepSeekMath) | 17.3 | 20.7 | 27.9 | 33.6 | **-5.8 (0.03)** |

   The InternLM runs are *penalized* by the old references (more PNV-correct samples marked wrong than the
   other way round: 82 vs 51, 94 vs 49). GT-RA is *rewarded*: 174 samples are correct only against the flawed
   ProofNet statement, 85 only against PNV. Its rewards concentrate on 40 problems, often all 8 samples.
   GT-RA retrieves the ground-truth Mathlib dependencies, which are taken from the reference statement, so
   the flawed reference's structure leaks into the prompt. That is a concrete example of an evaluation artifact:
   the "oracle retrieval" upper bound of the RAutoformalizer paper is partly an upper bound on copying the
   reference, including its errors. Against ProofNet# the same pattern appears, weaker (@8: -4.6, Holm p 0.007).
   The audit error types of those 40 problems are mostly "misunderstanding of the informal statement" (17) and
   missing premises (14).

3. **Apriel runs (one sample) are too small to show a reference effect** (|diff| <= 1.2 points, all p > 0.29).

4. **14 original ProofNet references are `instance` declarations, not theorems** (e.g. "G is abelian" written
   as `instance : CommGroup G`). BEq+ cannot compare against them, so under the original protocol every
   prediction there is wrong by construction. That cost 7 / 17 / 10 PNV-correct RAutoformalizer samples.
   21 ProofNet# references no longer elaborate on 4.28, and 2 are `def`s.

5. **BEq+ recovers the audit almost exactly.** Scoring the ProofNet reference as a prediction against PNV
   agrees with the audit's faithful / not-faithful label on 359 of 367 problems (158 + 201; 4 + 4 disagree).
   For ProofNet# it agrees on 333 of 367 (29 audited faithful but not proven equivalent, which is BEq+'s known
   recall gap). Overall, 44% of ProofNet and 65% of ProofNet# references are BEq+-equivalent to PNV.

6. **Toolchain drift is real but small next to the reference effect, and part of it is fixed false positives.**
   Of the samples the 2025 runs scored correct (BEq+, Lean 4.8, ProofNet), 32 / 41 / 60 (NoRA / RA / GT-RA)
   are no longer proven against the same reference on 4.28. 6 / 2 / 20 go the other way. 120 / 78 / 216
   samples that typechecked then no longer typecheck (Mathlib renames). Some of the lost successes were
   false positives of the original BEq+ guard, where the reference is a Mathlib lemma that `exact?` proves on
   its own (all 25 stored successes on Rudin 1.1a). The strict guard rejects these.

## Caveats

- The stored predictions were generated for Lean 4.7/4.8. Rows that fail to typecheck on 4.28 count as wrong
  under all three references alike, so the comparison stays paired. For RA, TC@1 went from 55.6% (4.8) to
  53.1% (4.28).
- BEq+ has false negatives (recall about 48% on ProofNetVerif), so "penalized" counts are lower bounds.
- The strict guard rejects a reference against *itself* on 2 problems (Axler 1.3, Herstein 2.8.15), where the
  statement is provable outright. That is the expected cost of the guard; report it.
- The audit labels ship with ProofNet-Verified. They come from a semi-automated pipeline: Lean proofs of q and of ¬q (106 of the 205 unfaithful items are refuted formally), an iterative LLM faithfulness judge, and human review of the 53 items the judge flagged. So the faithful / not-faithful split is only partly formally certified, and BEq+ agreeing with it on 359/367 is agreement with that pipeline, not with pure human labels.
- Only 1 sample for the Apriel systems, and the RAutoformalizer runs are single seeds with 8 samples.

## Files

- `results/e1/summary.md`: all tables. `results/e1/flips.jsonl`: every flipped sample with its audit label,
  the input for the manual audit. `results/e1/scored/`: raw verdicts.
- Reproduce: see `README.md` (collect -> `run_score.pbs` -> `analyze`).
