# E1: stored predictions rescored on ProofNet-Verified (Lean 4.28)

Scored files: 1; distinct predictions scored: 68; samples: 96.
Problems where no reference is known to fail to typecheck on 4.28 (used in tables 1 and 3): 367 of 367. References that do not typecheck on 4.28: ProofNet-Verified 0, ProofNet 0, ProofNet# 0.

## 1. Scores per reference set

| system | k | stored BEq+@1 (4.8, ProofNet) | TC@1 (4.28) | BEq+@1 ProofNet-Verified | BEq+@8 ProofNet-Verified | BEq+@1 ProofNet | BEq+@8 ProofNet | BEq+@1 ProofNet# | BEq+@8 ProofNet# | flagged | unscored |
|---|---|---|---|---|---|---|---|---|---|---|---|
| rautoformalizer-nora | 8 | 70.8% | 95.8% | 4.2% (3) | 33.3% (3) | 33.3% (3) | 66.7% (3) | 4.2% (3) | 33.3% (3) | 0 | 0 |
| rautoformalizer-ra | 8 | 75.0% | 95.8% | 8.3% (3) | 33.3% (3) | 37.5% (3) | 66.7% (3) | 8.3% (3) | 33.3% (3) | 0 | 0 |
| rautoformalizer-gtra | 8 | 66.7% | 95.8% | 4.2% (3) | 33.3% (3) | 37.5% (3) | 66.7% (3) | 4.2% (3) | 33.3% (3) | 0 | 0 |
| apriel-local | 1 | 66.7% | 66.7% | 33.3% (3) | - | 33.3% (3) | - | 33.3% (3) | - | 0 | 0 |
| apriel-api | 1 | 66.7% | 66.7% | 0.0% (3) | - | 0.0% (3) | - | 0.0% (3) | - | 0 | 0 |
| apriel-header | 1 | 66.7% | 66.7% | 33.3% (3) | - | 33.3% (3) | - | 33.3% (3) | - | 0 | 0 |
| apriel-loop | 1 | 66.7% | 66.7% | 33.3% (3) | - | 33.3% (3) | - | 33.3% (3) | - | 0 | 0 |
| apriel-loop-turn0 | 1 | - | 66.7% | 33.3% (3) | - | 33.3% (3) | - | 33.3% (3) | - | 0 | 0 |
| ref-pnv | 1 | - | 100.0% | 100.0% (3) | - | 33.3% (3) | - | 100.0% (3) | - | 0 | 0 |
| ref-proofnet | 1 | - | 100.0% | 33.3% (3) | - | 100.0% (3) | - | 33.3% (3) | - | 0 | 0 |
| ref-proofnet_sharp | 1 | - | 100.0% | 100.0% (3) | - | 33.3% (3) | - | 100.0% (3) | - | 0 | 0 |

@1 is the mean over samples (unbiased pass@1); @k is pass@k over the k stored samples. In brackets: problems with at least one real verdict. Stored BEq+ counts a sample that did not typecheck then as 0.

## 2. Reference effect: ProofNet vs ProofNet-Verified (per sample)

Audit label = ProofNet-Verified's faithfulness label of the ProofNet reference.

| system | audit label | samples | both 1 | both 0 | penalized (PNV 1, old 0) | rewarded (PNV 0, old 1) | disagree |
|---|---|---|---|---|---|---|---|
| rautoformalizer-nora | all | 24 | 1 | 16 | 0 | 7 | 29.2% |
| rautoformalizer-nora | faithful | 8 | 1 | 7 | 0 | 0 | 0.0% |
| rautoformalizer-nora | not faithful | 16 | 0 | 9 | 0 | 7 | 43.8% |
| rautoformalizer-ra | all | 24 | 2 | 15 | 0 | 7 | 29.2% |
| rautoformalizer-ra | faithful | 8 | 2 | 6 | 0 | 0 | 0.0% |
| rautoformalizer-ra | not faithful | 16 | 0 | 9 | 0 | 7 | 43.8% |
| rautoformalizer-gtra | all | 24 | 1 | 15 | 0 | 8 | 33.3% |
| rautoformalizer-gtra | faithful | 8 | 1 | 7 | 0 | 0 | 0.0% |
| rautoformalizer-gtra | not faithful | 16 | 0 | 8 | 0 | 8 | 50.0% |
| apriel-local | all | 3 | 1 | 2 | 0 | 0 | 0.0% |
| apriel-local | faithful | 1 | 1 | 0 | 0 | 0 | 0.0% |
| apriel-local | not faithful | 2 | 0 | 2 | 0 | 0 | 0.0% |
| apriel-api | all | 3 | 0 | 3 | 0 | 0 | 0.0% |
| apriel-api | faithful | 1 | 0 | 1 | 0 | 0 | 0.0% |
| apriel-api | not faithful | 2 | 0 | 2 | 0 | 0 | 0.0% |
| apriel-header | all | 3 | 1 | 2 | 0 | 0 | 0.0% |
| apriel-header | faithful | 1 | 1 | 0 | 0 | 0 | 0.0% |
| apriel-header | not faithful | 2 | 0 | 2 | 0 | 0 | 0.0% |
| apriel-loop | all | 3 | 1 | 2 | 0 | 0 | 0.0% |
| apriel-loop | faithful | 1 | 1 | 0 | 0 | 0 | 0.0% |
| apriel-loop | not faithful | 2 | 0 | 2 | 0 | 0 | 0.0% |
| apriel-loop-turn0 | all | 3 | 1 | 2 | 0 | 0 | 0.0% |
| apriel-loop-turn0 | faithful | 1 | 1 | 0 | 0 | 0 | 0.0% |
| apriel-loop-turn0 | not faithful | 2 | 0 | 2 | 0 | 0 | 0.0% |

