# What the same ticket costs the second time

2026-12-17 · reprod-lab 0.1.0, Python 3.14.7, NumPy 2.5.5, seed 117.

**A queue and a verifier change the decision.** On historical Python issues,
a cheap first pass with a fresh xhigh retry after *verified failure* passed
more distinct tickets per dollar than xhigh alone in both panels. But when
there were 15 tickets waiting, escalating each failure immediately displaced
enough fresh work to lose to the cheap pass alone. Serving new tickets first
reversed that result. A normal process exit identified almost none of the
failed tickets. So a plan valuation should specify the quality gate, queue
size, retry order and review budget along with the model.

This study isolates that mechanism. The dollar unit here is the **recorded
benchmark spend**. Historical models, agents and synthetic weekly budgets are
not the current retail plans. The comparison is within each panel, not across
the two model names. A passing ticket means an issue resolved by the benchmark
grader, not necessarily a change a maintainer would accept.

## What is actually paired?

[Nebius's pinned CC BY 4.0 release](https://huggingface.co/datasets/nebius/SWE-rebench-leaderboard-trajectories/tree/ed7fa382d5a6bbdd1524a0fde184f76fc88982e8)
contains repeated attempts at the same March–May 2026 issues. See the
[extraction note](../sources/benchmark-evidence.md), [recorded trials](../../data/benchmarks/trials.csv)
and [benchmark paper](https://arxiv.org/abs/2505.20411).

| Model, scaffold | Effort ladder | Complete issues / repositories | Repeats at each effort |
|---|---|---:|---:|
| GPT-5.5, swelike-py | medium, xhigh | 110 / 79 | 5 |
| Opus 4.8, Claude Code 2.1.160 | low, medium, high (default), xhigh | 109 / 78 | 2 |

Five missing Claude cost entries came from one issue resolved in all eight
attempts. Excluding that whole issue preserves matching. Including it for
accuracy alone would raise low → xhigh from 67.20% to 67.50%.
The GPT panel includes recorded runs selected after source-side retries.
Excluding all 31 issues with any such retry changes medium → xhigh from
66.00% at $2.028 to 70.23% at $1.843, and xhigh alone from 62.73% at $2.246
to 68.10% at $2.168. This sensitivity selects a different population.
Only the selected runs' cost is observed. Blank source retry metadata for
the CLI means unknown; the source-clean columns there retain the whole panel.

For each issue, pair every run at A with every run at B. When A and B are
the same effort, exclude the diagonal: a run cannot be its own retry. Average
the following over legal ordered pairs, then over issues:

$$
Y_{AB}=Y_A+(1-Y_A)Y_B,\qquad C_{AB}=C_A+(1-Y_A)C_B.
$$

This is a fresh run on the same initial state with early stopping, not a
repair prompt using the first attempt's context. Each issue contributes at
most one success. The chronology is simulated; the recorded successful and
failed executions and their costs are real. Pairing assumes exchangeability
of independent runs within each issue and effort. The Cartesian products do
not create thousands of independent issues. Intervals below are percentile
intervals from 4,096 paired repository-cluster bootstraps: resample whole
repositories and divide by the number of resampled issues. They describe
variation under that resampling population, not plan-meter variability or
guarantees for a new codebase.

## Why expected recoveries are much lower than a marginal rate

[Policy estimates](../../results/baseline/paired/policies.csv) · A is the lowest available
effort, H is xhigh. The last column is relative to H's rate, with a paired
95% interval. Dollars include failed starts.

| Panel | Policy | Pass | Mean $ / new issue | Passes / $ | Rate relative to H |
|---|---|---:|---:|---:|---:|
| GPT | A | 58.91% | 0.975 | 0.604 | 2.16 [1.99, 2.33] |
| | H | 62.73% | 2.246 | 0.279 | 1 |
| | A → A | 64.55% | 1.426 | 0.453 | 1.62 [1.46, 1.81] |
| | A → H | 66.00% | 2.028 | 0.325 | 1.17 [1.04, 1.34] |
| Opus | A | 53.21% | 0.905 | 0.588 | 2.87 [2.44, 3.38] |
| | H | 62.84% | 3.063 | 0.205 | 1 |
| | A → A | 60.55% | 1.372 | 0.441 | 2.15 [1.82, 2.59] |
| | A → H | 67.20% | 2.479 | 0.271 | 1.32 [1.16, 1.56] |

GPT medium failed on 226/550 starts. Pairing those failures with each of
the five xhigh trials for the same issue rescued 195 of 1,130 possible
pairs, **17.26%** rather than xhigh's population average 62.73%.
Opus rescued 61/204 failed low pairs, **29.90%** rather than 62.84%.
The independent-marginal estimate $1-(1-p_A)(1-p_H)$ gives 84.68% and
82.62%. Its overstatement is 18.68 percentage points [15.46, 20.91] and
15.41 [12.37, 18.01]. The same selection makes retries costlier than
budgeting the unconditional average: the latter predicts $1.898 and $2.338.

This is the mechanism behind the [dependence correction](../theory/policy-theory.md):
hard cases often defeat both settings. The question is whether A's misses
are recoverable by H at a favorable *conditional* cost. The high A → H rate
relative to H is compatible with a lower rate than A alone. Unrestricted
backlog throughput and coverage of a fixed batch reward different decisions.

## A verifier has to earn the benefit

The [gating study](../../results/baseline/paired/gates.csv) overwrites the first answer
if a detector fires. A process-status proxy (retry unless the run says
`submit` or `completed`) detects just 3/226 GPT failures, and also replaces
1/324 valid answers. It detects 0/102 Opus failures. The result is 59.20% and
53.21% pass, well below perfect detection. These are **observed** signals,
whereas the other gates below are sensitivity scenarios.

If a detector marks a random fraction $r$ of failed runs and $f$ of valid
runs, uniformly within those two strata, then

$$
p(r,f)=p_A+r(p_{AH}-p_A)-f(p_{AH}-p_H).
$$

The last term charges for discarding a good solution and replacing it with
a bad one. Matching H needs $r\ge(p_H-p_A+f(p_{AH}-p_H))/(p_{AH}-p_A)$.
With zero false alarms, the thresholds are **53.85%** and **68.85%**;
at 10% false alarms, **58.46%** and **71.97%**. Errors concentrated on
specific issues require measuring their joint outcomes, as the status
proxy does. With 80% detection and 10% false alarms the simulated rates
are 64.25% and 63.97%, costing $1.937 and $2.313. The analogous ratio
in `policies.csv` assumes zero false alarms; values above one indicate
that even retrying every failure falls short.

Review time changes throughput too. Let $t$ be serial minutes per attempted
run in addition to recorded agent minutes $d$. When time alone binds, A → H
beats H exactly when
$p_{AH}/[d_{AH}+(2-p_A)t]>p_H/(d_H+t)$.
The break-even reviews here are **1.84 min** (GPT) and **4.95 min** (Opus).
This assumes no overlap and perfect detection. With parallel agents or a
binding quota, these are not universal review-time cutoffs.

## Which mixtures generalize?

[Mixtures](../../results/baseline/paired/mixtures.csv) use the same
[frontier optimizer](../../src/reprod_lab/frontier.py) as the plan experiment.
One family chooses one effort per new ticket. The other also allows every
non-decreasing two-step policy above. Each ticket's policy is drawn before
observing the issue. Here the floor applies to the **eventual pass rate
per new issue**, after any permitted retry. A first-pass SLA would require
the one-attempt family.

| 60% target | Fitted policy by task share | In-panel passes / $ | Held-out pass | Held-out passes / $ |
|---|---|---:|---:|---:|
| GPT one attempt | 71.4% medium, 28.6% xhigh | 0.448 | 60.47% | 0.413 |
| GPT allow retry | 80.6% medium, 19.4% medium → medium | 0.565 | 60.72% | 0.558 |
| Opus one attempt | 62% high, 38% xhigh | 0.280 | 59.18% | 0.281 |
| Opus allow retry | 7.5% low, 92.5% low → low | 0.449 | 59.21% | 0.445 |

Each of 20 independent permutations partitions repositories into five
folds. Fit on four, then estimate cost and passes on the held-out issues
using exact task shares. Aggregate passes and dollars before dividing.
When the training floor is unattainable, use the highest-pass available
policy to keep test cases in the denominator. This fallback was needed in
18% / 11% of the single-attempt fits at 60% and zero retry-enabled fits.
At 65%, even with retries, average held-out coverage was only 64.63% / 63.99%.
The observed rate gains are useful, but a fitted boundary is not a service
guarantee; the Opus 60% mixtures both missed their target on holdout.

## A finite week: try all tickets before spending the rest

[Replay](../../results/baseline/paired/weeks.csv) draws 16,384 random weeks per panel,
without replacement within each week. Each policy sees the same issues,
initial order and matching trial draws. Budgets are 20 mean baseline attempts:
$19.508 (GPT) or $18.100 (Opus). Check limits are 20 or enough for every
possible retry. The first run crossing a hard reset is interrupted, yields
zero and ends the week. A successful answer uses one check; so does a
completed failed attempt. The scenarios assume ideal grading, uniform task
value, all work available at the start and no shorter reset or runtime limit.
Ordering by cheap first uses only already observed first-pass spend.

For **15 incoming issues and 20 checks**, entries are mean unique closures
and probability of closing **at least 9 of all 15**, including unstarted work
as unfilled. The 60% mixtures use the descriptive full-panel fit so that
the replay isolates the hard cutoff and queue effect; the table above is
the separate out-of-repository test.

| Queue discipline | GPT | Opus |
|---|---:|---:|
| A once | 8.81 · 57.0% | 7.89 · 37.5% |
| H once | 5.23 · 3.2% | 3.63 · 0.4% |
| One-attempt mixture fitted for 60% | 8.14 · 44.5% | 5.05 · 6.2% |
| Retry mixture fitted for 60%, immediate | 8.90 · 59.4% | 7.50 · 35.5% |
| A → H immediately | 6.43 · 22.3% | 5.26 · 14.1% |
| A on all, then H on failures in original order | 9.07 · 61.5% | 8.34 · 46.6% |
| A on all, then H on cheaper failures first | 9.12 · 62.9% | 8.71 · 54.8% |
| A on all, then A on cheaper failures first | 9.33 · 67.5% | 8.44 · 49.0% |

The biggest change here is reserving quota for first passes. Once new
tickets are exhausted, failure recovery competes against idle capacity.
With 40 incoming issues and only 20 checks, deferred policies all converge
to A once (11.15 and 9.80 closures). With spare capacity the best observed
retry tier varies by panel. These simulations reuse a modest empirical
population; `mc_se` measures Monte Carlo precision conditional on that
population, not external uncertainty. Cheap-first is an exploratory
heuristic, not a tested optimum.

## Reproduction and relation to existing work

Run from the project root:

```sh
uv run python -c "from pathlib import Path; from reprod_lab.simulation.paired import run; run(Path('data/benchmarks/trials.csv'), Path('results/baseline/paired'))"
uv run pytest -q tests/simulation/test_paired.py
```

[Implementation](../../src/reprod_lab/simulation/paired.py) · [executable examples](../../tests/simulation/test_paired.py).
[FrugalGPT](https://arxiv.org/abs/2305.05176) and
[cascade routing](https://arxiv.org/abs/2410.10347) motivate conditioning
follow-up calls on quality signals. [On Randomness in Agentic Evals](https://arxiv.org/abs/2602.07150)
motivates repeated trajectories and caution with small accuracy differences.
This analysis uses recorded costs and a matched set of issues, keeping
attempt order, verification error, and finite weekly demand explicit.
