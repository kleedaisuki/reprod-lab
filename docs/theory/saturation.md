# Saturated subscription productivity from a leaderboard

2026-12-17 · reprod-lab 0.1.0 · Python 3.14.7 · [calculator](../../results/calculator.html) · [results and external checks](../experiments/saturation-results.md) · [implementation](../../src/reprod_lab/saturation.py) · [reproduce](../../README.md)

**Object of measurement:** the sustainable supply of useful work from one
subscription when a fresh task is always waiting. Demand, deadlines and
personal schedules are separate constraints. The earlier finite-week
[queue experiment](../experiments/experiments.md) is one operating slice.

> Desk rule: count how many attempts the plan buys on each setting,
> multiply by the **square** of the benchmark pass fraction and keep the
> largest row. This approximates a *specified reliability-adjusted capacity
> index*. The physical count of passes uses one power. When the loss from
> a failure is known, compare net work directly.

## 1. Three numbers per row

Use the same task distribution, harness, grading criterion and pricing basis.
For a row with success probability $p$, mean debit per attempt $c$ over **all**
outcomes and replenishable allowance $B$ if the whole plan ran that row, form

$$
N=B/c,\qquad S=Np,\qquad F=N-S.
$$

$N$ is potential starts per week, $S$ successes per week, $F$ failures per week.
For direct plan telemetry, if $n$ starts burn $d$ percentage points of a week,
$N=100n/d$. For multiple clocks in the same units, use the minimum of weekly
allowance, monthly allowance divided by 4.348125 and the usable short-window
flow. Aggregate busy-month burst limits separately. With model-dependent
allowances, use $a_i=c_i/B_i$ as a fraction of the **same** pool. Match token
classes and price schedules first. With different resource constraints,
$a_{ri}$ is the fraction of resource $r$ required by one job in mode $i$.
The [ledger](../sources/leaderboards.md) and [operating-clock analysis](saturated-clocks.md)
explain how the study handles these cases.

With iid new tasks, finite mean charges and costless continuation across
resets, the renewal-reward rate is $S=B\,E[Y]/E[C]$ even when the binary
grade $Y$ and the cost $C$ of one execution are correlated. This is a ratio
of totals. A board quoting $C_{\rm pass}=\sum C/\sum Y$ already charges for
failed calls. Then $S=B/C_{\rm pass}$ and the quick index is
$Bp/C_{\rm pass}$. Mean spend *among successful calls alone* lacks the cost
of failures. A partial-credit composite requires a utility for that credit;
the binary calibration below uses seven binary panels.

### The entire calculation on the input side

Put $d_i=c_i/B_i$ (the single-job share of a week) on the horizontal axis
and $p_i$ vertically. A random assignment of **jobs**, independent of the
next outcome, mixes both coordinates linearly. Include $(0,0)$ and take
the increasing upper concave envelope $P(d)$, flat after its highest hit
rate. A skipped opportunity has zero value and zero cost. For a common pool
one can do this with a pencil: start with the row of largest $p/d$; from
there take the largest positive remaining $\Delta p/\Delta d$ among rows
to the right, and repeat. On a slope tie use the farthest point. Equivalently
sort by cost, keep the best at equal cost and pop the middle point whenever
the next slope rises. The envelope contains attainable mixtures, including
points between nominal reasoning labels.

Denote the remaining convex-hull vertices **in increasing debit order** by
$(d_i,p_i)$, $i=1,\ldots,k$, with $(d_0,p_0)=(0,0)$. Write
$r_i=(p_i-p_{i-1})/(d_i-d_{i-1})$ and $r_{k+1}=0$. Then

$$
\boxed{\displaystyle
R=r_1,\qquad
I=\int_0^\infty P'(d)^2\,dd
=\sum_i\frac{(p_i-p_{i-1})^2}{d_i-d_{i-1}},\qquad
\alpha_i=\frac{r_i-r_{i+1}}{R}.}
$$

For common $B$, use observed dollar costs in the denominator of the sum
and multiply once by $B$. $R$ is physical throughput. $I$ is the reference
index. $\alpha_i$ is the fraction of tasks in the induced centroid policy.
The first term of $I$ is the row with highest **throughput**, which can
differ from the row with the highest one-line **index**. Do not square
successive changes on a noisy, unfiltered list: it rewards zigzags.

