# Reading a saturated plan when the price of failure is uncertain

2026-12-17 · reprod-lab 0.1.0, Python 3.14 · [inputs](../../results/baseline/workload/charges.csv) · [attainable knots](../../results/baseline/workload/knots.csv) · [meter assumptions](../sources/leaderboards.md)

**Decision:** treat a leaderboard row as a quote for a *pair of flows*: successful
and failed jobs. A price of failure selects a quote. A range of prices can select
a **fixed mix**, without a distribution over prices or a distance between
reasoning labels. The derivations below use the mean-resource, unlimited-backlog
model; the [earlier note](policy-theory.md) treats the error from hard resets.

## The two numbers to read

For a fixed task population, one launch per new job, pass probability $p$ and
mean charge $c$ over all outcomes, write $N=B/c$ for starts per sustainable week
on a single common meter. With $S=Np$ and $F=N(1-p)$, let

$$
V(\lambda)=\max_{(S,F)\in K}(S-\lambda F),\qquad \lambda\ge0.
$$

$K$ is the convex set of attainable weekly pairs including zero. With one pool,
quota fractions mix $(S,F)$ linearly. With several simultaneous capacities use
the projection of $Ax\le\mathbf1$, $x\ge0$, with $S=p^Tx$, $F=(1-p)^Tx$;
[the existing solver](../../src/reprod_lab/capacity.py) constructs it.

- **Calibration.** If a successful job saves $g>0$ net minutes over the
  alternative, while a failed job adds $d\ge0$ minutes beyond that alternative,
  then $\lambda=d/g$. Net saved minutes/week are $gV(\lambda)$ when the same
  $g,d$ apply to every choice. For example, 40 minutes saved and 10 wasted
  imply $\lambda=0.25$. Count failed inference once in $c$ and only the
  additional burden in $d$. Unequal stakes require expected gains and losses
  by action, or stratification. The board alone identifies neither $g$ nor $d$.
- **Reading.** The setting with larger $S$ and smaller $F$ wins at all prices.
  A trade-off changes at $\lambda=(S_i-S_j)/(F_i-F_j)$ when the two lines are
  uppermost. The user can instead supply a break-even pass probability
  $q=\lambda/(1+\lambda)$, giving $V=\max N(p-q)/(1-q)$ with the idle option.
  This is the utility of attempting work rather than a hard mean quality floor.
- **Timing.** If $\lambda$ is known, a single meter always permits an optimal
  pure tier. A distribution over prices only matters if one may adapt, decline,
  or optimize a nonlinear criterion: committing to work before learning the
  price gives $E[S-\lambda F]=S-E[\lambda]F$.

### Real menu: AA Terminal-Bench 4.1

Frozen `terminal` rows, plentiful usable windows, nominal metering, off-peak
where relevant. $V$ is in net success-equivalents per week. This isolates quota;
execution time, review capacity and $g,d$ measurements are separate inputs.

| Plan | $V(0)$ | $V(0.5)$ | $V(1)$ | $V(1.5)$ |
|---|---:|---:|---:|---:|
| ChatGPT Plus | 94.04 | 44.08 | 18.03 | 5.75 |
| Claude Pro | 29.04 | 14.08 | 4.56 | 1.44 |
| Google AI Pro | 25.12 | 14.74 | 6.71 | 2.33 |
| OpenCode Go | 53.59 | 30.80 | 8.01 | 0.54 |

Plus's upper lines are $94.04-99.92\lambda$ (Astra low),
$51.51-33.48\lambda$ (medium), $22.99-11.50\lambda$ (xhigh), then zero.
Their switches are **0.6402, 1.2971 and 2.0000** using unrounded inputs.
Claude Pro beats Google AI Pro at zero, with the lead changing at **0.3048**.
Go's first line uses Muse Ember 1.1; [eligibility and rate periods](../pricing/opencode-evidence.md)
matter. These are fitted switching values, not precise claims about the
underlying populations.

## A practical guarantee without a prior

Fix an interval $[0,H]$, $H>0$, with $V_H=V(H)>0$. Let $V_0=V(0)$.
What **one precommitted mix** preserves the largest fraction of the
best informed policy over this entire interval?

$$
\eta^*=\max_{(S,F)\in K}\min_{0\le\lambda\le H}
 \frac{S-\lambda F}{V(\lambda)}.
$$

A candidate $\eta\ge0$ is feasible exactly when
$S\ge\eta V_0$ and $S-HF\ge\eta V_H$. Indeed $V$ is a maximum of
affine functions, so the difference between the candidate line and
$\eta V$ is concave. Checking both endpoints suffices. Other intervals
$[L,H]$ work by replacing the first constraint with
$S-LF\ge\eta V(L)$. If the informed value hits zero, use absolute
regret or restrict to prices with strictly positive value.

**Reduction to one existing floor query.** Write $T(q)$ for the maximum
raw successes at mean pass probability at least $q$. Then

$$
q_*=\frac{H V_0}{(1+H)V_0-V_H},\qquad
\eta^*=\frac{T(q_*)}{V_0}.
$$

Proof: put $r_*=(V_0-V_H)/(H V_0)$. A positive policy with
$F/S\le r_*$ has worst ratio $S/V_0$, and this half-space is precisely
$p\ge q_*$. An optimizer at $H$ lies in that half-space, since
$S-HF=V_H$ and $S\le V_0$. For any policy outside, interpolate toward
this optimizer until reaching $F/S=r_*$. Its binding value at $H$ can
only improve, and both endpoint ratios now agree. Thus optimizing inside
the half-space suffices. The resulting floor is *derived* from a price
range, not an externally selected service requirement.

