# E1: stored predictions rescored on ProofNet-Verified (Lean 4.28)

Scored files: 8; distinct predictions scored: 10694; samples: 11744.
Problems where no reference is known to fail to typecheck on 4.28 (used in tables 1 and 3): 330 of 367. References that do not typecheck on 4.28: ProofNet-Verified 0, ProofNet 14, ProofNet# 23.
Scorer revisions of the scored rows: rev 3: 1, rev 4: 9009, rev 5: 1684.

**Warning:** 18 verdicts are flagged (timeouts/crashes) and 0 are not scored yet. They are left out of every rate below; re-run score.py.

## 1. Scores per reference set

| system | k | stored BEq+@1 (4.8, ProofNet) | TC@1 (4.28) | BEq+@1 ProofNet-Verified | BEq+@8 ProofNet-Verified | BEq+@1 ProofNet | BEq+@8 ProofNet | BEq+@1 ProofNet# | BEq+@8 ProofNet# | flagged | unscored |
|---|---|---|---|---|---|---|---|---|---|---|---|
| rautoformalizer-nora | 8 | 9.6% | 47.5% | 10.0% (330) | 21.8% (330) | 8.9% (330) | 18.8% (330) | 10.1% (327) | 21.7% (327) | 1 | 0 |
| rautoformalizer-ra | 8 | 11.1% | 53.2% | 11.6% (330) | 23.9% (330) | 10.0% (330) | 20.6% (330) | 12.3% (327) | 25.1% (327) | 6 | 0 |
| rautoformalizer-gtra | 8 | 21.2% | 66.3% | 17.3% (330) | 27.9% (330) | 20.8% (330) | 33.9% (330) | 19.7% (328) | 32.6% (328) | 5 | 0 |
| apriel-local | 1 | 4.2% | 19.1% | 5.2% (330) | - | 3.9% (330) | - | 5.2% (327) | - | 0 | 0 |
| apriel-api | 1 | 6.4% | 13.6% | 4.8% (330) | - | 5.2% (330) | - | 5.5% (327) | - | 0 | 0 |
| apriel-header | 1 | 3.9% | 11.2% | 3.3% (330) | - | 3.0% (330) | - | 3.0% (329) | - | 0 | 0 |
| apriel-loop | 1 | 8.2% | 23.1% | 6.4% (329) | - | 6.7% (330) | - | 7.3% (327) | - | 2 | 0 |
| apriel-loop-turn0 | 1 | - | 13.0% | 4.2% (330) | - | 4.3% (329) | - | 4.9% (327) | - | 1 | 0 |
| ref-pnv | 1 | - | 100.0% | 99.7% (330) | - | 45.8% (330) | - | 69.7% (327) | - | 0 | 0 |
| ref-proofnet | 1 | - | 98.2% | 46.2% (327) | - | 99.4% (330) | - | 62.1% (327) | - | 3 | 0 |
| ref-proofnet_sharp | 1 | - | 96.1% | 70.0% (330) | - | 61.2% (330) | - | 96.0% (327) | - | 0 | 0 |

@1 is the mean over samples (unbiased pass@1); @k is pass@k over the k stored samples. In brackets: problems with at least one real verdict. Stored BEq+ counts a sample that did not typecheck then as 0.

## 2. Reference effect: ProofNet vs ProofNet-Verified (per sample)

Audit label = ProofNet-Verified's faithfulness label of the ProofNet reference.

