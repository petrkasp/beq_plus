# E3 by faithful/flawed original reference

Kimina-Autoformalizer was trained on ProofNet's original statements (arXiv 2504.11354, App. C.2.1), so the Kimina-based levels are inflated where the original was faithful and deflated where it was flawed. Input: results/e3/compact on branch e3-results (3e89f79).

## Does the critique text matter?

The semantic round has two parts: the judge rejects a statement, and a model then revises it. The controls keep the
judge's decision and take away the critique.

### Best setup: Qwen3 revises (Kimina drafts, Qwen3 repairs)

`+sem` shows Qwen3 the judge's issues, `+sem-blind` only says that the statement is not faithful. Among the 2,424
rejected statements (without flagged ones), BEq+ accepts 9.4% before the round, 26.7% after `+sem` and 26.4% after
`+sem-blind`.

| problems | no semantic round | +sem | +sem-blind | +sem minus +sem-blind [95% CI] | p |
|---|---|---|---|---|---|
| all | 34.8% | 39.5% | 39.5% | +0.1% [-0.4%, +0.5%] | 0.86 |
| faithful original | 61.9% | 64.2% | 64.0% | +0.2% [-0.3%, +0.7%] | 0.53 |
| flawed original | 13.4% | 20.0% | 20.1% | -0.0% [-0.9%, +0.7%] | 0.96 |

So the critique text adds nothing measurable here: the whole gain of the round (+4.7 points) is there without it.
What remains is being told that the statement is wrong, and Qwen3 revising it. The controls do not separate those
two (no run revises statements the judge accepted).

### Kimina revises its own statements

`+sem-fresh` replaces the critique by a new Kimina sample from the original prompt.

| problems | no semantic round | +sem | +sem-fresh | +sem minus +sem-fresh [95% CI] | p |
|---|---|---|---|---|---|
| all | 34.0% | 35.8% | 35.6% | +0.2% [-0.7%, +1.0%] | 0.74 |
| faithful original | 63.3% | 64.1% | 65.4% | -1.4% [-2.4%, -0.3%] | 0.013 |
| flawed original | 10.8% | 13.5% | 12.1% | +1.4% [+0.1%, +2.8%] | 0.044 |

## Critique turn: gains from copied statements

| source of the critique turn | problems | trajectories | copies | wrong to right (from copies) | right to wrong (from copies) | net gain | net gain without copies |
|---|---|---|---|---|---|---|---|
| goedel-v2-8b+repair | all | 8787 | 90 | 52 (0) | 8 (0) | +0.5% | +0.5% |
| goedel-v2-8b+repair | faithful original | 3882 | 89 | 17 (0) | 4 (0) | +0.3% | +0.3% |
| goedel-v2-8b+repair | flawed original | 4905 | 1 | 35 (0) | 4 (0) | +0.6% | +0.6% |
| goedel-v2-8b+resample | all | 8757 | 95 | 56 (0) | 9 (0) | +0.5% | +0.5% |
| goedel-v2-8b+resample | faithful original | 3871 | 94 | 21 (0) | 7 (0) | +0.4% | +0.4% |
| goedel-v2-8b+resample | flawed original | 4886 | 1 | 35 (0) | 2 (0) | +0.7% | +0.7% |
| kimina-7b+repair | all | 8797 | 2004 | 177 (39) | 37 (8) | +1.6% | +1.2% |
| kimina-7b+repair | faithful original | 3882 | 1315 | 43 (0) | 26 (8) | +0.4% | +0.6% |
| kimina-7b+repair | flawed original | 4915 | 689 | 134 (39) | 11 (0) | +2.5% | +1.7% |
| kimina-7b+repair-single | all | 8779 | 1994 | 155 (35) | 27 (12) | +1.5% | +1.2% |
| kimina-7b+repair-single | faithful original | 3873 | 1312 | 38 (0) | 26 (12) | +0.3% | +0.6% |
| kimina-7b+repair-single | flawed original | 4906 | 682 | 117 (35) | 1 (0) | +2.4% | +1.7% |
| kimina-7b+resample | all | 8788 | 2150 | 183 (33) | 23 (9) | +1.8% | +1.5% |
| kimina-7b+resample | faithful original | 3876 | 1380 | 50 (0) | 19 (9) | +0.8% | +1.0% |
| kimina-7b+resample | flawed original | 4912 | 770 | 133 (33) | 4 (0) | +2.6% | +2.0% |
| kimina-7b>qwen3-8b+repair | all | 8789 | 1965 | 472 (98) | 55 (6) | +4.7% | +3.7% |
| kimina-7b>qwen3-8b+repair | faithful original | 3880 | 1323 | 128 (0) | 37 (6) | +2.3% | +2.5% |
| kimina-7b>qwen3-8b+repair | flawed original | 4909 | 642 | 344 (98) | 18 (0) | +6.6% | +4.6% |
| qwen3-8b+repair | all | 8721 | 30 | 9 (0) | 3 (0) | +0.1% | +0.1% |
| qwen3-8b+repair | faithful original | 3841 | 30 | 6 (0) | 2 (0) | +0.1% | +0.1% |
| qwen3-8b+repair | flawed original | 4880 | 0 | 3 (0) | 1 (0) | +0.0% | +0.0% |
| qwen3-8b+resample | all | 8731 | 45 | 8 (0) | 0 (0) | +0.1% | +0.1% |
| qwen3-8b+resample | faithful original | 3848 | 45 | 6 (0) | 0 (0) | +0.2% | +0.2% |
| qwen3-8b+resample | flawed original | 4883 | 0 | 2 (0) | 0 (0) | +0.0% | +0.0% |

