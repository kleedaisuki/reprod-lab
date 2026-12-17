# Buying to a pooled success-rate floor

2026-12-17 · reprod-lab 0.1.0, Python 3.14.7, NumPy 2.5.5, SciPy 1.18.1.
[Fixed-cart bands](../../results/portfolio/quality.csv) · [SPI cart, dispatch reoptimized](../../results/portfolio/quality_spi.csv) · [comparison summary](../../results/portfolio/quality_summary.csv) · [envelope](../../src/reprod_lab/planning/quality.py) · [renewal scheduler](../../src/reprod_lab/planning/rotation.py).

**Decide what can change.** With an endless backlog and one monthly budget,
three questions have distinct answers. Which subscriptions maximize a
preference-averaged [SPI](../theory/saturation.md)? Which fixed purchase
maximizes successes at a known pooled quality requirement $q$? What if
purchases may change at renewals and the requirement applies only to
cumulative work? The last two choices can differ by a factor of 2.71
on the same $20 budget at 67% quality.

```powershell
uv run reprod-lab quality --panel terminal --budget 20
uv run reprod-lab quality --panel terminal --budget 20 --floor 67%
uv run reprod-lab quality --panel terminal --budget 20 --floor 67% --rotation
uv run reprod-lab quality --panel terminal --budget 20 --floor 60% --realization 90%
uv run reprod-lab quality --panel terminal --budget 500 --floor 67%
```

The tables cover six binary panels and $10, $20, $40, $50, $100, $200 and
$500 recurring monthly budgets. The base case uses personal USD offers,
one tier per [subscription family](../../src/reprod_lab/planning/routes.py),
independent meters across subscriptions and current direct API for the
residual cash. Use the family's market label, not a string prefix of the
model name. The API channel consumes dollars, not another subscription.
All throughput numbers are sustainable **weekly** means; clock, tariff,
menu and agent-transfer qualifications in the [market ledger](../sources/leaderboards.md)
apply. This is a conditional calculation given the estimated probabilities
and prices, not a finite-sample confidence guarantee.

## Worked decision: $20 per month, AA Terminal-Bench 4.1

Write A for ChatGPT Plus ($20), B for Command Code GOAT ($10) plus OpenCode Go
($10). The optimizer sees 60 feasible carts, including pure API. The following
table merges consecutive bands with identical purchases; the dispatch still
changes within them.

| Required pooled pass rate $q$ | Purchase | Weekly passes at upper endpoint |
|---|---|---:|
| 0 through 52.12704139% | A | 72.98858 |
| above 52.12704139% through 54.15024946% | B | 65.67498 |
| above 54.15024946% through 66⅔% | A | 22.99413 |
| above 66⅔% through 68.18181818% | B | 3.57357 |
| above 68.18181818% | no positive service | — |

The first two switches are ties. At $q=2/3$ the Plus XHigh operating point
is still feasible. Immediately to its right the best available fixed cart
delivers **3.90109**, rather than 22.99413. The upper endpoint is closed;
never smooth this jump or round 66⅔% up to 66.67% before solving.
These cut points describe the fitted board, not the precision of future jobs.

**Why not just buy the best SPI or sort by SPI per dollar?** SPI ranks A
above B, 48.033 vs 39.393. But at $q=53\%$, A can deliver 69.57311 and B
delivers 72.98858. B uses 36.57867 weekly starts on DeepSeek V4.1 Flash
1214 max through GOAT and 99.16802 on Muse Ember 1.1 max through Go.
At $q=55\%$, A wins again, 63.15590 vs 31.16751. A hard threshold cares
about one operating requirement rather than an integral over failure prices.

Even the greedy rule that buys only seats beating the marginal API SPI
per dollar would take OpenCode Go and the *$1* Command Code Go first
(about 2.901 SPI per monthly dollar each), locking out the more useful
GOAT tier and leaving $9 for API. Reoptimizing dispatch for that cart at
53% gives **66.98850**. At 60% it yields **5.08455**, versus 52.46859 for A.
Fee indivisibility, within-family exclusion and the pooled quality constraint
are three distinct sources of error.