For several meters, $P(d)$ maximizes $p^Tw$ subject to
$w\ge0,\ \mathbf1^Tw\le1,\ Aw\le d\mathbf1$. Solve the resource projection
before drawing the curve: an individual policy with $d_i=\max_r a_{ri}$
is feasible, yet mixing policies that use different resources can do better.

![Costs, marginal return and index](../../results/baseline/figures/saturation-inputs.png)

## 2. Opportunity costs expose the geometry

Let $g$ be the net value saved by a success relative to the outside option,
$\ell$ the incremental loss on a failure, and $\lambda=\ell/g$. Include human
verification in these outcomes once. Inference already went into $c$. If
success saves 40 minutes and a failure adds 10 minutes, $\lambda=0.25$.
A possible weekly workload has utility $g(S-\lambda F)$.

Let $K$ be all attainable pairs $(N,S)$, including the origin. A single
pool gives the convex hull of the rows and zero: allocate spend shares to
them. Several resource pools give the linear projection
$(\mathbf1^T x,p^Tx)$ of $x\ge0,\ Ax\le\mathbf1$, where $x_i$ counts new
jobs assigned to policy $i$. A policy can itself contain a conditional retry:
$p_i$ then means eventual success and $a_{ri}$ is expected *total* debit per
new job. Measured joint outcomes matter for this transformation; see
[paired restarts](../experiments/paired-study.md).

The exact menu value when the relative failure cost is known is

$$
V(\lambda)=\max_{(N,S)\in K}\left[S-\lambda(N-S)\right].
$$

For one meter, evaluate each row and zero. Another coordinate is the
break-even success fraction $t=\lambda/(1+\lambda)$. With one unit for
a successful outcome and an external debit of $t$ on **every** start,

$$
U(t)=\max_{(N,S)\in K}(S-tN)=(1-t)V(t/(1-t)).
$$

This is a soft, economic price. A hard minimum success rate is a different
constraint: maximize $S$ subject to $S\ge qN$. It can require mixing rather
than choosing the setting with maximum $S-qN$. The [earlier derivation](policy-theory.md)
covers the hard-floor problem. With zero additional cost, and interchangeable
new work, maximizing $S$ is exactly the right mathematical answer. Penalizing
a low setting further requires a decision about value.

## 3. The marginal-yield spectrum

Starting at $(0,0)$ follow the **upper concave boundary** of $K$ up to the
leftmost maximizer of $S$. Number the vertices $j=1,\ldots,k$ in order of
increasing starts. Write

$$
w_j=N_j-N_{j-1},\qquad m_j=\frac{S_j-S_{j-1}}{w_j}.
$$

Then $1\ge m_1>\cdots>m_k>0$ after removing collinear points. A marginal
yield is a slope, not the success probability of the endpoint model: moving
toward more starts can require downgrading some existing work. The
horizontal coordinate is the **chosen production intensity**, not a cap on
incoming requests. Effort names and their spacing never enter.

![Concave frontier and its slope](../../results/baseline/figures/spectrum.png)

A useful canonical representation of a subscription is the weighted set
$\{(w_j,m_j)\}$. It contains exactly the information required by every
nonnegative failure price:

$$
R=\sum_j w_jm_j=\max S,\qquad
U(t)=\sum_j w_j(m_j-t)_+,\qquad
V(\lambda)=\sum_j w_j[m_j-\lambda(1-m_j)]_+ .
$$

Indeed each segment adds $w_j(m_j-t)$ to the support value. In decreasing
slope order take the positive prefix. Conversely the jumps in the derivative
of $U$ recover every width and its slope. The ordinary intercept construction
gives the switch prices $\lambda_j=m_j/(1-m_j)$ with infinity for $m_j=1$.
Every new mode that lies below the envelope, including a duplicate or an
arbitrary lottery over old modes, leaves all these values unchanged.

## 4. The index, the centroid and the price convention

### Why a square? Two representations, one rule

Let $W(n)$ maximize successes for an allowance of at most $n$ starts under
the full weekly resource constraints. Here $n$ is a dual production
coordinate swept over the entire range. The question has no exogenous
backlog cap. Substituting $x=nw$ gives

