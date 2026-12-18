## Mathlib names and API (Lean 4.28)
- [b0025 +3/-3] Use CompletelyRegularSpace instead of RegularSpace for Stone-Čech compactification to match standard API.
- [b0036 +0/-1] Use Units α instead of Multiplicative for multiplicative groups to align with standard API.
- [b0047 +2/-1] Include all required typeclass instances (e.g., TopologicalSpace, OrderTopology) for topological structures.

## Types, coercions and casts
- [b0026 +4/-2] Use ℕ with Prime instances for primes in number theory to align with Mathlib's standard definitions.
- [b0029 +7/-6] Use Set α for subsets instead of Type* to ensure compatibility with topological functions.
- [b0044 +3/-4] Match function domains and codomains exactly to the problem's stated types, using Set α for subsets and ensuring subset uniform continuity via UniformContinuousOn.
- [b0051 +0/-0] Use MvPolynomial.X i for variables in multivariate polynomial rings to ensure correct typing.
- [b0054 +0/-0] Use Subgroup (Equiv.Perm α) explicitly for subgroup structures to align with Mathlib's API and capture subgroup hypotheses.

## Encoding mathematical notions
- [b0004 +10/-7] Use set comprehensions {x | P x} for function graphs to ensure correct types.
- [b0016 +3/-2] Use Set α for basis elements and Ioo for open intervals to align with real topology's standard API.
- [b0022 +4/-4] Use ‖x‖ for norms in complex or vector spaces instead of abs.
- [b0039 +0/-0] Use sum over support for polynomials via Mathlib's standard API to ensure correct formalization of derived expressions.
- [b0043 +0/-2] Use p '' A for codomains when restricting maps to subsets to ensure logical equivalence with the informal statement.
- [b0050 +0/-0] Use LinearOrder and IsStrictOrderedRing for ordered fields to align with Mathlib's API.
- [b0055 +0/-0] Define perfect sets via closure and absence of isolated points (e.g., ∀ x, x ∈ closure E ∧ ¬IsIsolated x) to match the problem's logical requirements.

## Faithfulness to the informal statement
- [b0017 +8/-6] Use Subgroup.index instead of cardinals for subgroup index calculations to ensure correctness and avoid requiring Fintype instances.
- [b0023 +11/-9] Use propositional conclusions (e.g., ∀ x y, x * y = y * x) instead of structures like CommRing to ensure logical equivalence and include all necessary hypotheses from the problem statement.
- [b0032 +2/-2] Use Nonempty to assert existence of isomorphisms rather than stating isomorphism types.
- [b0041 +2/-4] Use ≤ for subset invariance (e.g., Submodule.map S (ker(...)) ≤ ker(...)) instead of equality to match the informal statement's logical relation.
- [b0052 +0/-0] Include Nonempty hypotheses for existence claims (e.g., A.Nonempty) to ensure logical equivalence with the problem's stated requirements.

## Lean syntax
- [b0011 +0/-1] Use List.prod instead of Fin.prod in group contexts to avoid requiring commutativity.
- [b0015 +6/-4] Use `∑' n : ℕ, ...` for infinite series to avoid syntax errors and ensure correct summation semantics.
- [b0020 +0/-0] Use strictly monotonic index functions φ : ℕ → ℕ for subsequences in metric spaces.
- [b0021 +1/-1] Use ∑' with type annotations for finite sums to avoid syntax errors.
- [b0027 +1/-3] Use Real.sqrt for norms in real contexts to ensure correct typing and alignment with Mathlib's API.
- [b0037 +0/-0] Use 'in' as a keyword for summation over finsets, not '∈'.
- [b0042 +0/-1] Use ∈ for finset membership in summation (e.g., ∑ i ∈ range n, ...) instead of 'in' to avoid syntax errors.
- [b0048 +0/-0] Use (h : P) for hypotheses instead of [P] when P is a proposition.
- [b0053 +0/-0] Use ⟪u, v⟫_F for inner products instead of inner u v to match Mathlib's notation and avoid type mismatches.
