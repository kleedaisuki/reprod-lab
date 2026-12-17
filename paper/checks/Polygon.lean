import Std

/-!
The finite energy of an output polygon, read in three coordinate systems.
Vertices are listed from *most* to *fewest* starts. The output origin is
implicit at the end; the debit origin is implicit at the beginning.
-/

/- The algebraic conservation laws work even on an unordered list of slopes.
Ordered is used precisely where price lookup must attain the maximum. -/

namespace Polygon

structure Point where
  n : Rat
  s : Rat

def p (a : Point) : Rat := a.s / a.n
def d (a : Point) : Rat := 1 / a.n
def m (a b : Point) : Rat := (a.s - b.s) / (a.n - b.n)
def u (a : Point) (t : Rat) : Rat := a.s - t * a.n
def potential (a : Point) : Rat := a.s ^ 2 / a.n

/-- Twice the signed trapezoid under the affine line belonging to a. -/
def trap (a : Point) (l h : Rat) : Rat := (h - l) * (u a l + u a h)

def inputEdge (a b : Point) : Rat := (p b - p a)^2 / (d b - d a)
def outputEdge (a b : Point) : Rat := (a.n - b.n) * m a b ^ 2

/-- The projective change of variables contributes a boundary term. -/
theorem transpose (a b : Point) (ha : a.n ≠ 0) (hb : b.n ≠ 0)
    (hd : a.n - b.n ≠ 0) :
    potential a + inputEdge a b = outputEdge a b + potential b := by
  unfold potential inputEdge outputEdge p d m
  grind

/-- The two adjacent price lines cross at exactly their output slope. -/
theorem switch (a b : Point) (hd : a.n - b.n ≠ 0) :
    u a (m a b) = u b (m a b) := by
  unfold u m
  grind

theorem slice (a b : Point) (l : Rat) (hd : a.n - b.n ≠ 0) :
    trap a l (m a b) - trap b 0 (m a b) = outputEdge a b - trap a 0 l := by
  unfold trap u outputEdge m
  grind

theorem terminal (a : Point) (l : Rat) (ha : a.n ≠ 0) :
    trap a l (p a) = potential a - trap a 0 l := by
  unfold trap u p potential
  grind

/-- The nonempty chain starts at a. Traverse it right to left in (N,S). -/
def Regular (a : Point) : List Point → Prop
  | [] => 0 < a.n
  | b :: bs => b.n < a.n ∧ Regular b bs

/-- The current band opens at l. Collinear edges are permitted. -/
def Ordered (a : Point) (l : Rat) : List Point → Prop
  | [] => l ≤ p a ∧ p a ≤ 1
  | b :: bs => l ≤ m a b ∧ Ordered b (m a b) bs

def debitTail (a : Point) : List Point → Rat
  | [] => 0
  | b :: bs => inputEdge a b + debitTail b bs

def debit (a : Point) (bs : List Point) : Rat :=
  (p a)^2 / d a + debitTail a bs

def output (a : Point) : List Point → Rat
  | [] => a.n * (p a)^2
  | b :: bs => outputEdge a b + output b bs

def price (a : Point) (l : Rat) : List Point → Rat
  | [] => trap a l (p a)
  | b :: bs => trap a l (m a b) + price b (m a b) bs

/-- Integrate a vertex statistic with respect to the widths of its bands. -/
def moment (f : Point → Rat) (a : Point) (l : Rat) : List Point → Rat
  | [] => (p a - l) * f a
  | b :: bs => (m a b - l) * f a + moment f b (m a b) bs

theorem positive (a : Point) (bs : List Point) (h : Regular a bs) :
    0 < a.n := by
  induction bs generalizing a with
  | nil => exact h
  | cons b bs ih =>
    obtain ⟨step, tail⟩ := h
    have hb := ih b tail
    grind

theorem origin (a : Point) (ha : 0 < a.n) :
    (p a)^2 / d a = potential a ∧ a.n * (p a)^2 = potential a := by
  unfold p d potential
  grind

