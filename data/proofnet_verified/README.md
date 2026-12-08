# ProofNet-Verified data (Lean 4.28)

Copied from https://github.com/marcusm117/ProofNet-Verified at commit
`57c4e00534b242138713909050dcaf2162e34c4b` (Apache-2.0, see `LICENSE`).
Paper: An, Min, Si, Bastani. "Ground False: Dissecting and Repairing Errors in
Formal Mathematics Benchmarks", NeurIPS 2026 Datasets and Benchmarks.

| File here | Upstream path | Content |
|---|---|---|
| `proofnet-verified-4.28.jsonl` | `data/archive/proofnet-verified-4.28.jsonl` | 367 verified statements, Lean/Mathlib v4.28.0 |
| `proofnet-original-4.28.jsonl` | `data/proofnet/proofnet-4.28.jsonl` | the original ProofNet statements for the same 367 problems, on Lean 4.28 |
| `proofnet-sharp.jsonl` | `data/proofnet#/proofnet#.jsonl` | ProofNet# (371 rows, Lean 4.7 to 4.16) |
| `audit-proofnet.jsonl` | `error_taxonomy/proofnet/results.jsonl` | audit labels of the original ProofNet statements |
| `audit-proofnet-sharp.jsonl` | `error_taxonomy/proofnet#/results.jsonl` | audit labels of the ProofNet# statements |

Audit rows are keyed by `file` (`proofnet-<index>.lean`), where `<index>` is the
`index` field of the 4.28 JSONL files. ProofNet# ids (`Book|exercise_x`) map to
ProofNet-Verified names by replacing `|` and `-` with `_`.
