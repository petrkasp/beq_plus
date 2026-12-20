Problems: 367. Flagged trajectories are excluded (never counted as wrong).

| model+strategy | budget | TC@1 | BEq+@1 | gen tokens | prompt tokens | turns | flagged |
|---|---|---|---|---|---|---|---|
| goedel-v2-8b+repair | 1 | 63.4% ± 0.3% | 23.6% ± 0.2% | 638 ± 3 | 109 ± 0 | 1.00 | 21 |
| goedel-v2-8b+repair | 2 | 69.0% ± 0.4% | 24.8% ± 0.2% | 856 ± 6 | 335 ± 3 | 1.37 | 21 |
| goedel-v2-8b+repair | 3 | 71.0% ± 0.2% | 25.2% ± 0.2% | 1020 ± 8 | 680 ± 9 | 1.68 | 21 |
| goedel-v2-8b+repair | 4 | 72.1% ± 0.1% | 25.4% ± 0.1% | 1152 ± 9 | 1146 ± 12 | 1.97 | 21 |
| goedel-v2-8b+repair+sem | 4 | 72.1% ± 0.1% | 26.0% ± 0.2% | 2154 ± 17 | 1440 ± 14 | 2.07 | 11 |
| goedel-v2-8b+resample | 1 | 63.5% ± 0.4% | 23.6% ± 0.2% | 637 ± 3 | 109 ± 0 | 1.00 | 45 |
| goedel-v2-8b+resample | 2 | 71.8% ± 0.4% | 25.6% ± 0.4% | 881 ± 6 | 150 ± 0 | 1.36 | 45 |
| goedel-v2-8b+resample | 3 | 75.5% ± 0.3% | 26.5% ± 0.2% | 1072 ± 7 | 181 ± 1 | 1.65 | 45 |
| goedel-v2-8b+resample | 4 | 77.7% ± 0.1% | 26.8% ± 0.2% | 1237 ± 9 | 208 ± 1 | 1.89 | 45 |
| goedel-v2-8b+resample+sem | 4 | 77.6% ± 0.1% | 27.3% ± 0.1% | 2338 ± 12 | 530 ± 3 | 2.02 | 23 |
| kimina-7b+repair | 1 | 71.3% ± 0.8% | 31.1% ± 0.0% | 96 ± 1 | 110 ± 0 | 1.00 | 11 |
| kimina-7b+repair | 2 | 71.5% ± 0.7% | 31.2% ± 0.0% | 126 ± 1 | 267 ± 5 | 1.29 | 11 |
| kimina-7b+repair | 3 | 71.6% ± 0.7% | 31.2% ± 0.1% | 155 ± 1 | 543 ± 11 | 1.57 | 11 |
| kimina-7b+repair | 4 | 71.7% ± 0.7% | 31.2% ± 0.1% | 184 ± 1 | 938 ± 19 | 1.86 | 11 |
| kimina-7b+repair+sem | 4 | 71.7% ± 0.7% | 32.8% ± 0.3% | 1320 ± 10 | 1273 ± 13 | 2.11 | 11 |
| kimina-7b+repair-single | 1 | 71.4% ± 0.7% | 31.2% ± 0.1% | 96 ± 1 | 110 ± 0 | 1.00 | 29 |
| kimina-7b+repair-single | 2 | 71.8% ± 0.7% | 31.3% ± 0.1% | 129 ± 2 | 263 ± 4 | 1.29 | 29 |
| kimina-7b+repair-single | 3 | 72.2% ± 0.7% | 31.4% ± 0.1% | 159 ± 2 | 416 ± 5 | 1.57 | 29 |
| kimina-7b+repair-single | 4 | 72.3% ± 0.7% | 31.4% ± 0.1% | 189 ± 2 | 565 ± 7 | 1.85 | 29 |
| kimina-7b+repair-single+sem | 4 | 72.3% ± 0.7% | 32.9% ± 0.1% | 1308 ± 24 | 902 ± 4 | 2.10 | 29 |
| kimina-7b+resample | 1 | 71.3% ± 0.8% | 31.1% ± 0.0% | 96 ± 1 | 110 ± 0 | 1.00 | 16 |
| kimina-7b+resample | 2 | 78.7% ± 0.6% | 33.0% ± 0.1% | 127 ± 2 | 143 ± 1 | 1.29 | 16 |
| kimina-7b+resample | 3 | 81.7% ± 0.3% | 33.7% ± 0.1% | 150 ± 2 | 167 ± 1 | 1.50 | 16 |
| kimina-7b+resample | 4 | 83.2% ± 0.4% | 34.0% ± 0.3% | 168 ± 3 | 187 ± 2 | 1.68 | 16 |
| kimina-7b+resample+sem | 4 | 83.2% ± 0.4% | 35.8% ± 0.0% | 1488 ± 23 | 587 ± 1 | 1.99 | 15 |
| kimina-7b>qwen3-8b+repair | 1 | 71.3% ± 0.8% | 31.2% ± 0.1% | 96 ± 1 | 110 ± 0 | 1.00 | 18 |
| kimina-7b>qwen3-8b+repair | 2 | 77.6% ± 0.7% | 33.8% ± 0.1% | 1081 ± 9 | 276 ± 5 | 1.29 | 18 |
| kimina-7b>qwen3-8b+repair | 3 | 79.8% ± 0.4% | 34.6% ± 0.1% | 1881 ± 17 | 487 ± 11 | 1.51 | 18 |
| kimina-7b>qwen3-8b+repair | 4 | 81.1% ± 0.5% | 34.8% ± 0.1% | 2634 ± 42 | 752 ± 18 | 1.71 | 18 |
| kimina-7b>qwen3-8b+repair+sem | 4 | 81.0% ± 0.5% | 39.5% ± 0.4% | 4517 ± 56 | 1143 ± 17 | 1.99 | 12 |
| qwen3-8b+repair | 1 | 9.7% ± 0.5% | 1.7% ± 0.0% | 3345 ± 35 | 186 ± 0 | 1.00 | 82 |
| qwen3-8b+repair | 2 | 15.5% ± 0.3% | 3.0% ± 0.0% | 6302 ± 24 | 662 ± 4 | 1.90 | 82 |
| qwen3-8b+repair | 3 | 18.5% ± 0.3% | 3.6% ± 0.2% | 9215 ± 30 | 1402 ± 9 | 2.75 | 82 |
| qwen3-8b+repair | 4 | 20.3% ± 0.1% | 3.9% ± 0.2% | 12017 ± 26 | 2398 ± 16 | 3.56 | 82 |
| qwen3-8b+repair+sem | 4 | 20.4% ± 0.2% | 3.9% ± 0.2% | 12364 ± 49 | 2477 ± 18 | 3.59 | 33 |
| qwen3-8b+resample | 1 | 9.7% ± 0.5% | 1.7% ± 0.0% | 3343 ± 37 | 186 ± 0 | 1.00 | 69 |
| qwen3-8b+resample | 2 | 14.3% ± 0.4% | 2.6% ± 0.1% | 6420 ± 37 | 354 ± 1 | 1.90 | 69 |
| qwen3-8b+resample | 3 | 17.2% ± 0.2% | 3.2% ± 0.2% | 9376 ± 49 | 514 ± 2 | 2.76 | 69 |
| qwen3-8b+resample | 4 | 19.3% ± 0.1% | 3.6% ± 0.1% | 12263 ± 44 | 668 ± 2 | 3.59 | 69 |
| qwen3-8b+resample+sem | 4 | 19.2% ± 0.1% | 3.7% ± 0.1% | 12566 ± 38 | 738 ± 2 | 3.61 | 35 |