| system | audit label | samples | both 1 | both 0 | penalized (PNV 1, old 0) | rewarded (PNV 0, old 1) | disagree |
|---|---|---|---|---|---|---|---|
| rautoformalizer-nora | all | 2823 | 188 | 2501 | 82 | 52 | 4.7% |
| rautoformalizer-nora | faithful | 1295 | 188 | 1102 | 4 | 1 | 0.4% |
| rautoformalizer-nora | not faithful | 1528 | 0 | 1399 | 78 | 51 | 8.4% |
| rautoformalizer-ra | all | 2820 | 221 | 2456 | 94 | 49 | 5.1% |
| rautoformalizer-ra | faithful | 1294 | 215 | 1073 | 6 | 0 | 0.5% |
| rautoformalizer-ra | not faithful | 1526 | 6 | 1383 | 88 | 49 | 9.0% |
| rautoformalizer-gtra | all | 2820 | 378 | 2179 | 85 | 178 | 9.3% |
| rautoformalizer-gtra | faithful | 1295 | 368 | 920 | 7 | 0 | 0.5% |
| rautoformalizer-gtra | not faithful | 1525 | 10 | 1259 | 78 | 178 | 16.8% |
| apriel-local | all | 353 | 11 | 334 | 6 | 2 | 2.3% |
| apriel-local | faithful | 162 | 11 | 150 | 1 | 0 | 0.6% |
| apriel-local | not faithful | 191 | 0 | 184 | 5 | 2 | 3.7% |
| apriel-api | all | 353 | 14 | 334 | 2 | 3 | 1.4% |
| apriel-api | faithful | 162 | 13 | 149 | 0 | 0 | 0.0% |
| apriel-api | not faithful | 191 | 1 | 185 | 2 | 3 | 2.6% |
| apriel-header | all | 353 | 9 | 341 | 2 | 1 | 0.8% |
| apriel-header | faithful | 162 | 9 | 152 | 1 | 0 | 0.6% |
| apriel-header | not faithful | 191 | 0 | 189 | 1 | 1 | 1.0% |
| apriel-loop | all | 352 | 16 | 325 | 5 | 6 | 3.1% |
| apriel-loop | faithful | 162 | 16 | 145 | 0 | 1 | 0.6% |
| apriel-loop | not faithful | 190 | 0 | 180 | 5 | 5 | 5.3% |
| apriel-loop-turn0 | all | 352 | 10 | 334 | 4 | 4 | 2.3% |
| apriel-loop-turn0 | faithful | 161 | 10 | 150 | 0 | 1 | 0.6% |
| apriel-loop-turn0 | not faithful | 191 | 0 | 184 | 4 | 3 | 3.7% |

## 3. Paired per-problem BEq+@1: ProofNet-Verified vs ProofNet

| system | BEq+@1 ProofNet-Verified | BEq+@1 ProofNet | diff | 95% CI | p | p (Holm) | problems |
|---|---|---|---|---|---|---|---|
| rautoformalizer-nora | 10.0% | 8.9% | +1.1% | [-0.7%, +3.0%] | 0.279 | 1 | 330 |
| rautoformalizer-ra | 11.6% | 10.0% | +1.6% | [-0.3%, +3.4%] | 0.11 | 0.768 | 330 |
| rautoformalizer-gtra | 17.3% | 20.8% | -3.6% | [-6.4%, -0.8%] | 0.0115 | 0.0924 | 330 |
| apriel-local | 5.2% | 3.9% | +1.2% | [-0.3%, +3.0%] | 0.291 | 1 | 330 |
| apriel-api | 4.8% | 5.2% | -0.3% | [-1.8%, +0.9%] | 1 | 1 | 330 |
| apriel-header | 3.3% | 3.0% | +0.3% | [-0.6%, +1.5%] | 1 | 1 | 330 |
| apriel-loop | 6.4% | 6.7% | -0.3% | [-2.4%, +1.5%] | 1 | 1 | 329 |
| apriel-loop-turn0 | 4.3% | 4.3% | +0.0% | [-1.8%, +1.8%] | 1 | 1 | 329 |

## 3. Paired per-problem BEq+@8: ProofNet-Verified vs ProofNet

| system | BEq+@8 ProofNet-Verified | BEq+@8 ProofNet | diff | 95% CI | p | p (Holm) | problems |
|---|---|---|---|---|---|---|---|
| rautoformalizer-nora | 21.8% | 18.8% | +3.0% | [+0.0%, +6.4%] | 0.087 | 0.123 | 330 |
| rautoformalizer-ra | 23.9% | 20.6% | +3.3% | [+0.3%, +6.7%] | 0.0616 | 0.123 | 330 |
| rautoformalizer-gtra | 27.9% | 33.9% | -6.1% | [-10.3%, -1.8%] | 0.00775 | 0.0232 | 330 |

