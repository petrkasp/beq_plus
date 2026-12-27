# Choosing one statement among B samples

367 problems, BEq+ (strict) in % of problems. Same samples for every method. Left out because Lean timed out: goedel-v2-8b 28, qwen3-8b-e5a 1.

## Goedel (goedel-v2-8b)

| method | B=1 | B=2 | B=4 | B=8 | B=16 | B=24 |
|---|---|---|---|---|---|---|
| first typechecked | 23.5 | 25.5 | 26.7 | 27.6 | 28.1 | 28.2 |
| most similar text | 23.5 | 25.5 | 27.9 | 29.9 | 31.0 | 31.2 |
| most common text | 23.5 | 25.5 | 27.3 | 28.9 | 30.2 | 30.6 |
| most common statement | 23.5 | 25.5 | 28.0 | 30.0 | 31.5 | 32.0 |
| judge | 23.5 | 26.0 | 27.6 | 28.6 | 29.2 | 29.3 |
| judge + most common | 23.5 | 26.0 | 28.5 | 30.4 | 31.7 | 32.0 |
| perfect choice | 23.5 | 28.9 | 33.5 | 37.2 | 40.2 | 41.7 |
| tokens per problem, first typechecked (stops early) | 638 | 885 | 1239 | 1768 | 2567 | 3238 |
| tokens per problem, all B samples | 638 | 1276 | 2552 | 5103 | 10196 | 15264 |
| tokens per problem, judge (in addition) | 796 | 1442 | 2598 | 4631 | 8118 | 11112 |

Difference to "first typechecked" [95% CI]:

| method | B=2 | B=4 | B=8 | B=16 | B=24 |
|---|---|---|---|---|---|
| most similar text | +0.0 [+0.0, +0.0] | +1.2 [+0.7, +1.7] | +2.3 [+1.4, +3.3] | +3.0 [+1.7, +4.3] | +3.0 [+1.5, +4.6] |
| most common text | +0.0 [+0.0, +0.0] | +0.6 [+0.3, +0.9] | +1.3 [+0.6, +2.0] | +2.2 [+1.1, +3.3] | +2.5 [+1.1, +3.8] |
| most common statement | +0.0 [+0.0, +0.0] | +1.2 [+0.8, +1.7] | +2.5 [+1.6, +3.4] | +3.5 [+2.3, +4.7] | +3.8 [+2.2, +5.4] |
| judge | +0.5 [+0.3, +0.8] | +0.9 [+0.5, +1.2] | +1.0 [+0.6, +1.4] | +1.1 [+0.7, +1.5] | +1.1 [+0.7, +1.5] |
| judge + most common | +0.5 [+0.3, +0.8] | +1.7 [+1.2, +2.3] | +2.8 [+1.9, +3.8] | +3.7 [+2.5, +4.9] | +3.8 [+2.3, +5.5] |

How far the samples agree and how often the most common statement is right (all 24 samples):

| share of samples stating it | problems | right |
|---|---|---|
| none typechecks | 40 | 0% |
| under 25% | 109 | 12% |
| 25-50% | 80 | 40% |
| 50-75% | 49 | 43% |
| 75-100% | 89 | 57% |

## E5a (qwen3-8b-e5a)

| method | B=1 | B=2 | B=4 | B=8 | B=16 | B=24 |
|---|---|---|---|---|---|---|
| first typechecked | 17.9 | 19.9 | 21.3 | 22.2 | 22.7 | 22.9 |
| most similar text | 17.9 | 19.9 | 21.7 | 22.8 | 23.4 | 23.4 |
| most common text | 17.9 | 19.9 | 21.6 | 22.9 | 23.8 | 24.4 |
| most common statement | 17.9 | 19.9 | 21.9 | 23.2 | 24.2 | 24.8 |
| perfect choice | 17.9 | 22.3 | 26.0 | 28.8 | 30.7 | 31.3 |
| tokens per problem, first typechecked (stops early) | 85 | 129 | 199 | 316 | 521 | 708 |
| tokens per problem, all B samples | 85 | 169 | 339 | 678 | 1356 | 2034 |

Difference to "first typechecked" [95% CI]:

