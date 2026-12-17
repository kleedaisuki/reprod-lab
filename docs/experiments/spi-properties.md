# Can an SPI travel? Model efficiency across workloads and billing rules

2026-12-17 · Python 3.14 · [implementation](../../src/reprod_lab/research/properties.py) · [tests](../../tests/market/test_spi_properties.py) · [market ledger](../../results/market/rows.csv) · [model totals](../../results/market/models.csv) · [derived tables](../../results/properties)

**Decision.** Carry a model's *relative* efficiency to a new task only after
checking how similar the task is. A leaderboard can preserve the accuracy
ranking while changing the productivity ranking. A subscription can preserve
every effort choice within a model while reversing the choice between models.
A shortlist of candidates travels better than a single winner.

All numbers below concern a saturated stream of fresh tasks, with enough
execution and review capacity. SPI is the [integrated capacity index](../theory/saturation.md)
$I$, in perfect-job equivalents per week under a uniform reference price for
admission. Actual pass count $R$ has a different unit. Dollar comparisons
use a USD 20 monthly spend rate, i.e. $20/4.348125$ per week. Scaling a
subscription to that price **compares value**; buying it still means paying
for a whole seat. Within non-USD plans, use 20 units of their own currency
and compare only within that currency.

## 1. GPT-6.2: preserve the meter, change the work

The four rows below have **all five named efforts on both models**. Each
number integrates only that model's own menu. “Best” maximizes the single
row $H=Np^2$, not peak success. Direct API uses the market's effective
short-context quotes, including published cost proxies where indicated.
The [Plus estimate](../pricing/weekly-quota-evidence.md) uses the same account study
as the [original comparison](saturation-results.md).

