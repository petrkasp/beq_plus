# E3: compile-repair loop vs. budget-matched resampling

Question: when a formalizer's statement does not typecheck, is it better to show it
the Lean errors and ask for a fix (repair) or just to draw another independent sample
(resample)? And does the extra typechecking turn into more *correct* statements
(BEq+ against ProofNet-Verified), or only into more statements that compile?

This is the port of the earlier loop (`autoformalization_ra.py` / `turn_analysis.py`
on branch `proofnet-verif` of rethinking_autoformalization: Apriel-1.6-15B via API,
Lean 4.8, ProofNet 374, 3 turns; typecheck 91/374 with 50/23/18 per turn, BEq+@1 28/374)
to the Lean 4.28 / ProofNet-Verified harness.

## Protocol

| | |
|---|---|
| Benchmark | ProofNet-Verified 4.28, 367 statements (same file as E2) |
| Formalizers | any E2 config (`experiments/e2/models.py`): native prompt and sampling. Planned: `kimina-7b` (cheap, trained formalizer) and `qwen3-8b` (general, thinking). `goedel-v2-8b` optional |
| Backends | `vllm` in-process (default), `openai` (any OpenAI-compatible endpoint, e.g. a `vllm serve` or an API model), `scripted` (smoke test) |
| Trajectories | n = 8 per problem per seed, seeds 0-2; turn 0 taken from the E2 generations (`--init-from`), so budget 1 is exactly the E2 baseline |
| Budget | at most 4 generations per trajectory (`--max-turns`); stop at the first statement that typechecks |
| repair | history = first prompt, then for each failed turn the model's answer (reasoning stripped) and a feedback turn: the statement as checked with line numbers, up to 5 Lean errors with line/column, and "fix it without changing its meaning, end with `:= by sorry`, one ```lean4 block". The Lean header is shown in the feedback only if the first prompt did not show it (`--feedback-context auto`) |
| resample | the same stop rule, but each new turn is a fresh sample from the first prompt (new seed). Same number of generations as repair, so the comparison is budget-matched; tokens are reported too, since repair prompts grow |
| Typecheck in the loop | exactly the harness's check (`score.py`): statement with proof -> `sorry`, after the ProofNet-Verified header + helper, Lean 4.28 via LeanInteract, 120 s |
| Lean failures | a timed-out or crashed check is retried once at 240 s; if it fails again the trajectory is frozen with `loop_error`, is **never** shown to the model as an error and never counted as a failure (flagged and excluded), and is re-checked when the job is resubmitted |
| Scoring | `score.py` on the final prediction of each trajectory (sharded `run_score.pbs`). Since trajectories stop at the first typechecking turn, correct@b = `beq_plus and stop_turn < b` for every budget b, from one scoring pass |
| Metrics | TC@1 and BEq+@1 at budgets 1-4, generated and prompt tokens per trajectory, mean ± sd over seeds |
| Tests | paired over problems (per-problem BEq+@1 averaged over seeds): repair vs. resample at each budget; each strategy at budget b vs. 1. Sign-flip permutation p, Holm within each family, 95% bootstrap CI (`analyze.py`, reusing E2's functions) |

Differences from the old loop, on purpose: errors are formatted with positions instead
of `str(response)`; the assistant turn in the history has no reasoning; a Lean timeout
is no longer counted as a failed typecheck; generation is batched across all
problems per turn (vLLM) and typechecks run in a pool of Lean workers; there is a
resampling baseline with the same budget; BEq+ is computed at every budget.

## First GPU smoke (Kimina-7B, 40 problems x 2, 3 turns, 2026-12-08)

- resample: 53 -> 60 -> 62 of 80 typecheck by budget 1/2/3.
- repair (chat): 54 -> 54 -> 54. Kimina-Autoformalizer answers the feedback turn with
  its previous output byte for byte (different seeds, T 0.6), so the chat history makes it
  copy instead of fix. A single-turn formalizer does not follow a multi-turn conversation.
- Hence `--repair-format single`: one fresh prompt = the native first prompt + the last
  failed attempt + the Lean feedback (model tag `+repair-single`). The chat format stays
  the default for instruction-following models (Qwen3-8B). Both are reported; the Kimina
  chat result is itself a finding (trained single-turn formalizers cannot use feedback
  through a chat).

## Files

- `loop.py` driver (both strategies, resumable via `<out>.state.jsonl`)
- `formalizers.py` backends; add a model by adding an E2 `FormalizerConfig`
- `feedback.py` typecheck with positioned errors, feedback message, history cleaning
- `analyze.py` budget curves and paired tests
- `smoke.py` scripted formalizer for the Lean-side smoke test
- `run_loop.pbs` MetaCentrum job; `test_e3.py` tests without GPU or Lean

## Running

```bash
python -m pytest experiments/e3/test_e3.py            # no GPU, no Lean

# Lean-side smoke test, no GPU (2 Lean workers, ~1 min after Mathlib is warm)
python -m experiments.e3.loop --backend scripted --model qwen3-8b --strategy repair --seed 0 \
  --n 1 --limit 4 --max-turns 3 --workers 2 --lean-project ~/lean428 --out results/e3/smoke/repair.jsonl
python score.py --predictions results/e3/smoke/repair.jsonl --out results/e3/smoke/scored.jsonl \
  --workers 2 --lean-project ~/lean428
python -m experiments.e3.analyze results/e3/smoke/scored.jsonl
```

Expected smoke result: problem 1 typechecks at turn 1 after feedback and is BEq+-correct,
problem 2 at turn 0, problem 3 never (no Lean in the answer), problem 4 typechecks but is
not equivalent (conclusion replaced by `True`). TC 3/4, BEq+ 2/4.

Real runs: see the header of `run_loop.pbs`. Run a GPU smoke test first
(`EXTRA="--limit 5" N=2 TAG=_smoke`) to measure time per turn.

## Semantic round (`semantic.py`)

After the compile budget, an LLM judge (Qwen3-8B, thinking) reviews every typechecked final
statement against the informal problem and answers FAITHFUL / UNFAITHFUL with a list of
issues (identical statements judged once). Every UNFAITHFUL statement gets one more
formalizer turn with the issues as feedback (chat; one fresh prompt for Kimina, which copies
in a chat). The new statement replaces the old one only if it typechecks, so the round can
never lose a typechecking statement. Rows get the model tag `<source>+sem`; `analyze.py`
reports them at the final budget, compares each with its source (paired test) and, with
`--judgments`, tabulates judge verdicts against BEq+ (the judge as second opinion).
Lean failures in this round keep the old prediction and flag the row (`semantic_error`).

## Cross-model repair

`--init-from <Kimina E2 file> --init-model kimina-7b --model qwen3-8b`: Kimina's sample is
turn 0 and Qwen3 repairs it (model tag `kimina-7b>qwen3-8b+repair`). `analyze.py` pairs it
with `kimina-7b+resample` (same drafter, same number of generations; tokens differ and are
reported).

## Full run

`submit_full.sh` (on a MetaCentrum frontend) submits everything for seeds 0-2 with PBS
dependencies: 8 loop configurations per seed, each followed by scoring, judge, semantic
repair and scoring of the `+sem` output. Job ids land in `results/e3/jobs.txt`.
