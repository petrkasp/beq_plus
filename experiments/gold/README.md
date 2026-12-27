# Gold labels: how far can strict BEq+ and the LLM judge be trusted?

Claude (Opus 5.6) read 313 statements blind and compared each with its informal problem: 273 model outputs on
ProofNet-Verified and 40 ProofNetVerif pairs that have human labels. A second batch of 60 such pairs followed. Rules and sample: `PROTOCOL.md`, fixed before
labelling. Labels were committed before the key was opened (4aca44e, then the second batch), and are unchanged since.

## Results (27 Dec 2026)

Full tables: `results/gold/summary.md`. Shares refer to all samples of a model; 95% intervals from a stratified bootstrap.

| model | right by strict BEq+ | right by the labels | share of right statements that BEq+ finds |
|---|---|---|---|
| Goedel-V2-8B | 23.3 | 46.6 [41.9, 51.3] | 50.1 [45.5, 55.6] |
| E5a (our fine-tune) | 17.9 | 34.7 [30.6, 38.7] | 51.7 [46.3, 58.5] |
| plain Qwen3-8B, no thinking | 1.5 | 4.8 [3.1, 6.9] | 30.7 [21.4, 47.0] |
| Kimina-7B (trained on ProofNet) | 31.0 | 41.5 [35.4, 48.1] | 71.0 [62.0, 81.5] |

- **What BEq+ accepts is right.** None of the 88 accepted statements was unfaithful (at least 95.9% right, exact 95% interval).
- **It misses about half of the right ones**, and equally for Goedel and E5a (difference 1.7 points [-6.6, 10.3]), so it
  ranks these two correctly. The scores are lower bounds, not accuracies.
- **It isn't equally fair to Kimina.** It finds 20.9 points [9.9, 32.7] more of Kimina's right statements than of Goedel's.
  By BEq+ Kimina leads Goedel by 7.7 points; by the labels it is 5.1 points behind [-13.0, 3.1], so no lead is left. Likely
  reason: Kimina often repeats the original reference, whose wording the corrected one keeps. That reason wasn't tested.
- **The Qwen3-8B judge finds over 90% of the right statements but lets many wrong ones through:** 68% [50, 86] of Goedel's
  wrong statements that typecheck, and 24% [9, 41] of Kimina's.
- These findings hold when borderline items are all counted as wrong or all as right (summary.md).

## How reliable are the labels?

On 100 ProofNetVerif pairs, labelled without seeing the human labels, Claude agrees with 85 (kappa 0.70). In the 15 other
cases Claude checked again (`data/gold/adjudication.jsonl`): 9 are errors in the human labels, 8 of them shown by a Lean
proof in `disputed.lean`, and 6 depend on the convention (for example, whether a statement that fails only for n = 0
counts as right). Claude is a party in this second look, so Peter and Milan should check these 15 first.

## Limits

- One labeller, and an AI. Peter and Milan still have to check a part of the labels.
- The label compares with the informal text. Some of those texts leave out a needed assumption; literal
  formalizations of them count as right and are marked borderline.
- Some problems occur more than once in the sample; the bootstrap treats samples as independent.
- Only samples that typecheck were read. The judge numbers cover the statements that typechecked at the first try.
- In the first batch, a different spelling of the problem name showed which items came from ProofNetVerif, but not their label.

## Reproduce

    git archive origin/e2-results results/e2/compact | tar x -C W
    git archive origin/e3-results results/e3/compact | tar x -C W
    git archive origin/e5-results results/e5/compact results/e5/recheck_compact | tar x -C W
    python -m experiments.gold.analyze --scored W/results/e2/compact/*.shard*.jsonl \
        W/results/e5/compact/qwen3-8b-*_s?.jsonl W/results/e5/recheck_compact/*.jsonl \
        --judged W/results/e3/compact/{goedel-v2-8b,kimina-7b}+resample+sem_s?.jsonl.gz --out results/gold/summary
