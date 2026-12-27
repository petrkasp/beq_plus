/- Lean 4.28 checks of the claims in data/gold/adjudication.jsonl (numbers are items). Run in a Mathlib project:
   lake env lean disputed.lean -/
import Mathlib
open Filter Set TopologicalSpace Topology
-- 104: false for a preorder
example : ¬ ∀ (X Y : Type) [TopologicalSpace X] [Preorder Y] [TopologicalSpace Y] [OrderTopology Y] (f g : X → Y),
    Continuous f → Continuous g → IsClosed {x | f x ≤ g x} := by
  intro h
  let P : Preorder Bool := { le := fun a b => a = b, lt := fun _ _ => False, lt_iff_le_not_ge := fun a b => ⟨False.elim, fun h => h.2 h.1.symm⟩, le_refl := fun _ => rfl, le_trans := fun _ _ _ => Eq.trans }
  let T : TopologicalSpace Bool := ⊤
  have hO : @OrderTopology Bool T P := by
    refine @OrderTopology.mk Bool T P ?_
    symm
    have : {s : Set Bool | ∃ a, s = @Ioi Bool P a ∨ s = @Iio Bool P a} ⊆ {∅} := by
      rintro s ⟨a, rfl | rfl⟩ <;>
      · ext x
        simp only [Set.mem_Ioi, Set.mem_Iio, Set.mem_empty_iff_false, iff_false]
        intro hx
        exact hx
    apply le_antisymm le_top
    apply le_generateFrom
    intro s hs
    rw [this hs]
    exact @isOpen_empty _ ⊤
  have := @h Bool Bool T P T hO id (fun _ => true) continuous_id continuous_const
  have h2 : {x : Bool | @LE.le Bool P.toLE (id x) true} = {true} := by ext x; exact Iff.rfl
  rw [h2] at this
  have h3 := this.isOpen_compl
  rw [TopologicalSpace.isOpen_top_iff] at h3
  rcases h3 with h3 | h3
  · have : false ∈ ({true}ᶜ : Set Bool) := by simp
    rw [h3] at this; exact this
  · have : true ∈ ({true}ᶜ : Set Bool) := by rw [h3]; trivial
    simp at this
-- 282: left side always true
example {V : Type*} [AddCommGroup V] [Module ℝ V] (U W : Submodule ℝ V) :
    (U ⊔ W : Set V) = (U : Set V) ∪ (W : Set V) := rfl
-- 140: false for p = 2
example : ¬ ∃ (res nonres : Finset (ZMod 2)), res.card = (2 - 1) / 2 ∧ nonres.card = (2 - 1) / 2 ∧
    ∀ x : ZMod 2, x ≠ 0 → (x ∈ res ∨ x ∈ nonres) := by decide
-- 207: b ^ p = 1 and b ∉ A give order p
example {G : Type*} [Group G] {A : Subgroup G} {p : ℕ} {b : G} (hp : p.Prime) (hbA : b ∉ A) :
    b ^ p = 1 ↔ orderOf b = p := by
  haveI := Fact.mk hp
  constructor
  · intro h; exact orderOf_eq_prime h (fun h1 => hbA (h1 ▸ A.one_mem))
  · rintro rfl; exact pow_orderOf_eq_one b
-- 37: the extra hypothesis always holds
example {p m : ℕ} [hp : Fact p.Prime] : p ^ m ≠ 0 := pow_ne_zero _ hp.1.ne_zero
-- 155: sign of the i terms
example : (inner ℂ (1:ℂ) Complex.I : ℂ) ≠ ((‖(1:ℂ) + Complex.I‖ ^ 2 - ‖(1:ℂ) - Complex.I‖ ^ 2 + ‖(1:ℂ) + Complex.I • Complex.I‖ ^ 2 * Complex.I - ‖(1:ℂ) - Complex.I • Complex.I‖ ^ 2 * Complex.I) / 4 : ℂ) := by
  have e1 : ‖(1:ℂ) + Complex.I‖ ^ 2 = 2 := by rw [← Complex.normSq_eq_norm_sq]; simp [Complex.normSq_apply]; norm_num
  have e2 : ‖(1:ℂ) - Complex.I‖ ^ 2 = 2 := by rw [← Complex.normSq_eq_norm_sq]; simp [Complex.normSq_apply]; norm_num
  have e1' : (‖(1:ℂ) + Complex.I‖:ℂ) ^ 2 = 2 := by exact_mod_cast e1
  have e2' : (‖(1:ℂ) - Complex.I‖:ℂ) ^ 2 = 2 := by exact_mod_cast e2
  rw [e1', e2']
  simp [Complex.ext_iff]
  norm_num
