# What does the next tier actually buy?

2026-12-17 · Python 3.14 · [tier explorer](../../results/tiers/index.html) · [matched prices](../../src/reprod_lab/market/tiers.py) · [upgrade solver](../../src/reprod_lab/market/tier_effects.py) · [source ledger](../../results/tiers/evidence.csv)

A subscription has at least three economically distinct advantages: paying
less for the **same execution**, giving access to **different executions**,
and producing more than **the alternative use of the money**. The first
can be large while the third is negative. At a fixed budget the actual
upgrade decision compares a premium seat with the existing seat **plus
the price difference spent on the direct API**. A quality requirement can
reverse that decision again.

The examples use the [AA Terminal-Bench 4.1 workload](https://artificialanalysis.ai/evaluations/terminalbench-4-1)
unless marked otherwise. Hold the harness, task population, effort,
success frequency and token trajectory fixed across quotes. The supply
model has an unlimited stream of independent new work, enough execution
capacity, sustainable long-run clocks and the base off-peak schedule.
These are price counterfactuals, conditional on equivalent execution and
client eligibility. Compare different workloads using the
[matched-panel study](../experiments/spi-properties.md).

## 1. Three denominators for one seat

Write $P$ for the monthly recurring fee in USD, $W=365.2425/84=4.348125$
weeks per month, and $d_i$ for the fraction of a week used by one start
of setting $i$ on a seat dedicated to it. In a multi-clock plan this is
the largest applicable **normalized** debit. For a direct API price
$c_i$ per attempt (failures included), the same-setting purchasing power is

$$
G_i=\frac{1/d_i}{P/(Wc_i)}=\frac{Wc_i}{P d_i}.
$$

That is also the ratio of weekly pass rates and single-setting SPI for
positive success probability $p_i$: both comparisons cancel the same
factor, respectively $p_i$ or $p_i^2$. At zero success the start-price
comparison still exists. $1-1/G_i$ is the effective discount relative to
the quoted API at full use; it says nothing about supplier cost. If the
monthly balance $M_i$ and gateway price $c_{G,i}$ bind, this reduces to
$(M_i/P)(c_i/c_{G,i})$. A headline credit multiplier measures only the
first factor.

For a **menu**, let $I_s(B)$ be [weekly SPI](../theory/saturation.md)
from one seat restricted to settings $B$, and $I_a(B)$ weekly SPI from
USD 20 per month of direct API spend on $B$. Each side reoptimizes over
the permitted actions using their resource vectors. With seat choices
$S$, all direct choices $A$ and intersection $C=S\cap A$, positive common
indices give the exact decomposition

$$
\underbrace{\frac{20 I_s(S)}{P I_a(A)}}_{G_{\rm all}}=
\underbrace{\frac{I_s(S)}{I_s(C)}}_{\text{seat-only access}}
\underbrace{\frac{20 I_s(C)}{P I_a(C)}}_{G_{\rm same}}
\underbrace{\frac{I_a(C)}{I_a(A)}}_{\text{API alternatives}}.
$$

The outer factors are respectively at least and at most one by inclusion.
The middle one isolates repricing **on a common opportunity set**. It can
still include a switch between efforts. A proportional thinning of all
seat capacities to fraction $u$ multiplies $G_{\rm all}$ by $u$, so the
utilization required for parity is $1/G_{\rm all}$. A value above one
means even full use trails the unrestricted API on this objective.

| Seat | Common choices | Seat-only access | Same-menu gain | API alternatives | Gain vs all API | Utilization for parity |
|---|---:|---:|---:|---:|---:|---:|
| ChatGPT Plus | 43 | 1.000 | 19.678 | 0.2521 | 4.961 | 20.2% |
| OpenCode Go | 42 | 1.000 | 6.000 | 0.9990 | 5.994 | 16.7% |
| GitHub Copilot Pro+ | 90 | 1.000 | 1.795 | 0.2522 | 0.453 | 220.9% |
| GLM Coding Lite | 6 | 1.000 | 5.608 | 0.0594 | 0.333 | 300.3% |

For GLM Coding Lite all six common choices have direct list quotes.
The direct comparison menu's SPI at USD 20 rises from 0.575 on those six
to 9.681 on the full market. A buyer committed to GLM and a buyer free
to switch providers can rationally make opposite purchases. The market
denominator is especially sensitive to Ember eligibility and cache pricing;
see [cache replays](../../results/market/cache.csv) and
[conditional menus](../../results/market/conditional.csv).

**Where to read the values.** In [levels.csv](../../results/tiers/levels.csv),
`scope` is `effort`, `model` or `plan`; `api_same_gain` uses the matched
scope and `api_all_gain` always uses the unrestricted direct API on that
panel. `spi20` is a value comparison, while `spi` is the supplied weekly
index of a whole seat. In [economics.csv](../../results/market/economics.csv)
the three factors are `access_seat`, `price_on_common` and `access_api`.
There, selecting model scope also restricts the API denominator to that
model. Check `api_proxy_count` and [price methods](../pricing/api-rates.md):
some direct estimates transfer the benchmark bill. Hosted, retired and
board-only prices have separate ledgers. Missing common support leaves
the corresponding ratio undefined.

## 2. Meter changes and access changes between tiers

Compare a high tier $H$ and a low tier $L$ on the same panel and billing
unit. Let $C$ now be their shared settings and $I_j$ the full index of
tier $j$. Two decompositions in [upgrades.csv](../../results/tiers/upgrades.csv)
answer different questions:

$$
\frac{I_H/P_H}{I_L/P_L}=
\underbrace{\frac{I_H(C)/P_H}{I_L(C)/P_L}}_{\text{common unit ratio}}
\underbrace{\frac{I_H/I_H(C)}{I_L/I_L(C)}}_{\text{access factor}},
$$

$$
I_H-I_L=\big[I_H(C)-I_L(C)\big]
 +\big[I_H-I_H(C)\big]-\big[I_L-I_L(C)\big].
$$

The second identity measures the change on common rows, additional
opportunities on the high tier and opportunities lost on leaving the
lower tier. It works even when a denominator vanishes. An access factor
of one can mean that the extra settings lie below the efficient frontier;
it does not assert identical menus.

* [GitHub Copilot](https://docs.github.com/en/copilot/get-started/plans)
  Pro → Pro+ changes the monthly fee from USD 10 to 39. With the quoted
  flex allotments, output per dollar on the 38 common settings rises
  1.197×. Access contributes another 1.112×, giving 1.330× in total.
  The weekly SPI increment is 6.898: 6.040 from shared rows and 0.858
  from additional choices. See the [flex sensitivity](tier-aggregators.md).
* Devin Pro → Max is a sign reversal: the 14 common settings deliver
  **0.683×** per dollar, yet the complete menu delivers **2.117×**.
  The access factor is 3.100×. This is a
  [projected Max allowance](../pricing/subscription-expansion.md);
  the decomposition is exact conditional on that projection.

### The strongest possible one-number tier multiplier

For each common setting compute
$r_i=(d_{L,i}/d_{H,i})(P_L/P_H)$. This is $G_{H,i}/G_{L,i}$ whenever
both direct comparisons exist; the API rate cancels. Set
$a=\min r_i$, $b=\max r_i$. A universal per-dollar multiplier $m$ incurs
worst multiplicative error $\max(m/a,b/m)$, since each $r_i$ lies between
the extrema and both are realized. Equalizing the two terms gives

$$
m^*=\sqrt{ab},\qquad E^*=\sqrt{b/a}.
$$

Thus even an optimally chosen scalar can be a poor substitute for a rate
card. For a common menu with one shared pool per plan, every normalized
support value, hence the integrated ratio, lies between $a$ and $b$:
at each price each positive candidate scales within those bounds, so
the maximum does too. With several distinct constraints, equal standalone
debits can conceal different opportunities to combine settings. Rebuild
the resource projection in that case.

| Tier pair | Matched panel × model × effort rows | Per-dollar range | Best scalar | Worst error factor |
|---|---:|---:|---:|---:|
| OpenCode Go → Go Plus | 581 | 0.500–1.000 | 0.707 | 1.414 |
| Command Code Go → GOAT | 780 | 0.250–1.667 | 0.645 | 2.582 |
| ChatGPT Plus → Pro 100 | 316 | 1.874–3.298 | 2.486 | 1.327 |
| ChatGPT Pro 200 → Pro 500 | 316 | 0.960–1.034 | 0.996 | 1.038 |

These are extrema of the [priced schedules](../../results/tiers/interactions.csv),
including projected meters, rather than a sampling confidence interval.
The latter two use [Codex transfers](tier-openai.md); for example, on
6.3 Astra Low the modeled gain against the same direct job is
23.22× / 43.52× / 43.52× / 41.79× on Plus / Pro 100 / 200 / 500.
A constant ratio induced by a projection is an assumption. Compare the
[Claude](tier-claude.md) and [Google](tier-google.md) account evidence and
[alternative calibrations](../../results/tiers/scenarios.csv) separately.

The [OpenCode menu](https://opencode.ai/inference/go/v1/models) provides
a particularly clean example. For a [fourfold fee](https://opencode.ai/docs/console/go/),
5 of 27 paid chat routes double capacity, 5 triple and 17 quadruple it.
The 581 measured matches above repeat some routes across workloads.
The AA terminal menu's integrated ratio per dollar is **0.9991** even
though individual settings lose as much as half their value. At a 60%
minimum mean pass rate, whole-seat passes rise from 3.600 to 7.329,
just **2.036×**. The mix needs a high-success Kimi route whose quota only
doubles; Ember's quota quadruples. See [the metering details](tier-aggregators.md).

## 3. Spend the difference on API calls or upgrade?

Let $\Delta=P_H-P_L>0$ and $A$ be the full direct menu. Put
$k=\Delta/20$. With independent resources the feasible pairs of weekly
starts and passes for the cash alternative form the Minkowski sum
$K_L+k K_A$. For $U_j(t)=\max_{(N,S)\in K_j}(S-tN)$, optimizing a sum
over independently attainable pairs gives

$$
U_{\rm cash}(t)=U_L(t)+k U_A(t),\qquad
I_{\rm cash}=2\int_0^1 U_{\rm cash}(t)\,dt=I_L+kI_A.
$$

This is [support-function additivity](https://www.math.ucdavis.edu/~deloera/TEACHING/MATH114/convexitythylarge.pdf#page=36).
Consequently `incremental_vs_api` is $(I_H-I_L)/(kI_A)$; above one the
upgrade wins on SPI. Its reciprocal, when positive, is the fraction of
the **increment** required for parity if the full low-tier capacity is
retained and only the extra output is thinned proportionally. It differs
from the full-seat utilization threshold in Section 1. A fixed failure cost
$\lambda$ in units of a success instead compares support at
$t=\lambda/(1+\lambda)$. Split at every slope of the three frontiers and
every zero of the affine difference between successive slopes.

### A mean quality floor is a joint constraint

At required mean $q$, maximize $\sum_i p_i x_i$ over feasible weekly
starts $x_i\ge0$ subject to $\sum_i(p_i-q)x_i\ge0$. If one aggregate
quality target applies, a higher-quality pool can compensate for a
lower-quality pool. Imposing the same target separately on each pool
solves a stricter problem.

For the pooled solution, merge all positive marginal-pass bands from the
independent frontiers, in descending slope order, multiplying API widths
by $k$. An exchange of equal start volumes always favors the larger
available slope, and within each frontier the slopes already decrease.
At cumulative endpoint $(N,S)$ record $(p,d)=(S/N,1/N)$. On a straight
edge $S=mN+b$, so $p=m+bd$: the inverse cost $d(q)$ is piecewise affine.
From zero to the mean of the maximum-throughput point extend the curve
with $d(q)=q/R$ where $R$ is that maximum. The pass rate is then

$$
F(q)=q/d(q)\quad(0<q\le p_{\max}),\qquad F(0)=R.
$$

Beyond the peak, positive throughput is infeasible. On a common feasible
interval, the cheaper inverse wins. Merging inverse knots and finding
zeros of the cost difference therefore recovers **all** switches without
a grid. [topups.csv](../../results/tiers/topups.csv) stores the polygons
and both types of switch as `threshold_regions_q` and `threshold_regions_t`.
An endpoint where one menu becomes infeasible can be a boundary without
an equality. The quality fraction $q$ is a mean, whereas $t$ prices the
next marginal start.

| Equal spend and pair | SPI upgrade / cash | Passes at 60%, upgrade / cash | Which wins as the required mean rises? |
|---|---:|---:|---|
| USD 39: Copilot Pro → Pro+ | 8.545 / 15.685 | 8.473 / 4.447 | Cash below 55.469%, then upgrade through 68.182% |
| USD 40: OpenCode Go → Go Plus | 115.949 / 43.536 | 7.329 / 7.347 | Upgrade to 59.539%, cash to 61.234%, upgrade to 68.182% |

For OpenCode, separately gating each pool gives only
$3.6004+3.6315=7.2319$ passes per week. Pooled, Go spends approximately
2.602 starts on Kimi K3.1 Pro Max and 0.689 on Muse Ember 1.1 Max;
USD 30 of API funds 8.954 GPT-6.2 Sol High starts. The aggregate reaches
60% with 7.347 passes. The 0.018-pass advantage is a numerical near-tie
relative to measurement uncertainty. A larger example on the **native**
terminal panel: [Command Code GOAT](https://commandcode.ai/docs/plans/goat)
plus USD 10 of API yields 2.535 separately and 4.199 jointly, straddling
[Pro](https://commandcode.ai/docs/plans/pro) at 3.799.

## 4. How common are reversals in this snapshot?

Restrict [topups.csv](../../results/tiers/topups.csv) to
`same_billing_unit=1`. The 952 comparisons span 32 binary panels and
51 distinct tier pairs. As failure cost varies, 495 change the winner,
296 weakly favor cash everywhere, 147 weakly favor the upgrade everywhere,
and 14 tie. At $q=0.60$ both sides can operate in 488 cases. Comparing
`spi_upper` with `spi_cash` and `floor_600_upper` with `floor_600_cash`,
with relative tolerance $10^{-8}$ and absolute tolerance $10^{-10}$:

| Winner on SPI | Upgrade wins on passes | Cash wins on passes | Tie on passes |
|---|---:|---:|---:|
| Upgrade | 243 | 27 | 12 |
| Cash | 39 | 145 | 11 |
| Tie | 0 | 0 | 11 |

Among 454 strict two-way comparisons, **66 reverse**. In 45 of them
the winner exceeds the other option by over 10% under **each** metric.
Separately imposing the 60% gate on cash and the retained seat changes
12 strict pooled cash wins into upgrade wins. These counts describe the
covered workload × tier pairs; panels share models and evaluation tasks.
They do not estimate the probability of a reversal on a random user.

**Reconstruction check.** Re-solve the linear program above with one
variable per [market row](../../results/market/rows.csv) of the panel and
chosen plan(s), loading the resource coefficients from `use`. Give each
seat resource right-hand side 1, `API:cash` right-hand side $\Delta/20$.
On Python 3.14.7 / SciPy 1.18.1 HiGHS with primal and dual tolerances $10^{-9}$,
all 1,792 reported quality-interval midpoints agreed in winner; maximum
relative pass-count deviation at the 488 jointly attainable 60% comparisons
was $4.1\times10^{-15}$. The [test suite](../../tests/market/test_market.py)
also checks inverse interpolation against an independent resource projection.

**Purchase boundary.** Use same-region eligibility and compatible clients.
The tier tables translate CNY fees using the 2026-12-16 [ECB reference](https://www.ecb.europa.eu/stats/policy_and_exchange_rates/euro_reference_exchange_rates/html/index.en.html)
of 1.0704 USD and 7.1843 CNY per EUR; the market ledger preserves native
currencies. Recurring seat charges exclude introductory pricing and separate
claimable API grants. `spi_with_grant` adds a fully usable provider-restricted
pool. For a common review budget, multiple workloads, grants or integer
access choices, use the [portfolio planner](../planning/portfolio.md).
For uncertain allowance calibration, compare
[fixed purchases under alternative schedules](../planning/robust-purchase.md).