## 2. Reference effect: ProofNet# vs ProofNet-Verified (per sample)

Audit label = ProofNet-Verified's faithfulness label of the ProofNet# reference.

| system | audit label | samples | both 1 | both 0 | penalized (PNV 1, old 0) | rewarded (PNV 0, old 1) | disagree |
|---|---|---|---|---|---|---|---|
| rautoformalizer-nora | all | 2727 | 244 | 2436 | 26 | 21 | 1.7% |
| rautoformalizer-nora | faithful | 1959 | 241 | 1718 | 0 | 0 | 0.0% |
| rautoformalizer-nora | not faithful | 768 | 3 | 718 | 26 | 21 | 6.1% |
| rautoformalizer-ra | all | 2724 | 306 | 2380 | 17 | 21 | 1.4% |
| rautoformalizer-ra | faithful | 1958 | 298 | 1660 | 0 | 0 | 0.0% |
| rautoformalizer-ra | not faithful | 766 | 8 | 720 | 17 | 21 | 5.0% |
| rautoformalizer-gtra | all | 2726 | 437 | 2174 | 29 | 86 | 4.2% |
| rautoformalizer-gtra | faithful | 1960 | 428 | 1526 | 6 | 0 | 0.3% |
| rautoformalizer-gtra | not faithful | 766 | 9 | 648 | 23 | 86 | 14.2% |
| apriel-local | all | 341 | 16 | 321 | 2 | 2 | 1.2% |
| apriel-local | faithful | 245 | 16 | 227 | 2 | 0 | 0.8% |
| apriel-local | not faithful | 96 | 0 | 94 | 0 | 2 | 2.1% |
| apriel-api | all | 341 | 16 | 323 | 0 | 2 | 0.6% |
| apriel-api | faithful | 245 | 15 | 230 | 0 | 0 | 0.0% |
| apriel-api | not faithful | 96 | 1 | 93 | 0 | 2 | 2.1% |
| apriel-header | all | 343 | 10 | 332 | 1 | 0 | 0.3% |
| apriel-header | faithful | 246 | 10 | 235 | 1 | 0 | 0.4% |
| apriel-header | not faithful | 97 | 0 | 97 | 0 | 0 | 0.0% |
| apriel-loop | all | 340 | 20 | 314 | 2 | 4 | 1.8% |
| apriel-loop | faithful | 245 | 20 | 223 | 1 | 1 | 0.8% |
| apriel-loop | not faithful | 95 | 0 | 91 | 1 | 3 | 4.2% |
| apriel-loop-turn0 | all | 341 | 13 | 323 | 2 | 3 | 1.5% |
| apriel-loop-turn0 | faithful | 245 | 13 | 230 | 1 | 1 | 0.8% |
| apriel-loop-turn0 | not faithful | 96 | 0 | 93 | 1 | 2 | 3.1% |

## 3. Paired per-problem BEq+@1: ProofNet-Verified vs ProofNet#

| system | BEq+@1 ProofNet-Verified | BEq+@1 ProofNet# | diff | 95% CI | p | p (Holm) | problems |
|---|---|---|---|---|---|---|---|
| rautoformalizer-nora | 10.1% | 10.1% | -0.1% | [-1.1%, +1.0%] | 0.946 | 1 | 327 |
| rautoformalizer-ra | 11.7% | 12.3% | -0.6% | [-1.6%, +0.1%] | 0.16 | 1 | 327 |
| rautoformalizer-gtra | 17.4% | 19.7% | -2.3% | [-4.2%, -0.6%] | 0.0133 | 0.106 | 328 |
| apriel-local | 5.2% | 5.2% | +0.0% | [-1.2%, +1.2%] | 1 | 1 | 327 |
| apriel-api | 4.9% | 5.5% | -0.6% | [-1.5%, +0.0%] | 0.502 | 1 | 327 |
| apriel-header | 3.3% | 3.0% | +0.3% | [+0.0%, +0.9%] | 1 | 1 | 329 |
| apriel-loop | 6.4% | 7.4% | -0.9% | [-2.5%, +0.3%] | 0.373 | 1 | 326 |
| apriel-loop-turn0 | 4.3% | 4.9% | -0.6% | [-1.8%, +0.6%] | 0.629 | 1 | 327 |

