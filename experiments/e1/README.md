# E1: how much do reference errors change the verdict?

Question: ProofNet-Verified found that 204 of the 367 original ProofNet reference statements (Lean 4.28 port)
are not faithful to the informal statement. How much does that change the scores of real formalizers, and in
which direction? We take every prediction stored from the earlier runs (RAutoformalizer, Apriel-1.6-15B,
the compiler-feedback loop) and score each against three reference sets on Lean 4.28 with the same BEq+:

| reference set | source | header |
|---|---|---|
| `pnv` | ProofNet-Verified 4.28 (corrected; the headline metric of E2-E5) | its own header + helper |
| `proofnet` | original ProofNet, ported to 4.28 by the ProofNet-Verified authors | its own (`noncomputable section`, ...) |
| `proofnet_sharp` | ProofNet# (written for 4.7-4.16; scored only where it still typechecks on 4.28) | its own |

This is the "cheaper" E1 design from the plan: stored predictions, rescored on 4.28 where they compile.
Predictions that no longer typecheck on 4.28 count as wrong under all three references equally, so the
reference comparison stays paired; the size of that drift is reported separately (table 4).

## Systems (from `rethinking_autoformalization@ace-and-results:results/`)

| E1 name | run | samples/problem | stored score (374 problems, 4.8.0) |
|---|---|---|---|
| `rautoformalizer-nora` | InternLM2-Math-Plus-20B, no retrieval | 8 | BEq+@1 45, @8 66 |
| `rautoformalizer-ra` | the same with retrieval | 8 | 50 / 78 |
| `rautoformalizer-gtra` | DeepSeekMath, ground-truth retrieval | 8 | 85 / 123 |
| `apriel-local`, `apriel-api`, `apriel-header` | Apriel-1.6-15B-Thinker, RA prompt | 1 | 14, 21, 13 |
| `apriel-loop` / `apriel-loop-turn0` | compiler-feedback loop: final statement / first attempt | 1 | 28 / - |
| `ref-pnv`, `ref-proofnet`, `ref-proofnet_sharp` | controls: the references themselves | 1 | - |

7 ProofNet problems are not in ProofNet-Verified, so 367 remain. 11,744 samples, 10,694 distinct
(problem, statement) pairs; only the distinct ones are scored.

## Outputs (`analyze.py` -> `results/e1/summary.md`, `flips.jsonl`)

1. BEq+@1/@k per system under each reference set, on the problems where all three references typecheck.
2. Per-sample reference effect, split by the ProofNet-Verified audit label of the old reference:
   *penalized* (correct by PNV, wrong by the old reference) and *rewarded* (the reverse).
3. Paired per-problem test PNV vs old reference (mean diff, bootstrap CI, sign-flip p, Holm).
4. Toolchain drift: stored 4.8.0 verdict vs ProofNet rescored on 4.28.
5. Controls: references against each other. `ref-pnv` vs PNV must be 100% (harness check); `ref-proofnet`
   vs PNV shows how many reference corrections BEq+ itself detects.

`flips.jsonl` lists every flipped sample with the audit label, as the input for the manual audit.

Lean timeouts are never zeros: `score.py` flags them (`beq_timeout`, `ref_timeout`, `flagged_refs`),
re-scores them on resume, and `analyze.py` leaves any still-flagged verdict out and counts it.

## Running

```bash
python -m pytest experiments/e1/test_e1.py                                    # no Lean needed
python -m experiments.e1.collect --results <rethinking_autoformalization>/results --out results/e1
qsub -v REPO=$PWD,LIMIT=40,TAG=_smoke experiments/e1/run_score.pbs              # smoke
qsub -J 0-7 -v REPO=$PWD,NSHARDS=8 experiments/e1/run_score.pbs                 # full run
python -m experiments.e1.analyze                                              # tables
```

Cost (local smoke test, 4 cores): 68 distinct predictions in 6 min with 3 workers, i.e. about 16 worker-seconds
per prediction (max 137 s), no timeouts. The full 10,694 are about 50 worker-hours: 8 shards x 16 workers is
well under an hour after the scratch copy.

## Caveats to state in the thesis

- Predictions were generated for Lean 4.7/4.8 Mathlib; some fail on 4.28 only because of renames. This
  lowers all three columns equally and is reported as drift, not as a reference effect.
- ProofNet# references are 4.7-4.16 statements; the ones that do not typecheck on 4.28 are excluded.
- Toolchain drift is not only renames. Smoke test: all 25 stored "correct" RAutoformalizer samples on
  Rudin 1.1a (e.g. `r ≠ 0 → Irrational x → Irrational (r + x)`) are now wrong against the *same* ProofNet
  statement. The reference is a Mathlib lemma, so on 4.8 `exact?` proved it outright, without using the
  prediction; the "provable without `have`" guard that should catch this never fires (see the harness notes).
  So some stored BEq+ successes are BEq+ false positives, and table 4 measures this, not just Lean drift.
- BEq+ itself has false negatives (recall about 48% on ProofNetVerif), so "penalized" counts are a lower bound.
