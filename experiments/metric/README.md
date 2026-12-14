# Improving strict BEq+ (2026-12-14)

The thesis default is BEq+ with the strict guard (`guard="all"`, scorer rev 5): if a direction's target is provable
without the base theorem, only the BEqL step (`exact?` that uses the base theorem) may prove it. This work asks why
that guard costs recall, and what can win recall back without giving up the low false-positive rate.

Everything here is opt-in; the thesis default is unchanged.

## 1. Where the strict-guard false negatives come from (ProofNetVerif, Lean 4.28 + simp fix)

| FN cause (strict guard) | rows |
|---|---|
| every BEq+ step fails (both statements typecheck) | 532 |
| reference no longer typechecks on 4.28 | 60 |
| prediction no longer typechecks on 4.28 | 35 |
| blocked by the guard (upstream BEq+ accepts) | 27 |
| **total** | **654** |

The guard flips 40 rows from true to false: 27 correct, 13 incorrect. All of them sit on 8 problems whose
**reference is itself a known Mathlib fact** (Rudin 1.1a/1.1b, Dummit-Foote 1.1.3/1.1.4/1.1.15/1.1.20/2.4.4, Axler 1.4,
Munkres 32.3, Pugh 2.32a, Rudin 1.5/1.18b/2.19a). Once both statements are provable outright they are trivially
"equivalent" in Lean. Upstream BEq+ then proves the direction with `convert base_theorem using 0` followed by `simp`
or `exact?`, which proves both sides from scratch. That is the same mechanism behind the false positives (e.g. Rudin 1.1a
row 565: `¬Irrational x → ¬Irrational (r + x)` is true but is not the exercise). So the 27 "lost" TPs were lucky:
the metric had no evidence for them.

## 2. Necessity guard (`guard="necessity"`)

When the target is provable alone, the guard does not skip apply/convert/have. It retries them with only
the closing tactics that **fail on the target without the base theorem**. This is a per-tactic ablation: a script
that succeeds would fail with the base theorem removed. In detail (`beq_plus._necessity_steps`):

* each solver tactic (tauto, simp_all arith, noncomm_ring, exact?, plus any extra tactics) is run alone on the target;
  only the ones that fail there are allowed as closers (all of them together if that combination also fails alone,
  then each alone, then `assumption | rfl | ac_rfl`);
* apply / convert (using 0-4) with those closers;
* the same after putting both statements in AC normal form (`have hb := @base_theorem; ac_nf at hb ⊢`), because the
  weak closers can no longer reorder `x + ↑y` vs `↑r + x`;
* have step: the tactics proving the base conclusion must fail on the base statement alone, and `exact? using this`
  is allowed only when plain `exact?` fails on the target.

On the 40 guard-flipped rows: **22 of 27 TPs recovered, 0 of 13 FPs accepted**. The 5 that remain (Axler 1.4,
Munkres 32.3, Pugh 2.32a, Rudin 1.5, 1.18b) need the stronger side proved from scratch (e.g. pred `↔` vs ref `→`).

## 3. Universe retry (`normalize_universes=True`)

A reference over `{α : Type}` and a prediction over `{α : Type*}` mean the same thing informally, but BEq+ can never
prove the universe-polymorphic statement from the `Type`-only one. If a pair fails and one statement has a
universe-0 binder, BEq+ is retried with `Type*`, `Type _`, `Type u`, `Sort*` rewritten to `Type` in both.
It is a retry only, because rewriting up front broke a pair whose prediction had an auto-bound (implicitly polymorphic) `G`.
That cost one TP in the first attempt.

## 4. Results

ProofNetVerif valid+test (3,752 rows), Lean 4.28 + simp fix. The variant was run on the 3,094 rows where both
statements typecheck; the other rows are false under every variant. Outputs: `results/metric/pnverif_v4.28.0_necessity_univ.jsonl`
(rows record `steps`, the step that proved each direction). Compare: `python analysis/metric_variants.py
results/pnverif_v4.28.0_simpfix.jsonl results/guard/pnverif_v4.28.0_simpfix_guard-all.jsonl results/metric/pnverif_v4.28.0_necessity_univ.jsonl`.

