# Universe retry on ProofNet-Verified

`table.jsonl`: one row per distinct (problem, statement) that typechecks, fails strict BEq+, and could change when both
statements are put at `Type` (`universe_retry.py`). Later rows replace earlier ones for the same statement.
Convention: `{X : Type}` and `{X : Type*}` count as the same statement. Report `beq_plus_univ` as the headline and
`beq_plus` (plain strict BEq+) beside it.

E2 and E5a, 3 seeds, without Kimina (trained on ProofNet):

| model | BEq+@1 plain | with retry | BEq+@8 plain | with retry |
|---|---|---|---|---|
| Goedel-Formalizer-V2-8B | 23.5 | 23.8 | 37.5 | 37.8 |
| Qwen3-8B fine-tuned (E5a) | 17.9 | 17.9 | 29.1 | 29.1 |
| Qwen3-8B, thinking | 1.7 | 3.0 | 6.7 | 10.4 |
| Qwen3-8B, no thinking | 1.5 | 2.3 | 2.5 | 4.2 |

The order of the models does not change. Reproduce with `python -m experiments.e2.aggregate FILES --out OUT --verdict
beq_plus_univ`, on the compact score files of the branches e2-results and e5-results.
The labelling experiment (PR 39) found no wrong output accepted by the retry (0 of 29).

E3 and E4 (BEq+@1, 3 seeds; Kimina rows are for the record only):

| run | plain | with retry |
|---|---|---|
| Goedel, repair | 25.4 | 25.7 |
| Goedel, resample | 26.7 | 27.0 |
| Goedel, resample, Qwen3 judge and retry | 27.2 | 27.5 |
| Goedel drafts, Qwen3 repair | 26.3 | 26.6 |
| Qwen3-8B, repair | 3.9 | 6.5 |
| Qwen3-8B, resample | 3.7 | 6.6 |
| Kimina, resample | 34.0 | 34.9 |
| Kimina drafts, Qwen3 repair, judge and retry | 39.5 | 40.2 |
| Kimina, learned playbook (E4) | 28.3 | 29.3 |

The comparisons stay as they were: repair minus resample is -1.3 [-1.9, -0.7] for Goedel both ways, and +0.2 [-0.5, +1.0]
plain or -0.1 [-1.1, +1.0] with the retry for Qwen3-8B; judge and retry on Goedel +0.5 [0.2, 0.8] both ways.
