# FATE (algebra, Lean 4.28)

Second benchmark of the thesis. Source: [frenzymath/FATE](https://github.com/frenzymath/FATE) (MIT, `LICENSE`),
commits in `SOURCE.json`.

- `fate-4.28.jsonl`: 309 of the 350 problems (150 M, 99 H, 60 X), in the ProofNet-Verified row format. The other 41
  need definitions of their own and are listed in `SOURCE.json`.
- `overlap.json`: problems whose text also occurs in ProofNet, NuminaMath-LEAN or Herald. **Report results on the 248
  others** (`pnv_data.fate_clean()`: 101 M, 91 H, 56 X); the 61 matched ones only as a check.

All 309 references compile on Lean 4.28.0 / Mathlib v4.28.0. Scored against themselves, 306 get BEq+ true.

Load with `pnv_data.load_fate()` (same fields as `load_problems`). `score.py` recognises the ids.
Rebuild: `python -m experiments.fate.prepare --fate-dir DIR`, then `python -m experiments.fate.overlap --raw-dir RAW`.