/-- No concavity hypothesis is needed to telescope signed energies. -/
theorem energies (a : Point) (bs : List Point) (h : Regular a bs) :
    debit a bs = output a bs := by
  have ha := positive a bs h
  unfold debit
  rw [(origin a ha).1]
  induction bs generalizing a with
  | nil => rw [debitTail, output, (origin a ha).2, Rat.add_zero]
  | cons b bs ih =>
    obtain ⟨step, tail⟩ := h
    have hb := positive b bs tail
    have key := transpose a b (by grind) (by grind) (by grind)
    rw [debitTail, output, ← Rat.add_assoc, key, Rat.add_assoc, ih b tail hb]

theorem trapezoids (a : Point) (l : Rat) (bs : List Point) (h : Regular a bs) :
    price a l bs = output a bs - trap a 0 l := by
  induction bs generalizing a l with
  | nil =>
    have ha := positive a [] h
    rw [price, output, (origin a ha).2, terminal a l (by grind)]
  | cons b bs ih =>
    obtain ⟨step, tail⟩ := h
    have key := slice a b l (by grind)
    rw [price, output, ih b (m a b) tail]
    grind

theorem moments (a : Point) (l : Rat) (bs : List Point) (h : Regular a bs) :
    moment Point.n a l bs = a.s - l * a.n ∧
    moment Point.s a l bs = output a bs - l * a.s := by
  induction bs generalizing a l with
  | nil =>
    have ha := positive a [] h
    rw [moment, moment, output]
    unfold p
    grind
  | cons b bs ih =>
    obtain ⟨step, tail⟩ := h
    obtain ⟨hn, hs⟩ := ih b (m a b) tail
    rw [moment, moment, output, hn, hs]
    unfold outputEdge m
    grind

theorem certificate (a : Point) (bs : List Point) (h : Regular a bs) :
    debit a bs = output a bs ∧
    price a 0 bs = output a bs ∧
    moment Point.n a 0 bs = a.s ∧
    moment Point.s a 0 bs = output a bs := by
  obtain ⟨hn, hs⟩ := moments a 0 bs h
  have hp := trapezoids a 0 bs h
  have hz : trap a 0 0 = 0 := by unfold trap; grind
  exact ⟨energies a bs h, by grind, by grind, by grind⟩

/-- Exhaustive support, with idling among the alternatives. -/
def support (a : Point) (t : Rat) : List Point → Rat
  | [] => max (u a t) 0
  | b :: bs => max (u a t) (support b t bs)

/-- Look up a single active vertex by crossing prices. -/
def lookup (a : Point) (t : Rat) : List Point → Rat
  | [] => if t ≤ p a then u a t else 0
  | b :: bs => if t ≤ m a b then u a t else lookup b t bs

theorem first (a : Point) (l t : Rat) (bs : List Point)
    (ord : Ordered a l bs) (low : t ≤ l) : lookup a t bs = u a t := by
  cases bs with
  | nil =>
    rw [lookup, ite_eq_left (by have := ord.1; grind)]
  | cons b bs =>
    rw [lookup, ite_eq_left (by have := ord.1; grind)]

theorem above (a : Point) (t : Rat) (bs : List Point) :
    u a t ≤ support a t bs := by
  cases bs <;> rw [support] <;> grind

theorem sameSide (a b : Point) (t : Rat) (step : b.n < a.n) :
    (t ≤ m a b → u b t ≤ u a t) ∧ (m a b ≤ t → u a t ≤ u b t) := by
  have h : 0 ≤ a.n - b.n := by grind
  have tie := switch a b (by grind)
  unfold u at *
  constructor
  · intro ht
    have := Rat.mul_le_mul_of_nonneg_right ht h
    grind
  · intro ht
    have := Rat.mul_le_mul_of_nonneg_right ht h
    grind

theorem optimal (a : Point) (l t : Rat) (bs : List Point)
    (reg : Regular a bs) (ord : Ordered a l bs) :
    lookup a t bs = support a t bs := by
  induction bs generalizing a l with
  | nil =>
    have ha := positive a [] reg
    have zero : a.s = p a * a.n := by unfold p; grind
    rw [lookup, support]
    unfold u
    split
    · rename_i ht
      have := Rat.mul_le_mul_of_nonneg_right ht (by show 0 ≤ a.n; grind)
      grind
    · rename_i ht
      have := Rat.mul_le_mul_of_nonneg_right (by show p a ≤ t; grind)
        (by show 0 ≤ a.n; grind)
      grind
  | cons b bs ih =>
    obtain ⟨step, tail⟩ := reg
    have rest := ih b (m a b) tail ord.2
    have compare := sameSide a b t step
    rw [lookup, support]
    split
    · rename_i ht
      have := first b (m a b) t bs ord.2 ht
      grind
    · have := above b t bs
      grind