| method | B=2 | B=4 | B=8 | B=16 | B=24 |
|---|---|---|---|---|---|
| most similar text | +0.0 [+0.0, +0.0] | +0.5 [+0.1, +0.8] | +0.6 [+0.0, +1.3] | +0.7 [-0.3, +1.7] | +0.5 [-0.8, +1.9] |
| most common text | +0.0 [+0.0, +0.0] | +0.3 [+0.1, +0.5] | +0.7 [+0.3, +1.2] | +1.1 [+0.2, +2.0] | +1.5 [+0.2, +2.7] |
| most common statement | +0.0 [+0.0, +0.0] | +0.6 [+0.3, +1.0] | +1.0 [+0.4, +1.7] | +1.5 [+0.5, +2.5] | +1.9 [+0.5, +3.2] |

How far the samples agree and how often the most common statement is right (all 24 samples):

| share of samples stating it | problems | right |
|---|---|---|
| none typechecks | 85 | 0% |
| under 25% | 94 | 14% |
| 25-50% | 74 | 31% |
| 50-75% | 53 | 34% |
| 75-100% | 61 | 61% |

## Mix (goedel-v2-8b + qwen3-8b-e5a)

| method | B=2 | B=4 | B=8 | B=16 | B=24 |
|---|---|---|---|---|---|
| first typechecked | 25.8 | 27.2 | 28.1 | 28.6 | 28.8 |
| most similar text | 25.8 | 29.4 | 31.5 | 32.9 | 33.5 |
| most common text | 25.8 | 28.1 | 30.2 | 31.8 | 32.6 |
| most common statement | 25.8 | 29.1 | 31.9 | 33.9 | 34.8 |
| perfect choice | 30.9 | 36.4 | 40.8 | 44.1 | 45.6 |
| tokens per problem, first typechecked (stops early) | 535 | 724 | 971 | 1298 | 1535 |
| tokens per problem, all B samples | 723 | 1445 | 2891 | 5781 | 8672 |

Difference to "first typechecked" [95% CI]:

| method | B=4 | B=8 | B=16 | B=24 |
|---|---|---|---|---|
| most similar text | +2.2 [+1.4, +2.9] | +3.4 [+2.3, +4.6] | +4.3 [+2.8, +5.8] | +4.7 [+3.1, +6.4] |
| most common text | +0.9 [+0.4, +1.4] | +2.1 [+1.2, +3.0] | +3.1 [+1.9, +4.4] | +3.7 [+2.3, +5.2] |
| most common statement | +1.9 [+1.3, +2.4] | +3.8 [+2.8, +4.7] | +5.3 [+3.9, +6.6] | +6.0 [+4.4, +7.6] |

How far the samples agree and how often the most common statement is right (all 48 samples):

| share of samples stating it | problems | right |
|---|---|---|
| none typechecks | 19 | 0% |
| under 25% | 160 | 19% |
| 25-50% | 103 | 45% |
| 50-75% | 50 | 56% |
| 75-100% | 35 | 69% |

## Tests at B=8

Paired sign-flip test over problems, Holm-corrected over this table.

| comparison | difference | p | p (Holm) |
|---|---|---|---|
| Goedel: most similar text vs first typechecked | +2.3 [+1.4, +3.3] | 0.0000 | 0.0007 |
| Goedel: most common text vs first typechecked | +1.3 [+0.6, +2.0] | 0.0004 | 0.0027 |
| Goedel: most common statement vs first typechecked | +2.5 [+1.6, +3.4] | 0.0000 | 0.0007 |
| Goedel: judge vs first typechecked | +1.0 [+0.6, +1.4] | 0.0000 | 0.0007 |
| Goedel: judge + most common vs first typechecked | +2.8 [+1.9, +3.8] | 0.0000 | 0.0007 |
| E5a: most similar text vs first typechecked | +0.6 [+0.0, +1.3] | 0.0422 | 0.0845 |
| E5a: most common text vs first typechecked | +0.7 [+0.3, +1.2] | 0.0033 | 0.0100 |
| E5a: most common statement vs first typechecked | +1.0 [+0.4, +1.7] | 0.0017 | 0.0087 |
| Mix: most similar text vs first typechecked | +3.4 [+2.3, +4.6] | 0.0000 | 0.0007 |
| Mix: most common text vs first typechecked | +2.1 [+1.2, +3.0] | 0.0000 | 0.0007 |
| Mix: most common statement vs first typechecked | +3.8 [+2.8, +4.7] | 0.0000 | 0.0007 |
| E5a vs Goedel: most common statement | -6.8 [-11.0, -2.5] | 0.0019 | 0.0087 |
| Mix vs Goedel: most common statement | +1.8 [-0.4, +4.1] | 0.1158 | 0.1158 |
| Mix vs E5a: most common statement | +8.7 [+6.0, +11.4] | 0.0000 | 0.0007 |
