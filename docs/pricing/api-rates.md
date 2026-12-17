# Repricing the same work: API tariff ledger

2026-12-17 · reprod-lab 0.1.0, Python 3.14 · [quote engine](../../src/reprod_lab/pricing/api_rates.py) · [reproducible checks](../../tests/pricing/test_api_rates.py) · [original benchmark ledger](../sources/leaderboards.md) · [subscription meter evidence](weekly-quota-evidence.md).

## Scope

A model and its route are different things. Buying a subscription, sending
a public API request, buying a hosted checkpoint from a third party, and
replaying the original benchmark bill can buy different quantities of the
**same attempted work**. This experiment holds outcome probabilities and
resource counts fixed while changing tariffs. It estimates transfer under
the observed workload. It does not measure new behavior, latency, throttling,
or pricing under a different prompt distribution.

One rate row identifies a named release. One observed row also fixes the
test, scaffold and effort. Multiple names may refer to a common base model,
and a model may have numerous history and effort records. Counts here are
labels or observations, not independent samples. The original 74 labels all
have classified evidence: 32 current, 27 older public releases, 8 hosted,
6 historical and one routed product. Additional models from the market
expansion are joined by release, not fuzzy matches.

| Source ledger | What it establishes |
|---|---|
| [major.csv](../../data/api/major.csv) | OpenAI, Anthropic, Google, Mistral and Copilot route identities; primary model and pricing pages, retirement records |
| [challengers.csv](../../data/api/challengers.csv) | DeepSeek, MiniMax, Moonshot, Z.ai, Meta, Xiaomi, Alibaba and other model suppliers; [rate decisions and caveats](api-challengers.md) |
| [hosted.csv](../../data/api/hosted.csv) | Paid OpenRouter public route snapshot matched to individual released names, distinct from direct tariffs |
| [serverless.csv](../../data/api/serverless.csv) | Additional first-hand hosted PAYG offers with exact checkpoint, context, modality and independent payment evidence |
| [supplement.csv](../../data/api/supplement.csv) | Amazon Bedrock SKUs, additional published endpoints and archived route estimates; preserves legacy and workflow labels |
| [historical.csv](../../data/api/historical.csv) | Former list prices and pinned third-party price records to value token-only historical traces. An explicit effort overrides a release-wide tariff. |
| [AA release metadata](../../data/market/aa/aa_models.csv) | Creator, release, weight availability, model page, variant and original billing information, including entries without confirmed service |
| [AutomationBench 1.0.6](../../data/market/automation/automation_legacy.csv) | Separate release; GPT-6.2 launch reports include a disjoint token split. Other aggregate-only costs are historical or bundled. |

**Availability axis.** `current` is a confirmed public tariff, `legacy` an
older release still listed or in a notice period, `historical` an earlier
charge or tariff and `third_party` a separately hosted or indirectly
documented route. `bundled` records a routed or composite product for the
board channel only. `unknown` means the benchmark identity is available
without enough evidence for the corresponding API transaction. Older
aggregate-only runs explicitly stay in the archive, even for models
that today have a live rate card. The same model may therefore appear in
different channels for different observations. The live rate classes describe
the tariff, not guaranteed access for every new account.

**Cost-evidence axis.** `list_price` is the transfer of reported token
quantities to the selected card. `benchmark_proxy` preserves a compatible
measured or estimated board cost for a current endpoint when aggregate
pricing would lose a relevant feature (e.g. a fallback policy or a context
premium). `historical_proxy` keeps the original measured or reconstructed
historical cost. `historical_price` fills a missing historical bill with
archived token rates, and `third_party_proxy` simulates a named hosted route.
`unavailable` and `bundled` have no compatible price in this channel. A
missing bill is never zero-cost inference. A zero score with a positive
cost remains a valid observation.

**Weight availability axis.** `open` means a public checkpoint was
identified, including gated repositories where publishers set download
terms. It says nothing about commercial licensing, OSI compliance, freedom
of use, whether a hosted endpoint has exactly those tensors, or the user's
cost of self-hosting. `closed` means distributed as a service rather than
flagged as open in the cited evidence, `unknown` keeps ambiguous cases.
For all `open` live and hosted cards, publisher repositories were checked
for actual tensor files via the Hugging Face model API. Archived and
otherwise unpriced AA labels can also use its open-weight metadata.