## Problems with a faithful original ProofNet statement

Problems: 162. Flagged trajectories are excluded (never counted as wrong).

| model+strategy | budget | TC@1 | BEq+@1 | gen tokens | prompt tokens | turns | flagged |
|---|---|---|---|---|---|---|---|
| goedel-v2-8b+repair | 1 | 68.9% ± 0.5% | 30.0% ± 0.6% | 601 ± 1 | 100 ± 0 | 1.00 | 6 |
| goedel-v2-8b+repair | 4 | 76.9% ± 0.2% | 31.6% ± 0.4% | 1005 ± 5 | 900 ± 15 | 1.81 | 6 |
| goedel-v2-8b+repair+sem | 4 | 76.9% ± 0.2% | 32.0% ± 0.5% | 1874 ± 31 | 1187 ± 20 | 1.91 | 3 |
| goedel-v2-8b+resample | 1 | 69.2% ± 0.5% | 30.2% ± 0.7% | 600 ± 1 | 100 ± 0 | 1.00 | 16 |
| goedel-v2-8b+resample | 4 | 81.8% ± 0.1% | 33.0% ± 0.4% | 1066 ± 8 | 175 ± 2 | 1.74 | 16 |
| goedel-v2-8b+resample+sem | 4 | 81.7% ± 0.1% | 33.3% ± 0.6% | 2037 ± 8 | 486 ± 3 | 1.86 | 6 |
| kimina-7b+repair | 1 | 80.8% ± 0.3% | 59.1% ± 0.3% | 86 ± 1 | 101 ± 0 | 1.00 | 6 |
| kimina-7b+repair | 4 | 81.1% ± 0.3% | 59.2% ± 0.3% | 136 ± 3 | 613 ± 10 | 1.57 | 6 |
| kimina-7b+repair+sem | 4 | 81.1% ± 0.3% | 59.6% ± 0.6% | 1184 ± 48 | 920 ± 14 | 1.72 | 6 |
| kimina-7b+repair-single | 1 | 80.9% ± 0.1% | 59.2% ± 0.2% | 86 ± 1 | 101 ± 0 | 1.00 | 15 |
| kimina-7b+repair-single | 4 | 81.7% ± 0.1% | 59.5% ± 0.1% | 139 ± 2 | 380 ± 2 | 1.56 | 15 |
| kimina-7b+repair-single+sem | 4 | 81.7% ± 0.1% | 59.9% ± 0.1% | 1163 ± 34 | 689 ± 1 | 1.71 | 15 |
| kimina-7b+resample | 1 | 80.8% ± 0.2% | 59.1% ± 0.3% | 86 ± 1 | 101 ± 0 | 1.00 | 11 |
| kimina-7b+resample | 4 | 89.5% ± 0.1% | 63.3% ± 0.5% | 125 ± 1 | 147 ± 0 | 1.44 | 11 |
| kimina-7b+resample+sem | 4 | 89.4% ± 0.1% | 64.1% ± 0.2% | 1254 ± 19 | 492 ± 3 | 1.62 | 9 |
| kimina-7b+resample+sem-fresh | 4 | 89.4% ± 0.1% | 65.4% ± 0.4% | 1254 ± 19 | 439 ± 1 | 1.62 | 9 |
| kimina-7b>qwen3-8b+repair | 1 | 80.9% ± 0.2% | 59.2% ± 0.2% | 86 ± 1 | 101 ± 0 | 1.00 | 8 |
| kimina-7b>qwen3-8b+repair | 4 | 86.7% ± 0.4% | 61.9% ± 0.2% | 1862 ± 81 | 507 ± 10 | 1.48 | 8 |
| kimina-7b>qwen3-8b+repair+sem | 4 | 86.6% ± 0.4% | 64.2% ± 0.3% | 3342 ± 112 | 846 ± 11 | 1.64 | 4 |
| kimina-7b>qwen3-8b+repair+sem-blind | 4 | 86.6% ± 0.4% | 64.0% ± 0.1% | 3412 ± 134 | 835 ± 11 | 1.64 | 4 |
| qwen3-8b+repair | 1 | 12.0% ± 0.4% | 2.4% ± 0.1% | 3009 ± 39 | 177 ± 0 | 1.00 | 44 |
| qwen3-8b+repair | 4 | 23.8% ± 0.3% | 4.8% ± 0.2% | 11221 ± 26 | 2237 ± 30 | 3.48 | 44 |
| qwen3-8b+repair+sem | 4 | 23.8% ± 0.4% | 4.8% ± 0.3% | 11584 ± 38 | 2322 ± 35 | 3.51 | 17 |
| qwen3-8b+resample | 1 | 12.0% ± 0.4% | 2.4% ± 0.1% | 3006 ± 45 | 177 ± 0 | 1.00 | 38 |
| qwen3-8b+resample | 4 | 22.7% ± 0.5% | 4.9% ± 0.3% | 10747 ± 46 | 627 ± 1 | 3.51 | 38 |
| qwen3-8b+resample+sem | 4 | 22.8% ± 0.3% | 5.0% ± 0.3% | 11052 ± 48 | 699 ± 2 | 3.53 | 17 |

