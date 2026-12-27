# Gold labels against strict BEq+ and the LLM judge

## F counts as right (main)

| model | labelled | typechecks | BEq+@1 | right@1 by the labels | BEq+ precision | BEq+ recall | right among rejected |
|---|---|---|---|---|---|---|---|
| goedel-v2-8b | 90 | 63.2 | 23.3 | 46.6 [41.9, 51.3] | 100.0 [100.0, 100.0] | 50.1 [45.5, 55.6] | 58.3 [46.7, 70.0] |
| qwen3-8b-e5a | 90 | 52.6 | 17.9 | 34.7 [30.6, 38.7] | 100.0 [100.0, 100.0] | 51.7 [46.3, 58.5] | 48.3 [36.7, 60.0] |
| kimina-7b | 60 | 71.2 | 31.0 | 41.5 [35.4, 48.1] | 95.0 [85.0, 100.0] | 71.0 [62.0, 81.5] | 30.0 [17.5, 45.0] |
| qwen3-8b-nothink | 35 | 11.9 | 1.5 | 4.8 [3.1, 6.9] | 100.0 [100.0, 100.0] | 30.7 [21.4, 47.0] | 32.0 [16.0, 52.0] |

Differences to Goedel in right@1 and in recall (points):

- qwen3-8b-e5a: right@1 -11.9 [-18.4, -5.3], recall 1.7 [-6.6, 10.3]
- kimina-7b: right@1 -5.1 [-13.0, 3.1], recall 20.9 [9.9, 32.7]
- qwen3-8b-nothink: right@1 -41.8 [-47.0, -36.4], recall -19.4 [-30.4, -1.0]

## F and G count as right

| model | labelled | typechecks | BEq+@1 | right@1 by the labels | BEq+ precision | BEq+ recall | right among rejected |
|---|---|---|---|---|---|---|---|
| goedel-v2-8b | 90 | 63.2 | 23.3 | 48.6 [43.9, 53.2] | 100.0 [100.0, 100.0] | 48.0 [43.8, 53.1] | 63.3 [51.7, 75.0] |
| qwen3-8b-e5a | 90 | 52.6 | 17.9 | 36.4 [31.8, 40.5] | 100.0 [100.0, 100.0] | 49.3 [44.3, 56.4] | 53.3 [40.0, 65.0] |
| kimina-7b | 60 | 71.2 | 31.0 | 45.1 [39.0, 51.1] | 100.0 [100.0, 100.0] | 68.8 [60.7, 79.4] | 35.0 [20.0, 50.0] |
| qwen3-8b-nothink | 35 | 11.9 | 1.5 | 5.2 [3.6, 7.3] | 100.0 [100.0, 100.0] | 28.2 [20.2, 41.5] | 36.0 [20.0, 56.0] |

Differences to Goedel in right@1 and in recall (points):

- qwen3-8b-e5a: right@1 -12.2 [-18.6, -5.6], recall 1.3 [-6.3, 9.2]
- kimina-7b: right@1 -3.5 [-10.9, 4.2], recall 20.8 [11.0, 31.7]
- qwen3-8b-nothink: right@1 -43.4 [-48.4, -38.0], recall -19.8 [-29.5, -3.8]

## Strictest reading: F without borderline items

| model | labelled | typechecks | BEq+@1 | right@1 by the labels | BEq+ precision | BEq+ recall | right among rejected |
|---|---|---|---|---|---|---|---|
| goedel-v2-8b | 90 | 63.2 | 23.3 | 45.9 [41.3, 50.6] | 100.0 [100.0, 100.0] | 50.8 [46.1, 56.5] | 56.7 [45.0, 68.3] |
| qwen3-8b-e5a | 90 | 52.6 | 17.9 | 33.0 [28.9, 37.0] | 100.0 [100.0, 100.0] | 54.4 [48.5, 62.1] | 43.3 [31.7, 55.0] |
| kimina-7b | 60 | 71.2 | 31.0 | 40.5 [34.4, 47.1] | 95.0 [85.0, 100.0] | 72.7 [63.3, 83.7] | 27.5 [15.0, 42.5] |
| qwen3-8b-nothink | 35 | 11.9 | 1.5 | 4.8 [3.1, 6.9] | 100.0 [100.0, 100.0] | 30.7 [21.4, 47.0] | 32.0 [16.0, 52.0] |

Differences to Goedel in right@1 and in recall (points):

