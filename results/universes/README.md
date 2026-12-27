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
