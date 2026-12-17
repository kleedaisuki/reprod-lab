# How much work does a pass represent at saturation?

2026-12-17 · reprod-lab 0.1.0 · Python 3.14.7 · [program](../../src/reprod_lab/study/work.py) · [results](../../results/baseline/saturation/saturated_work.csv) · [independent checks](../../tests/core/test_saturated_work.py)

**Use the numerator that matches the purchase.** For an endless backlog drawn
from the benchmark population, $p/c$ measures successful jobs per unit spent.
Its numerator already includes average accuracy. If the buyer especially
values hard successes, a simple additional score has an operational meaning:
$p-dp(1-p)$ estimates success on the harder of two random jobs. For that
particular valuation, $d\approx0.6$ worked on the Terminal-Bench 4.1
snapshot, $d\approx0.8$ on the SWE-rebench panel. Both are benchmark-specific
approximations. For solved *expert workload*, ordinary $p$ was much closer
than either discount on the terminal panel. The hours attached to a pass and
the difficulty of obtaining that pass are different measurements.

## 1. The target supplies the correction

Let $Y$ be a binary pass on a random fresh job and $W$ the job's value in
units of the average incoming job, so $E[W]=1$. For a single shared pool and
a fixed policy, let $a$ be the average fraction of a sustainable week charged
per start, including failures. Long-run weighted work per week is

$$
\frac{g}{a},\qquad g=E[WY]=p+\mathrm{Cov}(W,Y)
=p-p(1-p)\{E[W\mid Y=0]-E[W\mid Y=1]\}.
$$