The distinction is especially large at **$40 and 60%**. The highest-SPI
cart, OpenCode Go Plus, delivers 7.32916 even after reoptimizing its
dispatch. The fixed floor-optimal purchase, ChatGPT Plus plus Google AI
Pro with $0.01 left for API, delivers **71.82585**. On the common fitted
workload this is 9.80× as much. Permitting cross-renewal pooling gives
**76.12718**: spend 16.054% of the time on Plus + GOAT + Go and the
remainder on Plus + Google AI Pro. Each purchasing period stays at or
below $40.

**A cross-provider quality trade.** At 67%, fixed B delivers **3.82266**
with Kimi K3.1 Pro max on both seats and a small Ember allocation. The signed
quality surplus of a route is $x_i(p_i-q)$, measured in weekly passes:

| Billing lane | Model | Starts/week | Pass probability | Surplus at 67% |
|---|---|---:|---:|---:|
| GOAT | Kimi K3.1 Pro max | 2.620622 | 68.1818% | +0.030971 |
| Go | Kimi K3.1 Pro max | 2.608021 | 68.1818% | +0.030822 |
| Go | Muse Ember 1.1 max | 0.476813 | 54.0404% | −0.061793 |

The surpluses cancel. Imposing 67% on **each route** instead would remove
Ember and give only 3.57357. Quality is weighted by starts, neither by
plan fees nor by equal weights across agents. Per-class obligations or
separate contractual floors should be expressed as separate constraints in
the [portfolio planner](portfolio.md).

**A larger budget.** At $500 and $q=60\%$ the optimizer buys Pro 500,
delivering 2,360.73 successes/week at the meter limit. At $q=67\%$ this
same plan alone cannot supply the requirement. One optimum spends $350
on ChatGPT Pro 100, Command Code GOAT, GitHub Copilot Max, Ollama Max and
OpenCode Go Plus, plus $150 on direct API. The 128.52958 weekly Astra
XHigh starts and 36.25193 Kimi K3.1 Pro max starts (6.55155 via API)
give **110.40361** weekly successes. Buying the most expensive seat
instead would leave no cash to raise the pooled pass rate. This example
assumes enough concurrent work for quota saturation.

## Fixed purchases: what the curve actually computes

Write $b$ for a monthly cash budget, $f_j$ for each indivisible fee,
$w=365.2425/84$ for weeks per month, $c_i$ for marginal API cost per
start (zero for included work), $p_i$ for success probability, and $a_{ri}$
for fraction of resource $r$ used per start. Index each resource by plan as
well as pool so different accounts retain separate budgets. One can solve
each $q$ independently by mixed-integer linear programming:

$$
\begin{aligned}
F_b(q)&=\max \ S=\sum_i p_i x_i,\qquad N=\sum_i x_i,\\
S-qN&\ge0,\quad x_i\ge0,\qquad y_j\in\{0,1\},\\
\sum_j f_jy_j+w\sum_i c_ix_i&\le b,\\
\sum_{i\text{ on }j} a_{ri}x_i&\le y_j\quad(\text{each }j,r),\\
\sum_{j\in g} y_j&\le1\quad(\text{each family }g).
\end{aligned}
$$

The zero vector produces zero in a conventional optimization problem. For
decision support we mark positive service **unattainable** when the quality
floor exceeds every affordable positive-capacity mode. The symbols $x_i$ are
weekly rates over a long stream. They may be fractional; $y_j$ are purchases.

### Why the inverse envelope gives every switching point

Fix a cart $J$ and include the API purchases its remaining cash allows. Its
dispatch projects to a compact convex polygon $P_J$ in $(N,S)$, containing
the idle point. Let $F_J(q)$ denote the best output in the part of $P_J$
above $S=qN$. On positive service define

$$
d_J(q)=q/F_J(q).
$$

