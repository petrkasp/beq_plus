**WARNING: 49 samples failed in the scoring infrastructure (timeouts, crashes) and are left out. Re-run score.py on the same files to re-score them.**

| model | seeds | TC@1 | BEq+@1 | BEq+@8 | tokens / correct | flagged |
|---|---|---|---|---|---|---|
| goedel-v2-8b | 3 | 63.3 ± 0.4 | 23.5 ± 0.3 | 37.5 ± 1.0 | 2743 | 28 |
| kimina-7b | 3 | 71.2 ± 1.0 | 31.1 ± 0.1 | 43.8 ± 0.2 | 311 | 14 |
| qwen3-8b | 3 | 9.6 ± 0.6 | 1.7 ± 0.1 | 6.7 ± 0.6 | 198045 | 0 |
| qwen3-8b-e5a | 3 | 52.6 ± 0.4 | 17.9 ± 0.3 | 29.1 ± 0.4 | 472 | 1 |
| qwen3-8b-nothink | 3 | 11.9 ± 0.3 | 1.5 ± 0.1 | 2.5 ± 0.3 | 8813 | 6 |

| metric | A | B | A − B (pp) | 95% CI | p (Holm) |
|---|---|---|---|---|---|
| BEq+@1 | goedel-v2-8b | kimina-7b | -7.6 | [-12.4, -3.0] | 0.0033 |
| BEq+@1 | goedel-v2-8b | qwen3-8b | +21.8 | [+18.4, +25.3] | 0.0005 |
| BEq+@1 | goedel-v2-8b | qwen3-8b-e5a | +5.6 | [+2.2, +8.9] | 0.0030 |
| BEq+@1 | goedel-v2-8b | qwen3-8b-nothink | +22.0 | [+18.5, +25.6] | 0.0005 |
| BEq+@1 | kimina-7b | qwen3-8b | +29.4 | [+25.5, +33.5] | 0.0005 |
| BEq+@1 | kimina-7b | qwen3-8b-e5a | +13.2 | [+9.3, +17.2] | 0.0005 |
| BEq+@1 | kimina-7b | qwen3-8b-nothink | +29.6 | [+25.7, +33.7] | 0.0005 |
| BEq+@1 | qwen3-8b | qwen3-8b-e5a | -16.2 | [-19.5, -13.2] | 0.0005 |
| BEq+@1 | qwen3-8b | qwen3-8b-nothink | +0.2 | [-0.9, +1.3] | 0.7199 |
| BEq+@1 | qwen3-8b-e5a | qwen3-8b-nothink | +16.5 | [+13.3, +19.8] | 0.0005 |
| BEq+@8 | goedel-v2-8b | kimina-7b | -6.3 | [-12.4, -0.5] | 0.0450 |
| BEq+@8 | goedel-v2-8b | qwen3-8b | +30.8 | [+26.2, +35.3] | 0.0005 |
| BEq+@8 | goedel-v2-8b | qwen3-8b-e5a | +8.4 | [+3.9, +12.9] | 0.0008 |
| BEq+@8 | goedel-v2-8b | qwen3-8b-nothink | +35.1 | [+30.4, +39.8] | 0.0005 |
| BEq+@8 | kimina-7b | qwen3-8b | +37.1 | [+32.2, +42.1] | 0.0005 |
| BEq+@8 | kimina-7b | qwen3-8b-e5a | +14.7 | [+9.6, +20.0] | 0.0005 |
| BEq+@8 | kimina-7b | qwen3-8b-nothink | +41.3 | [+36.5, +46.3] | 0.0005 |
| BEq+@8 | qwen3-8b | qwen3-8b-e5a | -22.3 | [-26.8, -18.1] | 0.0005 |
| BEq+@8 | qwen3-8b | qwen3-8b-nothink | +4.3 | [+2.4, +6.4] | 0.0005 |
| BEq+@8 | qwen3-8b-e5a | qwen3-8b-nothink | +26.6 | [+22.2, +31.2] | 0.0005 |

## By quality of the original ProofNet reference (BEq+@1)

Faithful: 162 problems, flawed: 205. Difference = model - qwen3-8b-e5a [95% CI], paired sign-flip p (uncorrected).

| model | faithful | flawed | difference, faithful | difference, flawed |
|---|---|---|---|---|
| goedel-v2-8b | 30.1 | 18.3 | +5.4 [-0.1, +10.8], p = 0.0524 | +5.7 [+1.5, +9.9], p = 0.0088 |
| kimina-7b | 59.1 | 9.0 | +34.4 [+28.0, +40.9], p = 0.0000 | -3.6 [-7.1, -0.1], p = 0.0474 |
| qwen3-8b | 2.4 | 1.2 | -22.3 [-28.0, -16.9], p = 0.0000 | -11.5 [-15.1, -8.1], p = 0.0000 |
| qwen3-8b-e5a | 24.7 | 12.6 |  |  |
| qwen3-8b-nothink | 2.5 | 0.6 | -22.1 [-27.9, -16.5], p = 0.0000 | -12.0 [-15.8, -8.5], p = 0.0000 |

## Word-for-word copies of the original reference, and problems solved

| model | samples equal to the original | problems | solved at least once in 24 samples |
|---|---|---|---|
| goedel-v2-8b | 1.0% | 14 | 153 |
| kimina-7b | 22.8% | 177 | 175 |
| qwen3-8b | 0.3% | 7 | 41 |
| qwen3-8b-e5a | 1.2% | 10 | 115 |
| qwen3-8b-nothink | 0.1% | 1 | 10 |

Training statements equal to a reference (same normalization): ProofNet 0, ProofNet-Verified 0.