$$
W(n)=nP(1/n).
$$

Suppose the index adds local contributions of the form
horizontal width times a function $\phi$ of the marginal return. Require
the **same numerical rule** in the debit–probability and volume–success
representations, measuring time in a fixed base period, and normalize a
perfect one-job service to one. For a single setting of weekly share $d$
and probability $p$ the two values are $d\,\phi(p/d)$ and
$d^{-1}\phi(p)$. Equality for all $d>0$ with $p=1$ forces
$\phi(z)=z^2$ for every $z>0$. Flat segments must contribute zero.
This uniqueness statement depends on separability, representation
symmetry and normalization. Dropping symmetry permits other valuations.

Conversely the squared derivative actually works for a whole menu. With
$d=1/n$, the derivative on each smooth interval is
$W'(n)=P(d)-dP'(d)$. Change variables:

$$
\int_0^\infty W'(n)^2\,dn
=\int_0^\infty\left[P'(d)^2-\frac{d}{dd}
 \left(\frac{P(d)^2}{d}\right)\right]\,dd
=\int_0^\infty P'(d)^2\,dd.
$$

The boundary term vanishes: the finite menu is linear near zero and
bounded at infinity. Interior boundary terms telescope by continuity.
Thus integrating the squared marginal return (a one-dimensional
Dirichlet energy) commutes with the change of coordinates. The two
tables of per-edge contributions differ; their sums agree.

Define the standard reference index

$$
\boxed{I=2\int_0^1 U(t)\,dt
=\sum_j w_jm_j^2
=\sum_j\frac{(\Delta S_j)^2}{\Delta N_j}.}
$$

There are three ways to understand exactly the same number.

1. **Perfect-job equivalents.** A perfect service doing $n$ jobs has
   $U(t)=n(1-t)$, so the index returns $n$. The factor 2 fixes this unit.
   In particular the one-row rule is $H=Np^2$. The equivalent cost per
   perfect job on that scale is $c/p^2$.
2. **Equal weight on break-even probabilities.** Suppose a regime's $t$
   is known before dispatch and uniformly distributed over $[0,1]$. A segment
   is active for a fraction $m_j$ of this range. That adds $m_j\Delta S_j$
   to the average number of passed jobs. Therefore
   $E_t[S^*(t)]=I$ and $E_t[N^*(t)]=R$. This includes the option to abstain
   above the best achievable pass rate. It does not assume rerunning the
   job twice. Equivalently $I$ averages *net* work $V(\lambda)$ with density
   $2/(1+\lambda)^3$ on nonnegative losses. Neither weight is an observed
   distribution of users. Compare $V$ directly if the loss is known.
3. **A geometric centroid.** For the staircase $m(n)$ of marginal yields,
   the area under the steps is $R$. The vertical coordinate of its filled
   area's centroid is
   $\bar y=\int_0^\infty m(n)^2\,dn/(2R)$. Thus $I=2R\bar y$.
   The equivalent quality $p_{\rm eff}=I/R$ is a success-weighted mean of
   marginal yields and has an implementable mixed-policy interpretation
   below. An all-failure service has $R=I=0$ and no defined centroid.

The normalization uses a uniform integral of the **unnormalized** surplus
$U$, not a uniform integral of $V$ over failure odds. Different assumptions
are easy to test: $I_\gamma=\sum_j w_jm_j^\gamma$ for $\gamma>1$ equals
$\gamma(\gamma-1)\int_0^1 t^{\gamma-2}U(t)\,dt$. Setting $\gamma=1$
returns $R$. A break-even reservation price $b$ gives
$\sum_j w_j((m_j-b)_+/(1-b))^2$; this removes credit below $b$ and
renormalizes perfect service. A population with measured preferences should
use its own price law. In particular **an area under a hard-floor supply
curve** and this price integral coincide for one row, but price and floor
generally produce different policies and different areas for a menu.

### What must a new setting earn?

A ranking becomes independent of the buyer's preferences when one menu can
replace another: it matches every target throughput with at most as many
failures. To see the equivalence with dominance in $F(q)$, choose the
competitor's realized rate $q=S/N$, match its passes at that floor, and
scale down to the same $S$. The replacement uses at most $N$ starts.

