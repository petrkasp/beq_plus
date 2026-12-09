**WARNING: 34 samples failed in the scoring infrastructure (timeouts, crashes) and are left out. Re-run score.py on the same files to re-score them.**

| model | seeds | TC@1 | BEq+@1 | BEq+@8 | tokens / correct | flagged |
|---|---|---|---|---|---|---|
| goedel-v2-8b | 3 | 63.4 ± 0.4 | 24.8 ± 0.3 | 38.4 ± 1.0 | 2580 | 10 |
| kimina-7b | 3 | 71.2 ± 1.0 | 32.0 ± 0.0 | 44.6 ± 0.2 | 302 | 20 |
| qwen3-8b | 3 | 9.6 ± 0.6 | 2.2 ± 0.1 | 7.4 ± 0.3 | 155631 | 4 |

| metric | A | B | A − B (pp) | 95% CI | p (Holm) |
|---|---|---|---|---|---|
| BEq+@1 | goedel-v2-8b | kimina-7b | -7.2 | [-11.9, -2.6] | 0.0026 |
| BEq+@1 | goedel-v2-8b | qwen3-8b | +22.6 | [+19.1, +26.2] | 0.0001 |
| BEq+@1 | kimina-7b | qwen3-8b | +29.8 | [+25.8, +34.1] | 0.0001 |
| BEq+@8 | goedel-v2-8b | kimina-7b | -6.2 | [-12.2, -0.3] | 0.0459 |
| BEq+@8 | goedel-v2-8b | qwen3-8b | +31.1 | [+26.5, +35.6] | 0.0001 |
| BEq+@8 | kimina-7b | qwen3-8b | +37.2 | [+32.4, +42.2] | 0.0001 |
