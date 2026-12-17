# Finite polygon certificate

The proof in [Polygon.lean](Polygon.lean) is standalone. It imports only
Lean's standard library. From this directory use an existing installation of
Lean 4.36.0, or ask elan for that exact version for this invocation:

```sh
lean +leanprover/lean4:v4.36.0 -DwarningAsError=true Polygon.lean
```

With the versioned Lean binary already on PATH, omit the `+leanprover/lean4:v4.36.0`
argument. There is no Lake project, package download or local build step.
Checked on 2026-12-17 with Lean 4.36.0, commit `611c117b`, in a clean
directory containing only this source. The two dependency reports are:

```text
'Polygon.polygon' depends on axioms: [propext, Classical.choice, Quot.sound]
'Polygon.ThreeRoutes.exampleValues' depends on axioms: [propext, Classical.choice, Quot.sound]
```

These are Lean's standard propositional extensionality, classical choice and
quotient soundness. The example uses kernel reduction for concrete arithmetic.

## What is proved

Take any nonempty finite list of rational points $(N_i,S_i)$, in strictly
decreasing order of positive starts. Append the output origin implicitly.
Form $d_i=1/N_i$, $p_i=S_i/N_i$ and put the debit origin **before** the list.
Write $t_1=0$ and $t_{i+1}=(S_i-S_{i+1})/(N_i-N_{i+1})$, using the origin for
the last edge. Each $t_{i+1}-t_i$ is the price width of vertex $i$.

- `transpose` and `energies` prove the local potential difference and its
  cancellation across the entire list. They require only the ordering of
  starts, not of the slopes.
- `trapezoids` and `moments` integrate the prescribed vertex lines and
  vertex statistics by **finite sums**. They also allow signed band widths.
- `optimal` proves that when $0=t_1\le\cdots\le t_{k+1}\le1$, a price lookup
  returns the exact maximum of zero and all $S_i-tN_i$, at every rational
  price. `samples` relates affine-band trapezoids to a single function
  evaluated at adjacent knots, including the final idle interval up to one.
- `polygon` combines these results: both sums of squared slopes times
  widths, **twice** the sampled support trapezoids and the price-weighted
  pass sum coincide. The price-weighted start sum is $S_1$.

The paper supplies the reduction from feasible resource allocations to
vertices, and the continuous interpretation of an affine segment's exact
quadrature. The proof starts with a supplied polygon; its inputs need no
floating-point tolerance, datasets, or optimization library.

## Reading the worked certificate

`ThreeRoutes.exampleValues` instantiates the result with
$(100,40),(60,36),(30,24)$. Its switches are $1/10,2/5,4/5$. The input
edge credits $16+6+12/5$ and the output credits $2/5+24/5+96/5$ both give
$122/5$. The same theorem checks the surplus $21$ at price $1/4$ and the
two unconditioned moments $40,122/5$. Conditioning on the active interval
of length $4/5$ gives $50$ starts and $61/2$ passes per active week.