## Units and comparison

All card columns are USD per million text tokens, with mutually exclusive
counts in **millions per attempt**. For incoming totals that include cache
reads and writes, subtract those classes before counting fresh input. Output
already includes billed reasoning. Cache write prices are the **entire**
price of those tokens. Thus for class vector $x=(F,W,R,O)$,

$$
c=x\cdot\pi = F\pi_F+W\pi_W+R\pi_R+O\pi_O,\qquad
S_{\$/1}=p/c,\quad H_{\$/1}=p^2/c.
$$

The multi-row API index is $I_{\$/1}=\sum_i (\Delta p_i)^2/\Delta c_i$
on the increasing upper concave envelope of $(c,p)$ with the origin.
With USD $M$ per month buy $M/4.348125$ dollars per average week. Rebuild
the envelope when tariff changes are non-proportional: substituting a
single blended multiplier can leave the wrong model on the frontier.
If every tariff component for every setting changes by a factor $k$,
the whole API index scales by $1/k$. For a subscription, divide each
debit by the corresponding usable pool before projecting; a card change
that rescales both $c$ and the API-equivalent allowance cancels. Relative
ranking can reverse even with identical measured pass rates.

The packaged API entry point is `RateBook.load(data).quote(observation)`.
It leaves `Observation.usd` intact. `ApiQuote.usd` is the selected estimate;
`short_usd` is the separate short-context counterfactual when available,
and `writes_usd` an all-writes alternative for unresolved non-read input.
The last is only an endpoint of the **short-context cache-split** sensitivity:
other charges can exceed it. In the native and SWE panels the split within
non-read input is often unobserved, so the primary short replay prices the
residual as fresh. True charging may also include tools, cache storage,
media, longer lifetimes, regional uplifts, hidden agents, batch service or
other charges. Those require disjoint billing evidence. All estimates are
before local taxes, price discounts negotiated by individual accounts,
and rate-limit bottlenecks.

## Release and price checks

