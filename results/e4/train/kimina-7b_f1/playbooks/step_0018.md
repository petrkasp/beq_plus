## Mathlib names and API (Lean 4.28)
- [b0035 +2/-0] Use Module.finrank for finite-dimensional vector spaces, not FiniteDimensional.finrank.
- [b0049 +0/-1] Use ZMOD for modular arithmetic instead of MOD to align with Mathlib's API.

## Types, coercions and casts
- [b0009 +3/-5] Use coercion syntax like `(ofInt a : GaussianInt)` instead of explicit function calls for type inference.
- [b0018 +2/-0] Use Equiv.Perm α for symmetric groups on a set α, not subgroup closures or product types.
- [b0027 +1/-2] Use Fin n → ℝ for sequences of real numbers, not matrices, when formalizing indexed summations.
- [b0046 +5/-4] Use ℚ for rational numbers and ℕ/ℤ for integers based on context, avoiding type mismatches in number-theoretic problems.

## Encoding mathematical notions
- [b0003 +21/-8] When formalizing topological concepts, use built-in operations like closure, Disjoint, and IsInducing to express subspace topology equivalence, avoiding hypothetical propositions for disjointness.
- [b0019 +0/-2] Avoid over-specifying differentiability conditions; use explicit derivative applications instead of ContDiffOn unless continuity is required.
- [b0021 +1/-2] Use `IsTopologicalBasis` with a set of sets and `generateFrom` to formalize topological bases.
- [b0024 +2/-2] Use Metric.diam for diameters and Bornology.IsBounded for boundedness in metric spaces; avoid MeasureTheory.volume and BddAbove.
- [b0025 +1/-1] Use sInf and sSup for infimum/supremum of real sets, not Inf/Sup.
- [b0042 +1/-3] Include necessary typeclass instances (e.g., [NormedAddCommGroup V]) for norm and inner product operations.
- [b0044 +1/-1] Ensure [LinearOrder Y] and [OrderTopology Y] are included for order topologies when required, and avoid adding irrelevant typeclasses like NormedAddCommGroup for purely topological concepts.
- [b0047 +0/-0] Use Icc and Ioo for intervals in topological contexts instead of Set.Icc and Set.Ioo.
- [b0052 +0/-0] Use Summable for series convergence instead of Tendsto to align with the correct API for summability.
- [b0053 +0/-0] Use EReal for intervals involving unbounded segments to correctly represent open sets in ℝ.

## Faithfulness to the informal statement
- [b0043 +1/-1] Explicitly encode primality conditions (e.g., p.Prime ∧ p > 2) for primes, not relying on Odd p alone.
- [b0050 +5/-3] Split distinct hypotheses (e.g., continuity, positivity) into separate parameters to ensure logical clarity and fidelity.

## Lean syntax
- [b0017 +1/-3] Use ⨅ for intersections instead of ASCII symbols like � to avoid parsing errors.
- [b0022 +0/-2] Use `UniformContinuousOn` for uniform continuity on a set, not global `UniformContinuous`.
- [b0023 +2/-4] Specify the target filter (e.g., `𝓝 x₀`) when using `Tendsto`.
- [b0028 +4/-3] Use ⊆ for subset relations in topological contexts to ensure compatibility with Mathlib's API.
- [b0029 +6/-4] Use ∑ i in s, e for indexed sums in Lean 4, ensuring a comma separates the range from the expression.
- [b0030 +1/-2] Use ⟨⟩ notation for complex numbers to ensure explicit type inference and compatibility with Mathlib's API.
- [b0031 +0/-0] Avoid variable names starting with '-', use alternatives like 'minus_A' to prevent syntax conflicts with negation operators.
- [b0034 +0/-1] Use ⟪x, y⟫_ℝ from InnerProductSpace namespace for inner products, avoiding ambiguous function names.
- [b0038 +0/-0] Use ⋂ i, s i for infinite intersections in Lean 4, not ⋂₀ or other notations.
- [b0041 +0/-0] Use ×ˢ for set products in topological contexts to denote the product of subsets with the space's topology.
- [b0051 +0/-1] Use ⋃ for unions and ⋂ for intersections in topological contexts to avoid parsing errors.