## 3. Paired per-problem BEq+@1: ProofNet-Verified vs ProofNet

| system | BEq+@1 ProofNet-Verified | BEq+@1 ProofNet | diff | 95% CI | p | p (Holm) | problems |
|---|---|---|---|---|---|---|---|
| rautoformalizer-nora | 4.2% | 33.3% | -29.2% | [-87.5%, +0.0%] | 1 | 1 | 3 |
| rautoformalizer-ra | 8.3% | 37.5% | -29.2% | [-87.5%, +0.0%] | 1 | 1 | 3 |
| rautoformalizer-gtra | 4.2% | 37.5% | -33.3% | [-100.0%, +0.0%] | 1 | 1 | 3 |
| apriel-local | 33.3% | 33.3% | +0.0% | [+0.0%, +0.0%] | 1 | 1 | 3 |
| apriel-api | 0.0% | 0.0% | +0.0% | [+0.0%, +0.0%] | 1 | 1 | 3 |
| apriel-header | 33.3% | 33.3% | +0.0% | [+0.0%, +0.0%] | 1 | 1 | 3 |
| apriel-loop | 33.3% | 33.3% | +0.0% | [+0.0%, +0.0%] | 1 | 1 | 3 |
| apriel-loop-turn0 | 33.3% | 33.3% | +0.0% | [+0.0%, +0.0%] | 1 | 1 | 3 |

## 3. Paired per-problem BEq+@8: ProofNet-Verified vs ProofNet

| system | BEq+@8 ProofNet-Verified | BEq+@8 ProofNet | diff | 95% CI | p | p (Holm) | problems |
|---|---|---|---|---|---|---|---|
| rautoformalizer-nora | 33.3% | 66.7% | -33.3% | [-100.0%, +0.0%] | 1 | 1 | 3 |
| rautoformalizer-ra | 33.3% | 66.7% | -33.3% | [-100.0%, +0.0%] | 1 | 1 | 3 |
| rautoformalizer-gtra | 33.3% | 66.7% | -33.3% | [-100.0%, +0.0%] | 1 | 1 | 3 |

## 2. Reference effect: ProofNet# vs ProofNet-Verified (per sample)

Audit label = ProofNet-Verified's faithfulness label of the ProofNet# reference.

| system | audit label | samples | both 1 | both 0 | penalized (PNV 1, old 0) | rewarded (PNV 0, old 1) | disagree |
|---|---|---|---|---|---|---|---|
| rautoformalizer-nora | all | 24 | 1 | 23 | 0 | 0 | 0.0% |
| rautoformalizer-nora | faithful | 24 | 1 | 23 | 0 | 0 | 0.0% |
| rautoformalizer-ra | all | 24 | 2 | 22 | 0 | 0 | 0.0% |
| rautoformalizer-ra | faithful | 24 | 2 | 22 | 0 | 0 | 0.0% |
| rautoformalizer-gtra | all | 24 | 1 | 23 | 0 | 0 | 0.0% |
| rautoformalizer-gtra | faithful | 24 | 1 | 23 | 0 | 0 | 0.0% |
| apriel-local | all | 3 | 1 | 2 | 0 | 0 | 0.0% |
| apriel-local | faithful | 3 | 1 | 2 | 0 | 0 | 0.0% |
| apriel-api | all | 3 | 0 | 3 | 0 | 0 | 0.0% |
| apriel-api | faithful | 3 | 0 | 3 | 0 | 0 | 0.0% |
| apriel-header | all | 3 | 1 | 2 | 0 | 0 | 0.0% |
| apriel-header | faithful | 3 | 1 | 2 | 0 | 0 | 0.0% |
| apriel-loop | all | 3 | 1 | 2 | 0 | 0 | 0.0% |
| apriel-loop | faithful | 3 | 1 | 2 | 0 | 0 | 0.0% |
| apriel-loop-turn0 | all | 3 | 1 | 2 | 0 | 0 | 0.0% |
| apriel-loop-turn0 | faithful | 3 | 1 | 2 | 0 | 0 | 0.0% |