* [OpenAI Standard pricing](https://developers.openai.com/api/docs/pricing/)
  and [the caching guide](https://developers.openai.com/api/docs/guides/prompt-caching/)
  distinguish automatic reads from chargeable writes. [6.2 Sol](https://developers.openai.com/api/docs/models/gpt-6.2-sol)
  uses 2 / 2.50 / 0.10 / 10, [6.2 Astra](https://developers.openai.com/api/docs/models/gpt-6.2-astra)
  and [6.3 Astra](https://developers.openai.com/api/docs/models/gpt-6.3-astra)
  both use 8 / 10 / 0.40 / 40. These are 30-minute writes. A 12-hour write
  is 2.5 times fresh rather than 1.25 times. [OpenAI deprecations](https://developers.openai.com/api/docs/deprecations/)
  distinguish live older releases from endpoints shut down: GPT-5, its
  Mini and Nano variants, o3 and o3-pro closed December 11. GPT-4o and
  GPT-4.1 have a January 14, 2027 deadline for specified revisions.
* [Anthropic's rate table](https://platform.claude.com/docs/en/about-claude/pricing)
  is the five-minute cache scenario; [lifecycle status](https://platform.claude.com/docs/en/about-claude/model-deprecations)
  overrides displayed prices on retired entries. AA explicitly tested
  [Fable 5 with Opus 4.8 fallback](https://artificialanalysis.ai/models/claude-fable-5),
  and the default fallback configurations on [Fable 5.1](https://artificialanalysis.ai/models/claude-fable-5-1),
  [Fable 5.2](https://artificialanalysis.ai/models/claude-fable-5-2),
  [Opus 5.5](https://artificialanalysis.ai/models/claude-opus-5-5)
  and [Sonnet 5.5](https://artificialanalysis.ai/models/claude-sonnet-5-5).
  For these 21 named AA configurations the observed bill, when available,
  is the price proxy for the evaluated API workflow. The primary-only
  short price is diagnostic. Their grades are workflow grades. [Zapier](https://zapier.com/benchmarks)
  says Fable 5.0; the Fable 5 tariff is a proxy for this distinct label.
  Explicitly bundled Zapier configurations stay in the board channel.
* [Google's list](https://ai.google.dev/gemini-api/docs/pricing)
  sets Carbon at 4 / 4 / 0.20 / 20 after the [November promotion](https://ai.google.dev/gemini-api/docs/changelog).
  Gemini 3.6 and 3.8 Flash introductory rates end December 31. The Gemini
  4 write premium begins January 12, 2027. [Endpoint redirects](https://ai.google.dev/gemini-api/docs/deprecations)
  are not model upgrades to old evaluations: 4 Argon is already routed
  to 4 Carbon as of December 15, and 3.5 / 3.7 Flash route to 3.6 / 3.8.
  The historic outcomes belong to the original systems. The native
  [Gemini 3.1 Pro submission](https://raw.githubusercontent.com/harbor-framework/terminal-bench/71788847648a05b97493c29a954574376b6a968c/leaderboard/submissions/2026-11-14-4-0-0-gemini-3-1-pro-high-antigravity-cli-1-5-2.json)
  displays the shorter label for the 3.1 Pro Preview model ID.
* [Mistral](https://docs.mistral.ai/inference/pricing) lists no explicit
  read rate for Small 4 and Ministral 3, so the alternatives charge those
  inputs at ordinary input price. Its [general caching page](https://docs.mistral.ai/inference/conversations/advanced)
  gives a discount for *most* models. The specific cards have precedence
  here; the original benchmark charge preserves the other comparison.
* [AWS price file](https://pricing.us-east-1.amazonaws.com/offers/v1.0/aws/AmazonBedrock/20261211204013/us-east-1/index.json),
  December 11, 2026, US East (N. Virginia), SHA-256
  `f46e745cf6bbdb23dd48b71aa455bbe0c76d305455a4f0f873e6edd49a02e06f`.
  Join `products[sku].attributes.usagetype` to the same SKU in
  `terms.OnDemand`, multiply USD per 1K by 1,000. Use global cross-region
  for Nova 2.0, standard text otherwise. A zero incremental write price
  leaves the ordinary base input cost. Third-party Bedrock SKUs use their
  named region. Some [legacy AWS models](https://docs.aws.amazon.com/bedrock/latest/userguide/model-lifecycle-legacy.html)
  only serve existing customers.
* The [OpenRouter model list](https://openrouter.ai/api/v1/models)
  (retrieved December 17, 2026; SHA-256
  `f03395680dd1e880ee6b5dd283ec2f949aab5ae5baf678fc0fe647ceffca2c08`)
  publishes route-specific price metadata. For `hosted.csv` each URL's
  path gives the exact ID; multiply prompt / cache write / cache read /
  completion rates by one million. A missing cache class uses the prompt
  rate. The response may change, so the ledger preserves the numbers.
  These are published routing prices, not a pinned backend or a first-party
  price. For historical token transfer, the [pinned LiteLLM archive](https://raw.githubusercontent.com/BerriAI/litellm/db94b4d55c0cc1869659c5a988f895bfe2925413/model_prices_and_context_window.json)
  uses the exact key in the comment and the same per-token conversion;
  other archived cards identify their sources alongside their rates.
* [Zapier's GPT-6.2 Sol](https://zapier.com/benchmarks/gpt6_2-sol-report)
  and [Astra](https://zapier.com/benchmarks/gpt6_2-astra-report) reports
  provide enough information to replay both five-effort menus. All ten
  costs recover the published values to USD 0.00005. AutomationBench
  1.0.6 and 1.5.3 remain separate tasks and grading contracts.

## Recovering paid routes for previously unpriced checkpoints

The second hosted pass (same December 17 snapshot) checks only model
keys without a confirmed applicable tariff. For each of 37 checkpoints
the publisher's Hugging Face model API returned a weight file. The
identification keys come from the release link on each AA page, checked
against the serving ID; the dated DeepSeek Vision release uses the
August 21 announcement and matching standard price. Reasoning and
instruction-tuned checkpoints remain separate where they differ.

* **Featherless, 30 cards.** Its [billing terms](https://featherless.ai/docs/billing)
  provide a zero-monthly-fee account with a prepaid balance. Charges apply
  to successful API responses, not successful benchmark outcomes. Use the
  [models endpoint](https://featherless.ai/docs/api-reference-models)
  with [all=true](https://api.featherless.ai/v1/models?all=true) rather than
  its default 50 trending entries. The 22,945-entry response SHA-256 was
  `4548f50d22b83a34d231ea1146061e74db8803c26f640aeb8fec70801a8c5c4b`.
  The model detail page and API agree on prompt and completion tariffs
  for all 30 cards; the detail page adds a distinct cache-read tariff
  where listed. For example, [Qwen3.5 2B](https://featherless.ai/models/Qwen/Qwen3.5-2B)
  is 0.08 / 0.016 / 0.40 and [4B](https://featherless.ai/models/Qwen/Qwen3.5-4B)
  is 0.10 / 0.020 / 0.20 for input / cache read / output per million.
  [Gemma 4 E4B](https://featherless.ai/models/google/gemma-4-E4B-it) has
  the latter prices on its text route. No unit charge for VRAM, GPU
  hours or subscription concurrency enters these rows.
* **Kilo Gateway, five cards.** The [pricing page](https://kilo.ai/pricing)
  distinguishes pay-as-you-go from Kilo Pass. The more specific current
  [gateway billing terms](https://kilo.ai/docs/gateway/usage-and-billing)
  say a dollar of purchased credits buys one dollar of usage, overriding
  the generic processing-fee table for this scenario. For Hy3, Hermes 4
  405B and the three Ling variants, use the public [gateway catalog](https://ai-gateway.kilo.ai/api/v1/models)
  (SHA-256 `4ae12394c16f1611658f8cfa46669682e1b5b656d7293c31969c1048750b30ae`).
  Check `isFree=false`, a nonempty provider list and positive input and
  output prices. Convert prompt, cache read and completion USD per token
  to per-million units. No monthly streak, bonus or membership discount.
* **DeepInfra, one card.** DeepSeek's [August release](https://api-docs.deepseek.com/news/news260821/)
  is [now redirected](https://api-docs.deepseek.com/guides/vision/) on its
  original endpoint. [DeepInfra](https://deepinfra.com/deepseek-ai/DeepSeek-V4-Flash-Vision-Exp)
  lists the exact Vision Exp model. Use its standard 0.44 / 0.014 / 1.32
  tariff rather than the temporary 51% discount. The [live catalog](https://api.deepinfra.com/v1/openai/models)
  response SHA-256 was `ff60d891f803038bdf80713cae410ff6bcb802f181539ea14a643c2676249b40`.
  This is a hosted rate, distinct from both DeepSeek direct and a pass.
* **RouterPlus, one card.** [The Gemma 4 12B listing](https://routerplus.com/models/google/gemma-4-12b-it/)
  identifies Sail Research and rates of 0.30 / 0.15 / 2.00. The hosted
  context is 16K. An open checkpoint's architectural maximum is not
  necessarily offered by each serving endpoint.

On the new cards, exclude unchanged single-prompt transfers when the mean
observed tokens exceed an explicit context or output cap; also exclude
image-required HLE-Diamond and MMMU transfers to text-only routes. A
mean below the cap cannot prove that every request fits. The maximum
test never uses cumulative agent tokens as one prompt. This leaves 167
additional hosted observations across 36 model names, 118 of which had
token counts but no original dollar charge. Fifty transfers are infeasible
or lack the necessary input support under these conditions; both published
K2 Horizon 32B observations exceed the hosted context. The combined hosted
sample now has 930 rows and 118 model names (115 with open weights).
The price replay holds the workload constant, rather than promising a
specific grade after switching serving engines.

**Qwen3.5 0.8B remains unpriced.** The same release was absent from the
active Featherless, DeepInfra and [Prime Intellect](https://api.pinference.ai/api/v1/models)
catalogs. [LLM.Buzz](https://llm.buzz/models/qwen/qwen3.5-0.8b) shows its
only provider as paused; [AA](https://artificialanalysis.ai/models/qwen3-5-0-8b/providers)
shows no active API provider. A stale numeric listing would change the
ranking without identifying spendable capacity.

## The long-context identification problem

Aggregate token counts tell us neither the longest request nor the share of
spend in a higher tier. A 1M-token trajectory could be a single long call
or many short calls. Never compare the sum to a per-request threshold.
The explicit projection in [api_rates.py](../../src/reprod_lab/pricing/api_rates.py)
uses these decisions:

1. Historical-only, third-party and bundled routes stay separate. With a
   published tariff and a usable token split, compute the short estimate.
2. Where a reported bill is jointly explained by the benchmark's documented
   price vector, reprice at the destination vector. This catches tariff
   changes even when they resemble a context premium. For example, on AA
   M3 the exact difference in the original sample was 0.075 times the
   estimate of cache writes in millions. Historical SWE-rebench tariffs
   are also explicitly repriced.
3. Otherwise, when an observed bill exceeds the short estimate and falls
   within a documented context or write-split envelope, retain that bill
   as a labelled proxy. The ceiling uses ×5 for Haiku 5.5 over 100K,
   ×3 for Muse Ember above 200K, ×2 for Grok 4.3/4.5/4.6/4.7 at 200K and
   M3 above 512K, and ×2 input/cache plus ×1.5 output for applicable GPT
   models above 272K and Gemini 3.1 Pro above 200K. This is a compatibility
   test, **not** an attribution of the premium to any individual call.
   Synthetic historical bills never decide this branch. Time-of-day
   pricing is a different mechanism: a DeepSeek peak expenditure share
   $h$ multiplies the full peak tariff by $(1+h)/2$; a uniform token rate
   over a regular non-holiday week implies $h=35/168$. The market's
   flexible scheduling scenario uses $h=0$. `RateBook.quote` alone defaults
   to $h=1$.
4. Absent transaction-level records, retaining both price views exposes
   the sensitivity. The short counterfactual is particularly misleading
   as a direct estimate when an inexpensive model heavily uses long prompts.

## Experiments on the pinned rows

Each row computes SPI per dollar on the **same chosen model and test**
before and after repricing. For the third column take the observed board
cost. For the fourth use the current route selection described above. The
last column deliberately forces every request into the base tariff. The
unit budget is one USD, and all efforts present on that panel participate.

| Panel | Model | Original | Direct | All short |
|---|---|---:|---:|---:|
| AA terminal | GPT-6.2 Sol | 0.50773 | 0.50773 | 0.50773 |
| AA terminal | GPT-6.2 Astra | 0.33838 | 0.33838 | 0.33838 |
| AA terminal | GPT-6.3 Astra | 0.44975 | 0.44975 | 0.44975 |
| AA terminal | Claude Haiku 5.5 | 0.05679 | 0.05679 | 0.22168 |
| AA terminal | Grok 4.7 | 0.00556 | 0.00556 | 0.00803 |
| AA terminal | Muse Ember | 0.29904 | 0.29904 | 0.66306 |
| Official terminal | Gemini 4 Carbon | 0.10122 | 0.05061 | 0.05061 |
| Official terminal | DeepSeek V4.1 Flash 1214, peak | 1.95658 | 0.52434 | 0.52434 |
| SWE-rebench Python Spring | MiniMax M3 | 0.19558 | 0.39115 | 0.39115 |
| SWE-rebench July | GPT-5.6 Luna | 1.75773 | 8.78864 | 8.78864 |
| AutomationBench 1.0.6 | GPT-6.2 Sol | 0.92308 | 0.92321 | 0.92321 |
| AutomationBench 1.0.6 | GPT-6.2 Astra | 0.38039 | 0.38039 | 0.38039 |

On the official terminal panel the off-peak DeepSeek number is 1.04868.
The 5× revaluation of Luna applies to the July reconstruction and its
three-class token basis. The release-specific token records, benchmark
agent and task distribution remain fixed. On both official and AA terminal
the mature pricing of one model can materially change its relative ranking;
a cheap old observation by itself is not a forecast of the next month's bill.
To reproduce, load `snapshot(Path("data"))` in `reprod_lab.market.sources`,
filter by panel and model, and feed `board_row(effort, obs.p, cost, 1)` to
`Spectrum.of`, substituting `obs.usd`, `quote.usd` and `quote.short_usd`.
The experiment uses the unrounded numbers.
