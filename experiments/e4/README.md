# E4: a learned playbook (ACE) for a frozen formalizer

Question: can a formalizer get better at ProofNet-Verified, with no weight updates, from a
short playbook of guidelines learned from its own Lean / BEq+ feedback? This is ACE
(Zhang et al., *Agentic Context Engineering*, 2025, offline mode) applied to statement
autoformalization; GEPA (dspy) is the planned second optimizer on the same harness.

## Protocol

| | |
|---|---|
| Benchmark | ProofNet-Verified, Lean 4.28 (367), split in 2 folds stratified by textbook (`folds.json`, 184 / 183) |
| Cross-fitting | fold k's playbook is learned on the other fold (75 % train, 25 % validation) and evaluated on fold k only; the two folds' test predictions together cover all 367 problems |
| Generator | Kimina-Autoformalizer-7B, its native E2 prompt + the playbook appended to the user message, E2 sampling. Empty playbook = the E2 prompt exactly, so E2 is the baseline |
| Environment signal | every training sample is scored like the final metric (`score.py`: typecheck in the PNV header + helper, BEq+ with the strict guard against the verified reference) |
| Reflector, curator | Qwen3-8B (thinking). The reflector sees the reference (offline ACE uses ground truth); the formalizer never does |
| Step | 16 problems x 4 samples -> reflect on each problem with a wrong sample (up to 2 distinct wrong attempts + 1 correct one) -> one curator call -> delta ops (ADD / EDIT / REMOVE, at most 4 ADDs) -> dedup, drop bullets tagged harmful 3+ times more than helpful, prune to 6,000 chars |
| Model selection | validation BEq+@1 (4 samples per problem, the same request seeds every time) at step 0 and after each epoch; 2 epochs; best snapshot wins, ties go to the earlier one (so "no playbook" wins unless something beats it) |
| Final evaluation | best playbook, held-out fold, seeds 0-2 x n = 8, scored by `e2/run_score.pbs`; compared with E2 Kimina on the same problems by `analyze.py` (paired over problems, bootstrap CI, sign-flip test) |
| Timeouts | Lean timeouts / crashes are retried once with twice the timeout; still-failing samples are left out of training signals and validation metrics, never counted as wrong |

Deviations from ACE, all deliberate: one curator call per batch instead of per sample (GPU and
Lean workers stay busy); the generator cannot cite bullet ids (Kimina is a narrow fine-tune), so
the reflector tags bullets; EDIT/REMOVE besides ACE's ADD; deterministic lexical dedup instead
of embedding dedup; no multi-round test-time retry (that is E3's subject).

## Files

- `playbook.py` bullets, delta ops, dedup, prune. `prompts.py` the three roles' prompts.
- `train.py` the ACE loop for one fold (resumable). `run_train.pbs` starts two vLLM servers + Lean workers.
- `generate.py`, `run_eval.pbs` held-out-fold generation with a playbook. `analyze.py` E4 vs E2.
- `folds.py` the split. `test_e4.py` tests without GPU / Lean (`python -m pytest experiments/e4`).

## Running (MetaCentrum)

`run_eval_all.pbs` does the whole held-out evaluation (both folds, 3 seeds) in one GPU job.

See the headers of `run_train.pbs` and `run_eval.pbs`. Smoke: `EXTRA="--limit 16 --epochs 1 --batch 8"`.

## Why the old `ace/` code was not reused

The adaptation on `rethinking_autoformalization` branch `ace-and-results` (`ace/`, agent-written
January 2026, never reviewed) was read on 2026-12-09 and replaced, because:

1. It targets the old setup: original ProofNet, Lean 4.8, upstream BEq+ (no strict guard), a single
   Lean server scoring samples one by one.
2. A scoring exception falls back to string equality, so a Lean timeout silently becomes a 0
   (against the project rule that timeouts are flagged and re-scored).
3. All three roles were RAutoformalizer, which cannot write JSON: in the only run (1 test sample)
   every curator call failed to parse and the playbook stayed empty (`curator_failures.txt`).
4. The generator context included the reference's own Mathlib dependencies (ground-truth leak), and
   the split was the first 70 / 15 / 15 % of the file, i.e. by textbook.
5. It started its own FastAPI vLLM server on deprecated vLLM internals.

What carries over is ACE's design (itemised bullets with helpful/harmful counters, incremental
deltas, reflector/curator split, grow-and-refine) and the shape of its reflector and curator
prompts. The E2/E3 harness provides generation, extraction, Lean scoring and statistics.

## Baseline facts that motivate a playbook (E2, Kimina seed 0, 2,936 samples)

BEq+-correct 907, typechecks but not equivalent 1,153, ill-typed 859. Frequent Lean errors in the
ill-typed ones: failed instance synthesis 344, application type mismatch 179, "type of theorem is
not a proposition" 109, `unexpected token 'in'` 94 (old `∑ x in s` big-operator syntax; Mathlib now
uses `∑ x ∈ s`), renamed constants (`FiniteDimensional.rank`, `Set.Span`). Systematic errors like
these are what a short playbook can fix; unfaithful statements are the harder part.