-- 1011: false without a separation axiom on Y
example : ¬ ∀ (X Y : Type) [TopologicalSpace X] [TopologicalSpace Y] (f g : X → Y) (E : Set X), Continuous f →
    Continuous g → Dense E → (∀ p ∈ E, g p = f p) → ∀ p, g p = f p := by
  intro h
  letI : TopologicalSpace Bool := ⊤
  have hd : Dense ({true} : Set Bool) := by
    rw [dense_iff_inter_open]
    intro U hU ⟨x, hx⟩
    rcases (TopologicalSpace.isOpen_top_iff U).1 hU with rfl | rfl
    · exact absurd hx (Set.notMem_empty x)
    · exact ⟨true, trivial, rfl⟩
  have := h Bool Bool id (fun _ => true) {true} continuous_top continuous_top hd (by simp) false
  simp at this
-- 1039: natural number division makes the series finite
example : Summable (fun n : ℕ => if Squarefree n then 1 / n else 0) := by
  apply summable_of_finite_support
  apply (Set.finite_le_nat 1).subset
  intro n hn
  by_contra h
  simp only [Set.mem_setOf_eq, not_le] at h
  exact hn (by simp [Nat.div_eq_of_lt h])
-- 1057: the trivial group has no such subgroup
example : ¬ ∀ (G : Type) [Group G], ∃ H : Subgroup G, H.Normal ∧ ¬ H.Characteristic := by
  intro h
  obtain ⟨H, -, hH⟩ := h Unit
  exact hH (by rw [Subsingleton.elim H ⊥]; infer_instance)
-- 1048: decreasing nonempty compact sets with empty intersection in a compact space that isn't Hausdorff
example : ¬ ∀ (X : Type) [TopologicalSpace X] [CompactSpace X] (K : ℕ → Set X), (∀ n, IsCompact (K n)) → (∀ n, K n ≠ ∅) →
    (∀ m n, m ≥ n → K m ⊆ K n) → ∃ x, ∀ n, x ∈ K n := by
  intro h
  letI : TopologicalSpace ℕ := ⊤
  have hc : ∀ s : Set ℕ, IsCompact s := fun s f hf hs => by
    obtain ⟨x, hx⟩ := hf.nonempty_of_mem (le_principal_iff.1 hs)
    refine ⟨x, hx, ?_⟩
    have hn : 𝓝 x = ⊤ := by
      refine top_unique fun t ht => ?_
      obtain ⟨u, hu, ho, hxu⟩ := mem_nhds_iff.1 ht
      rcases (TopologicalSpace.isOpen_top_iff u).1 ho with rfl | rfl
      · exact absurd hxu (Set.notMem_empty x)
      · exact mem_top.2 (Set.univ_subset_iff.1 hu)
    rw [ClusterPt, hn, top_inf_eq]
    exact hf
  haveI : CompactSpace ℕ := ⟨hc _⟩
  obtain ⟨x, hx⟩ := h ℕ (fun n => Set.Ici n) (fun n => hc _) (fun n => (Set.nonempty_Ici).ne_empty)
    (fun m n hmn => Set.Ici_subset_Ici.2 hmn)
  exact absurd (hx (x + 1)) (by simp)
-- 1002: false for n = 0
example : ¬ ((Nat.pred 0).factorial % 0 = 0 ∨ 0 = 4) := by decide
