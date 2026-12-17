# Can two rows stand in for the whole plan?

2026-12-17 · reprod-lab 0.1.0, Python 3.14.7 · [desk rule and theory](../theory/saturation.md) · [calculator](../../results/calculator.html) · [meter assumptions](../sources/leaderboards.md) · [input hashes](../../results/baseline/saturation/saturation.json)

**Question.** How much useful work can one seat supply when there is
always another task to attempt? Can someone looking at a board reproduce
the useful part of a full multi-setting comparison?

**Answer.** For pass fraction $p$, comparable average charge per attempt
$c$ and sustainable allowance $B$, keep a column $H=Bp^2/c$. Scan for a
complementary row when higher quality is available at a different price.
On 180 plan–board cells the strongest one-mode score understated the
full index by a median 2.04%. Retaining the best two options cut that to
0.09%. When known, use the actual loss of a failed task to choose an
operating point. Counting verified completions, weighting by difficulty
and valuing actual human hours are different objectives.

## 1. One worked lookup

Take the [AA Terminal-Bench 4.1](https://artificialanalysis.ai/evaluations/terminalbench-4-1)
component of [Astra 6.3](https://artificialanalysis.ai/models/gpt-6-3-astra),
averaging over failures as well as successes. The allowance proxy is
[one account study](https://www.reddit.com/r/codex/comments/1yj2zmz/astra_63_allowance_measured_its_good_gpt_models/),
$106.80 per sustainable week and $17.80 per five-hour window. Six full
window equivalents suffice. These are workload-specific estimates; see
[other calibrations](../pricing/weekly-quota-evidence.md).

| Effort | $p$ | $c$ (USD/start) | Single-row $N$ | $Np$ | $Np^2$ |
|---|---:|---:|---:|---:|---:|
| Low | 48.48% | 0.55061 | 193.97 | 94.04 | 45.60 |
| Medium | 60.61% | 1.25660 | 84.99 | 51.51 | 31.22 |
| High | 64.14% | 2.38986 | 44.69 | 28.66 | 18.39 |
| XHigh | 66.67% | 3.09644 | 34.49 | 22.99 | 15.33 |
| Max | 66.16% | 5.30263 | 20.14 | 13.33 | 8.82 |

The upper concave envelope in increasing charge order selects low, medium
and xhigh. On this point estimate high sits 0.20 percentage points below
the medium–xhigh chord. Xhigh is cheaper and measured slightly stronger
than max. The reliable conclusion here is small **marginal value** of
the other two settings, rather than a precise ordering of their true
probabilities. The three efficient rows also span the full 32-setting
Plus menu on this panel.

| Row added | Extra share of a week $\Delta d$ | $\Delta p$ | $r=\Delta p/\Delta d$ | $r\Delta p$ | Centroid task share |
|---|---:|---:|---:|---:|---:|
| Low | 0.005156 | 0.484848 | 94.04 | 45.598 | 80.50% |
| Medium | 0.006610 | 0.121212 | 18.34 | 2.223 | 15.76% |
| XHigh | 0.017227 | 0.060606 | 3.52 | 0.213 | 3.74% |

Numerically $H=45.60$, $H_2=47.82$, $I=48.03$. The saturated centroid
passes 72.05 jobs/week at $p_{\rm eff}=I/R=51.07$%. Optimizing just that
mean quality gives 77.76/week at 78.63% low and 21.37% medium by tasks.
This is **one** choice of operating target. An externally required 60%
would instead select 5% low and 95% medium for 52.47/week. Charging a
failure as much as the value of one success selects medium alone, yielding
51.51 passed, 33.48 failed and 18.03 net success-equivalents/week.

The [cost view and output view](../../results/baseline/saturation/saturation_bands.csv) have equal
total $I$. Attribution differs. A 1% local increase in the sustainable
volume of *just low*, holding probabilities and other vertices fixed,
increases $I$ by about 0.913%; medium gives 0.079%, xhigh 0.007%.
The corresponding local pass-rate elasticities are 1.528, 0.374 and
0.098. These elasticities tell the reader which metering or grading
observation is worth improving. Proportional changes to the common
allowance affect all three modes jointly.

### 1.1 When the cheaper model wins: GPT-6.2 Sol and GPT-6.2 Astra

[Open the comparison](../../results/calculator.html#pair) (模型对读) ·
[Sol](https://artificialanalysis.ai/models/gpt-6-2-sol) ·
[Astra](https://artificialanalysis.ai/models/gpt-6-2-astra) ·
[ten starting rows](../../results/baseline/saturation/saturation_rows.csv) ·
[quota series](../../data/quotas/weekly.csv).

Same 2026-12-17 AA Terminal-Bench 4.1 snapshot as above. Each row is
pass@1 over 66 tasks × three repeats, with all attempts in the cost
denominator. Infinite fresh demand describes the workload; the empirical
distribution comes from those 66 tasks. Normalize each row to a share of
one Plus week using the Dec 12 [measurement series](https://www.reddit.com/r/codex/comments/1yj2zmz/astra_63_allowance_measured_its_good_gpt_models/):
USD 46.80 for Sol, USD 35 for Astra if run exclusively. These are two
exchange rates for the same allowance, conditional on enough usable windows.

| Model | Effort | Pass | USD/start | Week/start | Passes/week | $Np^2$ |
|---|---|---:|---:|---:|---:|---:|
| Sol | Low | 37.88% | 0.35004 | 0.748% | 50.64 | 19.18 |
| Sol | Medium | 53.54% | 0.67749 | 1.448% | 36.98 | 19.80 |
| Sol | High | 58.08% | 0.77057 | 1.647% | 35.28 | 20.49 |
| Sol | XHigh | 55.05% | 0.93389 | 1.995% | 27.59 | 15.19 |
| Sol | Max | 60.10% | 1.29354 | 2.764% | 21.74 | 13.07 |
| Astra | Low | 51.01% | 0.79539 | 2.273% | 22.45 | 11.45 |
| Astra | Medium | 59.09% | 1.75490 | 5.014% | 11.79 | 6.96 |
| Astra | High | 62.12% | 2.49937 | 7.141% | 8.70 | 5.40 |
| Astra | XHigh | 66.16% | 2.88079 | 8.231% | 8.04 | 5.32 |
| Astra | Max | 64.65% | 4.65800 | 13.309% | 4.86 | 3.14 |

Astra passes more often at all five matched effort labels. But labels
are not a resource unit: Sol High costs 27.55% less weekly allowance than
Astra Low, while passing 7.07 percentage points more often. Sol Max also
dominates Astra Medium at the observed point estimates. In increasing
debit order, the surviving menus and their cost-side index increments are:

| Menu | Steps and increments | $I$ | Best two-row index | Centroid task weights in step order |
|---|---|---:|---:|---|
| Sol | Low 19.1832 → High 4.5419 → Max 0.0365 | 23.7617 | 23.7252 (Low, High) | 55.61%, 40.82%, 3.57% |
| Astra | Low 11.4499 → Medium 0.2382 → XHigh 0.1554 | 11.8435 | 11.8352 (Low, XHigh) | 86.87%, 3.34%, 9.79% |
| Both | Same Sol steps → Astra XHigh 0.0672 | 23.8289 | 23.7252 (Sol Low, High) | 55.61%, 40.82%, 1.38%, 2.19% |

Sol's 2.0063× index advantage factorizes into **1.5004× per API-equivalent
dollar** and **1.3371× in effective allowance**. A switch of the allowance
ratio $B_A/B_S$ past 1.5004 would flip the integrated ranking at unchanged
prices and pass rates. Equivalently, holding Sol at USD 46.80, Astra needs
USD 70.22 for parity. The alternative [ModelDial](https://modeldial.com/subscriptions)
Plus scenario (USD 52.80, USD 47.1438) gives 26.81 vs 15.95, a 1.68×
advantage. These are sensitivity scenarios rather than statistical bounds.

The Sol centroid passes 39.54 jobs/week at 46.92%; the Astra centroid
passes 17.90 at 52.76%. Their effective qualities differ. An external
average pass requirement puts the candidates on the **same** horizontal
slice. Solve it by mixing adjacent frontier vertices by numbers of new
jobs. The joint index rises by 0.28% over Sol, yet the best *feasible*
single model can give up substantial throughput in a specific slice:

| Minimum mean pass | Sol only | Astra only | Either model | Joint allocation by jobs |
|---:|---:|---:|---:|---|
| 55% | 36.44 | 15.17 | 36.44 | Sol Low 15.25% / High 84.75% |
| 60% | 22.16 | 11.05 | 22.16 | Sol High 5% / Max 95% |
| 61% | — | 10.37 | 17.06 | Sol Max 85.17% / Astra XHigh 14.83% |
| 62.5% | — | 9.52 | 12.68 | Sol Max 60.42% / Astra XHigh 39.58% |
| 65% | — | 8.44 | 9.05 | Sol Max 19.17% / Astra XHigh 80.83% |

At 62.5%, for example, the Astra weight is
$(0.625-119/198)/(131/198-119/198)=19/48$. The per-job weekly charge is
the average of the two debits with those job weights. It buys 20.29 starts
per week, hence 12.68 passes, 33.22% more than the best Astra-only line
at that floor. This is random assignment of fresh work before seeing
outcomes; a selective escalation after failure requires paired data.
A ceiling is the highest observed passing fraction, subject to finite-task
and harness variation.

Alternatively, at a known relative cost of failure, the joint optimum
progresses through Sol Low, Sol High, Sol Max and Astra XHigh as $\lambda$
passes 0.267, 1.227 and 1.328. At 1.955 the last row ties the outside option.
These are break-even prices for net work, not pass-rate targets. On this
particular panel restoring 6.3 Astra leaves its own three vertices as the
entire joint frontier. For a different harness compare like with like:
the single released Max rows of the [native board](https://www.tbench.ai/?efforts=all)
give Sol 17.55 vs Astra 3.31 in $I$, and the [Vals board](https://www.vals.ai/benchmarks/terminal-bench-4-1)
gives 15.00 vs 3.57. The same 66 tasks recur; the different runs probe
scaffold and cost sensitivity rather than independent task samples.

**Matched Codex check.** The [Sol manifest](https://raw.githubusercontent.com/harbor-framework/terminal-bench/71788847648a05b97493c29a954574376b6a968c/leaderboard/submissions/2026-11-17-4-1-0-gpt-6-2-sol-max-codex.json)
and [Astra manifest](https://raw.githubusercontent.com/harbor-framework/terminal-bench/71788847648a05b97493c29a954574376b6a968c/leaderboard/submissions/2026-11-17-4-1-0-gpt-6-2-astra-max-codex.json) use Codex
0.169.0 and Max. The [trial ledger](../../data/observations/native_trials.csv)
gives 203 vs 205 passes out of 330 each, with matched five-run totals
favoring Sol on 9 tasks, tied on 47 and favoring Astra on 10. The estimated
debits are 2.156% vs 11.654% of a week per trial, making Astra 5.41× as
costly in this client. That gives 28.53 vs 5.33 passes/week then 17.55 vs
3.31 in $I$. At fixed Max in AA the index ratio is 4.16×. The smaller
2.01× AA all-tier ratio mainly reflects Astra's option to run Low.

To reproduce the paired bootstrap, take the ChatGPT Plus native market
from [the holdout implementation](../../src/reprod_lab/study/holdout.py),
retain the two Max columns of its task × action × (pass, debits) array
and apply the same 4,096 multinomial task-mass vectors as `empirical`
(`default_rng([117,13])`, NumPy 2.5.5). For each draw, take the matrix
product with the task axis, recompute each $p$ and maximum fractional
debit $d$ from the weighted means, then divide the two $p^2/d$ values
*within the draw*. The 2.5th and 97.5th percentiles are 4.39× and 6.44×
for $I_S/I_A$ and −4.55 to +5.45 percentage points for $p_A-p_S$.
This resamples the 66 tasks with all five trials together, sharing the
same task multiplicities between models. It describes sensitivity to
task mix for **Codex Max only**, conditional on the quoted meter.

## 2. Put products on a common scale

Same AA terminal workload, single-attempt jobs, sufficient usable windows,
continuation permitted, base menu and no outside traffic. $R$ is the
maximum expected passes per sustainable week. $I$ is the integrated
reliability-adjusted capacity index, in perfect-job equivalents per week.
Net is priced at $\lambda=1$. The last column is $4.348125 I/$ monthly fee,
using the price in the quoted currency.

| Product | Fee/mo | $R$ | $H$ | $H_2$ | $I$ | Net | Index / USD |
|---|---:|---:|---:|---:|---:|---:|---:|
| ChatGPT Plus | $20 | 94.04 | 45.60 | 47.82 | 48.03 | 18.03 | 10.44 |
| Claude Pro | $20 | 29.04 | 13.40 | 13.71 | 14.09 | 4.56 | 3.06 |
| Google AI Pro | $19.99 | 25.12 | 13.59 | 13.92 | 13.95 | 6.71 | 3.04 |
| OpenCode Go | $10 | 53.59 | 28.96 | 29.01 | 29.01 | 8.01 | 12.62 |
| OpenCode Go Plus | $40 | 214.36 | 115.84 | 115.95 | 115.95 | 32.05 | 12.60 |
| GitHub Copilot Pro+ | $39 | 22.88 | 7.05 | 8.16 | 8.55 | 3.38 | 0.95 |
| ChatGPT Pro 100 | $100 | 881.26 | 427.28 | 448.10 | 450.10 | 168.94 | 19.57 |
| Claude Max | $100 | 145.18 | 67.00 | 68.58 | 70.44 | 22.81 | 3.06 |
| Google AI Ultra 5× | $99.99 | 124.56 | 67.38 | 69.00 | 69.20 | 33.26 | 3.01 |

[All package cells](../../results/baseline/saturation/saturation.csv) · [each model within each plan](../../results/baseline/saturation/saturation_models.csv) · [individual matched rows](../../results/baseline/saturation/saturation_rows.csv).
Large plans here have enough work and concurrency to use their allowance.
In contrast, the [limited queue](experiments.md) pays for unused capacity.
OpenAI Pro uses a [modelled tier conversion](../pricing/weekly-quota-evidence.md);
comparing the same source, ModelDial, reduces the Plus score to 44.44.
The relative gain is a scenario about inclusion, not a guaranteed subscription
multiplier. Claude is [headless](../pricing/claude-quota-evidence.md), Google uses
[weighted Antigravity charges](../pricing/google-evidence.md), and OpenCode uses
[the quoted Go rates](../pricing/opencode-evidence.md). All consumption assumptions are
held fixed across the operating points within a run.

**What changes the choice?** Claude Pro and Google AI Pro differ by less
than 1% in $I$. Their net-output order switches when failure loss reaches
30.48% of one success. On the entire range $0\le\lambda\le1$, Plus has
at least 1.232 times Go's absolute net value. Per subscription dollar
Go leads until $\lambda=0.9653$, then Plus through 1.
The comparator uses all kinks of the net envelope rather than just its
endpoints. [All switches](../../results/baseline/saturation/saturation_pairs.csv) ·
[derivation and robust fixed mixes](../theory/saturated-choice.md).

![Failure-cost switches](../../results/baseline/figures/saturated-decisions.png)

Coverage matters more than a close numerical result. Under the [sensitivity
runs](../../results/baseline/saturation/saturation_stress.csv), removing region-limited Muse Ember
takes Go's AA terminal index from 29.01 to 10.35. Interactive Claude Pro
rises to 17.61. The Google account-quartile scenarios give 12.92–14.65.
Changing from the quadratic index to the cubic moment changes the Claude
and Google comparison to 7.64 vs 8.19. Compare products on the same board;
for example [AutomationBench](https://zapier.com/benchmarks) instead gives
96.15 for Google AI Pro and 72.11 for Plus, even though Plus has higher
raw throughput on that board.

## 3. How much does a short lookup miss?

Use `1 − shortcut / I` on each positive-index menu. A mode is one attainable
policy vertex. In this base snapshot the best one-mode score agrees with
the best physical row in each menu. With independently usable credit lanes
a vertex can combine multiple physical settings. Inclusion in different
plans repeats many rows; these counts describe the lookup domain, not an
independent sample.

| Domain | Count | H median gap | H₂ median gap | H₂ 95th percentile | H₂ worst |
|---|---:|---:|---:|---:|---:|
| All plan × panel | 180 | 2.04% | 0.09% | 4.80% | 8.69% |
| At least two efficient modes | 153 | 4.47% | 0.28% | 5.73% | 8.69% |
| Unique rescaled shapes within each panel | 106 | 2.15% | 0.08% | 4.75% | 8.69% |
| Model × plan × panel with ≥2 efficient modes | 625 | 4.93% | 0.07% | 3.21% | 7.63% |

Recompute from [compression statistics](../../results/baseline/saturation/saturation_compression.csv)
and [optimal shortlists](../../results/baseline/saturation/saturation_shortlist.csv). At least
95% of the integrated score was retained by one mode in 116 cells, two
in 55 more, and three in the remaining nine. Of the 2,296 within-panel
pairs separated by a factor of at least 1.10 in the full index, the best
single mode reversed or tied three orders and the best pair zero. This last
count also follows mathematically from the largest loss observed:
$1.1(1-0.08691)>1$. It is a check on score compression, not a prediction
of ranking accuracy against usage logs.

## 4. Does the rule transfer to unseen work?

[Holdout results](../../results/baseline/saturation/saturation_holdout.csv) · [evaluation code](../../src/reprod_lab/study/holdout.py).
For each of 24 random partitions into two halves, train in both directions
(seed 117). Split by repository on SWE-rebench, by task on the terminal
board. Each held-out half supplies an empirical distribution for an **endless**
stream of fresh jobs; the number of examples in a fold is not a demand limit.
Use every saved trial and its charges. A rule chooses a recipe and its
switch/abstention prices using the training half. Keep the task shares fixed
for each price and let the number of jobs adjust to actual held-out mean
charges, just as a backlogged worker would run until its credit was spent.

On each training interval $[l,h]$ that selects one recipe, apply held-out
$p,N$ to get the signed contribution $N(h-l)(2p-l-h)$. Keep negative
economics. The denominator for comparison is the test-side perfect-information
index, reoptimized with full knowledge of the held-out distribution.
For one fixed choice with price cutoff $\hat p$, the loss relative to an
oracle knowing the true $p$ is exactly $N(\hat p-p)^2$. This gives the
quadratic formula a decision test beyond numerical integration.

| Rule | Five historical effort ladders | 24 native plans with ≥2 complete options |
|---|---:|---:|
| Always pick lowest cost | 84.77% | 93.24% |
| Always pick highest success rate | 54.41% | 24.85% |
| Highest $Np$ | 87.30% | 93.22% |
| Success-density effort centroid | 66.96% | — |
| Best single $Np^2$ | 88.29% | 94.57% |
| Two options, switch at fitted prices | 90.34% | 94.67% |
| Full price curve | 90.61% | 94.71% |

Each cell averages within-object ratios of mean realized to mean oracle
integral over 48 splits. The historical ladders use recorded dollars, not
retail allowances. They are the paired panels of the [centroid study](experiments.md#2-run-the-centroid-proposal-and-test-its-alternative).
They directly test interpolation with assignment density proportional to
success. All fixed rules, including that centroid, can abstain above their
training hit rate. The live-menu test uses [billable native records](../theory/saturated-clocks.md);
there is no common distance between different model names to define a
meaningful ordinal effort centroid across a plan. Extra settings can overfit:
on historical Opus 4.8 the one-mode rule retains 94.5% and full choice 93.8%.
These percentages are conditional on the specified decision criterion.
They do not estimate the percentage of real human effort saved.

## 5. How reliable are the inputs?

1. **Harness and menu changes.** Match exact model and effort names between
   AA and Vals on the same 66 task identities. Plus goes from 48.03 with
   all 32 AA options to 13.24 on the four common ones; Vals reports enough
   data for an index of 15.77 on those four. Applying the four-option AA
   policy to Vals yields 15.59. Much of the full-menu difference is coverage.
   [Common-menu transfer](../../results/baseline/saturation/saturation_transfer.csv) also decomposes
   a change in $I$ into a grade and a debit component by averaging both
   replacement orders. No claim is made that either component is causal.
2. **Task sampling.** Refit the entire menu over 4,096 paired resamples
   of the 66 task IDs (all five replicates stay together). These use the
   36 complete configurations with original trial-level grades, a strict
   subset of the native board. The nominal Plus minus Google index is
   +1.54; its empirical 2.5–97.5% interval is −7.17 to +7.37. The nominal
   Plus minus Go index is −6.37, with interval −15.48 to +1.26.
   [Results](../../results/baseline/saturation/saturation_resampling.csv) describe task-population
   instability, not meter or account uncertainty.
3. **Value of a pass.** An external set of 31 reconciled configurations in
   15 model families, disjoint by configuration from the 36 complete choices,
   supplies a common difficulty percentile. For each of 29 plans the
   [value table](../../results/baseline/saturation/saturation_value.csv) compares selectors based on
   counts, quadratic scores, difficulty weights and expert-hour weights.
   For instance Plus's Sol max has 28.53 raw passes, 22.00 difficulty-weighted
   jobs and 214.22 hours of *reference workload* per saturated week. The
   board-only difficulty shortcut $Np(0.4+0.6p)$ estimates 21.94 on this row.
   The [family-held-out study](../theory/saturated-work.md) explains why this correction
   helps for difficulty whereas $p$ alone better predicts expert work.
4. **Meter versus dollars.** Use a disjoint block of account-level spend when
   possible. The [Nov 19 same-six-task study](../sources/end-to-end-evidence.md)
   reverses the order of two Google modes under common-dollar accounting
   versus observed depletion. With those historic meter readings
   `uv run reprod-lab observed results/baseline/workload/measured_example.csv` returns
   $R=156.20$ and $I=130.16$ per normalized pool. This small, scaled example
   diagnoses the conversion; it is not a measured week of 156 deliverables.
5. **Interrupted work and concurrency.** For a single operating point the
   physical rate with free continuation is $Np$. On the native full-trace
   panel, a hard stop can favor cheap completions or discard good work.
   For example the Claude Pro Opus max estimate becomes 7.98 instead of
   9.00 per week. In the modeled Pro 500 case, saturating the Sol max budget
   requires at least six fully utilized parallel slots. [Clock equations,
   brackets and simulation](../theory/saturated-clocks.md) distinguish scheduling
   limits from the purchasing index.

**Reading advice.** For decisions, use $H$ for an immediate estimate,
$H_2$ when the ladder spans both cheap and high-reliability modes, and
$V(\lambda)$ when the actual work supplies its own price of failure. Use
$I$ to compare the entire menu under one common reference convention.
Honor the measurement resolution: near-ties call for checking eligible
models and the price of failure before further decimal places.