### repair_vs_resample (BEq+@1, paired over problems)

| comparison | budget | diff | 95% CI | p | p (Holm) |
|---|---|---|---|---|---|
| goedel-v2-8b+repair vs goedel-v2-8b+resample | 1 | -0.0% | [-0.0%, +0.0%] | 0.873 | 1 |
| kimina-7b+repair vs kimina-7b+resample | 1 | +0.0% | [+0.0%, +0.0%] | 1 | 1 |
| kimina-7b+repair-single vs kimina-7b+resample | 1 | +0.0% | [+0.0%, +0.0%] | 0.503 | 1 |
| kimina-7b>qwen3-8b+repair vs kimina-7b+resample | 1 | +0.0% | [+0.0%, +0.0%] | 1 | 1 |
| qwen3-8b+repair vs qwen3-8b+resample | 1 | +0.0% | [-0.0%, +0.0%] | 1 | 1 |
| goedel-v2-8b+repair vs goedel-v2-8b+resample | 2 | -0.7% | [-1.2%, -0.3%] | 0.00115 | 0.0138 |
| kimina-7b+repair vs kimina-7b+resample | 2 | -1.9% | [-2.4%, -1.4%] | 5e-05 | 0.001 |
| kimina-7b+repair-single vs kimina-7b+resample | 2 | -1.8% | [-2.3%, -1.3%] | 5e-05 | 0.001 |
| kimina-7b>qwen3-8b+repair vs kimina-7b+resample | 2 | +0.7% | [-0.3%, +1.9%] | 0.18 | 1 |
| qwen3-8b+repair vs qwen3-8b+resample | 2 | +0.4% | [-0.0%, +0.8%] | 0.0739 | 0.813 |
| goedel-v2-8b+repair vs goedel-v2-8b+resample | 3 | -1.1% | [-1.7%, -0.6%] | 0.0001 | 0.0013 |
| kimina-7b+repair vs kimina-7b+resample | 3 | -2.5% | [-3.2%, -1.8%] | 5e-05 | 0.001 |
| kimina-7b+repair-single vs kimina-7b+resample | 3 | -2.3% | [-3.0%, -1.7%] | 5e-05 | 0.001 |
| kimina-7b>qwen3-8b+repair vs kimina-7b+resample | 3 | +0.8% | [-0.4%, +2.2%] | 0.193 | 1 |
| qwen3-8b+repair vs qwen3-8b+resample | 3 | +0.4% | [-0.2%, +1.0%] | 0.245 | 1 |
| goedel-v2-8b+repair vs goedel-v2-8b+resample | 4 | -1.3% | [-1.9%, -0.7%] | 5e-05 | 0.001 |
| kimina-7b+repair vs kimina-7b+resample | 4 | -2.7% | [-3.6%, -2.0%] | 5e-05 | 0.001 |
| kimina-7b+repair-single vs kimina-7b+resample | 4 | -2.6% | [-3.4%, -1.8%] | 5e-05 | 0.001 |
| kimina-7b>qwen3-8b+repair vs kimina-7b+resample | 4 | +0.8% | [-0.4%, +2.1%] | 0.231 | 1 |
| qwen3-8b+repair vs qwen3-8b+resample | 4 | +0.2% | [-0.5%, +1.0%] | 0.557 | 1 |