On an active edge $S=a+tN$ with $a>0$, intersection with the quality ray
gives $d_J(q)=(q-t)/a$. If the floor is slack, $F_J$ is constant and $d_J$
is a line through the origin. In this case $d_J$ is an inverse **value**
coordinate, not the physical cost per actual start. In particular the
origin encodes an inactive requirement, not costless tasks. Use the original
dispatch to recover actual starts.

A useful second derivation sets $z=qx/S$ and $d=q/S$ for $q>0$.
With fixed-cart constraints $A_Jx\le b_J$, minimize $d$ subject to
$A_Jz\le d b_J$, $p^\top z=q$, $\mathbf1^\top z\le1$ and $z\ge0$.
This linear perspective shows directly that $d_J$ is convex and piecewise
linear on its attainable interval. Positive $q$ always needs $d>0$.
At $q=0$, take the raw optimum, equivalently the right limit of $q/d_J(q)$.

Different carts **compete** by $d(q)=\min_J d_J(q)$. The minimum of convex
functions need not be convex. Each pair of affine pieces has at most one
strict crossing in their overlap; identical pieces are ties. The finite
candidate set consists of their crossing points and original endpoints.
The [production algorithm](../../src/reprod_lab/planning/quality.py) merges
the envelopes directly. It compares supports at all price knots to prune
dominated purchase prefixes while reserving enough cash and plan slots for
the remaining families. This pruning is valid because, for fixed $J$,

$$
F_J(q)=\inf_{\lambda\ge0}\max_{(N,S)\in P_J}
      \{S+\lambda(S-qN)\}.
$$

With $t=\lambda/(1+\lambda)$ the inner expression is the support
$U_J(t)=\max_{P_J}(S-tN)$ divided by $1-t$. Supports are additive for
independently funded lanes and piecewise affine in $t$, so pointwise
dominance is checked at the union of their knots. Cash reserved for API
contributes the same per-dollar support to both sides. One must take the
infimum for each **fixed** purchase before maximizing over purchases.
Interchanging those operations permits rotations.

In [quality.csv](../../results/portfolio/quality.csv), use the row with
`q_lo < q <= q_hi` (first row also includes zero). For positive $q$, linearly
interpolate `d_lo` and `d_hi`, then divide $q$ by the result. At zero take
`passes_lo`. A row’s `passes_lo` denotes its **right limit**, whereas the
preceding row’s `passes_hi` is the attainable value at their shared boundary.
A cart that disappears immediately to the right can create a downward jump.
A listed cart is a maximizing witness; redundant unused subscriptions can
produce additional ties, especially for pooled credit near maximum quality.

## When the convex hull is implementable

Let $P=\bigcup_J P_J$. With one recurring purchase the attainable region
is $P$. With cart changes at renewal and a requirement on the **ratio of
cumulative expected totals**, it is the closure of time averages,
$\operatorname{conv}(P)$. Each period must still respect $b$ and its family
restrictions; this does not permit a $100 plan every fifth month on a $20
monthly cap. Conversely, if every period must separately satisfy $S\ge qN$,
mixing feasible periods cannot beat their best $F_b(q)$.

In the rotating case the upper edge intersecting $S=qN$ needs at most two
vertices, even though a general planar convex combination may need three.
Equivalently take the lower convex envelope of the fixed inverse curve,
using its attained endpoints. A right limit with a greater inverse cost at
the same $q$ cannot improve this hull. Inactive-floor segments lie on rays
from the origin; they add no useful physical endpoints. This explains the
[rotation implementation](../../src/reprod_lab/planning/rotation.py).

Let L and H be low- and high-quality phases with $p_L<q<p_H$, each
specified by $(N_i,S_i)$, $p_i=S_i/N_i$. The task fraction and time
fraction of L are different:

$$
u=\frac{p_H-q}{p_H-p_L},\qquad
w_L=\frac{u/N_L}{u/N_L+(1-u)/N_H}
=\frac{S_H-qN_H}{(S_H-qN_H)+(qN_L-S_L)}.
$$

The optimal output is $w_L S_L+(1-w_L)S_H$. Count API and subscription
spending within each phase **before** time weighting. At the $20, 67%
example the two endpoints are:

| Phase | Purchase, mode | $N$ | $S$ | Share of starts | Share of time |
|---|---|---:|---:|---:|---:|
| L | Plus, Astra 6.3 XHigh | 34.491190 | 22.994127 | 78% | 35.012749% |
| H | GOAT + Go, both Kimi K3.1 Pro max | 5.241243 | 3.573575 | 22% | 64.987251% |

This yields **10.37324** instead of **3.82266** successes/week. Under fixed
purchase or a separate requirement each month, reporting 10.37324 would
inflate output by 171.36%. Under the stated long-run rolling purchase
contract the very same gain is attainable as a limit. No representative
month buys fractions of either subscription.

### Reading the global comparisons

The [42-row summary](../../results/portfolio/quality_summary.csv) compares
fixed-rate optimization, the [SPI winner](../../results/portfolio/quality_spi.csv)
with its dispatch reoptimized and the best rotation. The shared-domain
retention minimum uses only floors feasible for both fixed purchases;
the full-domain version assigns zero retained delivery when the SPI
winner cannot serve the requested floor. At $20 on the terminal panel,
the first minimum is 91.66%, but the second is zero just above 66⅔%.
The supremum of rotating relative to fixed delivery is 5.89428× there,
on the **right** of 66⅔%; exactly at that floor both achieve 22.99413.
Fields with side = at use the attained endpoint; right uses its limit
from higher requirements.

On a joint affine interval the ratio of two positive throughputs is a
ratio of affine inverse costs and hence monotone or constant. Checking
all knots with the correct side is sufficient. The absolute gain is
different. If inverse costs are $d_r=a_r+b_rq$ and $d_f=a_f+b_fq$, the
gain derivative is $a_r/d_r^2-a_f/d_f^2$. For nonzero intercepts of
the same sign, also check any interior root of
$\sqrt{|a_r|}d_f-\sqrt{|a_f|}d_r=0$. If both intercepts vanish the gain
is constant. See the [summary calculation](../../src/reprod_lab/research/quality_summary.py).

### A prefix-safe renewal schedule

For $n$ equal-duration periods, use L in period $n$ exactly when
$\lfloor n w_L\rfloor-\lfloor(n-1)w_L\rfloor=1$, and H otherwise.
Each prefix has $k_n=\lfloor nw_L\rfloor$ L periods. Since L has negative
quality surplus and H positive, $k_n/n\le w_L$ ensures every prefix's
**expected total** passes divided by expected total starts is at least $q$.
Because the productive low-quality phase has $S_L>S_H$,

$$
0\le F_{\rm rot}(q)-\frac{k_n S_L+(n-k_n)S_H}{n}
=\frac{\{nw_L\}}{n}(S_L-S_H)<\frac{S_L-S_H}{n}.
$$

When the two outputs tie the difference is zero. In 12 equal cycles this
rule takes four Plus cycles and eight GOAT + Go cycles, averaging 10.04709
passes/week and 67.01982% expected pooled quality. It is an expectation
claim; actual pass rates fluctuate.

The schedule assumes renewability, stable pricing and eligibility, isolated
reset balances, and the same steady resource rate per phase. It assumes
switches have no downtime, lock-in, forfeited promotions, proration,
carryover penalty or transfer of a depleted weekly balance. If a month is
not an equal unit, use its actual duration and quota opportunities. For
rates that remain constant per unit time and known next duration $h_n$,
choose L only if cumulative L time plus $h_n$ stays at or below $w_L$ times
cumulative elapsed time **including** that period. Otherwise use H. The
cumulative deficit is less than the longest period by induction, so the
same proof uses $\max h_i/\sum h_i$ instead of $1/n$. When renewal changes
the rate itself (e.g. a loyalty benefit or inherited meter), phase state and
switch costs belong in the feasible set. The simple rotating result then
serves as a frictionless benchmark.

## What if only a fraction of the advertised passes materializes?

For either fixed or renewable purchasing, suppose all real pass probabilities
are $\alpha p_i$, $0<\alpha\le1$, and charges, exposure, time and availability
remain unchanged. Then every feasible point maps to $(N,\alpha S)$ and