### repair_vs_resample (BEq+@1, paired over problems)

| comparison | budget | diff | 95% CI | p | p (Holm) |
|---|---|---|---|---|---|
| goedel-v2-8b+repair vs goedel-v2-8b+resample | 1 | -0.0% | [-0.1%, +0.0%] | 1 | 1 |
| kimina-7b+repair vs kimina-7b+resample | 1 | +0.0% | [+0.0%, +0.0%] | 1 | 1 |
| kimina-7b+repair-single vs kimina-7b+resample | 1 | +0.0% | [+0.0%, +0.0%] | 0.504 | 1 |
| kimina-7b>qwen3-8b+repair vs kimina-7b+resample | 1 | +0.0% | [+0.0%, +0.0%] | 1 | 1 |
| qwen3-8b+repair vs qwen3-8b+resample | 1 | +0.0% | [-0.0%, +0.0%] | 1 | 1 |
| goedel-v2-8b+repair vs goedel-v2-8b+resample | 4 | -1.3% | [-2.4%, -0.3%] | 0.021 | 0.168 |
| kimina-7b+repair vs kimina-7b+resample | 4 | -4.1% | [-5.6%, -2.9%] | 5e-05 | 0.0005 |
| kimina-7b+repair-single vs kimina-7b+resample | 4 | -3.8% | [-5.3%, -2.5%] | 5e-05 | 0.0005 |
| kimina-7b>qwen3-8b+repair vs kimina-7b+resample | 4 | -1.5% | [-3.0%, +0.1%] | 0.0585 | 0.409 |
| qwen3-8b+repair vs qwen3-8b+resample | 4 | -0.1% | [-1.4%, +1.2%] | 0.846 | 1 |

### vs_budget1 (BEq+@1, paired over problems)

| comparison | budget | diff | 95% CI | p | p (Holm) |
|---|---|---|---|---|---|
| goedel-v2-8b+repair vs budget 1 | 4 | +1.6% | [+0.9%, +2.4%] | 5e-05 | 0.0004 |
| goedel-v2-8b+resample vs budget 1 | 4 | +2.9% | [+1.7%, +4.1%] | 5e-05 | 0.0004 |
| kimina-7b+repair vs budget 1 | 4 | +0.1% | [+0.0%, +0.1%] | 0.499 | 0.499 |
| kimina-7b+repair-single vs budget 1 | 4 | +0.4% | [+0.1%, +0.7%] | 0.017 | 0.0341 |
| kimina-7b+resample vs budget 1 | 4 | +4.2% | [+2.9%, +5.7%] | 5e-05 | 0.0004 |
| kimina-7b>qwen3-8b+repair vs budget 1 | 4 | +2.7% | [+1.5%, +4.1%] | 5e-05 | 0.0004 |
| qwen3-8b+repair vs budget 1 | 4 | +2.4% | [+1.3%, +3.7%] | 5e-05 | 0.0004 |
| qwen3-8b+resample vs budget 1 | 4 | +2.5% | [+1.4%, +3.8%] | 5e-05 | 0.0004 |

