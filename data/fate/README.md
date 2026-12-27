# FATE (algebra, Lean 4.28)

Second benchmark of the thesis. Source: [frenzymath/FATE](https://github.com/frenzymath/FATE) (MIT, `LICENSE`),
commits in `SOURCE.json`.

- `fate-4.28.jsonl`: 309 of the 350 problems (150 M, 99 H, 60 X), in the ProofNet-Verified row format. The other 41
  need definitions of their own and are listed in `SOURCE.json`.
- `overlap.json`: 72 problems whose text also occurs in ProofNet, NuminaMath-LEAN, Herald or FormalVerse.
- `audit/audit.json`: the other 237 references read against their informal statements by Claude, before any model was
  run: 12 wrong, 5 doubtful, reasons given. `audit/checks.lean` proves the reason for six of them.
- `formalverse_overlap.json`: MathForm-8B's training data (FormalVerse, 366,568 rows) against both benchmarks. 18 of the
  367 ProofNet-Verified problems occur in it nearly word for word (5-gram containment >= 0.8), so MathForm-8B is
  evaluated on FATE only.

**Report results on the 220 problems left** (`pnv_data.fate_clean()`: 87 M, 84 H, 49 X). The jobs run all 309.

All 309 references compile on Lean 4.28.0 / Mathlib v4.28.0. Scored against themselves, 306 get BEq+ true.

Load with `pnv_data.load_fate()` (same fields as `load_problems`). `score.py` recognises the ids.
Rebuild: `python -m experiments.fate.prepare --fate-dir DIR`,
`python -m experiments.fate.check_formalverse --data FormalVerse.jsonl`, `python -m experiments.fate.overlap --raw-dir RAW`.