$$
\boxed{F_{b,\alpha}(q)=\alpha F_b(q/\alpha)}.
$$

A floor above $\alpha p_{\max}$ has no positive solution. This is an exact
reparameterization: change the target before reading the curve, then scale
output. If instead each probability belongs to $[\alpha p_i,u_i]$, with
$u_i\le1$, and the uncertainty set contains the simultaneous lower vector,
the formula is also the exact **maximin** for a predetermined dispatch and
a floor required in every admissible state. For any nonnegative dispatch,
both total reward and surplus are componentwise increasing in $p_i$; the
same lower vector minimizes both simultaneously. The same worst-case value
holds even with perfect information after purchase because the lower vector
is feasible and its optimizer is safe throughout the box. Statistical
independence is unnecessary. Correlated errors excluding the all-low vector,
grade-dependent retry costs or a workload mix altered by routing require
their own optimization.

At $b=20$, $\alpha=0.9$, $q=60\%$, evaluate the nominal curve at $2/3$.
The fixed result is **20.69471** successes/week on Plus, compared with
47.22173 from simply multiplying the original 60% result by 0.9. Slightly
below 90% realization the Plus tier misses the floor; as $\alpha$ approaches
0.9 from below the fixed optimum approaches **3.51098** on B. The rotating
envelope avoids that particular discontinuity. Here $\alpha$ is a sensitivity
parameter, not a fitted generalization guarantee.

## Independent numerical reconstruction

The audit used only [market route records](../../results/market/rows.csv)
and [seat terms](../../results/tiers/levels.csv) to define the numerical
oracle. It matched the published plan-family and direct-API eligibility
filters, without using the production spectrum, optimizer or cart pruning
to derive expected values.

* For $10/$20/$40 on all six panels enumerate every legal family selection,
  including the empty cart. Build each lane polygon from the origin and the
  full-meter single-route vertices. If two different meters can bind,
  also intersect each pair of route columns at both full meters, retaining
  nonnegative feasible solutions. These exhaust basic feasible solutions
  for this snapshot (one common binding row, or two independent rows).
  Scale the direct-API polygon by residual dollars, form Cartesian sums of
  vertices and use a planar convex hull **inside each cart**. Intersect
  with the ray $S=qN$ and compare with feasible polygon vertices.
  Across 4,012 cart instances and 220,957 cart/threshold checks at published
  boundaries, midpoints and each cart's vertex ratios, the largest normalized
  difference at reported optima was below $6.22\times10^{-14}$.
* For $50/$100/$200/$500 solve the raw binary program above at zero and
  each published segment midpoint and upper endpoint, using SciPy HiGHS
  with requested relative MIP gap $10^{-11}$. Normalize each route by its
  standalone maximum starts and multiply the quality inequality by 1,000.
  The 962 comparisons on the 681-band release had maximum normalized error
  $2.011\times10^{-7}$, using $|\hat F-F|/\max(1,F)$. Numerical tolerances,
  particularly around tight quality ratios, remain distinct from the MIP gap.
* For rotation, hull all affordable polygons together only after pricing
  each separately. Evaluate every band midpoint, endpoint and immediately
  representable point to the right of each lower boundary plus 1,001 equally
  spaced targets per small-budget case, deduplicating coincident queries.
  All 18,636 values matched to normalized error below $1.13\times10^{-13}$.
  For 2,941 two-phase choices the first twelve schedule prefixes met both
  the expected-quality and finite-horizon loss bounds.

A numerical pitfall: near-coincident affine costs may produce a crossing
rounded exactly to an interval endpoint. The sign on the interior must
decide the winner. At `native` $200, $q=0.6833539826209911$, Pro 100 plus
GitHub Copilot Max can deliver **102.98378** passes/week on the measured
menu. Losing that segment to a rounded endpoint would report only 36.04432.
The original-constraint MILP and the independent geometric calculation
agree on the corrected value. The included [regressions](../../tests/planning/test_quality.py)
cover the quality-envelope contract.
