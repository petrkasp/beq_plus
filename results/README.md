# ProofNetVerif: BEq+ on Lean 4.8 vs Lean 4.28 (2026-12-08)

Per-row outputs of `run_proofnetverif.py` on PAug/ProofNetVerif valid+test (3,752 rows), BEq+ with timeout 120 s,
LeanInteract 0.11.6. Lean 4.8 = Mathlib v4.8.0 (`setup_lean_project.sh DIR v4.8.0`), Lean 4.28 = Mathlib v4.28.0
(8f9d9cf, the ProofNet-Verified snapshot). Compare with `python analysis/compare_proofnetverif.py results/pnverif_v4.8.0.jsonl results/pnverif_v4.28.0.jsonl`.

| Setting | n | TP | FP | FN | P | R | F1 |
|---|---|---|---|---|---|---|---|
| Lean 4.8, all rows (reproduces `beq_results.txt`) | 3752 | 551 | 7 | 591 | 98.75 | 48.25 | 64.82 |
| Lean 4.28, all rows | 3752 | 449 | 4 | 693 | 99.12 | 39.32 | 56.30 |
| Lean 4.8, rows typechecking on both versions | 3097 | 514 | 7 | 534 | 98.66 | 49.05 | 65.52 |
| Lean 4.28, rows typechecking on both versions | 3097 | 449 | 4 | 599 | 99.12 | 42.84 | 59.83 |

- On 4.28, 280 references and 546 predictions no longer typecheck (on 4.8: 0 and 268).
- 109 rows are BEq+-true only on 4.8: 37 fail to typecheck on 4.28, the other 72 (24 problems) typecheck but BEq+ no longer
  proves them. Not timeouts (only 2 hit 110 s+). Cause not yet investigated (candidate: tactic/`exact?` behaviour changes).
- 4 rows are BEq+-true only on 4.28 (2 of them labelled incorrect).
- Lean 4.28 false positives: Herstein|exercise_4_3_25, Dummit-Foote|exercise_1_3_8 (x2), Rudin|exercise_2_19a.
- Runtime on 4 cores / 16 GB: 4.8 with 4 workers ~3.3 h; 4.28 with 3 workers ~5 h (4 workers thrash the page cache).

## Update 2026-12-09: `simp_all_arith!` fix (scorer rev 3)

On Lean 4.28 `simp_all_arith!` is deprecated as an error; BEq+ runs it inside `try`, so it silently never closed a
goal. That explains 64 of the 72 rows above (diagnostics in `analysis/simp_arith_diag/`). With
`simp_all! +arith +decide` (picked automatically by `beq_plus.configure_tactics`), `pnverif_v4.28.0_simpfix.jsonl`:

| Setting | n | TP | FP | FN | P | R | F1 |
|---|---|---|---|---|---|---|---|
| Lean 4.28 + fix, all rows | 3752 | 515 | 17 | 627 | 96.80 | 45.10 | 61.53 |
| Lean 4.8, rows typechecking on both versions | 3094 | 513 | 7 | 534 | 98.65 | 49.00 | 65.48 |
| Lean 4.28 + fix, rows typechecking on both versions | 3094 | 515 | 17 | 532 | 96.80 | 49.19 | 65.23 |

- Recall on comparable rows is back to the 4.8 level; the remaining all-rows gap is statements that no longer typecheck.
- False positives rise from 7 to 17. The new ones are pairs where both statements are easy true facts that the stronger
  `simp_all! +arith +decide` now proves outright (e.g. Dummit-Foote 1.1.3: ZMod associativity vs. predictions about `%`
  on ℤ/ℕ). BEq+'s guard against this ("provable without have") never fires because it runs without the header, and the
  apply/convert steps have no such guard.

## BEq+ guard variants (2026-12-09)

BEq+ has a "provable without the base theorem" guard meant to stop the `have` step from accepting a target that is
provable on its own. Upstream (identical to LeanInteract `main` `examples/beq_plus.py`, timeout aside) it never fires,
on Lean 4.8 and 4.28 alike: it is run without the header, and the tactics are glued to `:= by` (Lean reads
`byall_goals`). All 7 Lean 4.8 false positives, and the 10 extra ones on 4.28, are pairs of easy true statements
(e.g. ZMod associativity vs. a `%` identity) proved through apply/convert, which the guard never covered anyway.

Opt-in variants (`beq_plus(..., guard=...)`, `run_proofnetverif.py --guard`, `score.py --beq-guard`; default = upstream):
`header` = the guard fixed as intended (have step only); `all` = if the target is provable alone, only the BEqL
(`exact?` with the base theorem) step may prove that direction. Only BEq+-true rows can change, so the variants
re-score those (`results/guard/`, `python analysis/guard_variants.py BASE VARIANT...`).

| Lean | guard | TP | FP | FN | P | R | F1 |
|---|---|---|---|---|---|---|---|
| 4.8 | original (upstream) | 551 | 7 | 591 | 98.75 | 48.25 | 64.82 |
| 4.8 | header | 549 | 7 | 593 | 98.74 | 48.07 | 64.66 |
| 4.8 | all | 526 | 2 | 616 | 99.62 | 46.06 | 62.99 |
| 4.28 (+ simp fix) | original (upstream) | 515 | 17 | 627 | 96.80 | 45.10 | 61.53 |
| 4.28 (+ simp fix) | header | 511 | 17 | 631 | 96.78 | 44.75 | 61.20 |
| 4.28 (+ simp fix) | all | 488 | 4 | 654 | 99.19 | 42.73 | 59.73 |

Remaining `all` false positives: Herstein 4.3.25 and Rudin 2.19a (both versions), Dummit-Foote 1.3.8 x2 (4.28).

**Default since 2026-12-09 (scorer rev 5):** `score.py` and `run_proofnetverif.py` use the strict guard (`all`).
Pass `--beq-guard original` / `--guard original` for upstream BEq+ (report it as a side column for comparison with
published numbers). `beq_plus()` itself keeps the upstream default so the older reproduction scripts are unchanged.
Re-score older outputs with `score.py --rescore-stale beq_true`.
