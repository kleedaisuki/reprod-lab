# Tier audit: coding aggregators, Kimi and GLM

2026-12-17 · reprod-lab 0.1.0, Python 3.14 · [machine-readable evidence](../../data/tier/aggregators.csv) · [new routable matches](../../data/tier/aggregator_routes.csv) · [original 19-plan cards](../../data/quotas/others.csv) · [expanded plans](../pricing/subscription-expansion.md).

**Question.** Does buying the next plan just scale capacity by its sticker
price? Within a route, the same provider can change model-specific limits,
monthly credits per dollar, the initial offer, or the effective tariff.
Across a plan, it can also change the menu. The comparison unit is one
explicit billable seat, monthly term, one billing vintage, region and
compatible client. The quantity called a *subsidy* below is purchasing
power relative to an external quote, not an estimate of supplier profit.

## The relevant multiplier

For a fixed workload on a matched model and effort, let $c_A$ denote the
direct token price of a start, $c_G$ its gateway debit, $F$ the seat fee
and $M$ the face value of using the entire month on that model. When the
monthly balance binds, the ratio to spending the fee on the API is

$$
\frac{M}{F}\frac{c_A}{c_G}.
$$

With $W=365.2425/84$ weeks per month and $d$ the binding fraction of a
week per start, the general expression is $W c_A/(Fd)$. The pass rate
cancels only at fixed workload, behavior and verification. When the
factor changes by model or effort, re-evaluate the *whole* menu: a
different point can become optimal. A higher monthly face value neither
identifies a common multiplier nor guarantees better value per dollar.

