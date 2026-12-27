# Choosing one statement among samples

Question: given B samples of a problem, which one should be submitted, and is choosing worth more than other uses
of the same budget? No reference is used for the choice; BEq+ only grades it: strict guard plus the universe retry, which
accepts `Type` against `Type*` (`beq_plus_univ`, PR 41).

Full tables: [results/selection/summary.md](../../results/selection/summary.md); the same with plain strict BEq+:
[summary_plain.md](../../results/selection/summary_plain.md) (levels up to 0.4 lower, same gains and conclusions). ProofNet-Verified, 367 problems, 24 stored
samples per problem and model (E2 and E5a; no new generation). Kimina is left out because it was trained on ProofNet.

## Methods

| method | submits |
|---|---|
| first typechecked | any sample that typechecks (baseline; what resampling until success does) |
| most similar text | the sample with the highest summed word-bigram overlap with the others |
| most common text | the most frequent text (theorem name, comments, spacing ignored) |
| **most common statement** | the most frequent statement after Lean's elaboration (`canonical.py`) |
| judge | any sample that Qwen3-8B judged faithful, else any typechecked one |
| judge + most common | the most common statement among those approved by the judge |
| perfect choice | a right sample if there is one (upper bound) |

Only typechecked samples vote or are submitted. Ties count with their expected value.

The canonical form ignores names, binder style, notation, universes (`Type` = `Type*`), the order of independent hypotheses, and whether something
stands before the colon or as `∀`/`→` after it. It costs one elaboration per distinct statement (minutes per benchmark), against
one BEq+ proof search per pair of statements. Check: on all statements of Goedel, E5a and Qwen3-8B, it reduces 5,610 texts to
2,779 statements, and in only 10 of these did BEq+ grade two samples differently (21 of 12,075 samples).

## Results (BEq+, % of problems)

| pool | one sample | B=8: first typechecked | B=8: most common statement | gain [95% CI] | B=24: most common statement | B=24: perfect choice |
|---|---|---|---|---|---|---|
| Goedel-V2-8B | 23.8 | 27.8 | 30.3 | +2.5 [1.6, 3.4] | 32.2 | 42.0 |
| E5a (our fine-tuned Qwen3-8B) | 17.9 | 22.2 | 23.2 | +1.0 [0.4, 1.7] | 24.8 | 31.3 |
| Mix, half of each | 20.9 | 28.2 | 32.0 | +3.8 [2.8, 4.7] | 34.9 | 45.9 |

- Choosing the most common statement beats taking the first typechecked one in all three pools (Holm p < 0.01), and the
  gain grows with B. The baseline levels off (Goedel: 28.5 with 24 samples), so its unused budget can't close the gap.
- The canonical form nearly doubles the gain of counting equal texts on Goedel (+2.5 against +1.3 at B=8).
- The mix gains most from voting, probably because two different models rarely repeat the same mistake (not tested). It uses 2,900 generated tokens
  at B=8, Goedel alone 5,100. Its lead over Goedel alone at the same B is not significant (+1.7 [-0.5, 4.0], p = 0.15).
- The 8B judge adds little: +1.0 alone, and 30.7 instead of 30.3 on top of voting, for almost twice the tokens.
- Agreement works as a confidence score. For Goedel the choice is right in 59% of the problems where at least 75% of the samples
  state the same thing, and in 12% where fewer than 25% do.
- For comparison, E3 on Goedel with up to 4 generations (plain strict BEq+): repair 25.4, resampling 26.8, resampling + judge round 27.3. Four samples
  and voting: 28.0 on the same scale, but voting always generates all four (2,552 tokens; resampling stops early at 1,237).

## Limits

- "Equal budget" means equal numbers of samples. Voting always needs all B, "first typechecked" stops early; the tables give tokens for both.
- The intervals cover the choice of problems, not a new draw of the 24 samples.
- E5a has no judge verdicts, so the judge is only tested on Goedel here.
- Voting was already tested by Poiroux et al. (arXiv 2406.07222) on older models. New here: equal-budget comparison on current
  formalizers, the elaborated canonical form, and voting across two models.
- While the script was developed, two variants that broke ties by text similarity were also tried on part of the problems; they
  changed nothing notable and were dropped.
- One benchmark so far. FATE follows when its samples exist.

## Run

The scored rows are on the branches `e2-results`, `e5-results` and `e3-results` (judge verdicts), here as worktrees `$R/<branch>`.

```bash
G="$R/e2-results/results/e2/compact/goedel*.shard*.jsonl"
F="$R/e5-results/results/e5/compact/qwen3-8b-e5a_s?.jsonl $R/e5-results/results/e5/recheck_compact/*.jsonl"   # re-checks last
python -m experiments.selection.canonical --scored $G $F --out canonical.jsonl --lean-project ~/lean428 --workers 3
python -m experiments.selection.evaluate --scored $G $F --canonical results/selection/canonical.jsonl.gz \
    --judge $R/e3-results/results/e3/compact/goedel-v2-8b+resample+sem_s?.jsonl.gz \
    --pool Goedel=goedel-v2-8b --pool E5a=qwen3-8b-e5a --pool Mix=goedel-v2-8b,qwen3-8b-e5a \
    --draws 100 --n-problems 367 --out results/selection/summary
```

The default verdict needs `universe_retry.py` and its table from PR 41; `--verdict beq_plus` works without them.
On unscored answers `canonical.py` already works (it then tries every statement), so the slow part can run before BEq+ scoring.

FATE (needs `pnv_data.load_fate` from PR 41): `--ids FILE` with the names of `pnv_data.fate_clean()`, and `--model-opens`, because most FATE
headers open no namespace and the scorer also retries with the model's own `open` lines (`score.py --model-opens`). The forms of
Goedel's and E5a's answers are in `results/selection/canonical_fate.jsonl.gz`; the BEq+ scores are not there yet.

Another benchmark needs only scored rows in the same format; `--ids FILE` restricts the problems (e.g. to `pnv_data.fate_clean()`).
`results/selection/canonical.jsonl.gz` also holds the statements of Qwen3-8B (thinking and not).