### semantic_vs_source (BEq+@1, paired over problems)

| comparison | budget | diff | 95% CI | p | p (Holm) |
|---|---|---|---|---|---|
| goedel-v2-8b+repair+sem vs goedel-v2-8b+repair | 4 | +0.3% | [+0.0%, +0.6%] | 0.0419 | 0.279 |
| goedel-v2-8b+resample+sem vs goedel-v2-8b+resample | 4 | +0.4% | [-0.1%, +0.8%] | 0.116 | 0.579 |
| kimina-7b+repair+sem vs kimina-7b+repair | 4 | +0.4% | [-0.4%, +1.2%] | 0.324 | 1 |
| kimina-7b+repair-single+sem vs kimina-7b+repair-single | 4 | +0.3% | [-0.6%, +1.1%] | 0.53 | 1 |
| kimina-7b+resample+sem vs kimina-7b+resample | 4 | +0.8% | [+0.1%, +1.6%] | 0.0399 | 0.279 |
| kimina-7b+resample+sem-fresh vs kimina-7b+resample | 4 | +2.2% | [+1.3%, +3.0%] | 5e-05 | 0.0005 |
| kimina-7b>qwen3-8b+repair+sem vs kimina-7b>qwen3-8b+repair | 4 | +2.3% | [+0.6%, +4.2%] | 0.0112 | 0.101 |
| kimina-7b>qwen3-8b+repair+sem-blind vs kimina-7b>qwen3-8b+repair | 4 | +2.2% | [+0.5%, +4.0%] | 0.0139 | 0.111 |
| qwen3-8b+repair+sem vs qwen3-8b+repair | 4 | +0.1% | [-0.1%, +0.2%] | 0.552 | 1 |
| qwen3-8b+resample+sem vs qwen3-8b+resample | 4 | +0.1% | [-0.1%, +0.3%] | 0.381 | 1 |

### critique_vs_control (BEq+@1, paired over problems)

| comparison | budget | diff | 95% CI | p | p (Holm) |
|---|---|---|---|---|---|
| kimina-7b+resample+sem vs kimina-7b+resample+sem-fresh | 4 | -1.4% | [-2.4%, -0.3%] | 0.0132 | 0.0265 |
| kimina-7b>qwen3-8b+repair+sem vs kimina-7b>qwen3-8b+repair+sem-blind | 4 | +0.2% | [-0.3%, +0.7%] | 0.528 | 0.528 |

## Problems with a flawed original ProofNet statement

Problems: 205. Flagged trajectories are excluded (never counted as wrong).

