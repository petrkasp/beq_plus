**WARNING: 42 samples failed in the scoring infrastructure (timeouts, crashes) and are counted as failures. Re-run score.py on the same files to re-score them.**

| model | seeds | TC@1 | BEq+@1 | BEq+@8 | tokens / correct | flagged |
|---|---|---|---|---|---|---|
| goedel-v2-8b | 3 | 63.0 ± 0.3 | 23.3 ± 0.2 | 37.5 ± 1.0 | 2743 | 28 |
| kimina-7b | 3 | 71.1 ± 1.1 | 30.9 ± 0.1 | 43.8 ± 0.2 | 311 | 14 |
| qwen3-8b | 3 | 9.6 ± 0.6 | 1.7 ± 0.1 | 6.7 ± 0.6 | 198045 | 0 |

| metric | A | B | A − B (pp) | 95% CI | p (Holm) |
|---|---|---|---|---|---|
| BEq+@1 | goedel-v2-8b | kimina-7b | -7.7 | [-12.5, -3.1] | 0.0015 |
| BEq+@1 | goedel-v2-8b | qwen3-8b | +21.6 | [+18.2, +25.0] | 0.0001 |
| BEq+@1 | kimina-7b | qwen3-8b | +29.3 | [+25.4, +33.4] | 0.0001 |
| BEq+@8 | goedel-v2-8b | kimina-7b | -6.3 | [-12.4, -0.5] | 0.0450 |
| BEq+@8 | goedel-v2-8b | qwen3-8b | +30.8 | [+26.2, +35.3] | 0.0001 |
| BEq+@8 | kimina-7b | qwen3-8b | +37.1 | [+32.2, +42.1] | 0.0001 |