For a new setting on a common pool, price the work it would displace.
With pass fraction $p$ and debit $d$, it increases surplus at price $t$
exactly when $p>t+dU(t)$. A strict win at one price improves SPI; a
strict win at every price supporting the incumbent's positive target
throughput improves that throughput. The dispatcher's service floor
and the entry threshold of a component are distinct. The
[matched calculation](../../paper/analysis/price_figures.py) holds
Terminal, Sol High on Plus and the 60% service floor fixed. Changing the
available Astra menu from 6.2 to 6.3 raises the pass rate required of the
same proposed route from 51.69% to 69.22%.

### What changes when the target is a quality floor?

**17 December 2026 · reprod-lab 0.2.0.** The paper's §3.5 and Appendices
C and I recover the exact difference. For cumulative passes $s(n)$ up to
$n$ starts, extend the curve flat after the first throughput maximum.
Let $m=s'$ and $Q=s/n$. A marginal increment $m(n)\,dn$ qualifies at price
$t$ for $t\le m(n)$ and under a pooled quality floor $q$ for $q\le Q(n)$.
Hence the two uniform sweeps return

$$
I=\int m^2\,dn,\qquad A_{\rm pool}=\int_0^1 F(q)\,dq=\int mQ\,dn.
$$

On an edge $s(n)=mn+b$ over $[l,r]$ the second integral adds
$mb\log(r/l)$ above SPI; use zero for the first edge. The ratio
$\beta=A_{\rm pool}/I-1$ measures what a dispatcher gains by spending the
quality surplus that the equal-number price policy leaves unused. When
$H=\max s(n)^2/n$ is the strongest standalone point, the sharp inequality
$(H/I)^2+\beta^2\le1$ gives a summary screen: a higher SPI than
$I+\sqrt{I^2-H^2}$ also wins on the pooled area. For two positive edges
the premium is at most 27.8465%; at fixed volume span it peaks when the
standalone scores tie.

The [reconstruction](../../paper/analysis/pooling.py) compares the closed
form with independent integration over quality. [All 27,178 menus](../../paper/data/pooling.csv)
include the area ratio, edge count, standalone fraction and knots. The
[sharp limits](../../paper/analysis/pooling_limits.py) recover both the
finite-step and fixed-range bounds. The table counts 26,519 positive menus
with 3,360 different shapes after removing a common price scale. The best
point screen alone decides 33,303 of 34,400 within-panel API model pairs
and 1,723 of 1,979 equal-fee subscription pairs on binary workloads.
If the team knows its actual price or floor, use that operating point
instead of either average.

### Why the multi-tier extension is pinned down

For any two genuinely independent credit pools facing a common price,
their attainable sets add in the Minkowski sense. Support values add.
Their marginal spectra therefore merge: pool all bands, sort decreasing
yields, and combine equal yields. If the pools share another binding
resource, include that resource before projecting instead.

Suppose a score is (i) invariant under agreement of all price decisions
in value, (ii) additive over independent credits, and (iii) equal to
$nf(p)$ on a single row of volume $n$. Any menu has exactly the support
curve of independent virtual rows of widths $w_j$ and yields $m_j$.
Consequently its only possible score is $\sum_j w_jf(m_j)$. This proves
uniqueness of the **extension**, given the single-row valuation; it
does not impose a universal $f$. Increasing convex $f$ with $f(0)=0$
preserves pointwise support dominance by the positive-part decomposition
$f(z)=f'_+(0)z+\int (z-t)_+\,df'(t)$. Quadratic credit is the case of
constant curvature. A larger menu can only improve its score; doubling
all replenishable budgets doubles it.

## 5. Turn the centroid into a policy

In the input view, the area under $P'$ is $p_{\max}$ and its centroid
height is $I/(2p_{\max})$. Exactly twice that height is the saturated
rate of a real policy. Take the slope drops $\alpha_i$ from Section 1.
They sum to one; summation by parts gives

$$
\sum_i\alpha_i d_i=\frac{\sum_i r_i\Delta d_i}{R}
=\frac{p_{\max}}{R},\qquad
\sum_i\alpha_i p_i=\frac{\sum_i r_i\Delta p_i}{R}=\frac{I}{R}.
$$

