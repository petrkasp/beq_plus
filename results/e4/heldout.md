# E4 held-out test of the learned playbooks

Kimina-Autoformalizer-7B with the playbook of the other fold (final playbooks, tag `ace-final`) against the same
model and prompt without a playbook (E2). 367 problems, 3 seeds x 8 samples, strict BEq+. Input: branch e4-results
(743b254) and e2-results.

- The final playbooks lower BEq+@1 by 2.8 points (31.1 to 28.3), in both folds.
- By the protocol (the playbook that was best on validation) fold 0 keeps its empty playbook, i.e. the E2 result,
  and fold 1 its final one: 29.4, still 1.7 points below E2.
- The loss is on problems whose original ProofNet statement was faithful (59.1 to 53.5). Kimina was trained on those
  statements and copies them less often with a playbook in the prompt (word for word: 33.8% to 29.0% of the samples
  there). So part of the loss may be weaker recall rather than worse formalization. On the flawed originals, where
  recall does not help, the playbook makes no significant difference (9.0 to 8.4).

Problems: 367 (folds [0, 1])



| model | seeds | TC@1 | BEq+@1 | BEq+@8 | tokens / correct | flagged |
|---|---|---|---|---|---|---|
| kimina-7b | 3 | 71.2 ± 1.0 | 31.1 ± 0.1 | 43.8 ± 0.2 | 311 | 14 |
| kimina-7b+ace-final | 3 | 68.8 ± 0.7 | 28.3 ± 0.4 | 41.4 ± 0.3 | 337 | 2 |

| metric | A | B | A − B (pp) | 95% CI | p (Holm) |
|---|---|---|---|---|---|
| BEq+@1 | kimina-7b | kimina-7b+ace-final | +2.8 | [+1.7, +3.9] | 0.0000 |
| BEq+@8 | kimina-7b | kimina-7b+ace-final | +2.4 | [+0.4, +4.4] | 0.0270 |

## Problems with a faithful original ProofNet statement (162)



| model | seeds | TC@1 | BEq+@1 | BEq+@8 | tokens / correct | flagged |
|---|---|---|---|---|---|---|
| kimina-7b | 3 | 80.7 ± 0.3 | 59.1 ± 0.3 | 76.7 ± 1.6 | 146 | 14 |
| kimina-7b+ace-final | 3 | 78.6 ± 0.8 | 53.5 ± 1.3 | 72.8 ± 1.1 | 160 | 2 |

| metric | A | B | A − B (pp) | 95% CI | p (Holm) |
|---|---|---|---|---|---|
| BEq+@1 | kimina-7b | kimina-7b+ace-final | +5.5 | [+3.4, +7.8] | 0.0000 |
| BEq+@8 | kimina-7b | kimina-7b+ace-final | +3.9 | [+0.4, +7.4] | 0.0364 |

## Problems with a flawed original ProofNet statement (205)

| model | seeds | TC@1 | BEq+@1 | BEq+@8 | tokens / correct | flagged |
|---|---|---|---|---|---|---|
| kimina-7b | 3 | 63.8 ± 1.5 | 9.0 ± 0.3 | 17.7 ± 1.5 | 1162 | 0 |
| kimina-7b+ace-final | 3 | 61.0 ± 0.7 | 8.4 ± 0.3 | 16.6 ± 1.0 | 1228 | 0 |

| metric | A | B | A − B (pp) | 95% CI | p (Holm) |
|---|---|---|---|---|---|
| BEq+@1 | kimina-7b | kimina-7b+ace-final | +0.6 | [-0.4, +1.6] | 0.2395 |
| BEq+@8 | kimina-7b | kimina-7b+ace-final | +1.1 | [-1.1, +3.4] | 0.4145 |

## Fold 0 (184)



| model | seeds | TC@1 | BEq+@1 | BEq+@8 | tokens / correct | flagged |
|---|---|---|---|---|---|---|
| kimina-7b | 3 | 69.1 ± 1.1 | 30.3 ± 0.4 | 39.9 ± 0.8 | 310 | 7 |
| kimina-7b+ace-final | 3 | 68.3 ± 0.7 | 28.1 ± 0.2 | 37.5 ± 0.0 | 336 | 2 |

| metric | A | B | A − B (pp) | 95% CI | p (Holm) |
|---|---|---|---|---|---|
| BEq+@1 | kimina-7b | kimina-7b+ace-final | +2.2 | [+0.6, +3.8] | 0.0065 |
| BEq+@8 | kimina-7b | kimina-7b+ace-final | +2.4 | [-0.0, +4.9] | 0.0924 |

## Fold 1 (183)



| model | seeds | TC@1 | BEq+@1 | BEq+@8 | tokens / correct | flagged |
|---|---|---|---|---|---|---|
| kimina-7b | 3 | 73.4 ± 1.0 | 32.0 ± 0.4 | 47.7 ± 0.6 | 313 | 7 |
| kimina-7b+ace-final | 3 | 69.2 ± 0.6 | 28.6 ± 0.9 | 45.4 ± 0.5 | 337 | 0 |

| metric | A | B | A − B (pp) | 95% CI | p (Holm) |
|---|---|---|---|---|---|
| BEq+@1 | kimina-7b | kimina-7b+ace-final | +3.4 | [+1.9, +5.1] | 0.0001 |
| BEq+@8 | kimina-7b | kimina-7b+ace-final | +2.4 | [-0.7, +5.5] | 0.1720 |
