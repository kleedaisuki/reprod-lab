# Direct API cards beyond OpenAI, Google and Anthropic

2026-12-17 · Python 3.14 · [76 rate and lifecycle records](../../data/api/challengers.csv)
· [pricing engine](../../src/reprod_lab/pricing/api_rates.py) · [run data](../sources/leaderboards.md)

The unit is **USD per million text tokens** in the order fresh input,
cache write, cache read, output. Class counts must be disjoint. A write
price is the full price of those tokens; use ordinary input where there is
no separately advertised creation class. The reference case is interactive,
standard service, short context, without paid tools, priority or batch discounts.
Price tiers are per request. A job consisting of many requests can exceed
a threshold in aggregate even if every request is short. The engine retains
the recorded cost separately for this reason.

The source and weights columns refer to different claims. An open-weight model
can have first-party, hosted and historical prices. **Open** means the named
publisher provides a downloadable checkpoint, not that every use is free,
that the license is OSI-approved, or that a hosted service is bit-identical.
All 53 open rows were checked against the publisher repositories on Hugging
Face for actual tensor files. A blank release link under **unknown** preserves
uncertainty about the exact deployed checkpoint.
The inventory counts tariff keys, not independent checkpoints. In particular,
the archive and AA disagree on spacing within Qwen3.5 35B-A3B. Both keys
point to the same release and charge.

## Rate decisions