Hence the ratio of these coordinates is $I/p_{\max}$. Both centroids
refer to the same policy: twice the input height gives passes per active
week; twice the output height gives the pooled pass probability. With
multiple resources $I/p_{\max}$ is a feasible time-share rate. Further
scaling may be possible when different policies leave complementary slack.

**A decomposition with no weekly demand distribution.** Put mass
$\alpha_i$ at each endpoint debit $d_i$ and denote this random *per-job
credit share* by $D_c$. Its survival function on each segment is
$r_i/R$ by telescoping. For two independent draws from this induced mix,

$$
I=R^2 E[\min(D_c,D'_c)]=R\,p_{\max}\,(1-G_c),\qquad
G_c=\frac{E|D_c-D'_c|}{2E[D_c]}.
$$

This follows by integrating the squared survival function and using
$E[D_c]=p_{\max}/R$. The unattainable combination of the best throughput
and best reliability, $R\,p_{\max}$, is discounted by the Gini coefficient
of *centroid debit levels*. It measures separation of throughput and
quality within a menu, **not** week-to-week volatility or the spread of
individual token charges. The earlier finite-week statistic uses a
different random variable and answers a different question.

Let $m_{k+1}=0$. Vertex $j$ is optimal over a price interval of length
$a_j=m_j-m_{j+1}$. These intervals add to $m_1=p_{\max}$. Exclude idle
regimes, and spend a fraction $a_j/p_{\max}$ of active time in that
vertex's recipe. The fraction of **tasks** for recipe $j$ is
$N_j a_j/R$. For a single common pool time fractions are also budget
fractions. For multiple resources time-share entire feasible allocations.

By summation by parts $\sum_j N_j a_j=R$ and $\sum_j S_j a_j=I$. This
produces a realizable center with

$$
N_C=R/p_{\max},\quad S_C=I/p_{\max},\quad p_C=I/R.
$$

The centroid mixes exposed endpoints and may lie strictly below the
frontier. Preserve $p_C$ as a quality floor and optimize a second time to
recover free throughput. This often leaves just two adjacent policies.
Use $I$, not $S_C$, for the reference index: adding a very expensive,
higher-accuracy setting can increase $p_{\max}$ enough to **decrease**
$S_C$ despite expanding the feasible set. For a known price or a range of
prices, direct optimization or [robust commitment](saturated-choice.md)
is more specific.

**The mix is the normalized gradient.** With an unchanged efficient set,
in input order, differentiating the two terms adjacent to each vertex gives
$$
\frac{\partial I}{\partial p_i}=2(r_i-r_{i+1})=2R\alpha_i,\qquad
\frac{\partial I}{\partial d_i}=-(r_i^2-r_{i+1}^2).
$$
Thus the task shares say where a small *absolute* gain in pass probability
is worth the most. At the Plus example's fitted values, an extra percentage
point on low is locally worth about 1.51 index units, versus 0.07 on xhigh.
Large changes can move a previously inactive tier onto the frontier.

**Which measurement matters most?** Equivalently, in output order,
differentiating the same integral gives
$\partial I/\partial p_j=2N_j a_j$ and
$\partial I/\partial N_j=a_j(2p_j-m_j-m_{j+1})$ in endpoint coordinates.
The switching-boundary terms cancel because adjacent values tie.
The resulting elasticities sum to 2 for pass rates and 1 for volumes.
The [band output](../../results/baseline/saturation/saturation_bands.csv) reports these
sensitivities. They refer to independent endpoint perturbations; metering
changes shared across rows should be evaluated jointly. A segment's
quadratic contribution and its endpoint's local elasticity answer different
questions.

## 6. One line, two lines and an error certificate

For one pool let $H=\max_i N_ip_i^2$. If different meters bind, use
attainable policy vertices to define $H$ and retain the strongest single
physical row separately. On the full reference menus they agree. One row
is a lower bound because its positive surplus line lies below the envelope.

For a faster row $a$ and a more reliable row $b$ with $N_a>N_b$,
$p_a<p_b$ **and** $S_a>S_b$, both are exposed in their own two-row menu.
With $d_i=c_i/B_i=1/N_i$,

$$
\boxed{I_{ab}=N_bp_b^2+\frac{(S_a-S_b)^2}{N_a-N_b}
=N_ap_a^2+\frac{(p_b-p_a)^2}{d_b-d_a}.}
$$

If the rows lack this trade-off, keep the dominant row. The strongest
pair $H_2$ is the maximum over eligible pairs and singletons. An optimal
pair can always be chosen among the vertices: for either fixed partner, the
integral of a maximum of affine functions is convex in the other point's
coordinates, and replacing a point below the boundary cannot help. This
also follows by taking the upper hull first. One worked panel is
[here](../experiments/saturation-results.md). A pair means **two available choices**;
the weight of each depends on price, not on a 50:50 assumption.

**Sharp bound.** Order the efficient endpoint probabilities as
$0<p_1<\cdots<p_k$. Then

$$
H\le H_2\le I\le H\left(1+\sum_{i=1}^{k-1}
\frac{p_{i+1}-p_i}{p_{i+1}+p_i}\right)
\le H\left(1+\tfrac12\log\frac{p_k}{p_1}\right).
$$

Proof: replace each volume by $H/p_i^2$, which can only lift its positive
support. Adjacent slopes of this enlarged curve are
$p_ip_{i+1}/(p_i+p_{i+1})$, and each new band adds exactly
$H(p_{i+1}-p_i)/(p_{i+1}+p_i)$ to the highest-rate endpoint's initial
$H$. The last step is $\tanh(z/2)\le z/2$ with
$z=\log(p_{i+1}/p_i)$. Equal one-row scores attain the first upper bound.
For example six success probabilities doubling from .02 to .64 with
$N_i=1/p_i^2$ have $H=1$, $H_2<2$ and $I=8/3$. Thus a small two-row
error on current boards is an empirical finding, not a universal bound.

The [exact shortlist](../../results/baseline/saturation/saturation_shortlist.csv) maximizes the
same index along a $k$-vertex subsequence. In debit order the dynamic
program initializes $L_1(j)=p_j^2/d_j$, then uses
$L_k(j)=\max_{i<j}\{L_{k-1}(i)+(p_j-p_i)^2/(d_j-d_i)\}$.
Take the best terminal vertex and reconstruct the path. With $h$ efficient
rows a direct scan costs $O(kh^2)$ scalar transitions. The
[Monge implementation](../planning/sparse-spi.md) uses monotone predecessors to
reduce this to $O(kh\log(h+1))$ after hull construction. Merging adjacent
bands loses the width times their width-weighted variance; omitting the
tail loses its remaining quadratic mass. This explains why two well-spaced
choices work well on many menus. For capped model identities, or to protect
the worst performance over every failure price and quality floor, use the
[fixed-menu algorithms](../planning/sparse-spi.md) and [priced shelf results](../../results/market/sparse.csv).

## 7. Ecology of the measurement

The index is conditional on a job population and a charging system. A
board's score and cost alone do not identify counterfactual human hours,
failure damage, heterogeneous task values, routing based on task features,
or what a second model can rescue after a failure. The [empirical study of
task credit](saturated-work.md) measures one alternative valuation from
difficulty ranks. The [renewal check](saturated-clocks.md) treats partial
debits and interruption. The [matched-meter check](../sources/end-to-end-evidence.md)
tests the exchange rate itself.

This construction combines ideas from [renewal rewards](https://ocw.mit.edu/courses/6-262-discrete-stochastic-processes-spring-2011/resources/lecture-11-renewals-strong-law-and-rewards/),
[threshold odds and net benefit](https://journals.sagepub.com/doi/10.1177/0272989X06295361),
[optimal cost curves and threshold choice](https://jmlr.org/papers/v13/hernandez-orallo12a.html)
and [cost-aware agent evaluation](https://arxiv.org/abs/2407.01502).
The additional structure here is that *the number of opportunities changes
with the selected mode*. Agent engineering similarly distinguishes
[trajectory, task and grade](https://www.anthropic.com/research/demystifying-evals-for-ai-agents).
[Actual releases](https://www.nber.org/papers/w35275) and [time-saved
estimation](https://metr.org/notes/2026-02-17-exploratory-transcript-analysis-for-estimating-time-savings-from-coding-agents/)
require additional evidence about the downstream production process.