- qwen3-8b-e5a: right@1 -13.0 [-19.5, -6.4], recall 3.7 [-5.2, 13.0]
- kimina-7b: right@1 -5.4 [-13.3, 2.6], recall 21.9 [10.6, 33.8]
- qwen3-8b-nothink: right@1 -41.1 [-46.3, -35.7], recall -20.1 [-31.1, -1.7]

## Most lenient reading: F, G and all borderline items

| model | labelled | typechecks | BEq+@1 | right@1 by the labels | BEq+ precision | BEq+ recall | right among rejected |
|---|---|---|---|---|---|---|---|
| goedel-v2-8b | 90 | 63.2 | 23.3 | 51.9 [47.3, 56.6] | 100.0 [100.0, 100.0] | 44.9 [41.2, 49.4] | 71.7 [60.0, 83.3] |
| qwen3-8b-e5a | 90 | 52.6 | 17.9 | 37.6 [33.0, 41.6] | 100.0 [100.0, 100.0] | 47.8 [43.1, 54.4] | 56.7 [43.3, 68.3] |
| kimina-7b | 60 | 71.2 | 31.0 | 47.1 [41.0, 53.1] | 100.0 [100.0, 100.0] | 65.9 [58.4, 75.5] | 40.0 [25.0, 55.0] |
| qwen3-8b-nothink | 35 | 11.9 | 1.5 | 6.1 [4.0, 8.2] | 100.0 [100.0, 100.0] | 24.3 [18.1, 37.1] | 44.0 [24.0, 64.0] |

Differences to Goedel in right@1 and in recall (points):

- qwen3-8b-e5a: right@1 -14.3 [-20.6, -8.0], recall 2.8 [-3.7, 9.9]
- kimina-7b: right@1 -4.8 [-12.2, 2.8], recall 20.9 [12.1, 31.2]
- qwen3-8b-nothink: right@1 -45.9 [-50.7, -40.8], recall -20.6 [-28.3, -8.4]

## LLM judge (Qwen3-8B)

| model | labelled with verdict | judge accepts | precision | recall | false acceptance rate |
|---|---|---|---|---|---|
| goedel-v2-8b | 90 of 90 | 87.0 [79.7, 93.5] | 79.5 [71.3, 87.1] | 93.8 [87.1, 98.6] | 68.0 [50.0, 85.7] |
| kimina-7b | 60 of 60 | 62.4 [51.0, 73.2] | 84.2 [73.7, 93.5] | 90.1 [77.8, 100.0] | 23.7 [9.3, 40.6] |

## Strict BEq+ precision, all models

Bootstrap intervals are empty when no error was seen, so this is the exact binomial interval.

88 of 88 accepted statements are F or G (95.9 to 100.0%).

## Labeller check: human labels of ProofNetVerif

| human label | F | G | U |
|---|---|---|---|
| correct | 39 | 2 | 9 |
| incorrect | 4 | 4 | 42 |

Agreement (F = correct): 85 of 100 (76 to 91%), Cohen's kappa 0.70. The 15 disagreements, checked again (adjudication.jsonl, disputed.lean): convention 6, gold 9.

## Counts (labelled samples, unweighted)

| model | BEq+ | F | G | U | borderline |
|---|---|---|---|---|---|
| goedel-v2-8b | accepts | 30 | 0 | 0 | 0 |
| goedel-v2-8b | rejects | 35 | 3 | 22 | 7 |
| qwen3-8b-e5a | accepts | 30 | 0 | 0 | 0 |
| qwen3-8b-e5a | rejects | 29 | 3 | 28 | 5 |
| kimina-7b | accepts | 19 | 1 | 0 | 0 |
| kimina-7b | rejects | 12 | 2 | 26 | 4 |
| qwen3-8b-nothink | accepts | 10 | 0 | 0 | 0 |
| qwen3-8b-nothink | rejects | 8 | 1 | 16 | 2 |
| pnverif | accepts | 9 | 0 | 0 | 0 |
| pnverif | rejects | 9 | 2 | 20 | 2 |

## By quality of the original ProofNet reference (F among BEq+-rejected samples)

- goedel-v2-8b, faithful original: 16 of 24
- goedel-v2-8b, flawed original: 19 of 36
- qwen3-8b-e5a, faithful original: 20 of 30
- qwen3-8b-e5a, flawed original: 9 of 30
- kimina-7b, faithful original: 7 of 13
- kimina-7b, flawed original: 5 of 27
- qwen3-8b-nothink, faithful original: 4 of 9
- qwen3-8b-nothink, flawed original: 4 of 16