Replaying the measured [AA terminal](https://artificialanalysis.ai/evaluations/terminalbench-4-1)
token classes at the 2026-12-17 base rates, using a long-run off-peak
schedule and a compatible region, gives these ratios for the same
Max-effort job:

| Subscription | DeepSeek V4.1 Flash 1214 | GLM-5.3 | Kimi K3.1 Pro | Muse Ember 1.1 |
|---|---:|---:|---:|---:|
| OpenCode Go | 10 | 20 | 6 | 6 |
| OpenCode Go Plus | 5 | 10 | 3 | 6 |
| OpenCode Go Teams | 5.25 | 10.25 | 3.25 | 3.25 |
| Command Code Go | 10 | 10 | 6 | 6 |
| Command Code GOAT | 10 | 6 | 6 | 2 |
| Command Code Pro | 5.5 | 3.5 | 3.5 | 1.5 |
| Command Code Max 10x / 20x | 1.5 | 1.5 | 1.5 | 1.5 |
| Kilo Pass mature monthly | 1.215 | 1.4 | 0.909 | 1.4 |

For the Kimi row, AA reports 0.562552M written, 14.916167M read, and
0.115723M generated tokens on average. The direct quote is USD 5.26556,
using 2 / 0.20 / 10 per million. Kilo lists 5 / 0.20 / 20 for these
same classes on `moonshotai/kimi-k3.1-pro`. The resulting USD 8.11045
debit makes even a mature 40% bonus worth 0.909× direct on this task
distribution. A different cache mix can reverse that comparison.

## OpenCode: three limits and three upgrade ratios

[Plan terms](https://opencode.ai/docs/console/go/) ·
[public menu](https://opencode.ai/inference/go/v1/models) ·
[console](https://opencode.ai/console/go). Token prices are shared between
tiers; the monthly model-specific denominator is not. Rechecking all 27
paid chat routes on the public menu retained every existing monetary term,
effort list and time multiplier. The [console](https://opencode.ai/console/go)
can also show region-limited contributor routes. We cost only paid chat
entries with a `go.monthly_usage` record. Free calls, decision models,
embeddings and generic balance purchases cannot enlarge that pool.

| Paid routes | Go USD/mo | Plus USD/mo | Teams USD/seat/mo | Plus/Go capacity | Teams/Go capacity |
|---:|---:|---:|---:|---:|---:|
| 12 | 15 | 60 | 20 | 4× | 1.333× |
| 2 | 20 | 80 | 25 | 4× | 1.250× |
| 1 | 30 | 90 | 35 | 3× | 1.167× |
| 2 | 60 | 120 | 65 | 2× | 1.083× |
| 4 | 60 | 180 | 65 | 3× | 1.083× |
| 3 | 60 | 240 | 65 | 4× | 1.083× |
| 2 | 100 | 200 | 105 | 2× | 1.050× |
| 1 | 200 | 400 | 205 | 2× | 1.025× |

Monthly fees USD 10/40/20. Prepaying Go or Plus for 3/6/12 months
reduces the fee by 5/7.5/10% with the same monthly limits. Teams is
monthly, gives each member separate limits, and excludes service accounts.
The five-hour allowance starts on first use (20%); the weekly share resets
Monday 00:00 UTC (50%). Each action debits a fraction of all applicable
clocks. [One account](https://www.reddit.com/r/opencode/comments/1xdj5se/new_to_opencode_go_hit_100_of_5hour_limit_and_40/)
reported 100% of a five-hour balance alongside 40% of its week, matching
20/50. [Wokey](https://wokey.ai/opencode-go-limits) reports 74 partial
windows on 34 accounts, 81.3% cached input share for DeepSeek traffic.
That is a traffic sample, not a population-wide replacement denominator.
DeepSeek has a 2× peak tariff weekdays 01–04 and 06–10 UTC. Step 5's
additional allowance is temporary. Check Global access for DeepSeek
and LongCat; Meta imposes geographical conditions for Ember 1.1.

**Operating point matters.** The AA terminal model pair forming the
OpenCode frontier in this snapshot is Muse Ember 1.1 Max and Kimi K3.1
Pro Max. The first allowance grows 4× on Plus and the second grows 2×.
At a 60% minimum mean pass rate the optimal assignment is 57.86% and
42.14% by jobs. The expensive second model accounts for approximately
96.5% of Go's quota at that point. On this slice the 4× fee buys only
2.036× as many completions. A second sensitivity removes the Ember route
alone, isolating its contribution without guessing the user's region.

| Monthly terms | Integrated SPI/week | Passes/week at 60% | SPI/week omitting Ember 1.1 |
|---|---:|---:|---:|
| Go | 29.015 | 3.600 | 11.780 |
| Go Plus | 115.949 | 7.329 | 23.559 |
| Go Teams | 31.432 | 3.900 | 12.371 |

## Kilo: common tariff, different tenure

[Kilo Pass](https://kilo.ai/pricing/kilo-pass) applies to eligible paid
models in the [gateway](https://ai-gateway.kilo.ai/api/v1/models).
Monthly deposits are USD 19, 49 and 199 on Starter, Pro and Expert.
A common earned-credit ratio applies across tiers. Usage consumes paid
credits and then awards monthly bonus credits. The bonus expires each
cycle; paid deposits normally last one calendar year. There is no
separate Pass-level weekly or five-hour throttle on paid models. Upstream
availability and endpoint settings still matter.

The [launch post](https://blog.kilo.ai/p/introducing-kilo-pass) described
a first-month welcome offer. The current pricing page instead puts the
10% bonus in month one, 50% welcome in month two, and a 40% cap from
month eight. Its annual offer gives 50% each month. The advertised monthly
first-year Pro calculator shows 776.65 credits on 588 paid. Under full use:

| Cohort | Face credits / fee | Capacity vs mature monthly | Pro terminal SPI/week |
|---|---:|---:|---:|
| First month | 1.10 | 0.7857 | 26.09 |
| Eligible second month | 1.50 | 1.0714 | 35.58 |
| First year, 12 monthly payments | 1.32083 | 0.9435 | 31.33 |
| Mature monthly | 1.40 | 1 | 33.21 |
| Annual | 1.50 | 1.0714 | 35.58 |

The original gateway snapshot and the fresh 11:46 UTC read (SHA-256
prefix `c3c13d566b806f`) agree on 57 of the 58 originally matched tariff
objects. Only `deepseek/deepseek-v4-pro-0813` moved from 1.32 / .044 /
3.96 to .66 / .022 / 1.98. The `kilo-live-v4` sensitivity doubles that
route's capacity. Two observations cannot establish a recurring clock for
this gateway. Neither value changes the winning terminal SPI menu.

## GitHub Copilot: separate the variable credit and the route

[Individual billing](https://docs.github.com/en/copilot/concepts/billing-and-usage/individuals/billing) ·
[prices](https://docs.github.com/en/copilot/reference/copilot-billing/models-and-pricing) ·
[eligibility](https://docs.github.com/en/copilot/reference/ai-models/supported-models).
Billing, model eligibility and pricing Markdown were byte-identical to
the earlier snapshot. One credit is USD .01. Balances expire at the
start of the calendar month. The flex allotment is a variable increment
at the same tariff, not a second model pool. A [community Pro+ report](https://www.reddit.com/r/GithubCopilot/comments/1ttmhyu/did_anyone_realize_copilot_gives_you_extra_money/)
also reports 3,900 + 3,100. Monthly usage-based individual plans:

| Tier | Fee USD | Base + flex | Full face multiplier | AA terminal SPI incl. flex | Base only |
|---|---:|---:|---:|---:|---:|
| Pro | 10 | 1,000 + 500 | 1.50× | 1.647 | 1.098 |
| Pro+ | 39 | 3,900 + 3,100 | 1.795× | 8.545 | 4.761 |
| Max | 100 | 10,000 + 10,000 | 2× | 24.415 | 12.207 |

The [Fusion table](https://docs.github.com/en/copilot/concepts/models/copilot-fusion)
lists Standard and Fast on all three, and High and Max on Pro+ and Max.
Only the matching Fusion Max observation is transferred. A 30% model-cost
discount through Dec 31, 2026 gives a 1/0.7 capacity sensitivity if the
reported bill is undiscounted. Auto mode's conditional 10% discount also
changes routing, so no fixed-action multiplier is claimed. MAI Code 2
and Flash each list doubled prices starting May 17, 2027. Legacy annual
request plans and their multipliers form a separate contract.

## Command Code: model credit amounts absorb the displayed deal

Official prices: [Go](https://commandcode.ai/docs/plans/go) USD 1,
[GOAT](https://commandcode.ai/docs/plans/goat) USD 10,
[Pro](https://commandcode.ai/docs/plans/pro) USD 20 and
[Max](https://commandcode.ai/docs/plans/max) USD 100/200.
All 209 originally matched prices and model ceilings agree with
the current tables. Tokens and ceilings need separate checks: a model
can have a favorable per-token deal, an increased monthly allocation,
both or neither. In particular MiniMax M3's 0.30 / 0.06 / 1.20 per M
is **already the discounted tariff** in the input CSVs, despite the
earlier narrative calling it a pre-deal price. The crossed-out tariff
would halve capacity. Never apply the 2× deal a second time.

Go is restricted to Command Code's CLI, desktop and VS Code. Only GOAT
and higher include Provider API access. [Ember 1.1](https://commandcode.ai/models/muse-ember-1-1)
is listed for the official CLI and separately in the Go plan's model
and request tables. Its USD 6/20/30/150/300 quotas are alternatives to
other model balances on those tiers. Unlike paid credits after exhaustion,
subscription use is paced by [rolling windows](https://commandcode.ai/docs/resources/usage-limits)
starting on first use. Go: 30/60%; GOAT and Pro: 20/50%. For Max the
standard caps are 45/90/150 and 90/180/300, while premium ceilings are
100 and 200 per month. The proportional model for mixed premium spend
and its inferred shorter shares reflect the request tables and remain a
conditional projection. Neither a sum of independent pools nor a specific
transaction ordering is documented by the category totals alone. ZDR
routing can bypass negotiated capacity (e.g. Go then uses USD 6). Our
base represents ordinary routing, not forced ZDR. The peak extra applies
to the DeepSeek model tariffs; the original V4 Pro *(latest)* row lacks
the peak flag and does not match the priced dated variants.

## Kimi and GLM: local meters

[New Kimi tiers](https://www.kimi.com/en/help/kimi-code/benefits) and
[monthly / annual prices](https://www.kimi.com/en/help/membership/membership-pricing)
differ from legacy contracts. Go has no Code allocation. Plus, Pro, Max
and Ultra charge CNY 99/199/699/1,399 monthly; annual equivalents are
79/159/559/1,119. Code shares the monthly balance with web usage. The
new tiers retain five-hour windows, while older contracts retain a weekly
limit too. HighSpeed and 1M context require at least Pro. [Wokey's study](https://wokey.ai/kimi-code-limits)
gives post-November 6 K3.1 Pro weights of 0.085 / 0.82 Max windows per
million fresh input / output (thinking included), versus 0.088 / 0.625
for K3. Cache hits were nearly free. The Pro 0.278× five-hour ratio is a
fit from eight accounts, not an independently measured monthly ratio.
A Max month is approximately 12.5 windows. The Plus and Ultra 1/7× and 2×
ratios are membership-based projections, not observed account totals.
Testing Pro's 4/14 instead of .278 bumps its terminal SPI from 2.603 to
2.676. The earlier approximately 11× K3.1 Pro debit was reversed on
November 6; `kimi-october` is a historical stress case only. The reported
20% input-coefficient uncertainty is not a uniform 20% quota change.

[Chinese GLM](https://docs.bigmodel.cn/cn/coding-plan/overview) and
[international Z.ai](https://docs.z.ai/devpack/overview) Lite/Pro/Max
publish the same 2,000/12,000/28,000 credits per five hours and
10,000/60,000/140,000 per week. Per-request use returns five hours later;
the seven-day cycle begins with the order. The [China renewal observations](https://wokey.ai/glm-coding-plan-limits)
are CNY 118/538/1,078; an older subscriber can face a different price.
The [international storefront](https://zcode.z.ai/en) displays USD
18/80/168 and discounted rates 12.60/56/117.60; this changes price, not
credited capacity. All three support GLM-5.4, GLM-5.3 and 5.3 Flash.
Model debits halve outside 14:00–18:00 UTC+8 on weekdays. Flash is also
half price Nov 24–Dec 24, 2026. A return to ordinary coefficients halves
its standalone capacity yet reduces Lite terminal SPI from 2.902 to
1.838 instead of 1.451, because the other two models remain available.
Separately metered search/reader tools cost 1.2 credits per call.

## Reproduction and limits

The supplemental route file appends 160 matched Command Code rows
(29/31/32/34/34) and 459 Kilo rows (153 per tier) with the original pool
identifiers. The command plan's public input/output/read/write columns
were mapped by label; Kilo values come from the gateway `pricing` fields
per token multiplied by one million. Retain dated routes, avoid matching
an unresolved generic label to a dated revision and exclude contributors,
free endpoints, TEE duplicates and routing aliases. A model listed by a
gateway can remain available there after first-party API retirement. This
is a gateway pricing observation, not proof of identical routing.

`effort_available` records the OpenCode `capabilities.reasoning.effort`
arrays (23 of 27 paid chat routes), Kilo `opencode.variants` (176 of 211
matched routes), and GitHub's Fusion table. Exact named-effort conflicts
matter: Kimi K3 Low on OpenCode and GLM-5.2 Max on Kilo are not among
the named route choices. A bare toggle, `instant`, `thinking` or an
unspecified historical setting does not establish an ordinal mapping.

To reproduce the numbers from the checkout, call
`market(Path("data"), panels=["terminal"])` from
[market/sources.py](../../src/reprod_lab/market/sources.py). Filter to
`channel == "subscription"` and use [spectrum](../../src/reprod_lab/market/ledger.py)
for each plan's listings, then `.index` and `.curve.choose(.6).solved`.
For the restricted sensitivity omit all items whose `model` equals
`Muse Ember 1.1`. For a priced sensitivity use
[tier_scenarios.apply](../../src/reprod_lab/pricing/calibration.py) before
constructing the spectrum. Multipliers divide **only the named route's**
usage, or every route if the model field is blank. Fee-only rows carry
no multiplier. Separate monthly cohorts and peak scenarios should be
compared independently, not summed. Each linked rate card is mutable;
the two dated CSVs record the parameters of this run.
