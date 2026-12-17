# Finite demand: how much work gets through a particular week?

For the main, permanently backlogged question, see [saturated productivity](../theory/saturation.md) and [the full-market results](saturation-results.md). The service curve here evaluates the narrower finite-queue decision.

**2026-12-17 · Reproduction study.** [Interactive calculator](../../results/calculator.html) · [One row per plan](../../results/baseline/replay/scorecard.csv) · [Methods](../theory/model.md) · [Rebuild](../../README.md)

**Decision:** benchmark a subscription by the distribution of distinct accepted jobs on the same incoming queue. Use an attainable frontier to choose effort and a held-out replay to estimate what a week delivers. Integrate over **delivery targets**, not nominal effort levels: the area is mean output and twice the area times the centroid height is expected output in the poorer of two independent weeks. See [the decision example](#5-integrate-over-the-buyers-targets) and [proof](../theory/policy-theory.md#6-a-centroid-with-an-interpretation-in-completed-work).

This is a reanalysis of public evidence. The runs are real recorded trials. Billing those trials through a subscription and replaying weeks are experiments on a model. The same-account experiments in Section 1 are separate. A passed benchmark is a proxy for an accepted deliverable; shipped code, retained usage and net developer hours require their own observations.

## 1. Test the conversion from advertised value to completed jobs

In [SubscriptionBench](https://github.com/data-john/SubscriptionBench/blob/7cc2a1f9fd3433da6d94926f54d15f457ec61fc0/site/data/benchmark_data.json), three configurations attempted the same six SWE-bench Verified issues through Antigravity on Google AI Pro on Nov 19. [An independent same-day experiment](https://www.subvalue.app/data/google-ai-pro-quota-2026-11-19.csv) implied about $105/week on both Gemini models. We test that bridge using the **actual task charges and outcomes**, rather than a separate proxy task cost.

| Setting | Accepted | Logged API equivalent | Published normalized pool used | Passes/pool from $105 | Passes/pool from depletion |
|---|---:|---:|---:|---:|---:|
| Hydrogen medium | 4/6 | $1.291 | 2.666% | 325.35 | 150.05 |
| Neon low | 5/6 | $1.938 | 3.201% | 270.91 | 156.20 |
| Neon medium | 5/6 | $3.774 | 5.586% | 139.09 | 89.51 |

Dividing $105 by spend per success favors Hydrogen by **20.1%**. Debiting the measured pool favors Neon low by **4.1%**. The first is a price transfer; the second is a local extrapolation from small blocks. The source normally scales a five-hour delta by 3.5 rather than observing a whole week. That common factor cancels in the ratio. Changing one grade could reverse the close comparison. This identifies a problem in treating dollar equivalents as fungible; it is not evidence that Neon universally wins. [Direct evidence, overlap checks and definitions](../sources/end-to-end-evidence.md) · [recomputed rows](../../results/baseline/workload/meter_check.csv).

A different failure occurs even under a published rate card. On the [SWE-rebench MiniMax M3 traces](../sources/benchmark-evidence.md) the recorded $1.0649/start and 45.64% pass rate give OpenCode Go 5.91 passes/week. With the [Go short-context prices](https://opencode.ai/inference/go/v1/models) the very same traces cost $0.5324/start, giving **11.83**. Using a full weekly burst each week gives 25.71. [Go](https://opencode.ai/docs/console/go/#usage-limits) has three overlapping clocks: 20% of month per five-hour window, 50% per week, and 100% per month. A sustained week can spend 22.998% of the month. That alone explains a **2.17×** peak-to-flow ratio. Long calls change the multipliers; see [repricing details](../pricing/opencode-evidence.md).

## 2. Run the centroid proposal and test its alternative

[Artificial Analysis (AA) Terminal-Bench 4.1](https://artificialanalysis.ai/evaluations/terminalbench-4-1) grades 66 tasks three times each. We reconstructed per-task prices from [GPT-6.3 Astra's individual evaluation contributions](https://artificialanalysis.ai/models/gpt-6-3-astra), rather than pairing a component score with the overall index price. The Plus calibration is the $106.80/wk, $17.80/5h [community estimate](https://www.reddit.com/r/codex/comments/1yj2zmz/astra_63_allowance_measured_its_good_gpt_models/). This subsection assumes enough windows, an abundant queue, transferable API-equivalent burn and a fixed mini-swe-agent harness. It isolates the estimator.

| Effort | Pass@1 | USD/start | Starts/week | Passes/week |
|---|---:|---:|---:|---:|
| Low | 48.48% | 0.551 | 193.97 | 94.04 |
| Medium | 60.61% | 1.257 | 84.99 | 51.51 |
| High | 64.14% | 2.390 | 44.69 | 28.66 |
| XHigh | 66.67% | 3.096 | 34.49 | 22.99 |
| Max | 66.16% | 5.303 | 20.14 | 13.33 |

The success-density centroid of a piecewise-linear path with equal effort spacing selects 62.59% reliability and $2.50/start: **26.71/wk**. Uniform task density gives 27.47. Changing to the cost axis with success density gives 63.83% and 22.71. At the rank centroid's own 62.59% target, a feasible 67.29% medium + 32.71% xhigh mix costs $1.86/start and produces **35.97/wk, +34.65%**. Max is slightly below xhigh on this sample despite greater cost. High is above the lower cost hull. The mix avoids both. At a 60% floor, 5% low + 95% medium gives 52.47/wk. Its gain over the best eligible single setting, 51.51, is just 1.86%. Large gains over the centroid and small gains over a good single setting can coexist. [Ladder estimates](../../results/baseline/workload/ladders.csv) · [allocation details](../../results/baseline/workload/policies.csv).

![Centroid and paired holdouts](../../results/baseline/figures/centroid.png)

**Does equal fitted quality survive task changes?** We fit on other tasks and evaluate the actual mixed predictions with 20 repetitions of five-fold holdout. SWE-rebench groups by repository, Terminal-Bench by task. Only issues with positive cost observations across the entire ladder enter. Here the denominator is recorded USD, keeping the meter conversion out of this test. Each cell reports change in passes per dollar and change in pass rate in percentage points versus the rank centroid.

| Paired ladder | Issues | Fit to same mean pass rate | Add paired margin, z=1.645 |
|---|---:|---:|---:|
| GPT-5.5 (2 settings) | 110 | +0.0%, 0.00 pp | +0.0%, 0.00 pp |
| Claude Opus 4.8 (4) | 109 | +9.8%, −0.85 pp | −0.4%, −0.28 pp |
| GPT-6 Astra (5) | 66 | +5.0%, −1.30 pp | +2.6%, +0.08 pp |
| Claude Fable 5.1 (5) | 65 | +35.0%, −0.57 pp | +9.0%, +0.21 pp |
| Claude Opus 5 (5) | 63 | +6.4%, −1.68 pp | +0.5%, +0.01 pp |

There is a systematic reason to keep the centroid as a control: every multi-tier point optimizer here lost some reliability on the held-out work. A paired uncertainty penalty shrank the displacement, usually at some efficiency cost. It is an empirical regularizer, not a guarantee. For GPT-6 Astra the held-out point optimizer's conditional bootstrap interval for change in pass rate was −2.45 to −0.25 pp. For Fable 5.1 the margin's throughput gain interval was +5.0% to +12.9%. These are 4,096 resamples of the held-out units with policies fixed, not independent replications of the entire selection procedure. Historical Fable and Opus labels use the reconstructed trial-level outcomes; see [audit](../sources/expert-hours.md). [All nine rules and intervals](../../results/baseline/workload/centroid_holdout.csv) · [derivation](../theory/model.md#5-the-price-of-sampling-noise).

## 3. Compare plans on the same job population

The width of the jobs axis is a choice. Start with the same AA task set and one attempt per job. This is a **quota-only capability experiment**; agent-hour, human-review and individual short-window effects enter Section 4. The number in parentheses is the count of joined options, not independent users.

| Plan | 20 incoming jobs | Unlimited demand | ≥55% among starts | ≥60% | ≥65% | Area under F, uniform 0–1 |
|---|---:|---:|---:|---:|---:|---:|
| ChatGPT Plus (32) | 13.33 | 94.04 | 63.16 | 52.47 | 26.80 | 55.73 |
| Claude Pro (10) | 12.03 | 29.04 | 22.34 | 12.30 | 7.36 | 16.82 |
| Google AI Pro (11) | 12.92 | 25.12 | 24.26 | 18.61 | 12.06 | 15.67 |
| OpenCode Go (27) | 11.11 | 53.59 | 15.58 | 3.60 | 2.18 | 29.76 |

The first two columns use no quality floor. The rest assume a saturated queue. Raising the floor reverses the order of Google and Claude, and drops Go sharply. The enormous allowance of a cheap setting has little use when the next job must be more reliable. At 60% the Go combination has to place 42.14% of starts on an expensive Kimi setting to offset Ember's measured 54.04%. Changing the mix of demand also flips ranks: on the point estimates Google AI Pro overtakes Claude Pro at low demand, while Claude leads past 45.3 tasks. Boundaries are descriptive, particularly near empirical ties.

![Quantity and quality frontiers](../../results/baseline/figures/frontiers.png)

**Changing the evaluation changes the answer.** With unlimited demand at a 60% floor, the [Zapier workflow](https://zapier.com/benchmarks) estimates are 95.51/wk for Google AI Pro and 74.02 for Plus; for the AA terminal tasks the order is reversed. These are different jobs, scores and cost distributions. In the [same 66 tasks evaluated by Vals](https://www.vals.ai/benchmarks/terminal-bench-4-1), Sol max passes 58.08% versus AA's 60.10%. A policy just clearing a floor in one run can miss it in another. Restricting to the four exact Plus model-effort choices common to those panels, one fixed policy feasible at 60% under **both** gives a worst-case 19.52/wk. Allowing all 32 AA options in one source yields 52.47; the difference includes menu coverage. [Implementation risk](../../results/baseline/workload/implementation_risk.csv) · [held-menu upgrades](../../results/baseline/workload/upgrades.csv).

**A pooled score can sacrifice an entire class.** On a declared mix of 50% terminal, 25% science, 25% documents, Plus optimized only for unlimited count can report 161.04 passes/wk while assigning the terminal half to a setting with **zero observed passes**. Its overall rate is 5.94%. Require an overall 50% plus 55% / 50% / 20% within the three classes and output is 53.13/wk. At a pooled 50% alone, an informed type router delivers 53.30 vs 45.03 for blind assignment on the same menu. These are in-sample frontiers; class labels are known before dispatch. [Breakdown](../../results/baseline/workload/routing.csv).

## 4. Put the candidate policies through a week

Start a new 20-job queue, hold it out of policy training and replay measured trial-level charges, outcomes and wall times. Five non-overlapping windows, four active agent-hours in each; three human hours, three minutes per review and eight more on a failure; no paid overage. Feedback allocation recomputes feasible remaining volume after each attempt. Process new work first, then use spare capacity for one fresh retry of failures under perfect verification. The retry draws a different saved trial of **the same task at the same setting**. No duplicate credit. Monthly allowances are smoothed to a week. [Method and clock](../theory/model.md#6-the-finite-week-experiment).

| Plan and monthly fee | Available settings in replay | Mean | P10–P90 | ≥12 of 20 | Fee per verified job |
|---|---:|---:|---:|---:|---:|
| ChatGPT Plus · $20 | 9 | 13.40 | 11–16 | 83.5% | $0.34 |
| OpenCode Go · $10 | 8 | 12.27 | 9–16 | 63.2% | $0.19 |
| Google AI Pro · $19.99 | 2 | 11.82 | 9–15 | 57.0% | $0.39 |
| Claude Pro · $20 | 2 | 3.55 | 2–6 | 0/8,448 | $1.29 |
| ChatGPT Pro 100 · $100 | 3 | 14.23 | 12–17 | 92.3% | $1.62 |
| Google AI Ultra 5× · $99.99 | 2 | 12.57 | 9–16 | 67.6% | $1.83 |
| Claude Max · $100 | 3 | 9.60 | 7–13 | 21.7% | $2.40 |

These are conditional outputs of a fixed scheduling rule, not claims about the maximum capability of each subscription. The distribution is over 8,448 pseudo-weeks from 2,112 balanced sets of 20 held-out jobs, reusing 66 tasks; the interval describes **week-to-week variation**, not accuracy of the mean. Primary replay: 36 distinct configurations with complete telemetry joined to 29 plans, drawn from the 23,760-trial archive. The full [scorecard](../../results/baseline/replay/scorecard.csv) includes Kilo, Command Code, GitHub Copilot, Kimi CN and GLM CN. Fees are local monthly rates; the division uses the ratio of long-run total fees to long-run total passes.

* [ChatGPT](../pricing/weekly-quota-evidence.md) uses Codex, with the Plus community exchange rates and ModelDial's modeled Pro tiers. In feedback mode, Astra 6.3 max gets 55.16% and Sol 6.2 max 44.84% of Plus starts. Changing the Plus calibration and menu to ModelDial gives 13.41. Halving available allowance gives 11.21.
* [OpenCode Go](../pricing/opencode-evidence.md) reprices external agent traces through its own rate card. DeepSeek V4.1 Flash 1214 max gets 96.48% and Kimi K3.1 Pro max 3.52%; both trajectories used Claude Code. Go supports that client. The assumption is the **same model behavior and completed trace** through a different backend. Check [Global-region eligibility](https://opencode.ai/docs/console/go/#enable-restricted-models). Removing DeepSeek and region-limited Ember leaves **3.83** under this complete-trace menu; the peak-tariff case gives 12.30 after adaptation. These are material qualifications to the price advantage.
* [Google](../pricing/google-evidence.md) uses Antigravity CLI Hydrogen and Carbon high. The more expansive sensitivity includes Neon xhigh with missing charges imputed from training only; it gives 11.68. Plus and Go beat each other in **58.6%** and **27.1%** of paired weeks with 14.4% ties; Go vs Google has 48.9% Go wins and 35.9% Google wins. See [paired differences](../../results/baseline/replay/replay_differences.csv).
* [Claude](../pricing/claude-quota-evidence.md) uses the **max-only** Opus/Sonnet options recorded on the native board and a headless meter estimate. Opus averages 0.883 of a five-hour allowance per attempted task in this scenario; short windows bind. Transferring the same trials to interactive metering gives **6.74**. Opus reconstructed 216 passes versus the board's 217; restricting to exact reconciliations retains only Sonnet and gives 2.18. This menu is especially unrepresentative of a person using medium effort. With five windows, the same review budget and 20 jobs, the AA multi-effort mean model instead estimates **10.46** headless (92% Opus medium and 8% Sonnet high) or **11.69** interactive. AA uses another harness, one attempt and no wall-clock cap. Reproduce with `compare --panel terminal --plan "Claude Pro" --demand 20 --windows 5 --review-hours 3` and add `--claude-mode interactive` for the latter.

**Policy is part of the treatment.** A fixed blind training mix on Plus yields 12.15, online feedback before retry 12.93 and feedback followed by deferred retry 13.40. The much simpler best-rate setting followed by retry achieves 13.17. On Go the simpler rule yields 12.35, slightly above 12.27. No one scheduler is assumed optimal. For OpenCode Go Plus feedback delivers 12.12; both tiers deliver 12.35 when the rate-first rule stays with DeepSeek. A larger feasible set cannot reduce its optimum. A spending rule can over-upgrade and reduce realized output. [Policy rows and sensitivities](../../results/baseline/replay/replay.csv).

**Which estimator predicts a week?** We froze the same assignment in each holdout. The target is mean deliveries among 64 unseen queues per split. Equal weight to each of 29 plans, each with 132 splits:

| Estimator | Mean absolute error, deliveries/week | Signed bias |
|---|---:|---:|
| Treat affordable starts as deliveries, limited by incoming jobs | 8.81 | +8.80 |
| Multiply all arrivals by pass probability, ignoring cost | 3.10 | +2.62 |
| Affordable starts × pass probability | 2.15 | +1.44 |
| Add mean human and agent budgets | 1.85 | +0.84 |
| Resample training jobs with their costs, outcomes and clock | 1.62 | +0.15 |

The distributional estimate reduces error by **24.6%** relative to the quota-plus-success estimate, and wins on 27/29 plans. Weighting each of nine product families equally changes the two figures to 2.18 and 1.65. This comparison checks the handling of cost variability and interruptions inside the model. The physical transfer from token usage to subscription consumption is common to prediction and target, and needs evidence like Section 1. [Prediction errors](../../results/baseline/replay/calibration.csv).

## 5. Integrate over the buyer's targets

Let the horizontal axis be a weekly delivery target and the height be the
chance of hitting it. These [20 step heights](../../results/baseline/replay/service.csv) can
be evaluated without choosing a conversion from API prices to perceived
intelligence. [Area and centroid](../theory/policy-theory.md#6-a-centroid-with-an-interpretation-in-completed-work)
combine into a stability measure in jobs: the expected lower count among
two independently drawn weeks. It penalizes variation at the same mean.
The result is a preference-sensitive score; target hit rates remain available.

| Reference policy | Mean | Lower of two independent weeks | Largest count reached in ≥90% of weeks | Mean gap to 12 |
|---|---:|---:|---:|---:|
| ChatGPT Plus | 13.40 | 12.29 | 11 | 0.28 |
| OpenCode Go | 12.27 | 10.83 | 9 | 0.89 |
| Google AI Pro | 11.82 | 10.46 | 9 | 1.03 |
| Claude Pro, max only | 3.55 | 2.65 | 2 | 8.45 |
| ChatGPT Pro 100 | 14.23 | 13.19 | 12 | 0.12 |

With the same reference policy and a 90% service level, the
[lowest observed US dollar fee](../../results/baseline/replay/service_cost.csv) for 9 jobs
is $10 (Go and Command Code GOAT); for 10 or 11, $20 (Plus); for 12, $100
(Pro 100). At an 80% service level, Plus covers 12. This is a fixed-policy
comparison of matched menus, not an optimality certificate or a provider SLA.
At 12 the mean gap is 0.28 on Plus and 0.12 on Pro 100, a difference of
only 0.16 jobs/week if work beyond 12 has no value.

Under the GitHub Copilot Pro calendar experiment, making a whole month
immediately spendable instead of releasing equal portions lifts the mean
2.00 → 2.08 but drops the lower-of-two score 1.33 → 0.60. Using *consecutive*
weeks, including renewal boundaries, gives 1.33 → 0.50. Calendar effects
can dominate the difference between competing effort assignments.

### Holding the model policy fixed identifies what the subscription costs

Use the best single first-pass probability on the training jobs. Keep its
same-setting retry rule and attempts fixed while introducing time and then
meter constraints, in that order. In the last column only, allow the
reference feedback policy to change settings. [Counterfactuals](../../results/baseline/replay/scorecard.csv).

| Plan | Grades only | + time and review | + subscription | Reallocate within the plan |
|---|---:|---:|---:|---:|
| ChatGPT Plus | 14.36 | 14.23 | 12.14 | 13.40 |
| ChatGPT Pro 100 | 14.36 | 14.23 | 14.23 | 14.23 |
| Google AI Pro | 14.70 | 12.24 | 3.27 | 11.82 |
| OpenCode Go | 13.83 | 9.89 | 3.79 | 12.27 |
| Claude Pro | 14.39 | 8.59 | 3.17 | 3.55 |

On Plus the subscription removes 2.10 passes at fixed settings, but
reallocation recovers 1.27. On Google, a pure quality ranking picks
Carbon high; most starts move to Hydrogen in the feedback rule. Reallocating
can even beat the third-party plan's *time-only* result for the slow,
quality-first policy. This is a different execution path, not free quota.

### A better second attempt can matter as much as a plan upgrade

Two strategies use the same assignments for the first round, picking the
highest passes per unit of the binding subscription meter in training.
After those fresh jobs, one repeats the same setting. The other chooses
by the estimated recovery probability and remaining cost, **conditional on
the first setting having failed**. A third applies the conditional retry
after feedback allocation. Each uses only the other 46 tasks for estimates.

| Plan | Rate first, same retry | Rate first, conditional retry | Feedback first, conditional retry |
|---|---:|---:|---:|
| ChatGPT Plus | 13.17 | 14.04 | 13.67 |
| ChatGPT Pro 100 | 13.20 | 14.26 | 14.57 |
| Google AI Pro | 11.86 | 12.06 | 11.92 |
| OpenCode Go | 12.35 | 12.56 | 12.44 |
| OpenCode Go Plus | 12.35 | 13.21 | 12.66 |

Plus's rate-first path starts with Sol 6.2 max and routes 94.7% of rescue
starts to Astra 6.3 max. In the full [paired record](../../results/baseline/replay/rescue_pairs.csv),
Astra recovers 212/635 (33.4%) of eligible Sol-failure pairs, against
86/508 (16.9%) on Sol again. These combinations reuse the same jobs. The
unconditional Astra pass rate, 68.2%, greatly overstates recovery. On
Pro 100 the feedback strategy reverses the order, starting 99.4% on Astra
and retrying 91.7% on Sol. With a perfect verifier the eventual union is
the same for the same two unrestricted attempts in either order. The
Sol-first sequence consumes less quota but requires more review:
4.63% of the effective weekly bottleneck and 9.28 minutes per incoming
job, versus 6.06% and 8.55 minutes in reverse. That is why a change of
package can change the best order of the same two models.

**Sensitivity.** Using 16 seeds (117–132) for the
[same 66 tasks](../../results/baseline/replay/recovery_stress.csv), the rate-first conditional
Plus policy delivers 14.00–14.06 on average, hitting 12 in 85.4–87.4% of
weeks. On Pro 100, feedback with conditional retry gives 14.55–14.59 and
92.6–93.9%. With only 75% of Plus credit the seed-117 mean is 13.32;
doubling review time gives 9.22. Random detection of 80% of failures
instead of all gives 13.86, assuming no false alarms. These are sensitivity
scenarios, not confidence bands for another task population.

We discovered a sampling trap while probing that 90% threshold. For the
same Plus policy and 8,448 draws, two shuffled rings with 20 consecutive
jobs per set and 64 queues per set hit the target in 76.0–93.5% of weeks
across seeds. Even though every task appeared equally often, close neighbors
often appeared together. Randomizing the offsets and using 2,112 different
sets × 4 orders reduced the spread to 85.4–87.4%. This more diverse design
drives the primary scorecard. The conditional forecast study keeps its
original 132 × 64 design to estimate a mean within each held-out task set.

## 6. What can change a decision?

* **Upgrade value saturates.** In Section 4, Plus → Pro 100 adds 0.83 deliveries/week for another $80/month, about $22 per additional success. Pro 100 → 200 → 500 adds effectively zero on this queue. In the extended 40-job, ten-window, 40-agent-hour, six-review-hour experiment, Plus, Go and Pro 100 give 25.18, 25.15 and 28.12. Go and Plus are effectively tied there. Changing only review costs to 6+16 minutes in the primary calendar produces Plus 10.67, Go 7.98, Google 8.03. [Volumes](../../results/baseline/replay/volume.csv) · [domain shifts](../../results/baseline/replay/domain_shift.csv).
* **The same expectation can hide idle weeks.** Under an identical rate-first policy, GitHub Copilot Pro's estimated mean changes only from 2.00 to 2.08 when all monthly credit is available up front. The share of zero-delivery weeks rises from 9.8% to 57.3%. Go consumes about 31% of its monthly allowance on the fixed DeepSeek workload; Go Plus consumes about 15% for the same output. [Calendar experiment](../../results/baseline/replay/calendar.csv).
* **Error detection is the scarce input to retries.** Astra max passes 225 of 330 native trials but only 49 of 66 tasks ever pass in five draws. Of 105 failures, zero have a nonempty error field. The same is true of all 127 Sol max and all 142 DeepSeek failures. A normal termination cannot replace the verifier. On [Zapier](../sources/benchmark-evidence.md), 120 of 123 configurations have five-try success below the homogeneous independent forecast, a median overstatement of 28.15 pp. On [SWE-rebench](paired-study.md), medium → xhigh recovery on GPT-5.5 is only 17.26% among prior failures; servicing new jobs first beats immediate escalation.
* **A job count is not a value distribution.** Native Astra max vs Sol max is 225 vs 203 passes, a 10.84% advantage. Weighting passes by the [authors' expert-hour metadata](../sources/expert-hours.md) gives 4.7205 vs 4.6186 hours of reference workload per start, a 2.2% advantage. The priority can actually change: for Plus the rate-first retry policy passes 13.17 jobs but 95.48 weighted hours, vs feedback's 13.40 jobs and 94.48 weighted hours. With only Vals category totals, pairing successes with the shortest vs longest tasks yields a wide [identified range](../../results/baseline/workload/vals_work_bounds.csv) rather than a point estimate.
* **Deployment matters.** Across evaluations of identical task IDs, the observation unit still includes the harness, context, model revision, provider pricing, verifier and recorded failures. Regrading accounted for 18 clock corrections; Kimi K3.1 Pro's 123.2-second display became 4,047.2 seconds using the original trial set. A dollar-only ranking would miss this completely.

For a new queue, collect distinct accepted outcomes and total meter burn per disjoint block, hold the workload mix fixed, and replay with the actual review calendar. Use the capacity curves for “what if?” and the observed week distribution for purchasing.
