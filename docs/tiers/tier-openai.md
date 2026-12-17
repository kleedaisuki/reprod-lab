# Codex: compare sponsorship within a model and across tiers

**2026-12-17, UTC · US monthly consumer prices · Codex Standard unless noted.**
[Evidence ledger](../../data/tier/openai.csv) · [rebuild](../../scripts/meters/tier_openai.py) ·
[original meter study](../pricing/weekly-quota-evidence.md) · [pricing epochs](../sources/leaderboards.md).

## The decision in one table

Hold model, task population, effort, context pricing, carry policy and non-credit resources fixed. Write $B_i$ for the effective same-workload weekly API-priced volume of subscription $i$, and $F_i$ for its monthly fee. Then $B_j/B_i$ is the multiplier on saturated quantity; $(B_j/B_i)/(F_j/F_i)$ is the multiplier on output per dollar. For a fixed policy that is credit-limited, the API task cost and quality adjustment cancel. They cease to cancel when the plan changes model access, speed, bottleneck or best route.

On [Nov 8 at 05:09 UTC](https://x.com/thsottiaux/status/2119296267545419987), the OpenAI Codex lead stated Pro allowances as multiples of Plus: 10, 20 and 50. Verified through the [public post mirror](https://www.nitter.cf/thsottiaux/status/2119296267545419987) and the [dated PlanYield archive](https://planyield.dev/changes/2026-11-08-codex-pro-multiples-staff/) (CC BY 4.0). [OpenAI's current product terms](https://help.openai.com/en/articles/9793128-about-chatgpt-pro-tiers) document the October change, ordered weekly capacities and tier prices. The staff post predates both GPT-6.2's November metering revision and 6.3's release. It is an important plan-ratio reference, not a guarantee of dollars or a current UltraFast eligibility matrix.

| Adjacent upgrade | Monthly fee factor | Nov 8 allowance factor | Nov 8 output/$ factor | Dec 6.3 Astra probes, USD-equivalent/week | Probe volume factor | Probe output/$ factor |
|---|---:|---:|---:|---|---:|---:|
| Plus → Pro 100 | $20 → $100 (5×) | 10× | 2× | 110.10 → 1,126.32 | 10.230× | 2.046× |
| Pro 100 → Pro 200 | $100 → $200 (2×) | 2× | 1× | 1,126.32 → 1,497.70 | 1.330× | 0.665× |
| Pro 200 → Pro 500 | $200 → $500 (2.5×) | 2.5× | 1× | 1,096 → 2,548 | 2.325× | 0.930× |

The first two probe comparisons use cache-heavy reports from **different accounts**. The first is a five-hour exhaustion with an approximate weekly reading; the second includes a few hours of a separate Pro 200 account. The last comparison uses a different, roughly 35%-cached, input-dominated Low probe on two accounts in the same report. **Do not chain the last three observed factors.** There is no single common Pro 200 denominator between rows two and three. The $1,096 vs $1,497.70 disagreement itself is 36.7%. No empirical ratio here identifies a causal discount independent of account, token mix, traffic, meter precision and epoch.

For one fixed task stream, the scale of effective sponsorship in each cell is $4.348125 B_i/F_i$ monthly API dollars per subscription dollar. This gives 23.94×, 48.97× and 32.56× on the cache-heavy estimates for Plus, Pro 100 and Pro 200, and 23.83× vs 22.16× in the input-heavy Pro 200/500 pair. A monthly fee of $500 can buy more total service while delivering less per dollar. Purchased credits and claimable API grants belong to separate ledgers below.

## Data reconciliation

Use a common short Standard price basis per million **fresh input, cached read, output**, $8/$0.40/$40 for [both Astra releases](https://openai.com/index/introducing-gpt-6-3-astra/) and $2/$0.10/$10 for [6.1 and 6.2 Sol](https://openai.com/index/introducing-gpt-6-2-astra-sol/). Count reasoning once within output; a total-input field includes cached reads. The [Codex purchased-credit tariff](https://help.openai.com/en/articles/12642688-chatgpt-rate-card-for-plus-pro-and-business) has proportional short text rates, 200/10/1,000 for the Astras and 50/2.5/250 for the Sols; it states that Codex does not add a cache-write charge. This tariff prices the comparison unit, not the subscription entitlement. For a local bill $c$ over $d$ weekly percentage points, extrapolate $100 c/d$.

### Plus

[Dec 12 report, #67551](https://github.com/openai/codex/issues/67551): a Windows desktop High session consumed one whole five-hour balance and approximately 16 weekly points. Repricing 197,875 / 34,421,376 / 56,619 tokens gives $17.6163104, or $110.10194/week. A ±1 pp sensitivity to that approximate read gives $103.63–117.44, not a confidence interval. The author gives the effort, not verified per-request speed. [IndividualPlus2011](https://www.reddit.com/r/codex/comments/1yj2zmz/astra_63_allowance_measured_its_good_gpt_models/) estimates $17.80/5h and uses six windows/week for $106.80. [ModelDial](https://modeldial.com/subscriptions) used $22.73 at 23 weekly points, about $98.83/week. Their Pro multipliers are mostly transfers from earlier releases.

[Nov 19 Sol windows](https://linux.do/t/topic/3204066): four exhausted five-hour observations per model averaged $11.38 on 6.2 Sol and $7.87 on 6.1 Sol. These are historical ahead of the November correction. The Dec 12 Plus estimate for 6.2 Sol is $7.80/5h or $46.80/week. The [older direct Plus effort sweep](../pricing/weekly-quota-evidence.md#a-replay-of-actual-low-to-max-meter-readings) supports a common rate within each tested model across Low through Max; it does not prove that law for all current tiers or releases.

### Pro 100

A [Dec 16 report, #68526](https://github.com/openai/codex/issues/68526) identifies three GPT-6.3 Astra Standard threads from one subscriber on either side of the shared-usage migration. A per-thread weekly percentage provides much more precision than integer account ticks. Dates are local UTC+8.

| Date | Fresh input | Cache reads | Output | Weekly pp | Extrapolated USD/week |
|---|---:|---:|---:|---:|---:|
| Dec 12 | 142,678 | 7,173,760 | 30,824 | 0.4655788411 | 1,126.32 |
| Dec 13 | 104,763 | 1,681,152 | 9,104 | 0.1664475290 | 1,126.32 |
| Dec 15 | 26,769 | 329,531 | 1,863 | 0.0373327271 | 1,126.32 |

Solving these three equations for percentage points per million tokens gives approximately (0.71028, 0.03551, 3.55140), matching the relative short Standard token weights 1:0.05:5. The rows were selected for agreement. With three equations for three unknowns and similar mixes, the solve has little evidentiary power by itself. A more useful check: apply these weights to the [same user's 11,587 increments](https://github.com/openai/codex/issues/68526#issuecomment-7770949670) including subagents, excluding automatic safety reviews and deduplicating inherited fork counters. The 19,366,878 / 1,549,707,648 / 3,830,754 vector (max input 246,723) predicts **82.40 weekly points**, vs 82 live and 82.043 in historical Astra attribution. Using the live reading alone gives **$1,131.77**. This aggregate overlaps the selected threads. A second window predicted 27.98 vs 25 points; post-migration a second thread implied $1,133.88. These discrepancies matter more than extra decimals in the selected fit.

Independent checks:

* [Vapor](https://vapor.town/blog/subscription-yield-measured-locally) observed the complete 0→100% weekly meter on Dec 12 for **$1,118**, with 99.2% input cache hits; main-model attribution and API long-request prices apply. [Isomoes](https://isomoes.github.io/en/blog/tools/chatgpt-codex-plan-value/) saw 242 OpenCode usage records after the Dec 15 reset with just two displayed points of change, yielding $1,067.53 at short prices and considerable rounding uncertainty.
* [10nx, Dec 13](https://10nx.app/blog/what-my-100-codex-plan-covered/) reported 92 and 41 weekly points in different windows. Their estimates imply $1,390 and $1,288/week. Reprice the second, mostly Medium, sample with rounded token classes of 10.74M / 738.09M / 1.62M: $445.956 rather than $527.97, or **$1,087.70/week**. The difference is a valuation sensitivity on the same usage; the author’s exact tariff per call is not available here.
* [#68137](https://github.com/openai/codex/issues/68137) reported two 12-point periods on a prolite account, Dec 12 and 15. Short-price estimates $1,025 and $492 differ sharply. Effort distribution, speed provenance and possible outside use differ; the observation is a stress case. It cannot identify a Max surcharge conditional on tokens.

### Pro 200 and Pro 500

* [micw, Dec 13](https://news.ycombinator.com/item?id=50876014) reported proxy-recorded token combinations per percentage point on Pro 200. On Astra 6.3, the joint vector 692,908 / 20.81M / 27,744 gives $1,497.70/week. The corresponding 6.2 and 6.1 Sol projections are $696.92 and $1,103.71 but cover unspecified periods. [Three-class identification bounds](../pricing/weekly-quota-evidence.md#what-a-single-calibration-identifies) show what can be inferred when the exact relative weights are uncertain.
* [Vapor](https://vapor.town/blog/subscription-yield-measured-locally) measured full 6.2 Astra-dominated windows on both Pro 100 and Pro 200. Pro 100 Dec 6–11: $1,418–1,822 across three individuals. Pro 200 after Nov 26: $1,742–2,073 across three individual windows and one shared average. The cross-endpoint envelope for the fee-normalized Pro 200 / Pro 100 ratio is **0.478–0.731**. Different jobs, cache behavior, omitted automated calls and long-input repricing all matter. This comparison belongs to 6.2 Astra; those values should not be used as 6.3 Astra measurements.
* [#67942, Dec 14](https://github.com/openai/codex/issues/67942) measured consecutive one-point steps at Low effort, Standard speed. Pro 500 used CLI 0.177.1, 12 parallel calls and about 76k input tokens each. Pro 200 used CLI 0.177.4, eight parallel calls and about 69k input. Both had roughly 35% input cached and negligible output. Pro 500 had small concurrent traffic. At $8 per million weighted tokens, multiply the mean step in millions by 800. For 6.3 Astra Pro 200: 1.28, 1.42, 1.45, 1.33 → $1,096. Pro 500: 3.20, 3.17 → $2,548. On that same Pro 500 account 6.2 Astra: 3.42, 3.30, 3.26 → $2,661.33. These recompute the displayed rows rather than adopting the slightly different prose means. The ratio 0.957 for 6.3 vs 6.2 on this account contrasts with OpenAI's [approximate 3× included usage](https://help.openai.com/en/articles/20001275-agentic-tools-in-chatgpt) on the same plan. This tiny input-heavy probe is a sensitivity case, not a correction to the announced model benefit.
* The [Dec 15 Pro 500 shared-meter report](https://github.com/openai/codex/issues/68574) includes a mix of Astra and Sol traffic and changing unknown attribution. It cannot establish an independent 6.2 Sol weekly price. In the absence of that matched measurement, keep the Pro 500 Sol ratio visibly **projected**.

## Access and separate credits

| Plan | US month | Included usage | Additional lane, when eligible |
|---|---:|---|---|
| Free / Go | $0 / $8 | GPT-6 Luna Standard on desktop, rollout dependent; no Codex Cloud | No matched recurring dollar denominator |
| Plus | $20 | Five-hour and weekly; shared usage rolling out | Selected accounts have separate limited Luna fallback |
| Pro 100, 200, 500 | $100 / $200 / $500 | Weekly only, shared with eligible ChatGPT use | Opt-in API grants of $100 / $200 / $500 per full monthly cycle |
| Business Standard | $25 ($20 annualized) | Five-hour and weekly | $20 API grant contribution per paid seat |
| Business Premium | $125 ($100 annualized) | Higher weekly allowance, weekly only | $100 API grant contribution per paid seat |
| Legacy Business Codex | Workspace credit usage | Credits from first request | Separate from ordinary seats |
| Enterprise / Edu / Healthcare | By agreement | Eligible surfaces and billing depend on workspace | No uniform matched denominator |

[Codex pricing](https://learn.chatgpt.com/docs/pricing) illustrates identical five-hour local-message ranges on Plus and Business Standard, not identical weekly dollar balances. [Business billing](https://help.openai.com/en/articles/8792536-managing-billing-and-seats-in-chatgpt-business) explicitly allows a new workspace with one paid seat, whereas the general pricing footnote still mentions two. [Business limits](https://help.openai.com/en/articles/12003714-chatgpt-business-models-and-limits) temporarily charge Fast at Standard through Dec 31, 2026. In Codex, Pro 200 adds Ultrafast for 6.2 Sol, Pro 500 also for selected other models. The included 6.2 multiplier is 6×, distinct from the 3× temporary purchased-credit tariff through Feb 28, 2027. GPT-6.3 Astra has Fast but no Ultrafast. [Product rules](https://help.openai.com/en/articles/11369540-using-codex-with-your-chatgpt-plan) and [Luna Reserve](https://help.openai.com/en/articles/20001499-luna-reserve-in-codex-and-chatgpt-work) distinguish eligible login work from generally billable usage.

The [API credits benefit](https://help.openai.com/en/articles/20001626-api-credits-benefit-for-eligible-chatgpt-subscriptions) requires activation after seven eligible days, includes proration for the first period, and funds a linked API organization. Business contributions are pooled and capped at $500 per month, or $6,000 per annual cycle billed upfront. Grants never refill signed-in Codex. Model them as another execution lane under an API tariff and time budget, rather than multiplying the entire observed Codex menu.

[Banked, referral and automatic resets](https://help.openai.com/en/articles/20001498-how-resets-work-in-codex) are discretionary finite grants. A launch week spanning two windows can validate local debit rates; adding the second window to every recurring week would overstate the long-run subsidy. The ledger prices a single regular refill.

## Reproduction and integration

Run `uv run python scripts/meters/tier_openai.py` from this checkout. Numerical inputs and dates are transcribed in the script and public URLs accompany every record. The baseline uses [weekly.csv](../../data/quotas/weekly.csv) Plus `ip`, the Pro `md` estimates, and [the gpt61 legacy picker](../../data/market/subscriptions/plans.csv). For any affected model/effort cell, divide its modeled debit by `base_multiplier`. Each scenario replaces its specified rows **once**; unmodified choices remain available at their previous values. The rest of the evidence ledger supplies no implicit adjustments.

* `openai_staff_ratio`: 15 Pro-model projections (three tiers × 6.3 Astra, 6.2 Astra, 6.2 Sol, 6.1 Sol and 6.1 Terra), preserving one common Plus measurement basis per model. The November staff multipliers are transferred conditionally to December; access to legacy models is a separate condition.
* `openai_cache`: replace 6.3 Astra across all efforts on Plus, Pro 100 and Pro 200 with the cache-heavy calculations in the first two rows of the adjacent comparison. Effort transfer is a scenario, not an observed invariance.
* `openai_low_probe`: replace only the measured Low cells on Pro 200 and 500, including the 6.2 Astra control on Pro 500. The optimizer may switch efforts.
* `openai_probe_transfer`: apply only the 6.3 Astra Low result to **every** effort on those two tiers. This probes whether the menu-level conclusion rests on treating a Low probe as a universal debit rate.