## 3. Paired per-problem BEq+@8: ProofNet-Verified vs ProofNet#

| system | BEq+@8 ProofNet-Verified | BEq+@8 ProofNet# | diff | 95% CI | p | p (Holm) | problems |
|---|---|---|---|---|---|---|---|
| rautoformalizer-nora | 22.0% | 21.7% | +0.3% | [-1.5%, +2.1%] | 1 | 1 | 327 |
| rautoformalizer-ra | 24.2% | 25.1% | -0.9% | [-2.4%, +0.3%] | 0.378 | 0.755 | 327 |
| rautoformalizer-gtra | 28.0% | 32.6% | -4.6% | [-7.3%, -1.8%] | 0.0023 | 0.0069 | 328 |

## 4b. Problems whose old reference cannot be scored on 4.28

Excluded from tables 1-3. Under that reference every prediction on these problems is wrong by construction, so a prediction that is correct by ProofNet-Verified is penalized there too.

| reference | problems | why | system | PNV-correct samples there |
|---|---|---|---|---|
| ProofNet | 14 | 14 `instance` (not a theorem) | rautoformalizer-nora | 7 |
| | | | rautoformalizer-ra | 17 |
| | | | rautoformalizer-gtra | 10 |
| | | | apriel-local | 1 |
| | | | apriel-api | 0 |
| | | | apriel-header | 0 |
| | | | apriel-loop | 1 |
| | | | apriel-loop-turn0 | 1 |
| ProofNet# | 23 | 21 ill-typed on 4.28, 2 `def` (not a theorem) | rautoformalizer-nora | 7 |
| | | | rautoformalizer-ra | 9 |
| | | | rautoformalizer-gtra | 7 |
| | | | apriel-local | 0 |
| | | | apriel-api | 0 |
| | | | apriel-header | 0 |
| | | | apriel-loop | 0 |
| | | | apriel-loop-turn0 | 0 |

## 4. Toolchain drift: stored verdict (4.8.0, ProofNet) vs ProofNet on 4.28

| system | samples | stored=1, 4.28=1 | stored=0, 4.28=0 | stored=1, 4.28=0 | stored=0, 4.28=1 | stored TC=1, 4.28 TC=0 |
|---|---|---|---|---|---|---|
| rautoformalizer-nora | 1412 | 232 | 1141 | 32 | 7 | 120 |
| rautoformalizer-ra | 1585 | 265 | 1277 | 41 | 2 | 78 |
| rautoformalizer-gtra | 1946 | 526 | 1344 | 56 | 20 | 216 |
| apriel-local | 350 | 12 | 335 | 2 | 1 | 3 |
| apriel-api | 350 | 17 | 329 | 4 | 0 | 4 |
| apriel-header | 336 | 10 | 323 | 3 | 0 | 7 |
| apriel-loop | 353 | 22 | 326 | 5 | 0 | 15 |

The stored verdict was only computed for samples that typechecked on the original toolchain.

## 5. Controls: references scored as predictions

| control | problems | TC (PNV header) | BEq+ vs PNV | BEq+ vs ProofNet | BEq+ vs ProofNet# |
|---|---|---|---|---|---|
| ref-pnv | 367 | 100.0% (367) | 99.5% (367) | 45.6% (353) | 68.9% (341) |
| ref-proofnet | 367 | 94.6% (367) | 44.5% (364) | 99.4% (353) | 59.5% (341) |
| ref-proofnet_sharp | 367 | 90.7% (367) | 65.4% (367) | 57.5% (353) | 95.9% (341) |