/-- Endpoints of the price bands, including the final idle band. -/
def knots (a : Point) : List Point → List Rat
  | [] => [p a, 1]
  | b :: bs => m a b :: knots b bs

/-- Twice the trapezoidal sum of a function sampled only at the given prices. -/
def twice (f : Rat → Rat) (l : Rat) : List Rat → Rat
  | [] => 0
  | h :: hs => (h - l) * (f l + f h) + twice f h hs

/-- Keep the same global function as we peel off its first band. At a shared
    knot both adjacent lines give the same value; either one can be used. -/
theorem samples (f : Rat → Rat) (a : Point) (l : Rat) (bs : List Point)
    (reg : Regular a bs) (ord : Ordered a l bs)
    (agree : ∀ t, l ≤ t → f t = lookup a t bs) :
    twice f l (knots a bs) = price a l bs := by
  have left : f l = u a l := by
    rw [agree l (by grind), first a l l bs ord (by grind)]
  induction bs generalizing a l with
  | nil =>
    have ha := positive a [] reg
    obtain ⟨hl, hh⟩ := ord
    have right := agree (p a) hl
    have last := agree 1 (by grind)
    rw [lookup, ite_eq_left (by grind)] at right
    rw [lookup] at last
    have zero : u a (p a) = 0 := by unfold u p; grind
    have final : f 1 = 0 := by grind
    rw [knots, twice, twice, twice, price, left, right, final]
    unfold trap
    grind
  | cons b bs ih =>
    obtain ⟨step, tail⟩ := reg
    obtain ⟨hl, ho⟩ := ord
    have right := agree (m a b) hl
    rw [lookup, ite_eq_left (by grind)] at right
    have tie := switch a b (by grind)
    have rest : ∀ t, m a b ≤ t → f t = lookup b t bs := by
      intro t ht
      rw [agree t (by grind), lookup]
      split
      · have equal : t = m a b := by grind
        rw [equal, first b (m a b) (m a b) bs ho (by grind), tie]
      · rfl
    have next := ih b (m a b) tail ho rest (right.trans tie)
    rw [knots, twice, price, left, right, next]
    rfl

/-- The input energy, output energy, support quadrature and pass moment
    agree for every admissible polygon. The start moment recovers throughput. -/
theorem polygon (a : Point) (bs : List Point) (reg : Regular a bs)
    (ord : Ordered a 0 bs) :
    debit a bs = output a bs ∧
    twice (fun t => support a t bs) 0 (knots a bs) = output a bs ∧
    moment Point.n a 0 bs = a.s ∧
    moment Point.s a 0 bs = output a bs := by
  obtain ⟨hd, hp, hn, hs⟩ := certificate a bs reg
  have agree : ∀ t, 0 ≤ t → support a t bs = lookup a t bs :=
    fun t _ => (optimal a 0 t bs reg ord).symm
  exact ⟨hd, (samples _ a 0 bs reg ord agree).trans hp, hn, hs⟩

namespace ThreeRoutes

def fast : Point := ⟨100, 40⟩
def rest : List Point := [⟨60, 36⟩, ⟨30, 24⟩]

theorem exampleValues :
    debit fast rest = 122/5 ∧
    twice (fun t => support fast t rest) 0 (knots fast rest) = 122/5 ∧
    moment Point.n fast 0 rest = 40 ∧
    moment Point.s fast 0 rest = 122/5 ∧
    support fast (1/4) rest = 21 := by
  have reg : Regular fast rest := by simp only [rest, Regular]; decide +kernel
  have ord : Ordered fast 0 rest := by simp only [rest, Ordered]; decide +kernel
  have value : output fast rest = 122/5 := by decide +kernel
  obtain ⟨hd, hp, hn, hs⟩ := polygon fast rest reg ord
  exact ⟨hd.trans value, hp.trans value, hn, hs.trans value, by decide +kernel⟩

end ThreeRoutes
end Polygon

#print axioms Polygon.polygon
#print axioms Polygon.ThreeRoutes.exampleValues
