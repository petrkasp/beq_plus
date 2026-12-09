# E2 results: formalizers under one protocol

ProofNet-Verified (Lean 4.28, 367 problems), 3 seeds × 8 samples per problem, scored with BEq+ against the verified references.
Main numbers use the **strict BEq+ guard** (scorer rev 5, the thesis default). The upstream-guard numbers (rev 4) are shown for comparison.
Mean ± sd over seeds. Samples whose scoring failed in the infrastructure (Lean timeouts even at 600 s) are left out and counted under *flagged*.

| model | TC@1 | BEq+@1 strict | BEq+@8 strict | BEq+@1 upstream | BEq+@8 upstream | tokens / correct (strict) | flagged |
|---|---|---|---|---|---|---|---|
| Kimina-Autoformalizer-7B | 71.2 ± 1.0 | **31.1 ± 0.1** | **43.8 ± 0.2** | 32.0 ± 0.0 | 44.6 ± 0.2 | 311 | 14 |
| Goedel-Formalizer-V2-8B | 63.3 ± 0.4 | **23.5 ± 0.3** | **37.5 ± 1.0** | 24.8 ± 0.3 | 38.4 ± 1.0 | 2,743 | 28 |
| Qwen3-8B (thinking) | 9.6 ± 0.6 | **1.7 ± 0.1** | **6.7 ± 0.6** | 2.2 ± 0.1 | 7.4 ± 0.3 | 198,045 | 0 |

## Paired comparisons (strict)

Per-problem score averaged over seeds; mean difference, 95% bootstrap CI over problems, two-sided sign-flip permutation test, Holm-corrected over the 6 tests.

| metric | A | B | A − B (pp) | 95% CI | p (Holm) |
|---|---|---|---|---|---|
| BEq+@1 | goedel-v2-8b | kimina-7b | -7.6 | [-12.4, -3.0] | 0.0016 |
| BEq+@1 | goedel-v2-8b | qwen3-8b | +21.8 | [+18.4, +25.3] | 0.0001 |
| BEq+@1 | kimina-7b | qwen3-8b | +29.4 | [+25.5, +33.5] | 0.0001 |
| BEq+@8 | goedel-v2-8b | kimina-7b | -6.3 | [-12.4, -0.5] | 0.0450 |
| BEq+@8 | goedel-v2-8b | qwen3-8b | +30.8 | [+26.2, +35.3] | 0.0001 |
| BEq+@8 | kimina-7b | qwen3-8b | +37.1 | [+32.2, +42.1] | 0.0001 |

## Notes

- Strict vs upstream: the strict guard turns 228 upstream-correct samples to not proven (Kimina 79 on 8 problems, Goedel 108 on 11, Qwen3 41 on 7); 38 more (Kimina 14, Goedel 24) now time out at typecheck even at 600 s and are flagged. Ranking and significance are unchanged.
- Counting the 42 flagged samples as wrong (`summary_flagged_as_fail.md`) lowers no BEq+ number by more than 0.2 points.
- Data: per-sample rows on branch `e2-results` (`results/e2/compact/`): strict at 7f298ac, upstream at a3f05be.
- `summary.json` holds every per-seed number (strict); `summary_upstream.json` the rev-4 numbers.
