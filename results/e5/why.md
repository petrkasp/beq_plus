# Why the fine-tune helps (E5a)

All rates are over samples (367 problems, 3 seeds, 8 samples each).

## 1. Typechecks more often, and right more often when it does

| model | typechecks | BEq+ among typechecked | BEq+ |
|---|---|---|---|
| qwen3-8b-nothink | 11.9% | 12.4% | 1.5% |
| qwen3-8b | 9.6% | 17.6% | 1.7% |
| qwen3-8b-e5a | 52.6% | 34.1% | 17.9% |
| goedel-v2-8b | 63.2% | 36.9% | 23.3% |
| kimina-7b | 71.2% | 43.5% | 31.0% |

Base to E5a is a factor of 12.1 = 4.4 (typechecks) x 2.8 (right when typechecked); on a log scale 59% and 41%.

### `Type` read as `Type*`

General models write `{X : Type}` where Mathlib and the references write `Type*`. Strict BEq+ rejects that (the statement covers only the lowest universe), even when the rest is word for word the reference. The same statements with `Type*` instead:

| model | typechecked statements with `Type` | BEq+ | BEq+ with `Type*` | BEq+ among typechecked, with `Type*` |
|---|---|---|---|---|
| qwen3-8b-nothink | 38% | 1.5% | 2.3% | 19.1% |
| qwen3-8b | 36% | 1.7% | 3.0% | 31.6% |
| qwen3-8b-e5a | 0% | 17.9% | 17.9% | 34.1% |
| goedel-v2-8b | 0% | 23.3% | 23.3% | 36.9% |
| kimina-7b | 1% | 31.0% | 31.0% | 43.6% |

The numbers below this point count these as correct.

- On the 81 problems where both qwen3-8b-e5a and qwen3-8b-nothink typecheck at least once: 28.1% vs 15.9% of typechecked samples pass BEq+ (mean over problems), +12.2 [+4.1, +20.4], p = 0.0035.
- On the 108 problems where both qwen3-8b-e5a and qwen3-8b typecheck at least once: 40.2% vs 34.0% of typechecked samples pass BEq+ (mean over problems), +6.3 [-1.3, +14.0], p = 0.1086.
- On the 261 problems where both qwen3-8b-e5a and goedel-v2-8b typecheck at least once: 30.5% vs 35.3% of typechecked samples pass BEq+ (mean over problems), -4.7 [-9.4, -0.1], p = 0.0482.

## 2. What breaks the statements that don't typecheck

Share of all samples.

| model | syntax error | name that doesn't exist | other (types, instances, arguments) |
|---|---|---|---|
| qwen3-8b-nothink | 26.1% | 32.1% | 29.9% |
| qwen3-8b | 20.4% | 33.4% | 36.6% |
| qwen3-8b-e5a | 4.2% | 21.8% | 21.3% |
| goedel-v2-8b | 5.5% | 12.2% | 19.1% |
| kimina-7b | 4.8% | 3.9% | 20.2% |

## 3. Names that don't exist in Mathlib v4.28.0

Checked against the list of constants, also in statements that don't parse. `x.field` on a variable is not checked.

| model | statements with a missing name | only Lean 3 spelling | at least one invented | most common missing names |
|---|---|---|---|---|
| qwen3-8b-nothink | 51.8% | 8.4% | 43.4% | `Compact`, `IsSimple`, `Connected`, `metric_space`, `IsAbelian`, `OrderOf`, `field`, `topological_space` |
| qwen3-8b | 61.9% | 14.0% | 47.9% | `fintype.card`, `tendsto`, `IsAbelian`, `Connected`, `irreducible`, `Compact`, `IsSimple`, `order_of` |
| qwen3-8b-e5a | 16.2% | 0.7% | 15.5% | `IsTopology`, `IsAbelian`, `UniformConvergenceOn`, `Commutative`, `dim`, `IsSylow`, `IsIsomorphic`, `Associative` |
| goedel-v2-8b | 14.1% | 0.3% | 13.8% | `Complex.abs`, `FiniteDimensional.finrank`, `IsLocalCompact`, `IsNormal`, `IsAbelian`, `IsCompletelyRegular`, `is_topology`, `IsLimitPt` |
| kimina-7b | 6.0% | 0.2% | 5.8% | `eigenspace`, `countably_compact`, `IsNormal`, `Sup`, `Inf`, `limit_point_compact_strong`, `MeasureTheory.volume`, `IsGroup` |

False alarms of this check, on statements that do typecheck: 1.4%.

## 4. BEq+@1 by how often the training set uses the reference's rarest constant

| training statements using it | problems | qwen3-8b-nothink | qwen3-8b-e5a | goedel-v2-8b | E5a - base | E5a - Goedel |
|---|---|---|---|---|---|---|
| no named constants | 21 | 14.7 | 28.8 | 28.8 | +14.1 [+4.0, +25.4] | +0.0 [-13.7, +13.3] |
| rarest: over 200 statements | 82 | 2.8 | 23.3 | 29.4 | +20.5 [+12.6, +28.9] | -6.1 [-14.4, +2.4] |
| rarest: 21-200 statements | 120 | 1.7 | 21.0 | 27.0 | +19.4 [+13.6, +25.5] | -6.0 [-12.0, +0.1] |
| rarest: 1-20 statements | 116 | 0.8 | 13.1 | 17.6 | +12.3 [+7.7, +17.5] | -4.5 [-9.8, +0.6] |
| rarest: never in training | 28 | 0.0 | 0.9 | 11.5 | +0.9 [+0.0, +2.4] | -10.6 [-20.7, -2.1] |
