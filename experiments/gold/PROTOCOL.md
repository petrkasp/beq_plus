# Gold labels: protocol (fixed before labelling)

**Question.** How often are strict BEq+ and the LLM judge right, and are they equally reliable for every model?

**Labeller.** Claude (Opus 5.6), in one session. Peter and Milan re-check a part of the labels afterwards. The labels
are therefore AI labels, and the thesis has to say so.

**Sample.** `sample.py`, seed 20261227. Only samples that typecheck (the others are wrong by definition), stratified by
model and strict BEq+ verdict: Goedel 60 rejected + 30 accepted, E5a 60 + 30, Kimina 40 + 20, plain Qwen3-8B without
thinking 25 + 10. Rejected samples get more weight because BEq+ is expected to err mostly there. 40 pairs of the
ProofNetVerif test split (20 labelled correct by humans, 20 incorrect) are mixed in to check the labeller.

**What the labeller sees.** `items.jsonl`: the informal problem, the `open` lines and helper definitions, and the
statement with a neutral name and without comments. Not shown: the model, the BEq+ and judge verdicts, the human label
and the reference statement. `key.jsonl` is opened only after the labels are committed.

**Labels.** The statement is compared with the informal problem, not with a reference.

- `F` faithful: same objects, hypotheses, quantifiers and conclusion, up to equivalent encodings and the usual
  conventions (`Type` or `Type*`, unused instances, a derivable extra hypothesis, junk values that don't matter).
- `G` more general or stronger, and the problem follows immediately by specialising it (for example a hypothesis that isn't
  needed is missing). True statements only.
- `U` unfaithful: anything else, including a missing part, an added restriction, a wrong or vacuous hypothesis, a
  conclusion that is trivial, false or about something else.

`F` counts as right in the main analysis, `F` + `G` in a second one. `b` marks borderline items, where another
careful reader could decide differently; the main label is still given. Every `U` and `G` has a reason.

**Lean.** Lean 4.28 may be used while labelling to look up definitions or to test a claim, never to compare with
the reference.

**After unblinding.** Blind labels are not changed. Items where BEq+ accepted and the label is `U`, or where the label
disagrees with the human label, are looked at again; corrections go into a separate column with the reason, and
results are given for both.