| $H=1$ · own-menu comparator | Implied $q_*$ | Best pure guarantee | Best fixed mix guarantee |
|---|---:|---:|---:|
| ChatGPT Plus | 55.30% | 54.77% | 66.27% |
| Claude Pro | 54.26% | 72.67% | 80.36% |
| Google AI Pro | 57.70% | 78.13% | 85.29% |
| OpenCode Go | 54.04% | 100% | 100% |

On Plus this is **25.43% low + 74.57% medium by quota**, equivalently
**43.77% low + 56.23% medium by jobs**. It delivers 62.33 raw successes
per week, preserving 66.27% of informed net value at worst. For $H=0.5$
the best mix is entirely low. These ratios measure **cost of committing
early**, not plan quality: a one-setting plan trivially scores 100%.

**Dual reading: what is knowing the price worth?** Let $\ell$ be the
chord from $(0,V_0)$ to $(H,V_H)$. There is an equivalent form

$$
\eta^*=\min_{0\le\lambda\le H}\frac{V(\lambda)}{\ell(\lambda)}
=\inf_{\pi:\,\lambda\in[0,H]}
\frac{V(E_\pi\lambda)}{E_\pi V(\lambda)}.
$$

For the first equality, dualize the two endpoint inequalities. The
adversary mixes the two normalized endpoint payoffs with weights
$1-t,t$. This is precisely $(S-\lambda F)/\ell(\lambda)$ for
$t=(\lambda/H)V_H/\ell(\lambda)$, spanning all $t\in[0,1]$; the best
response has numerator $V(\lambda)$. For the second, convexity gives
$E_\pi V(\lambda)\le\ell(E_\pi\lambda)$, attained by the two endpoint
prices at the same mean. The numerator is optimal precommitted value
when the distribution is known but the realized price is hidden.

Thus the maximum proportional loss from lacking price information is
$1-\eta^*$ under this timing. In the Plus example it is 33.73%: a
population with 64.02% of its mass at price one and the rest at zero
has informed mean value 45.38 and best precommitted value 30.08.
Go uses the same setting throughout this range; this information has
zero incremental value there. The chord calculation needs only the
endpoint values and the actual switches.

**Numerical check.** For every non-partial-credit panel, `compare` at
`Scenario()`, and $H$ in 0.25, 0.5, 1, 1.5, retain $V_H>10^{-8}$.
Obtain $V_0,V_H$ from the projected knots. Compare
`curve.choose(q_star).solved / V0` with an independent SciPy HiGHS linear
program over *all* original action counts, maximizing $\eta$ under the
original resource rows and the two endpoint inequalities. Maximum absolute
difference over 586 cases: $5.8\times10^{-15}$. At $H=1$, 94 of 130
eligible plan-panel pairs improved on the best single action by more than
$10^{-8}$, including benefits from combining meters. For the pure comparison
divide each action's smaller endpoint-normalized per-job value by its
largest resource fraction, then take the maximum. These scenarios share
evidence and are not independent samples.

## Buying a plan before choosing a setting

If one **can** adapt settings later, compare plans by
$\rho(A:B)=\min_{\lambda\in[L,H]}V_A(\lambda)/V_B(\lambda)$
where the denominator is positive throughout. Evaluate just both endpoints
and the switches of **A**: on each piece $V_A-\rho V_B$ is concave for
$\rho\ge0$. This also works against an oracle spanning several plans,
and with each $V$ divided by its own subscription fee.

On $[0,1]$ in the four-plan table, Plus buys at least **1.232×** Go's
absolute net capacity, with the tightest comparison at **0.6402**, inside
the interval. Under a uniform scaling of Plus capacities, the dominance
survives down to **81.17%** of their assumed amounts. At USD 10 vs USD 20
monthly, Go leads per dollar up to **0.9653**, then Plus leads through
1. The lowest relative value per dollar against the best of these four
plans is 88.90% for Go vs 61.60% for Plus. Only the second comparison
prices the subscription.

## Which area is meaningful?

Put $U(q)=(1-q)V(q/(1-q))=\max(S-qN)$. A uniform area in this
coordinate is a particular pricing convention:

$$
2\int_0^1 U(q)\,dq=\int_0^\infty V(\lambda)
 \frac{2\,d\lambda}{(1+\lambda)^3}.
$$

The implied failure-price density has mean 1 and median $\sqrt2-1$.
For a single setting with the option to abstain the area equals $Np^2$.
For an adaptive menu, integrate the upper envelope of all settings and
zero. This gives Plus 48.03, Claude Pro 14.09, Google AI Pro 13.95,
Go 29.01; choosing the best single setting for the integral gives
45.60, 13.40, 13.59, 28.96. Claude and Google change order. As a useful
distinction, integrating the maximum raw successes subject to a hard
mean floor, $T(q)$, answers a [different question](policy-theory.md).
Only the single-row formulas coincide.

### Connections

[Vickers and Elkin](https://pubmed.ncbi.nlm.nih.gov/17099194/) express
net benefit using threshold odds; [Provost and Fawcett](https://archive.nyu.edu/jspui/handle/2451/27765)
use a convex hull to vary classification costs; [Hernández-Orallo et al.](https://jmlr.org/papers/v13/hernandez-orallo12a.html)
separate decision timing from mixtures over operating conditions;
[Boutilier et al.](https://doi.org/10.1016/j.artint.2006.02.003)
study minimax regret under preference uncertainty. Here each option
changes the weekly number of starts as well as their success fraction.
The endpoint and floor reductions above follow directly from the
specific two-flow geometry.