| BEq+ variant (Lean 4.28) | TP | FP | FN | P | R | F1 |
|---|---|---|---|---|---|---|
| upstream guard | 515 | 17 | 627 | 96.80 | 45.10 | 61.53 |
| strict guard (thesis default) | 488 | 4 | 654 | 99.19 | 42.73 | 59.73 |
| necessity guard only (derived: the universe retry only touches its 15 rows) | 508 | 4 | 634 | 99.22 | 44.48 | 61.43 |
| necessity guard + universe retry | **522** | **5** | 620 | **99.05** | **45.71** | **62.55** |

* +34 TP vs strict: 20 from the necessity guard, 14 from the universe retry (Rudin 4.2a/4.3/4.4b and Dummit-Foote 7.1.11, none
  of which upstream BEq+ gets either). Recall is now above upstream BEq+ with 12 fewer false positives.
* The one new FP is Rudin 4.3 row 2982 (universe retry): the prediction adds `[T2Space X]` to a metric space. That is
  redundant, since every metric space is T2, so the two statements are genuinely equivalent; the label is strict about the
  extra hypothesis. The 4 strict-guard FPs are unchanged.
* No row went from true to false. 5 rows first came back with spurious "does not typecheck" after a Lean worker
  crash and were re-scored.

Human Equivalence (Liu et al., 200 predictions, 70 positive), Lean 4.8, `experiments/metric/human_equivalence.py`,
outputs `results/metric/he_v4.8.0_*.jsonl`:

| BEq+ variant (Lean 4.8) | TP | FP | FN | P | R |
|---|---|---|---|---|---|
| upstream guard (E0, earlier run) | 53 | 1 | 17 | 98.15 | 75.71 |
| strict guard | 53 | 0 | 17 | 100.00 | 75.71 |
| necessity guard only (derived) | 53 | 0 | 17 | 100.00 | 75.71 |
| necessity guard + universe retry | 53 | 2 | 17 | 96.36 | 75.71 |

The two new Human Equivalence FPs both come from the universe retry, and both are pure `Type` vs `Type*` differences
(o1 predictions for Rudin 4.3 and 4.12, otherwise the same statement). So the two benchmarks **label universe
generality differently**: ProofNetVerif counts `Type*` vs `Type` as correct (14 TP, 0 FP from the retry), Human Equivalence counts it
as wrong. The universe retry is therefore a labelling convention, not a soundness fix.

**Recommendation.** Make the necessity guard the strict guard (it only adds proofs where the base theorem is provably needed,
and it adds 0 FP on both benchmarks). Keep the universe retry opt-in and report it separately, stating the convention.

## 5. What did not help

* `grind` as an extra closer (`extra_tactics=("grind",)`): 150-row pilot (57 FNs, 86 negatives,
  `results/metric/pilot150_*`): +1 TP (Artin 2.3.2), 0 FP, at a noticeable runtime cost. More tactics barely help.
* The residual 525 FNs on typechecking rows are mostly genuine mathematical reformulations: a `Finset` vs an indexed
  union, a subsequence via `StrictMono` vs `l * n`, `deriv^[n]` vs `iteratedDeriv`, `∃ c, f = fun _ => c` vs
  `∃ c, ∀ x, f x = c`. Closing these needs real proofs.

## 6. Proposal: prover-assisted BEq+ (future experiment, needs a GPU)

Use an LLM prover (e.g. Kimina-Prover, DeepSeek-Prover-V2, Goedel-Prover-V2) for the directions that BEq+'s tactics
cannot close. The prover gets `theorem base_theorem … := sorry` in context and must prove the target. To keep false
positives low, keep the same necessity test: accept a proof only if (a) Lean checks it, (b) it uses `base_theorem`,
and (c) the same prover with the same budget fails to prove the target without `base_theorem` in context (the
prover-level analogue of the per-tactic ablation above). Evaluate on ProofNetVerif FNs + all negatives;
pass@k budget is the knob. This turns BEq+ from a fixed tactic script into "equivalence up to what a prover can show
using the reference", with an explicit FP control.