| Workload | Best Sol / Astra | API Sol / Astra | Plus Sol / Astra |
|---|---|---:|---:|
| [Terminal-Bench 4.1](https://artificialanalysis.ai/evaluations/terminalbench-4-1) | High / Low | 2.335 / 1.556 | 23.76 / 11.84 |
| [Terminal-Bench-Science](https://artificialanalysis.ai/evaluations/terminal-bench-science) | Medium / Low | 2.009 / 0.691 | 20.44 / 5.26 |
| [GDP.pdf](https://artificialanalysis.ai/evaluations/gdp-pdf) | Medium / Medium | 1.177 / 0.282 | 11.98 / 2.14 |
| [AutomationBench 1.0.6](../sources/automation-legacy.md) | Medium / Medium | 4.246 / 1.750 | 43.20 / 13.31 |

The last comparison uses **657 workflows** executed at five efforts for each
6.2 model. The Zapier reports publish usage and costs including failures;
the four-class reconstruction matches all ten means within USD 0.00005.
The [1.5.3 version](https://zapier.com/benchmarks) tests a different
population, with five runs per task. The two versions are distinct panels.
The same reasoning effort can be an excellent setting on one workload and
a dominated option on another. Work units differ across panels; comparing
these raw magnitudes across jobs would silently assign all jobs the same
value.


There are two distinct decisions. If Sol is fixed, carrying **High** from
Terminal-Bench into the old Zapier panel retains 89.7% of the best
single-row $H$ there; carrying Astra Low retains 89.6%. Going the other
way, Sol Medium retains 96.6% but Astra Medium retains only 60.8%.
Retuning the same model and changing the model are separate levers.
See the matched rows in [bridges.csv](../../results/properties/bridges.csv).

## 2. What stays invariant when prices change?

Let $d_i$ be the fraction of a normalized week per start; $p_i$ is the
one-shot success probability. In a common pool, write $P(d)$ for the
increasing upper concave envelope of these points and the origin. If
every effort obeys $d'_i=\beta d_i$ and $p'_i=\alpha p_i$, with positive
constants and all probabilities feasible, then

$$
\widetilde P'(d)=(\alpha/\beta)P'(d/\beta),
\qquad I'=\alpha^2 I/\beta,\qquad R'=\alpha R/\beta.
$$

Substitution in the integral proves this and preserves the vertex order
and the centroid's **task shares**. A price multiplier common to all
models preserves their ranking. Different multipliers can flip two
models even while preserving all of their internal effort choices.

There is also a tight bound for *uneven* repricing at fixed success rates.
Let $g_i=d_i/d'_i$ and use the old and new efficient effort sets $E,E'$:

$$
\boxed{\min_{i\in E}g_i\ \le I'/I\ \le \max_{i\in E'}g_i.}
$$

The old frontier by itself, repriced at its worst exchange multiplier,
is feasible under the new menu. Monotonicity follows by integrating the
upper envelope of weekly values $\max(0,\max_i (p_i-t)/d_i)$ for
$t\in[0,1]$ and multiplying by two. Reverse the comparison for the upper
bound. Uniform exchange attains equality. The implementation uses this
bound only for scalar menus whose model and effort labels match and whose
index is positive; multi-constraint menus retain the full projection.

**Empirical price swap.** For each model, intersect the efforts offered in
both channels and transfer the same measured pass rates. Within each
candidate set, rank model-level SPI. The retention column is the SPI of
the API-selected model on the subscription divided by the best subscription
SPI on that same restricted set. This comparison concerns direct billing,
not the past US dollar cost column of the public leaderboard.

| Panel and plan | Shared models | Pair reversals | API winner → subscription winner | Retention |
|---|---:|---:|---|---:|
| Terminal · ChatGPT Plus | 8 | 3 / 28 | 6.2 Sol → 6.3 Astra | 49.5% |
| Science · ChatGPT Plus | 8 | 3 / 28 | 6.2 Sol → 6.3 Astra | 57.1% |
| Science · Claude Max | 3 | 2 / 3 | Fable 5.2 → Opus 5.5 | 21.8% |
| Documents · OpenCode Go | 19 | 39 / 171 | Muse Ember 1.1 → itself | 100% |

In the first row, 6.2 Sol at 2.335 beats 6.3 Astra at 2.069 in
direct API units. Plus gives them **10.175× and 23.219×** their respective
API volumes. The integrated order reverses to 23.76 vs 48.03, preserving
High and Low as the best individual efforts. Price changes can also
**tilt** a model's own frontier: Grok 4.7 on OpenCode Go on GDP.pdf
moves from High to Low, with 2.145× the API SPI between the frontier
bounds 2.088× and 2.163×. See [billing](../../results/properties/billing.csv)
and [per-model exchange](../../results/properties/exchange.csv).

## 3. Why ranking and buying can give opposite answers

Let $N_*$ be the largest number of starts regardless of success, $p_*$
the best pass fraction. In one pool $N_*=1/\min d_i$. For several
resources maximize the count jointly. The exact decomposition

$$
I=N_* p_*^2\,J,\qquad
J=\frac{R}{N_*p_*}\frac{I/R}{p_*}\ \in[0,1]
$$

separates **capacity**, **peak success**, and **how much of these two
advantages can be realized together**. Indeed $R\le N_*p_*$ and
$I\le Rp_*$ because every marginal pass fraction is at most $p_*$.
At zero successes $I=0$ and we leave $J$ undefined. For a single
positive row, $J=1$. Low $J$ identifies a model whose fastest and most
capable modes are far apart in economic terms.

[Within each panel](../../results/properties/within.csv), compare the complete
direct API menus. Rank correlations are Spearman coefficients using
midranks. Retention for a tied winner averages uniformly over the ties.

| Direct API workload | Models | $\rho(I,p_*)$ | $\rho(I,N_*)$ | $\rho(I,R)$ | SPI kept by picking highest $p_*$ |
|---|---:|---:|---:|---:|---:|
| Terminal 4.1 · AA | 77 | .912 | .176 | .974 | 4.2% |
| Science | 50 | .876 | .232 | .928 | 76.7% |
| Documents | 77 | .303 | .352 | .811 | 3.3% |
| Automation 1.5.3 | 24 | .518 | .676 | .953 | 46.2% |
| GPQA | 80 | −.429 | .967 | .989 | 1.9% |

The first row looks contradictory until we inspect the **top** of
the distribution. [Kimi K3.1 Pro](https://artificialanalysis.ai/models/kimi-k3-1-pro)
has the highest observed pass fraction (68.18%) at $5.266 per start.
[Muse Ember 1.1](https://artificialanalysis.ai/models/muse-ember-1-1)
achieves 54.04% at $0.139. Each has one priced effort in this panel.
The latter loses a factor of about 1.59 in $p^2$ but gains a factor of
37.84 in capacity. A high rank correlation over the whole table says very
little about the opportunity cost of buying the first row. If 60% success
is mandatory, Muse cannot meet that constraint here; screen feasibility
before comparing utility.

**What if guessing is cheap?** On GPQA and MMMU re-evaluate the marginal
spectrum above the known uniform-choice baselines of 25% and 10%:
replace a marginal pass fraction $m$ by $(m-b)_+/(1-b)$ before squaring.
GPQA's API rank correlation before and after is .980, yet the leader
moves from [Nova Micro](https://artificialanalysis.ai/models/nova-micro)
to GPT-5.6 Luna. Nova Micro's measured pass fraction is 35.76% and its
quoted task price is about $0.0000443. It keeps **32.3%** of the adjusted
leader's index. On MMMU the leader stays GPT-6 Luna. This sensitivity
charges for performance relative to a zero-resource outside option.
Use the appropriate outside value for real work, not a universal guessing
rate.

The `cov_` columns attribute log spread to $2\log p_*$, $\log N_*$
and $\log J$ on positive cells: each term's covariance with $\log I$
divided by $\operatorname{Var}(\log I)$. The three signed contributions
sum to one when defined. A component can exceed one if another component
offsets it. This is accounting, not an intervention that holds all other
variables independent.


## 4. Same models, different work

### Keep the cohort fixed first

The [balanced comparison](../../results/properties/balanced.csv) uses the
same **20 direct API models** on terminal tasks, scientific workflows,
document questions and AutomationBench 1.5.3 (block `domains`). Restricting
to identical models makes correlations comparable. A model missing from
one board is absent from all four in this comparison. Each model retains
its available efforts within each board.

| A → B | Peak $p$ rank correlation | SPI rank correlation | SPI reversals / 190 | Of which still reverse at ±10% debit | A's choice on B |
|---|---:|---:|---:|---:|---:|
| Terminal → Science | .862 | .898 | 25 | 8 | 66.8% |
| Terminal → Documents | .747 | .083 | 88 | 73 | 35.2% |
| Terminal → Automation | .843 | .602 | 54 | 43 | 78.8% |
| Science → Documents | .771 | −.078 | 101 | 84 | 5.8% |
| Science → Automation | .809 | .424 | 71 | 58 | 35.7% |
| Documents → Automation | .709 | .755 | 38 | 29 | 100% |

For each model allow its cost to move independently by up to 10% in
either direction on either board. A strict order survives if the SPI
ratio exceeds $1.1/0.9$; the stress column requires that on *both* boards.
These are scenario bounds. Model pairs share observations, and 190
comparisons are not 190 independent experiments. Deleting one provider
at a time gives .782–.925 for Terminal–Science and −.152–.055 for
Science–Documents. This descriptive stability check measures dependence
on provider inclusion, not sampling error on tasks.

On these same 20 models, 6.3 Astra ranks first on Science and 16th on
Documents. GPT-6 Luna ranks 11th and first. The Science winner retains
5.8% on Documents; the Documents winner retains 6.1% on Science. Retention
is directional: the numerator is a different model after reversal.

### Change one thing at a time

[All pairwise overlaps](../../results/properties/across.csv) show three
controls: `menu` uses all available tiers per model, `shared` recomputes
on intersected tiers, `fixed` uses the highest common published effort
label per model before inspecting its success. The last two controls can
drop models without a common effort. Identical labels still allow changes
in software, grading and sampling. In particular:

* When changing only the *comparison set*, the Science–Documents SPI
  correlation on 50 shared API models and intersected effort menus is
  .201 (peak correlation .869), falling to .109 on one common effort.
  The .201 and −.078 statistics apply to different cohorts.
* Terminal–Science on 50 shared models gives .888 across joint effort
  intersections and .813 on the highest common setting. On the fixed
  setting both favor Muse Ember 1.1, whereas with effort choice the
  Science leader is 6.2 Sol.
* Natural controls are the **same 66 tasks**, rescored by the updated
  [Terminal-Bench 4.1 verifiers](https://artificialanalysis.ai/evaluations/terminalbench-4-1).
  On official 4.0 vs 4.1 boards at recorded prices, 43 shared models
  give .998. The same test suite evaluated with different clients can
  move the leader: on AA vs official 4.1, at recorded prices and
  intersected settings, .955 correlation coexists with only 18.3%
  retention of the AA choice on the official board. Direct repricing
  changes both the coverage and result. Treat `terminal`, `native`,
  `vals`, `tb40` and `native40` as related controls, not five
  independent task populations.

### Transfer prices or pass probabilities?

For each shared model intersect its effort labels and evaluate $F(P,D)$,
the full menu index from the pass vector $P$ and quota vectors $D$.
Let $F_{ab}=F(P_a,D_b)$. The two paths, swapping pass rates first or
costs first, give the symmetric multiplicative bridge

$$
g_P=\sqrt{\frac{F_{ba}}{F_{aa}}\frac{F_{bb}}{F_{ab}}},\quad
g_D=\sqrt{\frac{F_{ab}}{F_{aa}}\frac{F_{bb}}{F_{ba}}},\qquad
g_Pg_D=F_{bb}/F_{aa}.
$$

With one effort the two terms reduce exactly to $(p_b/p_a)^2$ and
$d_a/d_b$. With several efforts this recomputes the efficient frontier
after each substitution. It is an accounting intervention, not a claim
that pass rate and token use can be controlled independently.

| Starting at AA Terminal → target (API) | Matched models | Source SPI ρ | Only target $p$ ρ | Only target cost ρ | Multitier models | Source single effort retains target $H$ |
|---|---:|---:|---:|---:|---:|---:|
| Science | 50 | .888 | .993 | .866 | 28 | 95.9% |
| Documents | 77 | .536 | .588 | .676 | 34 | 91.8% |
| Automation 1.5.3 | 21 | .662 | .819 | .796 | 20 | 84.0% |
| GPQA | 46 | .079 | .621 | .112 | 11 | 38.6% |
| Vals, same terminal suite | 21 | .923 | .948 | .956 | 0 | — |

The final column is the equal-model mean for models with at least two
common settings and positive indices: freeze the best source $H$ setting
and compute its fraction of the best *single-setting* target score.
Only one of 11 GPQA transfers retained the best setting; 19 of 28 Science
transfers did. Eighty-six percent of the log-index **change dispersion**
on Vals is attributed to the cost side by the signed covariance rule on
models with positive SPI at both endpoints. The corresponding number for Science is 3%.
A cheap calibration experiment should measure both outcomes and costs
when possible; these differences indicate which inputs matter most for
each switch. See [swaps](../../results/properties/swaps.csv) and
[model-level bridges](../../results/properties/bridges.csv).


## 5. Two or three measured models as probes of an unseen board

An exact model × board factorization $I_{mb}=A_mB_b$ would preserve
every ordering. Test the departure from it via additive main effects
and multiplicative interaction ([AMMI](https://acsess.onlinelibrary.wiley.com/doi/full/10.2135/cropsci2005.07-0193)),
applied to **log SPI** rather than to raw accuracy:

$$
Y_{mb}=\log I_{mb}=\mu+a_m+b_b+E_{mb},\qquad
E=U\,\mathrm{diag}(s)\,V^\top .
$$

Subtract row and column means, add back the grand mean, then take the
singular value decomposition. This yields orthogonal squared-error shares
for model, board and interaction. In a balanced positive matrix it is the
least-squares fit in log units. It is invariant to arbitrary changes of
units per board and to a constant price multiplier per model in $E$.

For the four-domain 20-model API matrix the model, board and interaction
shares are 33.2%, 41.5% and 25.4% (rounded separately). The first axis
explains **90.6% of the interaction**, not 90.6% of total variation.
Its coefficients are +.317 Terminal, +.621 Science, −.661 Documents and
−.277 Automation. Thus models with positive loadings specialize *relative
to their own mean* toward the terminal workloads. A factorization without
that axis misses by a geometric mean absolute factor of 1.877×, compared
with 1.211× after fitting it. On one fixed effort, the first axis still
explains 87.6% of the interaction. At recorded board prices, including
a slightly different cohort of 21 models, it explains 90.2%.

On **exactly the same 19 models throughout**, the four-domain axis captures
90.9%; adding HLE-Diamond and CritPt v2 Hard reduces that to 61.4%.
The second axis adds 29.0%, with the two exam-style panels on the
positive side and all four original workloads on the negative side.
This is evidence for an additional economic dimension. By contrast,
across three implementations of the same terminal tasks, the entire
interaction accounts for only 7.5% of log variation (19 API models),
or 2.0% at one common effort (15 models). See [factors](../../results/properties/factors.csv)
and [profiles](../../results/properties/profiles.csv). These are in-sample fits.

### A transfer rule with a falsifiable prediction

Hide a target column. From the remaining columns compute row log means
$r_m$ and the leading interaction coordinate, rescaled to $t_m\in[0,1]$.
Probe the two models attaining 0 and 1 on the target workload. Let
$\delta_i=\log I_{i,\mathrm{target}}-r_i$ at these endpoints. Then

$$
\boxed{\widehat I_m=\exp(r_m+(1-t_m)\delta_0+t_m\delta_1).}
$$

This rule is exact when the log model–board interaction has rank one and
its direction is revealed by the training boards: the target residual
after subtracting $r_m$ must be affine in $t_m$, so two points identify
it. Model-wide price updates add row offsets; source-board unit changes
add a constant offset. The probes absorb both kinds of offsets if prices
are applied consistently to the training and target columns.

For a second axis $u_m$, let $h_m=u_m-(1-t_m)u_0-t_mu_1$.
Choose $k=\arg\max|h_m|$, the third point forming the largest triangle
with the two fixed endpoints. Add
$(h_m/h_k)(\log I_k-\log\widehat I_k)$ to the predicted log SPI.
This extends exact identification to rank two when the training
interaction spans both directions. The source endpoints need no
target data. The optional third correction has magnitude up to that of
the measured discrepancy and vanishes at the original probes.

```python
from reprod_lab.research.properties import Anchors
from numpy.typing import NDArray
import numpy as np

def transfer(source: NDArray[np.float64], target_pilots: dict[int, float]) -> NDArray[np.float64]:
    probes: Anchors = Anchors.fit(source)  # models × source workloads
    return probes.estimate(target_pilots[probes.low], target_pilots[probes.high])["contrast"]
```

### Hold the target out before choosing the probes

For each of four workloads refit on the other three. Observe two target
model menus, not just two single attempts. Evaluate the other **18**
models. Compare `scale` (mean anchor log correction to source geometric
means), `nearest` (transfer the source with the closest pilot log ratio,
calibrated for scale), and `contrast` (the equation above). Every method
uses the same probes. The target's own distribution, prices, and grading
can differ; no test score is used to choose anchors.

| Target | Scale ρ | Nearest ρ | Contrast ρ | Contrast factor error | Retained by contrast winner / best of its first three |
|---|---:|---:|---:|---:|---:|
| Terminal | .730 | .878 | .853 | 1.44× | 100% / 100% |
| Science | .521 | .874 | .917 | 1.82× | 100% / 100% |
| Documents | .478 | .866 | .825 | 1.84× | 100% / 100% |
| Automation | .783 | .606 | .938 | 1.46× | 78.8% / 100% |

Compare [all held-out results](../../results/properties/pilots.csv). A random
three-model shortlist's expected best retains 39.0–54.3% over these folds,
computed exactly over equally likely subsets. Four folds sharing source
boards are exploratory, rather than a universal performance guarantee.
The shortlist outcome assumes measuring the finalists to identify its
best model. The probe and evaluation costs are separate from steady-state SPI.

**Failure test.** On the six-domain cohort evaluate two and three probes
on the same 16 held-out models ([third probe](../../results/properties/third_probe.csv)).
On Documents, the second axis increases rank correlation from .326 to .782
and the top-three retention from 38.3% to 100%. But picking only its
first choice worsens from 38.3% to 15.0%. On CritPt the second axis lowers
rank correlation from .815 to .679. More axes need a task-matching signal.
The appropriate use is a small **audition set**, followed by direct
measurement on that workload. A zero measured pilot prevents this
log-space fit and is recorded as `zero_anchor`; other held-out zeros
remain in rank and regret. Factor errors are
$\exp\{\operatorname{mean}|\log(\widehat I/I)|\}$ on positive targets.

## 6. A paired uncertainty check at recorded prices

The [native trial ledger](../../data/observations/native_trials.csv) allows
an uncertainty calculation that aggregate AA prices cannot support.
Require all 330 per-trial dollar costs to be present and positive, their
sum to match the published total to the nearest cent, and the pass total
to match exactly. Keep failed runs including errors as graded in the
ledger. This leaves 21 settings across 14 models. Retain the audited
settings only; the candidate set is deliberately different from both
the full native price table and the direct API channel.

Resample the same 66 task IDs with replacement for all models, retaining
each task's five executions, their costs, and their grades together.
Recompute mean cost, mean pass fraction, and the optimal envelope on
every draw. In 4,096 draws (seed [117,13]), Gemini 4 Hydrogen, the
full-sample winner with 0.1337 SPI per reported USD, ranks first **54.5%**
of the time and among the first three **97.6%** of the time. The
Hydrogen minus GPT-6.1 Terra paired SPI/USD gap has 2.5th and 97.5th
percentiles −0.0661 and +0.0815. Such broad overlap at the decision
boundary favors evaluating several finalists. These are descriptive
task-resampling frequencies conditional on this audit and observed prices,
not the probability of winning on an arbitrary production workload.
[Full table](../../results/properties/native_clusters.csv).

## 7. Reproduction and interpretation

Run `uv run reprod-lab market --studies`, or from the project root after
generating the [market](../../results/market) run just these tables:

```powershell
uv run python -c "from pathlib import Path; from reprod_lab.research.properties import run,native_clusters; out=Path('results/properties'); run(Path('results/market'),out); native_clusters(Path('data'),out)"
uv run pytest -q tests/market/test_spi_properties.py tests/market/test_automation_legacy.py
```

* The script consumes `rows.csv` and `models.csv`, validates the
  normalized SPI reconstructed from resource-level charges, and treats
  only binary panels as pass probabilities. The cost bridge requires
  exact settings on each matched pair. The fixed-effort priority is
  persistent, max, xhigh, high, medium, low, none, then the first other
  common label in lexical order. This aligns labels, not reasoning tokens.
* `api` covers currently priced direct endpoints, including estimates
  identified in the market's method column. `board` retains recorded
  benchmark prices, including past tariffs. `hosted`, `archive`,
  `subscription` and `retired` remain separate. Use the channel and plan
  keys every time. Related plan tiers often share a measurement series.
* Within a block we select the same models across all specified boards.
  Profiles include zeros; log decompositions use the positive submatrix.
  Pilot fits filter on **training positivity only**, with at least five
  unseen candidate models. The forecast code reports all eligible folds
  including zero-anchor cases. The additional blocks test versions of
  Terminal-Bench, native versions, SWE variants, Aider variants and a
  larger workflow basket when they overlap. Small or dependent panels
  are diagnostics.
* Ranks and decisions are empirical quantities, conditioned on source
  snapshots, harnesses and charges. The ±10% debit test and provider
  deletions are sensitivity analyses. Shared task counts alone do not
  identify the distribution of *paired* task-level price and grade
  differences. For that experiment see the
  [paired GPT-6.2 Codex bootstrap](saturation-results.md).
* All arithmetic and comparisons run at full precision. Derived CSV
  tables other than native clusters use eight significant digits; use the full market rows for
  repricing. Repeating near-tied rankings at the rounded precision can
  produce artificial ties.

**Research context.** The problem resembles
[BenchPress](https://www.microsoft.com/en-us/research/publication/you-dont-need-to-run-every-eval/)
in inferring an incomplete model scorecard. Here the response is log
reliability-adjusted capacity; a previously unseen *workload* is calibrated
with a few measured models. [Huang](https://arxiv.org/abs/2609.07785)
motivates fixing comparison support and utility; [Srinivasan and Menzies](https://arxiv.org/abs/2611.21515)
motivate measuring shortlist value and controlling the billing rule.
[Artificial Analysis](https://artificialanalysis.ai/methodology/intelligence-benchmarking)
and [Zapier](https://zapier.com/benchmarks) show why the unit is an entire
attempt with failures, caching and reasoning costs rather than a nominal
token price. These sources motivate the design; the numerical estimates
above are computed from this repository's snapshot.