* [DeepSeek](https://api-docs.deepseek.com/quick_start/pricing/) identifies
  the two served revisions as Flash 1214 and Pro 0813. The peak cards are
  0.30 / 0.30 / 0.006 / 1.20 and 1.32 / 1.32 / 0.044 / 3.96 respectively.
  At a fraction h of token expenditure in peak periods, multiply the
  entire card by (1+h)/2. A constant token rate over a non-holiday week
  gives h = 35/168 (01:00–04:00 and 06:00–10:00 UTC on weekdays), i.e.
  a multiplier of 0.60417. Chinese public holidays move to the lower rate.
  Preserve the 1017 and 0731 runs and unpinned aliases as separate historical
  observations. July V4 cards in the ledger come from the dated
  [models.dev registry](https://github.com/sst/models.dev/tree/2e25bad01c845ead97c6a3404e19a0c2403a940e/providers/deepseek/models).
* [Z.ai's international text tariff](https://docs.z.ai/guides/overview/pricing)
  still quotes GLM-4.7, 5.1 and 5.2 in its previous-generation section.
  Cached input storage is free under the quoted promotion. The Flash SKU
  is distinct from FlashX. GLM-4.7-Flash is free on the provider's page;
  its sustained throughput requires a separate rate-limit observation.
  The historical paid benchmark survives only in the recorded channel.
  GLM-5-Turbo and GLM 5V Turbo have archive prices but no entry in the
  current provider schedule. A published [GLM-5.3](https://huggingface.co/zai-org/GLM-5.3)
  release does not establish a GLM-5.4 checkpoint.
* [Kimi](https://platform.kimi.ai/docs/pricing/chat) restricts K2 to older
  accounts and describes a planned end-of-December retirement. K3 uses
  [five-minute write pricing](https://platform.kimi.ai/docs/guide/context-caching)
  by default; a one-hour write doubles the write class. Numerical cross-check:
  [Moonshot provider cards](https://github.com/sst/models.dev/tree/31ae65c3032e54d9378ddd7dcaa13c6a62bed1de/providers/moonshotai/models).
* [MiniMax](https://platform.minimax.io/docs/pricing/overview) lists a
  permanent 50% M3 cut; standard up to 512K now costs 0.30 / 0.30 / 0.06 /
  1.20. Above 512K all three published classes double. M3.1 Flash and M4
  are separate cards. The old SWE-rebench M3 record used exactly twice
  today's base rates. For that fixed token mix, a dollar therefore buys
  twice the starts and twice the single-row SPI after repricing.
* [Grok](https://docs.grok.com/developers/pricing) doubles all three rates at
  ≥200K input for 4.3, 4.5, 4.6 and 4.7; 4.5 cache reads differ from 4.6
  and 4.7. [Meta](https://dev.meta.ai/docs/pricing-rate-limits)
  charges triple above 200K for Ember 1.0, unlike Ember 1.1. Spark Standard
  and Contributor represent materially different products. [Fireworks
  Ember-1](https://fireworks.ai/models/fireworks/ember-1) is a separate model.
  [Amazon Ergo](https://docs.aws.amazon.com/bedrock/latest/userguide/model-card-amazon-ergo-1-0.html)
  uses Global CRIS standard. [Mistral Large 4](https://docs.mistral.ai/models/mistral-large-4-0)
  has an explicit per-read rate.
* [Alibaba International](https://www.alibabacloud.com/help/en/model-studio/model-pricing)
  and its [context cache guidance](https://www.alibabacloud.com/help/en/model-studio/context-cache)
  distinguish implicit and explicit caches. Qwen4 Max uses the observed AA
  implicit split at input 1.50 and read 0.075 (the provider refers the
  specific cache rates to its console); [Alibaba global](https://raw.githubusercontent.com/sst/models.dev/31ae65c3032e54d9378ddd7dcaa13c6a62bed1de/providers/alibaba/models/qwen4-max.toml)
  uses a different region and also has a roughly 5% read ratio.
  Qwen3.8 Max and 0902 use the explicit 2.50 write and 0.17 read
  [provider registry scenario](https://raw.githubusercontent.com/sst/models.dev/31ae65c3032e54d9378ddd7dcaa13c6a62bed1de/providers/alibaba/models/qwen3.8-max.toml);
  implicit read costs 0.25 there. Qwen3.6 Plus and Qwen3.7 use explicit
  125% / 10% at International rates, including the 20% Qwen3.7 Plus
  discount. For the older named 27B/35B/122B/397B checkpoints take ordinary input cost for all input to avoid
  inventing a cache discount. The [Qwen3.8 weight card](https://huggingface.co/Qwen/Qwen3.8-2.4T-A95B)
  describes additional features in Max, so the two are distinct.
* [Xiaomi Pro](https://huggingface.co/XiaomiMiMo/MiMo-V2.6-Pro-RL) and
  [Flash](https://huggingface.co/XiaomiMiMo/MiMo-V2.6-Flash-RL) identify
  their respective RL checkpoints as available via the API and OpenRouter.
  The paid routes use [Xiaomi international real-time pricing](https://mimo.mi.com/docs/en-US/price/pay-as-you-go).
  [StepFun](https://platform.stepfun.ai/docs/en/guides/pricing/details.md)
  lists Step 5 and Preview at identical rates, including writes in cache
  misses and reasoning in output, alongside both Step 3.5 Flash editions.
  [Step 5 Preview](https://huggingface.co/stepfun-ai/Step-5-Preview) is
  downloadable. The [production listing](https://openrouter.ai/stepfun/step-5)
  references another checkpoint, whose tensor inventory was unavailable
  via the public publisher API at collection.

For **third_party** rows, the recorded source is the [OpenRouter](https://openrouter.ai/api/v1/models)
paid endpoint listing or a versioned external provider registry. The selected
route amounts are pinned in the CSV; the live listings can rotate. The
publisher column describes model identity, not a promise of direct access.
MiMo V2.5 Pro, Laguna M.1 and V3.2 historical prices use pinned registry
revisions. Listed historical rates are context, not active deployments.

## Why preserve both estimates?

Using the native Terminal-Bench 4.1 mean token columns and taking all
non-read input as ordinary input produces these USD per-attempt contrasts:

| Model, effort | Recorded benchmark | Short-rate transfer |
|---|---:|---:|
| DeepSeek V4.1 Flash 1214 Max | 0.166 | 0.619 peak, 0.310 off-peak |
| Kimi K3 Max | 5.818 | 10.347 |
| Qwen3.8-Max-0902 Max | 14.047 | 3.949 explicit cache scenario |
| Grok 4.6 High | 10.884 | 7.024 |

These come from [native rows](../../data/observations/leaderboards.csv) via
the scalar product of disjoint input, write, read and output counts with
the table's rates. Even the off-peak case for Flash exceeds the recorded
cost. Conversely, many Grok calls may have crossed a long-context tier.
Aggregate totals alone cannot assign these differences to specific calls
or prove which tariff a particular subscriber pays. Keeping both cost
columns exposes this distinction when ranking models.
