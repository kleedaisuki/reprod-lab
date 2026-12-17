# Weekly quotas: what a measured dollar buys

2026-12-17 · US consumer plans · historical and current coding workloads · USD

[OpenAI scenarios](../../data/quotas/weekly.csv) · [Claude evidence](claude-quota-evidence.md) · [Google evidence](google-evidence.md)

## What goes into a policy

An API-equivalent week is the list price of a **specific workload** that fills
a particular meter. A subscription does not hand the customer that amount to
spend on arbitrary API calls. With one covered task stream, use the expected
fraction of the week per attempt, ideally from the weekly meter itself. Given
only API-priced attempts, an approximation for model/effort `i` is
`q_i = E[c_i]/B_i`, matching the price basis in cost and capacity. If `x_i`
is a **task** share, the saturated long-run conditional prediction is
`sum(x_i p_i) / sum(x_i q_i)` successful attempts per week. For **quota**
shares `z_i`, the same prediction is `sum(z_i p_i/q_i)`. This assumes
fresh tasks, no extra paid usage and enough independently verified demand.
The same model's capacities across effort settings are correlated; vary one
shared denominator in a sensitivity run unless there is contrary evidence.

The [OpenAI usage rules](https://help.openai.com/en/articles/20001625-understanding-chatgpt-and-codex-shared-usage-limits)
describe a December rollout of shared ChatGPT/Codex usage. Plus has both
five-hour and weekly constraints; [Pro 100, 200, 500](https://help.openai.com/en/articles/9793128-about-chatgpt-pro-tiers)
have weekly limits only. Their prices are monthly. The official page orders
the Pro tiers and documents the October changes; it gives no absolute
included dollar allowance or current universal Plus-to-Pro multiplier.
For `k` independent, equally usable five-hour windows and a single model,
`min(B_week, k B_5h)` is an upper bound. For multiple models, impose both
`sum(n_i c_i / B_week,i) <= 1` and an analogous per-window constraint.
Activities such as other higher-reasoning chat can consume the same pool.
Each plan's model rows are alternatives, never additive balances.

### Meter and price tests before a join

- [API list rates](https://developers.openai.com/api/docs/pricing/) for short
  Standard requests, in USD per million fresh input / cache read / output, are
  **8 / 0.40 / 40** for GPT-6.3 Astra and **2 / 0.10 / 10** for GPT-6.2 Sol.
  Add explicit cache writes as their own input category when billed. Reasoning
  is a subset of output. Where total input includes cached input, subtract it
  before pricing fresh tokens. Apply request-level context thresholds before
  aggregating. Separate auxiliary models, sandbox, search and third-party
  charges from plan-covered usage. A bundled benchmark cost may represent a
  different bill even if the labels match.
- [Codex pricing](https://learn.chatgpt.com/docs/pricing) lists the corresponding
  **purchased credit** rates 200 / 10 / 1000 and 50 / 2.5 / 250, with separate
  rules for included usage, speed, and cache writes. These are different
  contracts. A useful counterexample is [6.3 vs 6.2 Astra](https://help.openai.com/en/articles/20001275-agentic-tools-in-chatgpt):
  the two models have the same Standard credit price yet OpenAI describes
  roughly three times the included usage on 6.3. Across the accounts below
  the realized exchange rate varies substantially.
- A common proportional rescaling of both list prices and capacity cancels
  in `c/B`. Changing prices for only a subset of tokens generally does not.
  [SemiAnalysis's measurement design](https://newsletter.semianalysis.com/p/anthropic-subscriptions-offer-5x)
  isolates token types and measures steps of the actual meter. In a single
  mixed workload one observes one linear combination, not the underlying
  coefficients. The public headline totals therefore remain scenarios.

## Matched scenarios for GPT-6.3 Astra vs GPT-6.2 Sol

Suffixes identify series in [weekly.csv](../../data/quotas/weekly.csv). The
monthly subscription fee occurs once per plan. Blank numeric values are
unmeasured or inapplicable. `period` can be a snapshot date, as documented
below. `monthly_usd` preserves an original monthly estimate when available.

| Source and tier | Astra USD/week | Sol USD/week | Astra/Sol | Interpretation |
|---|---:|---:|---:|---|
| [ModelDial](https://modeldial.com/subscriptions), Plus (`md`) | 98.80 | 52.80 | 1.871 | One Astra partial-week sample; Sol prior calibration adjusted |
| ModelDial, Pro 100 | 1000.78 | 534.83 | 1.871 | Tier projection |
| ModelDial, Pro 200 | 2001.56 | 1069.66 | 1.871 | Tier projection |
| ModelDial, Pro 500 | 4805.27 | 2568.00 | 1.871 | Tier projection |
| [IndividualPlus2011](https://www.reddit.com/r/codex/comments/1yj2zmz/astra_63_allowance_measured_its_good_gpt_models/), Plus (`ip`) | 106.80 | 46.80 | 2.282 | Five-hour estimates × six |
| [micw](https://news.ycombinator.com/item?id=50876014), Pro 200 (`hn`) | 1497.70 | 696.92 | 2.149 | Same user's proxy counts per percent, different collection periods |
| SemiAnalysis, Pro 200 (`sa`) | 2443.93 | 1046.27 | 2.336 | Standard coding mix; 30-day month convention |

For two positive success probabilities the break-even rule for single
attempts is particularly easy to reuse. Astra wins exactly when
`(c_A / p_A) / (c_S / p_S) < B_A / B_S` under the one-pool model. Thus a
ratio below 1.87 or above 2.34 is stable **over these matched scenarios**;
inside the interval a change in calibration alone can reverse the ranking.
Dollar quotas on their own do not answer that question. Neither these
thresholds nor the measurements are confidence bounds across all subscribers.

### Provenance, controls and disagreements

* **ModelDial.** Its Dec 12 note reports 30.94M tokens, USD 22.73 at 1× and
  23 weekly percentage points on Plus. A direct extrapolation is USD 98.83.
  The table reports 428.13 per average month; this archive reverses the
  source's factor of 52/12 for every model, producing 98.80. Its reported
  1.42 five-hour windows imply about 16.01 per burst. Sol and 6.2 Astra come
  from Nov 20 baselines with Nov 26 corrections. The Pro rows share the
  assumptions of the Plus projections; they are not independent replications.
* **IndividualPlus2011.** Fresh contexts, mostly capped at 272K. This
  [Dec 12 post](https://www.reddit.com/r/codex/comments/1yj2zmz/astra_63_allowance_measured_its_good_gpt_models/)
  carries forward older measurements. Its [change log](https://www.reddit.com/r/codex/comments/1xhhrxs/allowance_table_update_for_gpt_competitors_and/)
  is important: the same estimate for 6.2 Sol changed twice in November.
  The author's recommended Pro multipliers are conjectures. The archive uses
  the Plus rows directly. GPT-5.6 Sol uses [August promotional rates](https://community.openai.com/t/20-price-reduction-for-gpt-5-6-sol-api-codex-credits-and-chatgpt-work/1391726),
  distinct from [later Standard rates](https://developers.openai.com/api/docs/models/gpt-5.6-sol).
* **micw, Dec 13.** Per one percentage point of the USD 200 subscription,
  vectors of (fresh, cached, output) in millions are Astra
  (0.692908, 20.81, 0.027744) and Sol (1.210935, 40.62, 0.048536). Multiply
  the dot product with the short Standard prices above by 100. This uses
  no cache-write premium. The [original comment](https://news.ycombinator.com/item?id=50876014)
  gives a few hours of Astra and unspecified days of Sol; sample sizes are
  unreported. The vector describes a *joint bundle*, not three separately
  spendable upper bounds.
* **SemiAnalysis.** [Dec 3 announcement](https://x.com/SemiAnalysis_/status/2128294227326926985)
  as [archived by Vapor Trail v0.6.7](https://github.com/vaportown/vapor-trail/blob/v0.6.7/data/benchmarks.json)
  and [Dec 14 update](https://x.com/SemiAnalysis_/status/2132309660434571639)
  as [reported by Which Model HQ](https://whichmodelhq.com/guides/plan-multiples-compared).
  The analysis uses the accessible transcriptions. At USD 200/month these give
  monthly equivalents 10474 / 3538 / 4484 (6.3 Astra / 6.2 Astra / 6.2 Sol),
  11726 / 2460 (Opus 5.5 / Fable 5.2), 10436 / 3477 (Neon / Carbon).
  `derived_30d` multiplies by 7/30 as an explicit normalization convention.
  The matched ratio is invariant to this convention. The new Astra number
  is from the later post. Only pool rules established for that provider
  should be applied; e.g., Fable's own limit can bind first.
* **Direct windows, Dec 6–13.** [Vapor engineering](https://vapor.town/blog/subscription-yield-measured-locally)
  tracked the meter all the way from zero to 100%. Pro 100 yielded 1118 on
  Dec 12 on 6.3 Astra, with 99.2% of input cached. On 6.2 Astra it reported
  1418–1822 on Pro 100 and 1742–2073 on Pro 200 after Nov 26. The Pro 200
  range includes a group average. These measure workloads dominated by the
  named model; auto-review calls were unpriced. Both endpoints in the CSV
  are scenario values, not separate independent experiments.
* **Stress interpretation.** In [Codex issue 67942](https://github.com/openai/codex/issues/67942)
  the Dec 14 Pro 200 test got 1.28, 1.42, 1.45 and 1.33 million weighted
  tokens per full point on 6.3 Astra, or USD 1096/week. The Pro 500 test
  used about 35% cached input and negligible output. Repricing its listed
  steps, not the author's slightly different summaries, gives 2548 vs
  2661.33 for 6.3 vs 6.2 Astra. These are input-heavy, low-effort partial
  runs. The Pro 500 test had another small session active. They test the
  workload transfer assumption, not the cause of the discrepancy.
* **Other checks.** [LINUX DO](https://linux.do/t/topic/3375303) gives
  partial-usage estimates of 117.82 (Plus) and 1170 (Pro 100) on 6.3 Astra;
  [Awesome Coding Plan](https://github.com/mahonzhan/awesome-coding-plan/blob/11035e8599fc913321890608402da654b4b9df10/README.md)
  reports 126.33 for Plus. [Wokey](https://wokey.ai/codex-usage-limits)
  aggregates mixed traffic over Dec 7–14 across 211 Plus and 9 Pro 200
  accounts; the supplied interquartile ranges are across accounts. This week
  straddles the release. Retain the mixed rows as scale checks only.
  GPT-5.4, 5.5, 5.6 and October 6.1 rows in the CSV preserve historical
  comparisons with their dates, prices and direct evidence links.

### What a single calibration identifies

Let `x>0` be an observed token bundle per 1 percentage point, and let `w`
be the unknown nonnegative vector of fractions of a weekly meter per token.
For additive, stable, through-the-origin pricing, `wᵀx=0.01`. Therefore
the **sharp** bounds for a task with bundle `y` are
`0.01 min_j(y_j/x_j) <= wᵀy <= 0.01 max_j(y_j/x_j)`.
Indeed the weights `100 w_j x_j` sum to one; each extreme is attained by
charging only one category. The proportional API model is one interior
choice. If a category is absent from the calibration but present in the
benchmark, its coefficient requires an additional observation or restriction.
Fixed fees, context tiers or model changes require additional features.

### Can the ranking be identified while the capacities remain unknown?

Yes, under a specific restriction on relative rates. Take the two Pro 200
bundles above from the [same reporter](https://news.ycombinator.com/item?id=50876014).
Compare **max against max** on three matched panels in
[leaderboards.csv](../../data/observations/leaderboards.csv). For the
[official board](https://www.tbench.ai/?efforts=all), fresh input includes
writes. For [Artificial Analysis](https://artificialanalysis.ai/models/gpt-6-3-astra),
add reported writes back to fresh input. This assumes a write costs the same
as fresh input on the included meter. Use separate cache reads and output.
The benchmark supplies mean token counts and pass@1, not subscription debits.

Let `x_m` be the measured bundle per percentage point and `y_m` the mean
task bundle for model `m`. If relative prices of fresh input, cache reads and
output have the same shape `w >= 0` on both models, each model can still have
its own arbitrary positive scale. Its calibrated share per attempt is
`0.01 (wᵀy_m)/(wᵀx_m)`. Thus the Astra-to-Sol ratio of single-attempt
successes per saturated week is

`R = (p_A/p_S) (wᵀx_A / wᵀx_S) (wᵀy_S / wᵀy_A)`.

| Panel | Astra successes/week | Sol successes/week | Sharp range of R, shared shape | First possible tie, D |
|---|---:|---:|---:|---:|
| Native Codex | 216 [38, 369] | 425 [61, 797] | 0.415–0.621 | 2.695 |
| AA Terminal | 198 [35, 317] | 343 [53, 622] | 0.510–0.651 | 2.419 |
| AA Science | 102 [29, 178] | 203 [34, 324] | 0.332–0.844 | 1.741 |

The point scenario uses `w = (1, 0.05, 5)`, the **relative** short Standard
rates, with no explicit write premium. These projections can differ from a
direct division of published API cost into a weekly total. Brackets allow
each model its own unrestricted price shape, and overlap in all panels.
The **joint** common-shape bounds are entirely below one. This is how
assuming less than a known tariff can still identify a ranking. These are
conditional on calibration, unlimited fresh work, the reported pass rates
and estimated mean consumption. They address weekly quota only: a calendar
or scarce human review time can favor a different model. Panel results
should be read separately, not as independent replications on disjoint tasks.

The native example also shows the scale of that caveat. The point estimate
for Sol uses 690.68 starts at 1,214.3 reported agent-seconds each, or 233.0
agent-hours/week. Astra uses 317.29 starts at 1,516.2 seconds each, or 133.6
hours/week. Thus one serial worker with 168 hours could deliver only about
306.4 Sol passes at those mean times, versus 216.3 Astra passes under the
quota cap. A 40-hour serial budget instead gives about 72.9 vs 64.8.
These are agent-occupancy scenarios, not measurements of user time saved.
For a finite backlog of just 50 equally valued jobs and adequate time,
even the worst compatible single-model Astra capacity exceeds 50 starts;
its higher pass@1 gives 34.1 expected passes versus Sol's 30.8. The winner
reverses with demand even when the metering rule stays fixed.

**Sensitivity.** Let Astra's price shape be `w ⊙ m` for componentwise
distortions `1 <= m_j <= D`. The table gives the smallest D for which any
admissible weights can produce a tie. A uniform multiplier cancels; only
*relative* changes across token categories matter. For example, on the
native panel the relative weights must differ by a factor of at least
2.695 between some two token categories before Sol's weekly lead can vanish
under this model. This does not constrain a shift in the reference account's
absolute model-specific capacity between collection periods.

**Computation.** At fixed `w`, the objective is linear-fractional in `m`,
so extrema occur at box vertices (holding all other components fixed, each
one-dimensional slice is monotone or constant). At fixed `m`, rescale `w`
so `wᵀx_S = 1` and condition on any feasible value of `(w ⊙ m)ᵀx_A`.
The remaining ratio is linear-fractional on a nonnegative polytope with
two equality constraints, and admits an extremizer on at most two categories.
Thus search all three category pairs. On each edge the ratio is a quotient
of quadratics in the relative weight, so its derivative has at most a
quadratic numerator. Evaluate the endpoints and positive stationary points;
bisect in D since feasible sets are nested. Run
`uv run scripts/meters/bundle_bounds.py` for [results and exact panel IDs](../../data/quotas/bundle_bounds.csv).
An independent numerical cross-check (SciPy differential evolution, seed
187, population multiplier 16, tolerance 1e-8, direct six-coordinate
optimization) reproduced all six common-shape extrema and all three ties
to within 3e-9 in R.

## A replay of actual low-to-max meter readings

The question here is whether *apart from its token use* changing the effort
setting needs a separate dollar denominator. Run
`uv run scripts/meters/replay_probes.py` from the repository root. The script
reads the [fixed, hashed public Plus experiment](https://github.com/kongleiwork-art/codex-cost/tree/5f71655b14b63cc407c70eeb5314dd52efe47961/research)
and reproduces [cell summaries](../../data/quotas/effort_probes.csv) and
[meter fits](../../data/quotas/probe_calibrations.csv). No account access or
paid calls are involved. The archived results suffice for offline use.

Use the 2026-09-09 00:00–04:00 UTC campaign: 296 single-event sessions with
distinct identifiers, simultaneously observed 300-minute and 10080-minute
meters, and five effort levels on each of two models. The source found a
one-call lag. Pair each call with the **following** reading, dropping the
47-minute gap and trailing unpaired call: 294 usable intervals. Separate
blocks have independent unknown starting phases. GPT-5.6 rates are from the
[August announcement](https://community.openai.com/t/20-price-reduction-for-gpt-5-6-sol-api-codex-credits-and-chatgpt-work/1391726),
GPT-6 Astra [uses 10 / 1 / 50](https://developers.openai.com/api/docs/models/gpt-6-astra),
GPT-5.5 [uses 5 / 0.5 / 30](https://developers.openai.com/api/docs/models/gpt-5.5).
These calls reported zero explicit cache-write tokens.

For two integer meter readings within the same contiguous run let `d` be
the displayed point difference and `C` the intervening list cost. Under a
constant exchange rate `B` and integer rounding, the latent difference must
satisfy `d - 1 < 100 C/B < d + 1`. Every pair gives an open interval
`(100 C/(d+1), 100 C/(d-1))` with infinite upper endpoint if `d <= 1`.
Intersect over **every pair** in each uninterrupted run and then over runs.
This is sufficient as well as necessary under the model: all intervals
for one run's unknown rounding phase intersect exactly when they overlap
pairwise. These are identification regions conditional on the assumptions,
not sampling confidence intervals. Small reporting errors can move the bounds.

| Model and cells | Usable calls | Five-hour USD | Weekly USD |
|---|---:|---:|---:|
| 5.6 Sol, effort sweep | 70 | 14.259–14.307 | 89.196–92.844 |
| 5.6 Sol, all cells | 187 | Empty: lower 14.573 > upper 14.300 | 90.059–92.844 |
| 6 Astra, effort sweep | 17 | 9.901–10.191 | 57.929–67.340 |
| 6 Astra, all cells | 22 | 9.901–10.191 | 59.683–65.205 |
| 5.6 Luna, all cells | 30 | >4.365 | >4.365 |

One conversion per model fits all five reasoning levels of the same sweep.
The two models' compatible weekly ranges are disjoint. The Sol burst
discrepancy on broader prompts shows where a simple scalar ceases to fit
exactly. Changing to immediate rather than lagged billing makes the Astra
weekly interval empty and also breaks Sol's effort-only burst fit.
Thirty Luna calls consumed USD 0.04365 at list rates with zero whole ticks;
this is weak evidence, not an unlimited plan. These experiments measure
resource consumption only. They neither estimate task success nor pin down
December rates on newer models.