| model+strategy | budget | TC@1 | BEq+@1 | gen tokens | prompt tokens | turns | flagged |
|---|---|---|---|---|---|---|---|
| goedel-v2-8b+repair | 1 | 58.9% ± 0.5% | 18.4% ± 0.2% | 667 ± 6 | 117 ± 0 | 1.00 | 15 |
| goedel-v2-8b+repair | 4 | 68.3% ± 0.3% | 20.5% ± 0.3% | 1268 ± 13 | 1341 ± 11 | 2.09 | 15 |
| goedel-v2-8b+repair+sem | 4 | 68.3% ± 0.3% | 21.2% ± 0.2% | 2375 ± 16 | 1640 ± 11 | 2.21 | 8 |
| goedel-v2-8b+resample | 1 | 59.0% ± 0.5% | 18.5% ± 0.1% | 667 ± 6 | 117 ± 0 | 1.00 | 29 |
| goedel-v2-8b+resample | 4 | 74.4% ± 0.2% | 21.9% ± 0.3% | 1373 ± 21 | 234 ± 1 | 2.01 | 29 |
| goedel-v2-8b+resample+sem | 4 | 74.5% ± 0.2% | 22.5% ± 0.5% | 2576 ± 23 | 565 ± 4 | 2.15 | 17 |
| kimina-7b+repair | 1 | 63.7% ± 1.2% | 9.0% ± 0.3% | 105 ± 2 | 117 ± 0 | 1.00 | 5 |
| kimina-7b+repair | 4 | 64.3% ± 1.0% | 9.2% ± 0.3% | 222 ± 2 | 1195 ± 26 | 2.08 | 5 |
| kimina-7b+repair+sem | 4 | 64.3% ± 1.0% | 11.7% ± 0.1% | 1427 ± 20 | 1552 ± 13 | 2.41 | 5 |
| kimina-7b+repair-single | 1 | 63.8% ± 1.2% | 9.1% ± 0.3% | 105 ± 2 | 117 ± 0 | 1.00 | 14 |
| kimina-7b+repair-single | 4 | 64.9% ± 1.1% | 9.2% ± 0.2% | 229 ± 6 | 711 ± 12 | 2.07 | 14 |
| kimina-7b+repair-single+sem | 4 | 64.9% ± 1.1% | 11.6% ± 0.2% | 1422 ± 16 | 1070 ± 6 | 2.40 | 14 |
| kimina-7b+resample | 1 | 63.8% ± 1.3% | 9.0% ± 0.3% | 105 ± 2 | 117 ± 0 | 1.00 | 5 |
| kimina-7b+resample | 4 | 78.3% ± 0.7% | 10.8% ± 0.2% | 203 ± 4 | 219 ± 3 | 1.87 | 5 |
| kimina-7b+resample+sem | 4 | 78.3% ± 0.6% | 13.5% ± 0.2% | 1673 ± 27 | 661 ± 4 | 2.28 | 6 |
| kimina-7b+resample+sem-fresh | 4 | 78.3% ± 0.6% | 12.1% ± 0.1% | 1673 ± 28 | 530 ± 1 | 2.28 | 7 |
| kimina-7b>qwen3-8b+repair | 1 | 63.7% ± 1.2% | 9.0% ± 0.3% | 105 ± 2 | 117 ± 0 | 1.00 | 10 |
| kimina-7b>qwen3-8b+repair | 4 | 76.6% ± 0.8% | 13.4% ± 0.3% | 3243 ± 18 | 944 ± 28 | 1.90 | 10 |
| kimina-7b>qwen3-8b+repair+sem | 4 | 76.6% ± 0.8% | 20.0% ± 0.8% | 5446 ± 38 | 1377 ± 22 | 2.26 | 8 |
| kimina-7b>qwen3-8b+repair+sem-blind | 4 | 76.6% ± 0.8% | 20.1% ± 0.9% | 5539 ± 27 | 1351 ± 23 | 2.26 | 7 |
| qwen3-8b+repair | 1 | 7.8% ± 0.5% | 1.2% ± 0.1% | 3609 ± 32 | 192 ± 0 | 1.00 | 38 |
| qwen3-8b+repair | 4 | 17.6% ± 0.1% | 3.2% ± 0.4% | 12644 ± 28 | 2524 ± 10 | 3.63 | 38 |
| qwen3-8b+repair+sem | 4 | 17.7% ± 0.1% | 3.2% ± 0.4% | 12981 ± 60 | 2600 ± 9 | 3.66 | 16 |
| qwen3-8b+resample | 1 | 7.8% ± 0.5% | 1.2% ± 0.1% | 3607 ± 31 | 193 ± 0 | 1.00 | 31 |
| qwen3-8b+resample | 4 | 16.6% ± 0.4% | 2.7% ± 0.1% | 13457 ± 113 | 700 ± 3 | 3.65 | 31 |
| qwen3-8b+resample+sem | 4 | 16.5% ± 0.5% | 2.7% ± 0.1% | 13761 ± 111 | 768 ± 4 | 3.68 | 18 |

### repair_vs_resample (BEq+@1, paired over problems)

| comparison | budget | diff | 95% CI | p | p (Holm) |
|---|---|---|---|---|---|
| goedel-v2-8b+repair vs goedel-v2-8b+resample | 1 | +0.0% | [-0.0%, +0.1%] | 1 | 1 |
| kimina-7b+repair vs kimina-7b+resample | 1 | +0.0% | [+0.0%, +0.0%] | 1 | 1 |
| kimina-7b+repair-single vs kimina-7b+resample | 1 | +0.0% | [+0.0%, +0.0%] | 1 | 1 |
| kimina-7b>qwen3-8b+repair vs kimina-7b+resample | 1 | +0.0% | [+0.0%, +0.0%] | 1 | 1 |
| qwen3-8b+repair vs qwen3-8b+resample | 1 | +0.0% | [+0.0%, +0.0%] | 1 | 1 |
| goedel-v2-8b+repair vs goedel-v2-8b+resample | 4 | -1.3% | [-2.1%, -0.6%] | 0.0005 | 0.004 |
| kimina-7b+repair vs kimina-7b+resample | 4 | -1.6% | [-2.6%, -0.9%] | 5e-05 | 0.0005 |
| kimina-7b+repair-single vs kimina-7b+resample | 4 | -1.6% | [-2.5%, -0.9%] | 5e-05 | 0.0005 |
| kimina-7b>qwen3-8b+repair vs kimina-7b+resample | 4 | +2.6% | [+0.9%, +4.5%] | 0.0044 | 0.0308 |
| qwen3-8b+repair vs qwen3-8b+resample | 4 | +0.5% | [-0.3%, +1.5%] | 0.267 | 1 |

