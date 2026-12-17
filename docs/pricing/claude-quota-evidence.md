# Claude Code: pricing a task in fractions of a week

2026-12-17 · US consumer web plans · Atlas ADE a5v5 · USD at standard text API prices.

Use [claude_rates.csv](../../data/quotas/claude_rates.csv) for **disjoint per-task token counts**. Use
[claude.csv](../../data/quotas/claude.csv) for **USD-only benchmarks** and sensitivity analysis.
Each row is a scenario; rows describing one plan draw on the same subscription.
The best weekly denominator is the measured change in the plan's own usage meter for the same workload.

## Plan rules

| Monthly fee | Weekly capacity relative to Pro | 5-hour capacity | Fable share of the same week | Separate monthly API credit |
|---|---:|---|---:|---:|
| [Pro, $20](https://support.claude.com/en/articles/8325606-what-is-the-pro-plan) | 1 | Pro baseline | 0 | $0 |
| [Max, $100](https://support.claude.com/en/articles/11049741-what-is-the-max-plan) | 5 | 5× Pro | ≤50% | $100 |
| [Ultra, $200](https://support.claude.com/en/articles/17728952-what-is-the-ultra-plan) | 10 | Weekly only for verified accounts; temporary cap otherwise | ≤50% | $200 |

[Fable terms](https://support.claude.com/en/articles/15424964-claude-fable-models-on-your-plan)
impose a second constraint inside one pool. Pro access uses additional paid credits. The
[launch offer](https://support.claude.com/en/articles/17506494-claude-fable-5-2-launch-offers)
ended on Nov 16 for Pro; some existing Max and Ultra customers received finite resets expiring Mar 8, 2027.
Recurring-week estimates exclude promotional resets. Historical Max 5x / Max 20x labels in the data identify the plans at measurement time.

[Monthly API credits](https://support.claude.com/en/articles/17154008-monthly-api-credits-for-max-ultra-and-team-plans)
require a linked Console organization. Eligible key-billed API, Agent SDK and self-run `claude -p` calls
can draw on that balance. Interactive Claude Code and subscription-authenticated `-p` draw on the plan
meter. Count the API balance once per billing cycle and plan, separate from the weekly pool. A mixed
workflow can add a second, API-priced execution lane with a **monthly** constraint. Its steady-state
weekly allocation is credit × 7 / days per billing cycle, contingent on utilization. It does not refill the plan meter.

## Direct token pricing

[Atlas ADE's exchange rates](https://atlas-ade.dev/docs/plan-usage-burn-data/) were checked on one
Ultra account on Dec 5. Their [method](https://atlas-ade.dev/docs/how-we-measured-the-meter/)
uses full percentage-point transitions and isolated token workloads. Cross-checks against two weeks
of real use were within a few percentage points on that account. The cache-read/write ratio partly rests
on prior calibration. Treat the quoted precision as rounded, with the largest uncertainty on output.

| Model | Fresh input | Cache write | Cache read | Output | Unit |
|---|---:|---:|---:|---:|---|
| Opus 5.5 | 4.7 | 4.1 | 150 | 1.1 | Mtokens per 1 percentage point of Ultra |
| Sonnet 5.5 | 6.8 | 5.9 | 220 | 1.5 | same |
| Fable 5.2 | 1.3 | 1.1 | 43 | 0.3 | same, before the 50% subcap |

Let `T[m,k]` be the table above. Each `weekly_*` or `five_hour_*` column in the rates file is a
**fraction of its meter per million tokens**, e.g. 0.01 means one percentage point.
For plan-size factor `s = 0.1, 0.5, 1` for Pro, Max, verified Ultra respectively:

1. Interactive weekly rate: `r[m,k] = 1 / (100 × s × T[m,k])`. Headless weekly rate: `1.25 × r`,
   using Atlas ADE's weekly factor. This is a scenario for subscription-authenticated headless use.
2. Pro and Max interactive 5h rate: `r / 0.126` using [Atlas ADE's window ratio](https://atlas-ade.dev/docs/claude-code-usage-limits/).
   Headless 5h rate: `(1.25 × r) × 1.53 / 0.126`. The [three-account study](https://github.com/jonathanavis96/claude-usage-tracker/blob/main/docs/findings/2026-10-05-headless-repro/PROOF.md)
   measured the 1.53 factor **per weekly point**, interval 1.41–1.67, on 306 steps of the former
   Max 20x plan. Transfer to today's Pro and Max and multiplication with the December weekly factor
   are assumptions. This estimates a regular window; peak periods may be tighter. Ultra's blank 5h
   fields denote verified accounts.
3. Sum rate × token count / 1e6 over disjoint classes and over **all** calls per attempt. Fresh input
   excludes cache reads and writes. Combine 5-minute and 1-hour cache creations for plan burn. Include
   billed thinking in output once. If a data source gives only total input and reads, the residual
   may include cache writes: bracket it as all fresh vs all writes. An input field already excluding
   cache writes requires a separate count of those writes. Keep missing classes explicit.
4. Require aggregate weekly burn ≤1, **Fable weekly burn ≤0.5**, and burn in each applicable 5h
   window ≤1. Include failure, retry, subagent and review calls. At a fixed task mix with `W` fully
   available windows the continuous capacity is the minimum of `1 / mean_weekly_burn`,
   `0.5 / mean_Fable_weekly_burn` and `W / mean_5h_burn`, omitting inactive terms. Integer schedules,
   partially used windows and indivisible jobs may deliver less.

Reasoning effort affects the token vector (including tool loops), execution time and success. The
data establish no separately calibrated effort multiplier. Applying a second effort penalty would
need evidence of extra meter movement *conditional on* the token mix, mode and model.

## A common workload for comparing calibrations

I summed the two weekly `calls.csv` files in phuryn's pinned [peak](https://github.com/phuryn/experiments/blob/d4fe93ddc80281a0ed843269ed5f496935f4e9b7/subscription-multipliers/05-claude-pro/results/peak/weekly/calls.csv)
and [off-peak](https://github.com/phuryn/experiments/blob/d4fe93ddc80281a0ed843269ed5f496935f4e9b7/subscription-multipliers/05-claude-pro/results/offpeak/weekly/calls.csv)
Claude Code 2.1.287 logs from Oct 2. The 5h files duplicate those calls. The workload is Opus 5.5 high,
headless, including subagents. The pooled mix below fixes the token vector while changing the pricing
rule. This isolates quota conversion; the same task may need very different tokens on another model.

| Input to calculation | Fresh | Write 5m | Write 1h | Read | Output |
|---|---:|---:|---:|---:|---:|
| Peak, 159 calls | 318 | 480,945 | 234,156 | 13,622,788 | 221,841 |
| Off-peak, 233 calls | 466 | 920,982 | 230,269 | 17,268,857 | 296,427 |
| Pooled, 392 calls | 784 | 1,401,927 | 464,425 | 30,891,645 | 518,268 |
| Opus 5.5, USD/M | 4 | 5 | 8 | 0.20 | 20 |
| Sonnet 5.5, USD/M | 2 | 2.5 | 4 | 0.10 | 10 |
| Fable 5.2, USD/M | 8 | 10 | 16 | 0.20 | 40 |

Using [Anthropic's standard rates](https://platform.claude.com/docs/en/about-claude/pricing), the
same vector prices at $27.27186, $13.63593 and $48.365391 respectively. For a given model and plan,
let `D` be that dollar value and `q, h` the fractions from the direct formula. The `token_model` rows
store `weekly_usd = shared_cap_fraction × D/q` and `five_hour_usd = D/h`. A 5h value reflects the
common meter; the weekly sublimit still applies.

| Model | Pro | Max | Verified Ultra |
|---|---:|---:|---:|
| Opus 5.5 | 192.65 / 240.82 | 963.27 / 1,204.09 | 1,926.54 / 2,408.17 |
| Sonnet 5.5 | 135.96 / 169.94 | 679.78 / 849.72 | 1,359.56 / 1,699.45 |
| Fable 5.2 | paid separately | 233.47 / 291.83 | 466.93 / 583.66 |

Entries are estimated API-equivalent USD/week, **headless / interactive**, with 94.30% of input
read from cache. The headless Pro prediction ($192.65) closely tracks the source's $193 extrapolation
on this same trace. Its estimated $15.87/5h tracks the off-peak window ($15.8–16.0) but overstates
the peak window ($11.4–11.9). At five such active windows per week, burst limits allow about
$79 or $58 respectively, well below $193. A workflow with these scheduling constraints can reverse
a weekly-only comparison.

For dollar-only mixtures, write `B_m = weekly_usd`, `k_m = shared_cap_fraction` and let `d_m`
be API-equivalent weekly spend on model m. The shared constraint is `sum(k_m × d_m / B_m) ≤ 1`;
also require `sum_Fable(k_m × d_m / B_m) ≤ 0.5`. The factor in the numerator reverses the cap
already folded into B. In particular a full Fable-only week consumes about half the common pool.
With the same window and source, the remainder could support half an Opus week. Choose one
calibration per model for a coherent scenario. Avoid summing different observations of the same meter.

## Evidence ledger

* **Full windows.** [Vapor](https://vapor.town/blog/subscription-yield-measured-locally) observed
  Dec 7–10: a Fable-only Ultra reached its sublimit at $514 with 51% of the shared meter used;
  another Ultra reached 100% at $2,076 with 15% of API dollars on Fable. These are different accounts.
  The $257 Max Fable row transfers the same mix at the official 5:10 weekly ratio.
* **Weekly steps.** [Phuryn Pro](https://github.com/phuryn/experiments/tree/d4fe93ddc80281a0ed843269ed5f496935f4e9b7/subscription-multipliers/05-claude-pro)
  pooled 5 and 8 whole steps; the peak and off-peak rows are its constituents. Interrupted requests
  affect end points. [Max 20x](https://github.com/phuryn/experiments/tree/d4fe93ddc80281a0ed843269ed5f496935f4e9b7/subscription-multipliers/02-claude-max)
  had 1,329 Opus 5.5 and 74 Sonnet 5 calls; the four-step bracket is $2,041–2,129, midpoint $2,085.
  These are measurement brackets, not population intervals. `derived_ratio` rows transfer the
  measured Pro value to the current tiers.
* **Account-level estimates.** [Wokey](https://wokey.ai/claude-usage-limits), snapshot Dec 14,
  valued across-account median weeks at a common ~92% cache-read mix, with a separate Fable
  adjustment. Minimum 10-point spans, at least 10 requests; selection for gateway coverage. Mixed
  medians: Pro $205 (49 accounts), Max $785 (10, week ending Dec 7), Ultra $1,974 (25). The CSV
  quartiles describe accounts, not uncertainty on any one user's next week. This commercial gateway
  sample and its model mix differ from a single-model benchmark. Its Ultra 5h data cover accounts
  subject to that cap.
* **Monthly translation.** [SemiAnalysis via Vapor's Dec 3 snapshot](https://vapor.town/examples/subscription-usage.json):
  Ultra Opus $11,726 and Fable $2,460 per month. `derived_30d` converts at 7/30 for cross-vendor
  comparison. Fable already incorporates its scope. The assumed month and workload govern this
  translation; it is a separate sensitivity case.
* **Historical 4.x.** [Botfarm](https://botfarm.run/blog/claude-max-true-price/) observed 95% Opus
  4.6 workloads in Feb–Mar. The $100 plan uses the stated $152 / 28% = $542.86, while the article
  separately prints $523. The $200 plan uses $253 / 23% = $1,100.
  Awesome Coding Plan snapshots report Claude Pro [Sonnet 4.6 in April](https://github.com/mahonzhan/awesome-coding-plan/blob/b0ff9904bd088a7066b4dd7b002f460207523e19/README.md),
  [Opus 4.7 in May](https://github.com/mahonzhan/awesome-coding-plan/blob/1f33613fa2d46676d5c8be0443f526c790be17e3/README.md)
  and [Opus 4.8 in July](https://github.com/mahonzhan/awesome-coding-plan/blob/40efe6bb9f29498fd6ade68d4000c3112a472fb1/README.md).
  Dates are snapshots; original token mixes, pricing assumptions and meter steps are only partially
  specified. The July Opus 4.8 weekly number is 10× the five-hour estimate and matches the
  [June snapshot](https://github.com/mahonzhan/awesome-coding-plan/blob/4b633364cf190e83c38abd8910c7cc7d8b08b6a0/README.md).
  [Anthropic's promotion](https://support.claude.com/en/articles/15910845-claude-code-may-august-2026-weekly-limits-promotion)
  lifted weekly limits 50% May 13–Sep 13 and 25% relative to the prior baseline after that. A comparison
  across these snapshots confounds calendar, pricing, model and workload. Use historical numbers as
  separate scenarios for historical boards.
