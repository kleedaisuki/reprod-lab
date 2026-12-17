# What the area, centroid and mixed policy each measure

2026-12-17 · reprod-lab 0.1.0 · analytic companion. All numbers in the worked
example are constructed; the unit of quota is arbitrary.

**Decision.** Report the curve of weekly successful tasks against the acceptable
failure burden. Its area answers a specified population question; its centroid
describes the shape. A task router and a retry policy need more information
than a table of mean costs and pass rates.

## 1. One opportunity, one unit of credit

Each incoming task is worth one if correctly resolved, zero otherwise. For
effort level $i$, let $p_i$ be the success probability and $c_i>0$ the **mean
cost over all starts**, including failures, on the same task population. Match
the cost unit to spendable weekly quota $B$. A plan metering cached input or
specific models differently from API prices needs its own $c_i$. A reported
cost *per success*, defined as total spend divided by successes, already
estimates $c_i/p_i$. Multiplying its reciprocal by $p_i$ charges failure twice.

For a fixed policy on independent, identically distributed (cost, reward) pairs
with finite means, cumulative reward divided by spend approaches $p/c$ by the
law of large numbers. Cost and reward **within** a pair may be dependent.
$R=Bp/c$ is a long-run rate scaled to a week, not an exact expectation for a
week with a hard reset. This is the [renewal-reward model](https://ocw.mit.edu/courses/6-262-discrete-stochastic-processes-spring-2011/resources/lecture-11-renewals-strong-law-and-rewards/).

For example, count a prefix up to, but excluding, the first item $\tau$ that
would exceed $B$. Write $O=\sum_{j\le\tau} C_j-B$ for the overshoot and $Y_j$
for success. Since starting item $j$ depends only on preceding items,
$E\sum_{j\le\tau}Y_j=p E\tau$ and similarly for cost. Thus

$$
E\sum_{j<\tau} Y_j = Bp/c + p E[O]/c - E[Y_\tau].
$$

Constant costs give $p\lfloor B/c\rfloor$. Variable costs require their joint
distribution with success and the actual stopping rule. Several small windows
can accumulate several boundary effects even over many weeks.

## 2. Interpolate the quantities that add

A blind policy assigns task fractions $w_i$ before seeing the task. Put
$\bar c=\sum w_i c_i$ and $\bar p=\sum w_i p_i$. The following three coordinate
systems are equivalent when their denominators are positive.

| What the weight counts | Weight of level $i$ | Coordinates that mix linearly |
|---|---:|---|
| Started tasks | $w_i$ | $(c_i,p_i)$ |
| Spent quota | $w_i c_i/\bar c$ | (starts/week, successes/week) $=(B/c_i,Bp_i/c_i)$ |
| Delivered successes | $w_i p_i/\bar p$ | (failures/success, quota/success) $=((1-p_i)/p_i,c_i/p_i)$ |

A zero-success option consumes resources and can be dropped when maximizing
successes subject to a minimum success rate. With only a quota, the second row
implies $B\bar p/\bar c\le\max_i R_i$: mixing can never beat the best pure
throughput. The third row exposes the human meaning of $p\ge q$: at most
$(1-q)/q$ failures per success, e.g. one failure per four successes at $q=0.8$.
This is a ratio across starts, not a promise for every task.

For two tiers, let $x$ be the fraction of tasks using the second. Interpolating
weekly successes **against success probability** gives the chord
$L=(1-x)R_1+xR_2$. Direct subtraction gives its exact bias:

$$
L-\frac{B\bar p}{\bar c}
=\frac{x(1-x)(c_2-c_1)(R_1-R_2)}{\bar c}.
$$

The chord is optimistic when additional reliability costs more and reduces
throughput. A smoother spline does not repair the denominator. Interpolation
in a nominal low/medium/high index additionally assumes a spacing and a
distribution over settings. If a policy really chooses tasks uniformly in a
continuous effort coordinate $t$, its throughput is
$B\int p(t)\,dt/\int c(t)\,dt$. Averaging $Bp(t)/c(t)$ instead corresponds to
equal **quota** per interval.

## 3. Balance quality without inventing an effort scale

For a known minimum mean success rate $q$, let

$$
F(q)=\max_{w_i\ge0,\ \sum_i w_i=1,\ \bar p\ge q} B\bar p/\bar c,
$$

using zero delivery when infeasible and marking this as infeasible in decisions.
In quota-share coordinates the constraint is successes $\ge q$ times starts.
Intersecting the simplex with this one half-space leaves vertices at feasible
pure tiers and cuts of edges. A linear objective attains its maximum at one of
them. Thus evaluate pure choices and all pairs $p_i<q<p_j$ at high-tier task
fraction $(q-p_i)/(p_j-p_i)$. A dominated tier or an exact duplicate leaves
$F$ unchanged. To see the former, in the third row of the table replace a
dominated point by one using weakly less quota and incurring weakly fewer
failures per success.

For analytic integration, use the lower convex hull of cost against probability.
Throughput on each edge $c=a+bq$ has derivative $Ba/(a+bq)^2$. As the slopes
$b$ increase along this hull, intercepts $a$ weakly decrease (adjacent edges
meet at nonnegative $q$). Therefore $F$ is flat up to the rightmost best-rate
tier, then follows the declining edges and drops to zero beyond the highest
success rate. On a declining edge $[l,u]$:

$$
\int_l^u F(q)\,dq =
B\left[\frac{u-l}{b}
-\frac{a}{b^2}\log\frac{a+bu}{a+bl}\right].
$$

Integrate a constant-cost edge directly as $B(u^2-l^2)/(2a)$ if needed. For
small relative cost differences, quadrature on each smooth segment avoids
cancellation. Keep the final jump separate; connecting it to $(1,0)$ invents
capability.

### The timing of the decision changes the score

Let $G$ be the CDF of a workload's required mean success rate $Q$; suppose
weeks below threshold receive zero credit and the workload distribution and
quota are otherwise fixed.

* **Threshold known before choosing the weekly policy:**
  $A_G=E[F(Q)]$. For uniform $Q$ on $[0,1]$ this is the area of the region
  dominated by attainable (reliability, throughput) points relative to $(0,0)$,
  a [hypervolume indicator](https://sop.tik.ee.ethz.ch/publicationListFiles/zbt2007a.pdf).
  Two plans rank in the same weak order for *every* $G$ exactly when their
  curves have that pointwise order: a point mass tests any single threshold.
  At a specified $q$, two positive unit-quota rates $f_A,f_B$ break even when
  $B_A/B_B=f_B(q)/f_A(q)$. This comparison can survive uncertain quota data.
* **One fixed policy chosen before learning the threshold:**
  $\max_w B\bar p\,G(\bar p)/\bar c\le A_G$. For uniform $Q$ this becomes
  $\max_i Bp_i^2/c_i$. Indeed for every $\alpha\ge1$, convexity gives
  $\bar p^\alpha\le\sum_i w_i p_i^\alpha\le\bar c\max_i p_i^\alpha/c_i$.
  Hence tuning an exponent on a fixed score cannot by itself justify mixing.
* **Uniform tolerance of failures instead:** if the acceptable failures per
  success $U$ is uniform on $[0,r]$, $r>0$, then $Q=1/(1+U)$ and
  $pG(p)=[p-(1-p)/r]_+$, where $[v]_+=\max(v,0)$. For a fixed policy this is
  exactly a penalty of $1/r$ success-equivalents per failure with an option to
  abstain. For policies chosen after seeing $Q$, integrate $F(q)/(r q^2)$
  from $1/(1+r)$ to $1$. These two notions of “uniform” encode different users.

For the uniform area $A>0$, the geometric centroid **under** $F$ is
$(\int q F(q)\,dq/A,\ \int F(q)^2\,dq/(2A))$. Its first coordinate is the
average *required* rate weighted by deliveries, not the achieved rate. Its
second is the mean height of points in the filled region, not mean deliveries.

### A single two-tier counterexample

Take $B=100$, $(p_1,c_1)=(0.5,1)$, $(p_2,c_2)=(0.9,3)$. Pure rates are 50
and 30 successes/week. For $q=0.7$ equal **task** shares use 25% and 75% of
quota, delivering 35 against the chord's 40. The exact curve is 50 through
$q=0.5$, then $20+30/(5q-1.5)$ through $0.9$, then zero.

| Decision | Expected credited successes/week under uniform $Q$ |
|---|---:|
| Fix one policy before learning $Q$ | 27 |
| Choose one tier after learning $Q$ | 37 |
| Choose a mix after learning $Q$ | $33+6\log 3\approx39.592$ |

The second minus first row measures timing, the third minus second measures
mixing. With only the cheap tier the area is 25 and centroid is $(0.25,25)$.
Adding the stronger tier increases area to 39.592 yet moves the centroid to
$(0.410,22.652)$: the vertical score *falls* as capability expands.

## 4. Two other mechanisms that can make stronger effort worthwhile

**Review capacity.** For expected weekly starts $n_i\ge0$, review minutes
$h_i$ per start and capacity $H$, maximize $\sum n_i p_i$ subject to
$\sum n_i c_i\le B$, $\sum n_i h_i\le H$ and, if desired,
$\sum n_i(p_i-q)\ge0$. This is a fluid linear program; review time can include
extra minutes on failure. In the example, with 50 review slots, one per start,
and no quality floor, pure choices yield 25 and 30. Starting 25 tasks at each
tier yields 35. This is optimal since $p_i=0.2 c_i+0.3$ for both tiers, so
the two bounds imply at most $0.2(100)+0.3(50)=35$. A separate time budget
and a penalty measured in success-equivalents capture different constraints.

**Information before choosing effort.** Let $Z$ be an observable signal costing
$\kappa$ per task, $p_i(Z),c_i(Z)$ the corresponding conditional means and
$\rho=\max_i p_i/c_i$ the unconditional best rate. Under one quota an informed
router can strictly beat that baseline exactly when

$$
E_Z\max_i\{p_i(Z)-\rho c_i(Z)\}>\rho\kappa.
$$

Proof: subtract $\rho$ times expected spend from the expected reward of any
router, then maximize pointwise. With two tiers and tier 1 best unconditionally,
the left side equals $E[(\Delta p(Z)-\rho\Delta c(Z))_+]$, with increments
from tier 1 to 2. Predict the **incremental value of upgrading**, not difficulty
alone. This criterion tests the existence of improvement; maximizing the rate
itself requires adjusting the reference rate until equality. The information
must be available before choosing. Evaluate a learned router on held-out tasks,
charge for its signal, and compare with a budget-matched blind mix.
[Dekoninck et al.](https://arxiv.org/abs/2410.10347) analyze routing versus
cascading; [Moslem et al.](https://arxiv.org/abs/2606.27457v3) empirically
compare to random splits and show how the chosen cost unit changes routing.

## 5. Why retry performance is only partially identified

Take a fresh task with latent per-attempt success probability $\Theta$ and
$E\Theta=p$. Given that task, attempts are independent restarts, each costs
$c$, and a perfect verifier stops on success or at $K$ attempts. Put
$g_K(\theta)=\sum_{j=0}^{K-1}(1-\theta)^j$. Per new task, expected starts are
$E[g_K]$ and probability of resolution is $E[\Theta g_K]$. The long-run
throughput of **distinct resolved tasks** obeys sharp bounds:

$$
\frac{B}{c}\frac{p}{K-(K-1)p}
\ \le\ T_K=\frac{B}{c}\frac{E[\Theta g_K]}{E[g_K]}
\ \le\ \frac{B}{c}p.
$$

For the lower bound, $\Theta g_K\ge\Theta$ and
$g_K\le 1+(K-1)(1-\Theta)$. Tasks that always succeed or always fail attain
it. For the upper bound, $g_K$ decreases in $\Theta$, hence their covariance
is nonpositive; homogeneous tasks attain equality. For $K=2$,
$T_2=(B/c)(p-\operatorname{Var}(\Theta)/(2-p))$. More generally adding the
next attempt weights tasks by $(1-\Theta)^K$, selecting harder tasks than
each earlier attempt: successive attempt-specific success rates decrease by
the same covariance argument. Thus coverage rises weakly while throughput
falls weakly. With unlimited retries, positive $\Theta$ almost surely and
finite $E[1/\Theta]$, the rate is $(B/c)/E[1/\Theta]$, a harmonic mean.
Feedback, changing state, selective verification or variable costs require
their own policy estimates.

For a first tier followed by a second on failure, let $Y_1,Y_2$ be binary
potential outcomes of fresh runs on the same task, and $C_2$ the potential
second cost. Under a perfect verifier,

$$
p_{12}=p_1+(1-p_1)p_2-\operatorname{Cov}(Y_1,Y_2),\qquad
c_{12}=c_1+(1-p_1)c_2-\operatorname{Cov}(Y_1,C_2).
$$

These are expansions of $Y_1+(1-Y_1)Y_2$ and $C_1+(1-Y_1)C_2$. Marginals
alone permit every union probability between $\max(p_1,p_2)$ and
$\min(1,p_1+p_2)$ by nesting or separating successes. At fixed second cost,
both endpoints give attainable throughput bounds after multiplying by
$B/[c_1+(1-p_1)c_2]$. With variable cost, measure cost on the failed subset.
A second run that edits the first answer is a different intervention.

With paired logs, estimate both expressions on the same tasks and resample
task IDs jointly across tiers; distinguish task variation from repeated-run
noise. With $n$ exchangeable independent restarts conditional on a task and
$s$ passes, the chance of at least one pass among $k\le n$ random draws
without replacement is $1-\binom{n-s}{k}/\binom nk$. Use these per-task
estimates for coverage and the sum of no-pass probabilities for $k=0,\ldots,K-1$
for expected starts, then take the ratio of the two aggregate means. See
[Chen et al.](https://arxiv.org/abs/2107.03374) for pass@k,
[Anthropic's engineering guide](https://www.anthropic.com/research/demystifying-evals-for-ai-agents)
for repeated trials and grading, and [Milletarì and Kundu](https://arxiv.org/abs/2611.19614)
for hierarchical uncertainty.

## 6. A centroid with an interpretation in completed work

Changing what is integrated can remove the arbitrary distance between effort
labels. Fix a plan, a deployable policy and a population of weeks. Let $Y$
count unique jobs accepted before the weekly deadline. Draw unit-wide
rectangles over $[k-1,k)$ with height $s_k=\Pr(Y\ge k)$ for $k=1,\ldots,D$.
This is the survival curve of delivered volume, expressed as service targets.
The [implementation](../../src/reprod_lab/simulation/service.py) works on either the
[replayed distribution](../../results/baseline/replay/service.csv) or actual account weeks.
Deadlines and review standards precede the calculation.

For positive area, the geometric centroid of the filled region satisfies

$$
A=\sum_k s_k=E[Y],\quad
\bar x=\frac{\sum_k(k-\tfrac12)s_k}{A}=\frac{E[Y^2]}{2E[Y]},\quad
\bar y=\frac{\sum_k s_k^2}{2A}.
$$

The identities follow by summing $1$ and $2k-1$ up to the realized count.
The horizontal coordinate is **size-biased**: $2\bar x=E[Y]+\mathrm{Var}(Y)/E[Y]$.
It rewards volatility at a fixed mean. The vertical coordinate is about
consistency. Multiply twice its height by the area to recover jobs per week:

$$
R_2=2A\bar y=\sum_k s_k^2=E[\min(Y_1,Y_2)]
= E[Y]-\tfrac12 E|Y_1-Y_2|=E[Y]\,(1-G).
$$

Here $Y_1,Y_2$ are independent draws with replacement from the same
distribution. $G$ is its population Gini coefficient. The joint chance
that both reach $k$ is $s_k^2$; $\min(a,b)=(a+b-|a-b|)/2$ supplies the
second identity. Zero production has zero area and $R_2=0$; no centroid or
relative Gini is assigned. The survival–Gini link also occurs in other
domains: see [Aburto et al., Eq. 6](https://doi.org/10.1073/pnas.1915884117).
The interpretation as the lower of two independently sampled subscription
weeks is the application here. More generally, $R_m=\sum_k s_k^m$ describes
the minimum across $m$ independent draws. Choosing $m$ expresses a preference,
not an objectively correct penalty.

**A decision before a score.** For any nondecreasing value function $u$,
$E[u(Y)]-u(0)=\sum_k (u(k)-u(k-1))s_k$. A buyer who needs $K$ successes
uses $s_K$ for an all-or-nothing target, or $\sum_{k\le K}s_k$ for expected
production capped at $K$. Expected missing jobs are $K-\sum_{k\le K}s_k$,
including zero loss on good weeks. If one curve is everywhere higher,
every such valuation weakly prefers it on output. This is first-order
stochastic dominance of the stated distributions; subscription fees remain
separate. If they cross, a target can be more informative than a scalar.
The [cost table](../../results/baseline/replay/service_cost.csv) minimizes the monthly fee within
each currency subject to $s_K\ge\alpha$ for a fixed decision rule. It keeps
all price ties and empty feasible sets. This parallels the use of multiple
[service-level objectives](https://sre.google/sre-book/service-level-objectives/).

**A repeated schedule is different from independent sampling.** For consecutive
weeks the right sum is $\sum_k\Pr(Y_t\ge k,Y_{t+1}\ge k)$. In the
[calendar experiment](../../src/reprod_lab/simulation/variants.py), a renewal period
of length $L$ contributes $L-1$ observed internal pairs and one cross-renewal
pair. Weight months by their stated probabilities. Compute the boundary
term as the dot product of the mixture's last- and first-week tails under
independently renewed months, then divide the combined expected total by
$E[L]$. This samples a pair uniformly in calendar time. In actual weekly
logs, take the empirical minimum across observed adjacent weeks, skipping
gaps. No independence or billing-phase assumption is needed then.