### vs_budget1 (BEq+@1, paired over problems)

| comparison | budget | diff | 95% CI | p | p (Holm) |
|---|---|---|---|---|---|
| goedel-v2-8b+repair vs budget 1 | 2 | +1.3% | [+0.9%, +1.7%] | 5e-05 | 0.0012 |
| goedel-v2-8b+repair vs budget 1 | 3 | +1.7% | [+1.1%, +2.3%] | 5e-05 | 0.0012 |
| goedel-v2-8b+repair vs budget 1 | 4 | +1.9% | [+1.3%, +2.5%] | 5e-05 | 0.0012 |
| goedel-v2-8b+resample vs budget 1 | 2 | +2.0% | [+1.5%, +2.5%] | 5e-05 | 0.0012 |
| goedel-v2-8b+resample vs budget 1 | 3 | +2.8% | [+2.1%, +3.6%] | 5e-05 | 0.0012 |
| goedel-v2-8b+resample vs budget 1 | 4 | +3.2% | [+2.3%, +4.1%] | 5e-05 | 0.0012 |
| kimina-7b+repair vs budget 1 | 2 | +0.0% | [+0.0%, +0.1%] | 0.252 | 0.252 |
| kimina-7b+repair vs budget 1 | 3 | +0.1% | [+0.0%, +0.2%] | 0.032 | 0.0853 |
| kimina-7b+repair vs budget 1 | 4 | +0.1% | [+0.0%, +0.2%] | 0.0284 | 0.0853 |
| kimina-7b+repair-single vs budget 1 | 2 | +0.1% | [+0.0%, +0.2%] | 0.0167 | 0.0668 |
| kimina-7b+repair-single vs budget 1 | 3 | +0.2% | [+0.1%, +0.4%] | 0.00135 | 0.00675 |
| kimina-7b+repair-single vs budget 1 | 4 | +0.3% | [+0.1%, +0.5%] | 0.0009 | 0.0054 |
| kimina-7b+resample vs budget 1 | 2 | +1.9% | [+1.4%, +2.5%] | 5e-05 | 0.0012 |
| kimina-7b+resample vs budget 1 | 3 | +2.6% | [+1.9%, +3.3%] | 5e-05 | 0.0012 |
| kimina-7b+resample vs budget 1 | 4 | +2.8% | [+2.1%, +3.7%] | 5e-05 | 0.0012 |
| kimina-7b>qwen3-8b+repair vs budget 1 | 2 | +2.7% | [+1.7%, +3.8%] | 5e-05 | 0.0012 |
| kimina-7b>qwen3-8b+repair vs budget 1 | 3 | +3.4% | [+2.2%, +4.7%] | 5e-05 | 0.0012 |
| kimina-7b>qwen3-8b+repair vs budget 1 | 4 | +3.6% | [+2.5%, +5.0%] | 5e-05 | 0.0012 |
| qwen3-8b+repair vs budget 1 | 2 | +1.3% | [+0.8%, +1.8%] | 5e-05 | 0.0012 |
| qwen3-8b+repair vs budget 1 | 3 | +1.9% | [+1.2%, +2.6%] | 5e-05 | 0.0012 |
| qwen3-8b+repair vs budget 1 | 4 | +2.2% | [+1.4%, +3.1%] | 5e-05 | 0.0012 |
| qwen3-8b+resample vs budget 1 | 2 | +0.9% | [+0.5%, +1.3%] | 5e-05 | 0.0012 |
| qwen3-8b+resample vs budget 1 | 3 | +1.5% | [+0.9%, +2.1%] | 5e-05 | 0.0012 |
| qwen3-8b+resample vs budget 1 | 4 | +2.0% | [+1.3%, +2.7%] | 5e-05 | 0.0012 |

