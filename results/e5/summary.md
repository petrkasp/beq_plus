**WARNING: 49 samples failed in the scoring infrastructure (timeouts, crashes) and are left out. Re-run score.py on the same files to re-score them.**

| model | seeds | TC@1 | BEq+@1 | BEq+@8 | tokens / correct | flagged |
|---|---|---|---|---|---|---|
| goedel-v2-8b | 3 | 63.3 ± 0.4 | 23.8 ± 0.3 | 37.8 ± 1.0 | 2712 | 28 |
| kimina-7b | 3 | 71.2 ± 1.0 | 32.0 ± 0.1 | 44.1 ± 0.3 | 303 | 14 |
| qwen3-8b | 3 | 9.6 ± 0.6 | 3.0 ± 0.1 | 10.4 ± 1.2 | 110121 | 0 |
| qwen3-8b-e5a | 3 | 52.6 ± 0.4 | 17.9 ± 0.3 | 29.1 ± 0.4 | 472 | 1 |
| qwen3-8b-nothink | 3 | 11.9 ± 0.3 | 2.3 ± 0.1 | 4.2 ± 0.4 | 5718 | 6 |

| metric | A | B | A − B (pp) | 95% CI | p (Holm) |
|---|---|---|---|---|---|
| BEq+@1 | goedel-v2-8b | kimina-7b | -8.2 | [-13.1, -3.6] | 0.0022 |
| BEq+@1 | goedel-v2-8b | qwen3-8b | +20.7 | [+17.4, +24.2] | 0.0005 |
| BEq+@1 | goedel-v2-8b | qwen3-8b-e5a | +5.8 | [+2.4, +9.3] | 0.0022 |
| BEq+@1 | goedel-v2-8b | qwen3-8b-nothink | +21.5 | [+18.0, +25.1] | 0.0005 |
| BEq+@1 | kimina-7b | qwen3-8b | +29.0 | [+25.0, +33.2] | 0.0005 |
| BEq+@1 | kimina-7b | qwen3-8b-e5a | +14.1 | [+10.0, +18.2] | 0.0005 |
| BEq+@1 | kimina-7b | qwen3-8b-nothink | +29.7 | [+25.8, +33.9] | 0.0005 |
| BEq+@1 | qwen3-8b | qwen3-8b-e5a | -14.9 | [-18.0, -11.9] | 0.0005 |
| BEq+@1 | qwen3-8b | qwen3-8b-nothink | +0.8 | [-0.6, +2.1] | 0.2754 |
| BEq+@1 | qwen3-8b-e5a | qwen3-8b-nothink | +15.7 | [+12.6, +18.9] | 0.0005 |
| BEq+@8 | goedel-v2-8b | kimina-7b | -6.4 | [-12.4, -0.5] | 0.0416 |
| BEq+@8 | goedel-v2-8b | qwen3-8b | +27.4 | [+23.0, +31.9] | 0.0005 |
| BEq+@8 | goedel-v2-8b | qwen3-8b-e5a | +8.7 | [+4.1, +13.2] | 0.0005 |
| BEq+@8 | goedel-v2-8b | qwen3-8b-nothink | +33.6 | [+29.0, +38.2] | 0.0005 |
| BEq+@8 | kimina-7b | qwen3-8b | +33.8 | [+28.9, +38.9] | 0.0005 |
| BEq+@8 | kimina-7b | qwen3-8b-e5a | +15.1 | [+10.0, +20.4] | 0.0005 |
| BEq+@8 | kimina-7b | qwen3-8b-nothink | +40.0 | [+35.1, +45.0] | 0.0005 |
| BEq+@8 | qwen3-8b | qwen3-8b-e5a | -18.7 | [-23.1, -14.4] | 0.0005 |
| BEq+@8 | qwen3-8b | qwen3-8b-nothink | +6.2 | [+3.6, +8.8] | 0.0005 |
| BEq+@8 | qwen3-8b-e5a | qwen3-8b-nothink | +24.9 | [+20.6, +29.3] | 0.0005 |

## By quality of the original ProofNet reference (BEq+@1)

Faithful: 162 problems, flawed: 205. Difference = model - qwen3-8b-e5a [95% CI], paired sign-flip p (uncorrected).

| model | faithful | flawed | difference, faithful | difference, flawed |
|---|---|---|---|---|
| goedel-v2-8b | 30.7 | 18.3 | +6.0 [+0.4, +11.4], p = 0.0339 | +5.7 [+1.5, +9.9], p = 0.0088 |
| kimina-7b | 60.6 | 9.4 | +36.0 [+29.4, +42.7], p = 0.0000 | -3.2 [-6.8, +0.4], p = 0.0852 |
| qwen3-8b | 4.1 | 2.2 | -20.6 [-26.2, -15.3], p = 0.0000 | -10.4 [-13.8, -7.2], p = 0.0000 |
| qwen3-8b-e5a | 24.7 | 12.6 |  |  |
| qwen3-8b-nothink | 4.2 | 0.8 | -20.5 [-26.1, -15.0], p = 0.0000 | -11.9 [-15.7, -8.4], p = 0.0000 |

## Word-for-word copies of the original reference, and problems solved

| model | samples equal to the original | problems | solved at least once in 24 samples |
|---|---|---|---|
| goedel-v2-8b | 1.0% | 14 | 154 |
| kimina-7b | 22.8% | 177 | 176 |
| qwen3-8b | 0.3% | 7 | 56 |
| qwen3-8b-e5a | 1.2% | 10 | 115 |
| qwen3-8b-nothink | 0.1% | 1 | 18 |

Training statements equal to a reference (same normalization): ProofNet 0, ProofNet-Verified 0.
