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