With direct cost $c$ and matching budget $B$, use $a=c/B$. The expression
uses $E[WY]/E[C]$, not an average of per-job value/cost ratios. It is the
renewal-reward rate under divisible, continuously usable capacity; see
[boundary effects](policy-theory.md#1-one-opportunity-one-unit-of-credit).
If the source supplies spend *per success*, multiply its reciprocal only
by $g/p$, not by $g$ a second time. For a blind task-share mix $w$ use
$\sum_i w_i g_i / \sum_i w_i a_i$. With a common $d\ge0$, applying the
quadratic to the averaged $p$ instead loses $d\,\mathrm{Var}_w(p_i)$ per
start. Equivalently, rank separation of a mixed policy generally differs
from rank separation of its components. A router assigned different job
types needs conditional grades and charges on those types.

### A. Count completed jobs

$W=1$ gives $g=p$. With a constant backlog of exchangeable jobs and perfect
grading, a low effort's high successful throughput is a real property of
that objective. A quality floor or a cost for a failed attempt changes the
decision separately.

### B. Weight by difficulty percentile

Give each task a difficulty score independent of the family being evaluated.
Here this is the fraction of failures among other model families, each
family receiving equal weight, then each configuration within a family
receiving equal weight. Let $U$ be the mid-percentile of that score among
tasks: probability that another random task is strictly easier plus half
the probability of a tie. Use $W=2U$. This weight has mean one, preserves
the ordering under monotone rescalings, and gives equal value to equal
difficulty. **The normalized numerator is the success probability on the
harder of two independent tasks**, breaking ties at random. Each of the two
positions contributes $E[UY]$. This is a reward weight on the original
unscreened stream. Physically selecting and serving only the harder job
requires its own conditional cost and any screening overhead.

Let $F,S$ denote independent tasks drawn conditional on failure and success.
Set $d=\Pr(F\text{ harder than }S)-\Pr(S\text{ harder than }F)$, i.e.
the signed rank-biserial correlation in the failure-as-higher convention.
The tie-aware concordance probability is $(1+d)/2$. For a random success,
another random task is a success with probability $p$, contributing a
mean rank of $1/2$ by symmetry. A failure contributes $(1-d)/2$. Hence

$$
\boxed{g=2p\,E[U\mid Y=1]=p(1-d+dp)}.
$$

This is an identity for the population distribution, including ties. The
approximation is in using a shared or inferred $d$. Independence of rank
and grade gives $d=0$; perfect separation with every failure strictly harder
gives $d=1$ and $g=p^2$. A specialist can have negative $d$. More generally
$p^2\le g\le2p-p^2$. With no rank observations, these are sharp over
continuous ranks by assigning successes to the easiest or hardest $p$
fraction. Relative to the maximum-separation case, every below-perfect
separation admits some harder successes. See
[Kerby (2014)](https://doi.org/10.2466/11.IT.3.1) on pairwise superiority.
[RankLLM](https://arxiv.org/abs/2602.12424) also weights questions from
cross-model outcomes; the calculation here instead fixes an external
ordering for each comparison and asks what a printed score can recover.

### C. Weight by explicit expert time or by a reference agent's misses

For $W=h/E[h]$, multiply $g$ by the mean hours per job to get reference
expert-hours per start. [The task template](https://github.com/harbor-framework/terminal-bench/blob/4070d6cef56a7d20cb5dc98d5e10ada88a6b9440/docs/task-template.toml)
requests a best-case estimate, not measured manual time saved. This is
different from the [METR time horizon](https://metr.org/time-horizons/),
which estimates the task length associated with a specified completion
probability on its own distribution.

For $W=\Pr(\mathrm{peer\ misses}\mid\mathrm{task})/\Pr(\mathrm{peer\ misses})$,
$g$ estimates the pass probability conditional on a random peer having
failed the same task, assuming independent initial runs given that task.
Unlike the rank transformation, this retains the absolute severity of
each task's miss rate. Its fitted curvature can exceed one because the
normalized weight can exceed two. Use observations from the relevant
peer population; a rank calibration is not a general retry law.

## 2. A pass@2 shortcut and its limit

Let $\theta$ be the task-specific probability of a pass. For independent
fresh attempts given the task, with consistent grading, $p=E[\theta]$ and
$p_2=2p-E[\theta^2]$ where $p_2$ is the probability of at least one success
in two tries. Then

$$
v=\frac{\mathrm{Var}(\theta)}{p(1-p)}
=1-\frac{p_2-p}{p(1-p)}.
$$

The formula uses **any of two**, not two successes and not the observed
success of a feedback-assisted repair. For a task with $s$ passes out of
$n$ recorded starts, use $s/n+s(n-s)/(n(n-1))$ before averaging over
tasks. This excludes reusing one draw twice, following the finite-sample
[pass@k calculation](https://arxiv.org/abs/2107.03374). See also recent
evaluations of [agentic randomness](https://arxiv.org/abs/2602.07150)
and [hierarchical pass-rate uncertainty](https://arxiv.org/abs/2611.19614).

One transparent model linking difficulty ordering to heterogeneity is a
noisy cutoff. On a continuous uniform difficulty rank, let

$$
\theta(U)=(1-d)p+d\,1\{U\le p\},\quad 0\le d\le1.
$$

With probability $d$ the answer follows the ordered cutoff; otherwise it is
an uninformative draw with rate $p$. This preserves $E[\theta]=p$, has
$v=d^2$ and gives exactly the rank credit above. It motivates the board-only
estimate $d=\sqrt v$. An equivalent formula using only the two columns is

$$
g_{\rm row}=p-\sqrt{p(1-p)\,[2p-p^2-p_2]_+}.
$$

Clamp the normalized concentration to $[0,1]$ for rounding or empirical
noise. At $p=0,1$ use $g=p$; the concentration is unidentified. A pooled
variant takes the square root of the mean concentration of the available
reference configurations, averaged first within family then across families.
A richer reference population can change that number. The strict test
excludes the held family from pooling.

**Why it is a useful approximation, not an identification theorem.**
Permuting all the $\theta$'s between tasks preserves every pass@k but can
reverse their relation to external difficulty. A model can be internally
consistent for idiosyncratic reasons. The inequality
$|p-g|\le\sqrt{\mathrm{Var}(\theta)/3}$ follows from Cauchy–Schwarz and
$\mathrm{Var}(U)\le1/12$ for a midrank, but the sign needs ordering
information. The following two configurations illustrate the ambiguity on
the actual, reconciled board. Both are evaluated against the **same 15
families**, excluding GPT and Claude together.

| Configuration | Pass@1 | Pass@2 | Difficulty credit | Expert-hours per start |
|---|---:|---:|---:|---:|
| GPT-6.1 Terra max | 176/330 | 61.515% | 40.54% | 3.783 |
| Claude Opus 5 xhigh | 176/330 | 61.515% | 35.16% | 3.268 |

The job-identity difference is large enough to move a break-even price
ratio from 1 to 1.153 on rank credit, or 1.158 on reference hours.
[The regression example](../../tests/core/test_saturated_work.py) computes these
directly from the trial and metadata joins.

## 3. What held-out scores predict

The [native panel](../sources/expert-hours.md) uses 62 reconciled configurations in
17 name families, 66 tasks × five trials. The
[SWE-rebench panel](../sources/benchmark-evidence.md) uses all 15 configurations
in six families on the same 110 issues in 79 repositories. This exercise
uses their grades, including the five entries with unavailable cost, not
imputed spend. Family prefixes keep effort levels and releases together;
Ember-1 joins Muse and Qwen version names are normalized. These groups are
labels, not verified independent training lineages. Scores range from 0 to
71.2% on the terminal panel and 45.6–63.2% on SWE-rebench. The panels
have different workflows, configurations and ranges.

Each outer fold removes one family. External difficulty uses only other
families. For fitted curves, each reference family's training label is
recomputed without *both* it and the test family. Expert weights are fixed
for every configuration. Fit $d$ by weighted least squares with
$x_i=p_i(1-p_i)$: $\sum w_i x_i(p_i-g_i)/\sum w_i x_i^2$.
Each family has equal total weight in fitting and scoring. The alternative
power $p^\gamma$ is fitted over $0.05\le\gamma\le5$. The simple fractions
below are illustrative approximations chosen after exploring these boards;
the fitted and pooled columns implement the actual holdouts. The estimated
errors concern **credit per start**, conditional on the same benchmark's
score. The transfer to an entirely new benchmark population requires its
own calibration.

| Predictor of rank credit | Terminal MAE, pp | SWE MAE, pp | Terminal MAE at p ≥ 50%, pp | SWE MAE at p ≥ 50%, pp |
|---|---:|---:|---:|---:|
| $p$ | 9.97 | 20.07 | 14.14 | 20.12 |
| $p^2$ | 6.40 | 4.64 | 9.44 | 4.53 |
| $p^{1.5}$ | 1.88 | 5.66 | 2.29 | 5.91 |
| Fitted power | 1.94 | 0.78 | 2.30 | 1.01 |
| $d=0.6$ | 1.37 | 5.24 | 1.97 | 5.33 |
| $d=0.8$ | 3.13 | 0.66 | 4.73 | 0.87 |
| Row's own $\sqrt v$ | 1.58 | 0.88 | 3.95 | 0.85 |
| Other families' pooled $\sqrt{\bar v}$ | **1.35** | 0.89 | **1.86** | 0.91 |
| Nested fitted $d$ | 1.40 | **0.72** | 2.02 | 0.94 |

Each high-score column rebalances only the families still represented:
22 configurations on terminal and 12 on SWE. The row estimate systematically
understates credit on high-scoring terminal models (−3.95 pp); a shared
coefficient works better for their absolute numerator.

| Valuation | All-panel fitted curvature | Task-cluster resampling interval | MAE of p | MAE of p² | MAE of fitted curvature |
|---|---:|---:|---:|---:|---:|
| Terminal difficulty rank | 0.625 | 0.528 to 0.708 | 9.97 | 6.40 | 1.40 |
| SWE difficulty rank | 0.812 | 0.747 to 0.862 | 20.07 | 4.64 | 0.72 |
| Terminal expert-hours | 0.001 | −0.279 to 0.287 | **2.52** | 16.01 | 2.62 |
| Terminal hours capped at 12 | −0.082 | −0.283 to 0.134 | 1.58 | 17.50 | 1.22 |
| Terminal peer misses | 0.280 | 0.214 to 0.345 | 4.48 | 11.88 | 0.60 |
| SWE peer misses | 1.107 | 0.928 to 1.328 | 27.36 | 2.78 | 1.01 |

MAEs are percentage points. Even calibrating the overall scale of $p^2$ on
the other families gives 8.81 pp for expert-hours. The two full-panel
pooled repeat coefficients are 0.648 and 0.830. The intervals are the
2.5th–97.5th percentiles of 1,024 task-cluster bootstrap draws, seed 117,
sampling terminal tasks or SWE repositories together across configurations
and recomputing percentile ranks with multiplicities. They describe sensitivity
to the empirical task population, conditional on the recorded attempts and
family list. The 12-hour cap is a separate sensitivity to a long right tail,
including one 60-hour estimate. This check puts little weight on the idea
that squaring accuracy can stand in for the value of expert time.

## 4. A purchasing decision is a ratio

For any two options on one pool the tie occurs at $a_A/a_B=g_A/g_B$.
If both columns use compatible charges $c_i/B_i$, option A wins when
$B_A/B_B>(c_A/c_B)(g_B/g_A)$. Thus errors in relative credit directly
multiply errors in the break-even price or quota ratio. Changing an overall
scale can improve absolute fit while leaving that choice untouched.

To compare across providers, **hold out each pair of families together**.
Compute one difficulty order from the remaining families, use it for both
candidates, and fit or pool using those families only. Within each family
pair average the absolute log error of the predicted credit ratio; average
those means with equal mass per family pair, then exponentiate and subtract
one. This is a geometric multiplicative error, not the frequency of picking
a wrong model. The `p25` slice uses $p\ge0.25$ on both sides; the positive
slice retains all pairs with defined ratios, including near-zero scores.

| Rank-credit estimator | Terminal, all 1,614 pairs | Terminal, 661 pairs at p ≥ 25% | SWE, all 80 pairs |
|---|---:|---:|---:|
| $p$ | 34.2% | 20.7% | 8.3% |
| $p^2$ | 335.0% | 23.9% | 5.8% |
| $d=0.6$ | 39.2% | 8.6% | 3.6% |
| Own $\sqrt v$ | **29.9%** | **6.1%** | 4.5% |
| Pooled $\sqrt{\bar v}$ | 43.7% | 8.4% | 3.4% |
| Fitted $d$ | 41.2% | 8.5% | **3.0%** |

The best calibration for a level and the best calibration for a ratio can
differ. A common downward error on two similar models cancels in a ratio.
The instability among near-zero terminal rows is the reason to show the
full comparison alongside the higher-scoring slice. For a consequential
near-tie, look up the actual shared-task throughput and meter when available.

Rebuild via `uv run reprod-lab study --seed 117` or call
`reprod_lab.study.work.run(Path("data"), 117)` from the repository root.