## 3. Paired per-problem BEq+@1: ProofNet-Verified vs ProofNet#

| system | BEq+@1 ProofNet-Verified | BEq+@1 ProofNet# | diff | 95% CI | p | p (Holm) | problems |
|---|---|---|---|---|---|---|---|
| rautoformalizer-nora | 4.2% | 4.2% | +0.0% | [+0.0%, +0.0%] | 1 | 1 | 3 |
| rautoformalizer-ra | 8.3% | 8.3% | +0.0% | [+0.0%, +0.0%] | 1 | 1 | 3 |
| rautoformalizer-gtra | 4.2% | 4.2% | +0.0% | [+0.0%, +0.0%] | 1 | 1 | 3 |
| apriel-local | 33.3% | 33.3% | +0.0% | [+0.0%, +0.0%] | 1 | 1 | 3 |
| apriel-api | 0.0% | 0.0% | +0.0% | [+0.0%, +0.0%] | 1 | 1 | 3 |
| apriel-header | 33.3% | 33.3% | +0.0% | [+0.0%, +0.0%] | 1 | 1 | 3 |
| apriel-loop | 33.3% | 33.3% | +0.0% | [+0.0%, +0.0%] | 1 | 1 | 3 |
| apriel-loop-turn0 | 33.3% | 33.3% | +0.0% | [+0.0%, +0.0%] | 1 | 1 | 3 |

## 3. Paired per-problem BEq+@8: ProofNet-Verified vs ProofNet#

| system | BEq+@8 ProofNet-Verified | BEq+@8 ProofNet# | diff | 95% CI | p | p (Holm) | problems |
|---|---|---|---|---|---|---|---|
| rautoformalizer-nora | 33.3% | 33.3% | +0.0% | [+0.0%, +0.0%] | 1 | 1 | 3 |
| rautoformalizer-ra | 33.3% | 33.3% | +0.0% | [+0.0%, +0.0%] | 1 | 1 | 3 |
| rautoformalizer-gtra | 33.3% | 33.3% | +0.0% | [+0.0%, +0.0%] | 1 | 1 | 3 |

## 4. Toolchain drift: stored verdict (4.8.0, ProofNet) vs ProofNet on 4.28

| system | samples | stored=1, 4.28=1 | stored=0, 4.28=0 | stored=1, 4.28=0 | stored=0, 4.28=1 | stored TC=1, 4.28 TC=0 |
|---|---|---|---|---|---|---|
| rautoformalizer-nora | 23 | 8 | 6 | 9 | 0 | 0 |
| rautoformalizer-ra | 23 | 9 | 5 | 9 | 0 | 0 |
| rautoformalizer-gtra | 23 | 9 | 7 | 7 | 0 | 0 |
| apriel-local | 3 | 1 | 1 | 1 | 0 | 0 |
| apriel-api | 3 | 0 | 1 | 2 | 0 | 0 |
| apriel-header | 3 | 1 | 1 | 1 | 0 | 0 |
| apriel-loop | 3 | 1 | 1 | 1 | 0 | 0 |

The stored verdict was only computed for samples that typechecked on the original toolchain.

## 5. Controls: references scored as predictions

| control | problems | TC (PNV header) | BEq+ vs PNV | BEq+ vs ProofNet | BEq+ vs ProofNet# |
|---|---|---|---|---|---|
| ref-pnv | 3 | 100.0% (3) | 100.0% (3) | 33.3% (3) | 100.0% (3) |
| ref-proofnet | 3 | 100.0% (3) | 33.3% (3) | 100.0% (3) | 33.3% (3) |
| ref-proofnet_sharp | 3 | 100.0% (3) | 100.0% (3) | 33.3% (3) | 100.0% (3) |