### semantic_vs_source (BEq+@1, paired over problems)

| comparison | budget | diff | 95% CI | p | p (Holm) |
|---|---|---|---|---|---|
| goedel-v2-8b+repair+sem vs goedel-v2-8b+repair | 4 | +0.5% | [+0.3%, +0.7%] | 0.0001 | 0.0004 |
| goedel-v2-8b+resample+sem vs goedel-v2-8b+resample | 4 | +0.5% | [+0.3%, +0.8%] | 5e-05 | 0.0004 |
| kimina-7b+repair+sem vs kimina-7b+repair | 4 | +1.6% | [+0.9%, +2.4%] | 5e-05 | 0.0004 |
| kimina-7b+repair-single+sem vs kimina-7b+repair-single | 4 | +1.5% | [+0.7%, +2.3%] | 5e-05 | 0.0004 |
| kimina-7b+resample+sem vs kimina-7b+resample | 4 | +1.8% | [+1.1%, +2.7%] | 5e-05 | 0.0004 |
| kimina-7b>qwen3-8b+repair+sem vs kimina-7b>qwen3-8b+repair | 4 | +4.7% | [+3.1%, +6.4%] | 5e-05 | 0.0004 |
| qwen3-8b+repair+sem vs qwen3-8b+repair | 4 | +0.0% | [-0.0%, +0.1%] | 0.312 | 0.38 |
| qwen3-8b+resample+sem vs qwen3-8b+resample | 4 | +0.1% | [-0.0%, +0.2%] | 0.19 | 0.38 |

### Judge vs BEq+ (typechecked final statements)

| judge \ BEq+ | equivalent | not proven |
|---|---|---|
| FAITHFUL | 15611 | 15835 |
| UNFAITHFUL | 1182 | 11069 |

No verdict: 5. Judge precision w.r.t. BEq+ 49.6%, recall 93.0%. BEq+ misses many true equivalences (recall ~50% on ProofNetVerif), so FAITHFUL & not proven is not necessarily a judge error.