### vs_budget1 (BEq+@1, paired over problems)

| comparison | budget | diff | 95% CI | p | p (Holm) |
|---|---|---|---|---|---|
| goedel-v2-8b+repair vs budget 1 | 4 | +2.1% | [+1.2%, +3.1%] | 5e-05 | 0.0004 |
| goedel-v2-8b+resample vs budget 1 | 4 | +3.4% | [+2.2%, +4.7%] | 5e-05 | 0.0004 |
| kimina-7b+repair vs budget 1 | 4 | +0.1% | [+0.0%, +0.3%] | 0.125 | 0.25 |
| kimina-7b+repair-single vs budget 1 | 4 | +0.2% | [+0.0%, +0.4%] | 0.127 | 0.25 |
| kimina-7b+resample vs budget 1 | 4 | +1.8% | [+1.0%, +2.8%] | 5e-05 | 0.0004 |
| kimina-7b>qwen3-8b+repair vs budget 1 | 4 | +4.3% | [+2.5%, +6.5%] | 5e-05 | 0.0004 |
| qwen3-8b+repair vs budget 1 | 4 | +2.0% | [+1.1%, +3.2%] | 5e-05 | 0.0004 |
| qwen3-8b+resample vs budget 1 | 4 | +1.5% | [+0.7%, +2.5%] | 5e-05 | 0.0004 |

### semantic_vs_source (BEq+@1, paired over problems)

| comparison | budget | diff | 95% CI | p | p (Holm) |
|---|---|---|---|---|---|
| goedel-v2-8b+repair+sem vs goedel-v2-8b+repair | 4 | +0.6% | [+0.3%, +1.0%] | 0.0002 | 0.0006 |
| goedel-v2-8b+resample+sem vs goedel-v2-8b+resample | 4 | +0.7% | [+0.4%, +1.0%] | 5e-05 | 0.0005 |
| kimina-7b+repair+sem vs kimina-7b+repair | 4 | +2.5% | [+1.4%, +3.8%] | 5e-05 | 0.0005 |
| kimina-7b+repair-single+sem vs kimina-7b+repair-single | 4 | +2.4% | [+1.2%, +3.7%] | 5e-05 | 0.0005 |
| kimina-7b+resample+sem vs kimina-7b+resample | 4 | +2.6% | [+1.5%, +4.0%] | 5e-05 | 0.0005 |
| kimina-7b+resample+sem-fresh vs kimina-7b+resample | 4 | +1.3% | [+0.7%, +1.9%] | 5e-05 | 0.0005 |
| kimina-7b>qwen3-8b+repair+sem vs kimina-7b>qwen3-8b+repair | 4 | +6.6% | [+4.2%, +9.2%] | 5e-05 | 0.0005 |
| kimina-7b>qwen3-8b+repair+sem-blind vs kimina-7b>qwen3-8b+repair | 4 | +6.7% | [+4.3%, +9.3%] | 5e-05 | 0.0005 |
| qwen3-8b+repair+sem vs qwen3-8b+repair | 4 | +0.0% | [-0.0%, +0.1%] | 0.617 | 0.985 |
| qwen3-8b+resample+sem vs qwen3-8b+resample | 4 | +0.0% | [+0.0%, +0.1%] | 0.492 | 0.985 |

### critique_vs_control (BEq+@1, paired over problems)

| comparison | budget | diff | 95% CI | p | p (Holm) |
|---|---|---|---|---|---|
| kimina-7b+resample+sem vs kimina-7b+resample+sem-fresh | 4 | +1.4% | [+0.1%, +2.8%] | 0.0436 | 0.0873 |
| kimina-7b>qwen3-8b+repair+sem vs kimina-7b>qwen3-8b+repair+sem-blind | 4 | -0.0% | [-0.9%, +0.7%] | 0.962 | 0.962 |
