# Antigravity tier audit: a rate multiplier is not a weekly budget

2026-12-17 · US consumer list-price comparison · [evidence ledger](../../data/tier/google.csv)
· [rebuild from the project root](../../scripts/meters/tier_google.py) with
`uv run python scripts/meters/tier_google.py` · [base meter](../../data/quotas/google.csv)
· [original billing note](../pricing/google-evidence.md).

**Conclusion.** Repricing every subscription from one Pro sample would
obscure a meaningful difference between the five-hour and weekly bottlenecks.
Google [announced 5× and 20× token rate-limit ratios on May 19](https://antigravity.google/blog/changes-to-antigravity-plans/).
The matched *weekly* medians of Pro and Ultra 20× in December imply 18.10×
on Neon, whereas the five-hour ratio is 20.00×. Ultra 5× has useful
**independent evidence**, including a December Carbon meter check below.
The estimate of its Neon/Hydrogen pool is less direct than the 20× fit.

## Base: full sustainable use within the native client

Model columns are alternatives inside the same Gemini pool. Each cell gives
the standard API dollars that would price the corresponding work, weekly /
per five hours. A grant of this amount is not part of the subscription.

| Tier | USD / month | Neon or Hydrogen | Carbon | Full Neon windows/week | Monthly list value / fee, Neon ; Carbon |
|---|---:|---:|---:|---:|---:|
| Free | 0 | Hydrogen only · weekly amount unknown | — | weekly only | — |
| Plus | 4.99 | Hydrogen only · weekly amount unknown | — | weekly only | — |
| Pro | 19.99 | 121 / 30 | 40 / 10 | 4.03 | 26.32 ; 8.70 |
| Ultra 5× | 99.99 | 600 / 150 | 200 / 50 | 4.00 | 26.09 ; 8.70 |
| Ultra 20× | 199.99 | 2,190 / 600 | 730 / 200 | 3.65 | 47.61 ; 15.87 |

Use 365.2425/84 weeks per average month. A fee multiple measures the end
user's exchange rate at full use relative to a list-price counterfactual;
it gives neither a refund nor a provider cost. For identical model, workload
and list rate across tiers, the per-fee productivity ratio is the weekly
allowance ratio divided by the fee ratio. If usable windows bind, apply both
limits to the whole task allocation. Avoid multiplying the short window by
a universal constant. The 5×/Pro nominal fee ratio is 5.002, but the
20×/5× ratio is **2.000**. Hence 20× need only double the 5× allowance to
tie its unit value, rather than quadruple it.

[Google's plan matrix](https://one.google.com/about/google-ai-plans/),
[pricing announcement](https://blog.google/products-and-platforms/products/google-one/google-ai-subscriptions/),
[Antigravity eligibility](https://antigravity.google/docs/plans/) and
[model matrix](https://antigravity.google/docs/models/) control the current
comparison. US fees with cents use [Wokey's tier table](https://wokey.ai/antigravity-limits).
Paid Pro and both Ultra levels allow Neon and Hydrogen at Low, Medium, High,
Extra (XHigh), and Carbon at Low, Medium and High. The user-facing
Orchestrator executes a multi-model workflow: a single-model benchmark does
not measure that policy. Argon and 3.8 Flash left personal Antigravity in
December; retain their November observations as historical evidence only.

Free and AI Plus share a weekly-refresh class for Hydrogen. In the
[December 3 Plus report and forum response](https://discuss.ai.google.dev/t/google-ai-plus-entire-weekly-antigravity-quota-exhausted-in-just-25-minutes/208923)
the account exhausted its allotment in roughly 25 minutes on one unfinished
task. It gives no disjoint input, cached read or output counts.
[TokenUsage](https://tokenusage.dev/antigravity-limits) and Wokey both
identify a gap for Free/Plus. The same quota class supports no asserted
dollar equality or positive incremental capacity. To tie Pro **on Hydrogen
alone per dollar**, a USD 4.99 Plus seat would need
`121 × 4.99 / 19.99 = 30.20` equivalent USD/week, or 27.21 under the
standalone Hydrogen estimate. These are decision thresholds, not measured
Plus quotas. Standard and promotional Pro trials get a lower entitlement;
eligible premium-device trials have paid-Pro Gemini access. A
[student offer](https://blog.google/innovation-and-ai/products/gemini-app/student-offer-google-ai/)
can change the outlay and trial class. Verify actual account status rather
than pricing a free trial as an ordinary paid seat.

## Evidence by tier and model

**Pro and Ultra 5×, 2026-11-19.** The script checks the hashes of
[Pro](https://www.subvalue.app/data/google-ai-pro-quota-2026-11-19.csv) and
[Ultra 5×](https://www.subvalue.app/data/google-ai-ultra-5x-quota-2026-11-19.csv)
before independently pricing 173 Gemini calls (72 Pro, 101 Ultra) from the
disjoint tokens, matching published costs within their six-decimal rounding.
Each dollar estimate is the median across positive per-call quota deltas
`API_USD / (fraction_before − fraction_after)`. Preserve both clocks and
reasoning effort separately; retain outliers and show observed minima and
maxima in the ledger. These are two accounts, not 173 independent users.

| Model | Pro Low / High weekly | Ultra 5× Low / High weekly | Ultra 5× / Pro weekly High | Ultra 5× / Pro short High |
|---|---:|---:|---:|---:|
| Neon | 105.002 / 105.001 | 599.949 / 599.980 | 5.7141 | 5.0000 |
| Hydrogen | 105.001 / 105.004 | 600.235 / 599.984 | 5.7139 | 5.0002 |
| Carbon | unavailable | 200.018 / 200.006 | — | — |

All five same-account, same-model High/Low **allowance ratios** differ from
one by under 0.05%. They do not imply that individual jobs have the same
cost or pass rate at these efforts. Medium and Extra have no independent
effort-level rate identification in the two CSVs. A shared exchange rate
within a model is an extrapolation for those settings. The historical Pro
Argon allowance used a separate weekly-only pool, while Ultra 5× Argon
shared the Gemini pool; this is a concrete case of changing constraints
between tiers, not merely a different scalar.

**Ultra 20×, 2026-11-25.** [TokenUsage's own measurement](https://tokenusage.dev/antigravity-limits)
reported USD 24 per weekly percentage point for Neon/Hydrogen and USD 8
for Carbon at its launch rate. A five-hour window used a quarter of the
week. That implies 2,400/600 and 800/200. Its Pro and Ultra 5× figures are
explicitly projections. Its pre-change Carbon estimate at future API rates
assumed a constant token debit; subsequent measurements supersede that
assumption.

**December switch.** At [standard Gemini rates](https://aistudio.google.com/docs/pricing),
fresh/read/output now cost 1.50/0.075/7.50 (Hydrogen), 3/0.15/15 (Neon)
and 4/0.20/20 (Carbon) per million. Output includes thinking. On December
1 the Carbon launch rate of 2/0.10/10 ended. For a fixed token mix,
the November 5× and 20× evidence implied **3× the then-current promotional
rate**. That is **1.5× the later standard rate**. The December observations
support about **3× the standard rate**, i.e. twice the former token debit.
A nominal USD 200 before and after the price change can therefore buy half
the former tokens. This resolves the apparent conflict between sources
reporting a multiplier of three at both times and others reporting a jump
from 1.5 to three. Apply a rate to cost **once**: dividing a Carbon job by
a Carbon-specific budget already encodes the weighting.

**Pro, December 3.** A [controlled user comparison and Dec 9 forum reply](https://discuss.ai.google.dev/t/google-ai-pro-quota-i-reproduced-1-20-per-weekly-percentage-point-on-neon-high-but-measured-0-40-on-carbon-is-this-expected/209009)
matched six Neon High and Carbon Low prompts. Their respective same-account
five-hour equivalents were 30.00 and 10.00–10.86; Carbon High on the first
three prompts implied 10.00–10.56. The official response confirms
model-specific weighting, without guaranteeing a coefficient. A separate
[December 5 probe](https://www.dreamfree.space/articles/quota_tests/google-ai/)
reports an approximately 1:2:8 per-token debit at equal token mix for
Hydrogen:Neon:Carbon. It also documents delayed and reversing meter updates.
Its Ultra figures are projections from Pro. In a [mixed Pro
window](https://www.reddit.com/r/AntigravityGoogle/comments/1yigwx3/i_bought_google_ai_pro_and_burned_a_5hour_window/),
USD 9.74 Hydrogen + 7.41 Neon + 4.61 Carbon looks like 21.76 raw dollars,
but after Carbon weighting gives **30.98** pooled units before an unpriced
variant, near the observed 30-dollar window. Inferring an indiscriminate
21.76-dollar window from the unweighted bill would confound policy and mix.

**Ultra 5×, December 2.** A [single-tier field test](https://linux.do/t/topic/3286790)
has two cumulative readings ([first](https://cdn3.ldstatic.com/original/4X/d/7/d/d7df767e453c3f571658b1f7076514e49609b56f.png),
[second](https://cdn3.ldstatic.com/original/4X/0/a/d/0ad3ca7e02d43f1a53d71592d8ebbda714a095ee.png)).
Recompute at December rates rather than copying the summary:

| Carbon High interval | Fresh | Cached | Output | USD | 5 h points | Week points |
|---|---:|---:|---:|---:|---:|---:|
| A | 14,581 | 977,504 | 43,154 | 1.1169048 | 2.21 | 0.55 |
| B, incremental | 57,531 | 1,114,096 | 86,735 | 2.1876432 | 4.38 | 1.10 |
| Total | 72,112 | 2,091,600 | 129,889 | 3.3045480 | 6.59 | 1.65 |

The ratio of sums gives **50.145 / five hours and 200.276 / week**.
Individual weekly estimates are 203.074 and 198.877. This genuinely
checks the 5× Carbon rate after repricing. A 600 Neon-equivalent week
follows if Carbon is charged at three times list. Independent November
Neon/Hydrogen observations support that conditional extrapolation.
Both screenshots describe one account, a small fraction of a week, and
two intervals; the repeated estimate is not a population survey.

**Ultra 20×, December 2.** The [author](https://linux.do/t/topic/3286379)
published a [local Carbon fit](https://cdn3.ldstatic.com/original/4X/f/f/2/ff2deaa3087dd32894bb83623572f61951d559d9.jpeg)
using 81 post-change intervals. Reported pool units are 1,735,809 weekly
and 434,000 per five hours. Fitted units per million fresh/read/output
are 8,500.184/422.499/42,347.932. Each class independently implies a
budget `pool × API price / fitted units`. The three estimates span
816.83–821.69 weekly and 204.23–205.44 per five hours. These are
within-fit class differences, not statistical confidence limits.
Treat this as a single-account fit rather than a replacement for the
larger pooled study.

**Pro vs Ultra 20×, December 1–5.** [Wokey](https://wokey.ai/antigravity-limits)
compares windows before 12:00 UTC and after 13:30 UTC December 1. The
post-change regression estimates Carbon weights 2.80 (Pro short), 2.91
(Pro weekly) and 2.87 (20× short); the pooled account fits use 3:1:1
Carbon:Neon:Hydrogen. Pro uses 23 accounts from 7 owners, 20× uses 33
weekly accounts from 4 owners and 38 short-window accounts. Weekly
middle halves are 112–127 and 1,990–2,430 (Carbon 37–42 and 663–810).
A subset of 13 Ultra accounts with little off-gateway use has median
2,120; the cleanest individual fit gives Neon 2,390 and Carbon 795.
This is commercial gateway telemetry with account-specific use adjustments,
not independent users or hard account entitlements. Only four 5× accounts
were fittable historically and **none** met its post-change Gemini sample
floor. Its pre-change 5× short median of 151 supports the November direct
check. A weekly 5× claim attributed to this December gateway sample would
be a transfer from another tier.

## Sensitivity propagated through the actual menu

At fixed monthly price, use the numeric `base_multiplier` only for matching
plan/model rows of the same named scenario, dividing each affected weekly
debit by this factor. All other rows retain the existing baseline.
Recompute the hull after every change, including when a previously
dominated effort becomes useful. The limits below are full-use **monthly
SPI per subscription dollar**, AA Terminal-Bench 4.1, 11 settings per SKU,
as of this snapshot. Each scenario is a separate comparison.

| Scenario | Pro | Ultra 5× | Ultra 20× | 5× / Pro | 20× / 5× |
|---|---:|---:|---:|---:|---:|
| Current baseline | 3.0354 | 3.0091 | 5.4913 | 0.9913 | 1.8249 |
| `google_p25` | 2.8096 | 3.0091 | 4.9898 | 1.0710 | 1.6583 |
| `google_p75` | 3.1859 | 3.0091 | 6.0931 | 0.9445 | 2.0249 |
| `google_hydrogen` | 2.8631 | 3.0091 | 5.4913 | 1.0510 | 1.8249 |
| `google_modeldial` | 2.6372 | 2.7458 | 5.4913 | 1.0412 | 1.9999 |
| `google_nominal` | 3.0103 | 3.0091 | 6.0179 | 0.9996 | 1.9999 |

The quartile scenarios shift Pro and 20× together and retain the independent
5× estimate. They describe fitted account dispersion, not joint probability
bounds. The Hydrogen-specific Pro regression uses 109/week in place of
121; the same change moves Pro's science-panel score by zero and its
documents-panel result from 16.3103 to 14.6933, because the active menu
differs by workload. [ModelDial](https://modeldial.com/subscriptions)
uses earlier Pro estimates and transfers 20× data to 5×. Its monthly
455.56 / 2,372.50 / 9,490 for Neon or Hydrogen become 105.13 / 547.50 /
2,190 by reversing its 52/12 convention; Carbon gives 35.00 / 182.50 /
730. This scenario overlaps Wokey. The nominal case applies advertised
multipliers to the independent round-number Pro estimate 120/40.
**5× versus Pro unit value changes sign across these cases, while 20×
has higher unit output in all six.** Buying five times more total capacity
can therefore make practical sense even near unit-price parity.

## Distinct allowances and lifecycle

- **Third-party models inside Antigravity.** Paid tiers have a second
  shared Claude pool. [Pro](https://www.subvalue.app/plans/google-ai-pro/)
  and [Ultra 5×](https://www.subvalue.app/plans/google-ai-ultra-5x/)
  November 19 paired-call estimates imply 5/2.50 and 25/12.50 weekly/5h
  USD. On December 5 a 5× user measured 205 Opus 5.5 High calls over
  five sessions, using half the partner week in one short window:
  11.93–12.80 depending on the unreported write mix, or 23.86–25.60
  weekly ([Wokey](https://wokey.ai/antigravity-limits)).
  A separate [Turkish Ultra 20× account](https://linux.do/t/topic/3125380)
  reports two November 5 Opus intervals. Exclude its November 4 traffic
  explicitly attributed to a different Pro account. The first
  [meter](https://cdn3.ldstatic.com/original/4X/a/d/7/ad744915072e1c2d22d78122f63a6cca3d2e000a.png)
  shows 83% short / 91% weekly remaining after USD 8.03. Following a
  reset, the [second meter](https://cdn3.ldstatic.com/original/4X/e/1/7/e17d6da036477916731fbab108639ab65b5e6089.png)
  shows 82% short / 82% weekly after [USD 9.24 additional usage](https://cdn3.ldstatic.com/original/4X/f/8/5/f85b4f10ee843cbae50b74a19647211a34763c7d.png).
  Conditional on full initial allowance, complete logs and plain uncached
  input, that implies 17.27 / 0.18 ≈ **95.94 weekly** and 17.27 / 0.35
  ≈ **49.34 per five hours**. Ledger ranges permit one percentage point
  of reading error per display; cache-write and start-time uncertainty
  remain separate. Use as a cross-check, not an unconditional 20× grant.
- **Google Cloud credits on paid Gemini API keys.** Per the [official
  claim guide](https://aistudio.google.com/learn/claim-google-ai-plan-credits-in-ai-studio)
  Pro / 5× / 20× grant 10 / 40 / 100 USD monthly, valid for 12 months
  per grant. Eligible primary personal subscribers claim on one Cloud
  Billing account; new Prepay requires USD 5, which remains a paid balance.
  Plus and family members lack the separate grant. The credit is distinct
  from consumer AI credits for overages, and from [AI Studio web's daily
  quota](https://aistudio.google.com/docs/google-ai-plans). The one-time
  Ultra Antigravity overage bonus expired May 25. Using one's own API key
  changes the billing lane; count any credit only once.
- **Ultra via eligible external applications.** The [December 9 pilot](https://aistudio.google.com/docs/google-ai-plan-in-other-apps)
  runs through January 9, 2027 for personal Ultra account owners in
  supported regions. One shared monthly pilot pool covers OpenCode, Amp,
  fx, Hermes Agent, omp, OpenClaw and Pi, independent of the Antigravity
  runtime (including T3 via ACP), the API grant and OpenCode Go.
  [SemiAnalysis via BAAI](https://hub.baai.ac.cn/view/60586) reports
  about USD 100 / 200 on mostly Neon, a **2×** pilot ratio against the
  roughly 4× native-clock ratio. One [924-step OpenCode
  depletion](https://www.reddit.com/r/AntigravityGoogle/comments/1yl9ysq/omg_gemini_ultra_quota_is_terrible_or_is_it_i/)
  independently reports 99.89 at 5×. The monthly pilot is not recurring
  weekly capacity. Compare it only inside its dated eligibility window.
