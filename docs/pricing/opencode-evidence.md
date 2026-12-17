# Subscription metering outside the three first-party stacks

Snapshot: 2026-12-17, monthly billing per subscriber or seat, before regional taxes or
top-ups. [Provider rows](../../data/quotas/others.csv) contain 544 selected
plan–model pairs on 19 plans. These are **alternatives**, not balances to add.
The measurements below are public observations and replays of published
traces, not new paid inference calls.

## What buys a task?

For model `i`, let `M_i` be the monthly consumption at its *own* metered
prices if that model consumes the entire plan, and `c_i` the mean metered
cost of **all** attempts, failures included. In a shared pool, `sum(n_i c_i /
M_i) <= 1` per month. Apply the same accounting separately to **every**
binding 5-hour and weekly window. If the consumer can spread work evenly,
the renewal-average weekly allowance is at most `M_i * 84 / 365.2425`
(12 monthly issues per Gregorian mean year), also bounded by the weekly cap
and by usable 5-hour windows. In a single busy week the remaining balance,
reset boundaries, and actual schedule govern. Allowances can be fractional;
this is a long-run rate, not a guarantee of integer completions.

- `period` is the snapshot date. `weekly_usd` and `five_hour_usd` are **window
  limits**, `sustainable_weekly_usd` is a monthly **flow**, and `pool`
  identifies the plan shared across rows. The geography, timing and meter of
  different families remain distinct. Empty means unavailable or inapplicable.
- `input_per_m`, `cached_read_per_m`, `output_per_m`, `cached_write_per_m`
  are USD for one million tokens in **disjoint** base-price text categories.
  Model-specific API definitions determine whether writes are separately
  billed, and whether reasoning is already in output. Never add cache hits
  on top of a total-input field that includes them. `model_id` identifies the
  exact API route where provided. `long_above` is a per-call threshold in
  tokens, never the sum over a trajectory. `long_*` replaces the short rate.
  `cache_write_options` gives rates by retention time; the flat field uses
  the shortest option. `internal_reasoning_per_m` records a distinct Kilo
  field, not evidence that a specific trace incurred a surcharge.
- This table covers base text prices. When the source lacks a full tier
  curve for the route, use base-rate scenarios or independently reprice
  calls with their context, cache tiers, media, auxiliary calls and fees.
  Client, model revision, effort controls and verification still determine
  whether a benchmark's success probability transfers. Meter parity alone
  establishes a price comparison, not observed agent productivity.

## Accounting audit on the task logs

Source: [SWE-rebench trajectories](https://huggingface.co/datasets/nebius/SWE-rebench-leaderboard-trajectories/tree/ed7fa382d5a6bbdd1524a0fde184f76fc88982e8)
via [trials.csv](../../data/benchmarks/trials.csv) and [the pinned extractor](../../scripts/sources/fetch_benchmarks.py).
Using Python 3.14 and NumPy, group the `swelike-py` rows by model (including
all efforts). Fit `numpy.linalg.lstsq(X, cost_usd, rcond=None)`, where columns
of X are `(reported_input_tokens - cached_input_tokens, cached_input_tokens,
output_tokens) / 1e6`. The maximum absolute residual across the following
4,400 traces is below USD 6e-15. Rates that exactly reconstruct old benchmark
charges can still differ from the selected plan's rates.

| Model | Runs | Recovered USD/M (input, read, output) | Example match or change at snapshot |
|---|---:|---|---|
| GPT-5.5 | 1,100 | 5 / .5 / 30 | Kilo and Command Code base |
| GPT-5.4 | 550 | 2.5 / .25 / 15 | Kilo and Command Code base |
| Gemini 3.1 Pro Preview | 550 | 2 / .2 / 12 | Kilo text rates |
| Gemini 3.5 Flash | 550 | 1.5 / .15 / 9 | Kilo text rates |
| GLM-5.1 | 550 | 1.4 / .26 / 4.4 | Kilo base |
| Kimi K2.6 | 550 | .95 / .16 / 4 | Command Code Max; Kilo .65 / .15 / 3.41 |
| MiniMax M3 | 550 | .6 / .12 / 2.4 | OpenCode Go base .3 / .06 / 1.2 |

For the other 1,650 common-scaffold rows, assume short-lived write price
1.25a for ordinary input price a; let r and o be the read and output rates.
The implied writes are `W = (1e6*cost - a*(input-read) - r*read - o*output) /
(.25*a)`. For Opus 4.8 (5, .5, 25) and Sonnet 4.6 (3, .3, 15), every W is
within 5e-9 tokens of a feasible integer; ordinary uncached non-write tokens
range from 1–299 and 17–173 respectively. This is a consistency check,
not independent observation of cache writes. The separate Claude Code CLI
counter reports very different input semantics and lacks write counts:
use the recorded total for matched billing scenarios.

**Worked replay.** For MiniMax M3, 251 of 550 trials succeed. Mean recorded
cost is $1.0648923. Repricing each trace at OpenCode Go base yields
$0.5324462, exactly half within floating-point precision. For the $10 Go
plan ($60 M3 monthly, $30 weekly burst, $12 per 5 hours), this changes
the implied renewal-average successful tasks/week from **5.91 to 11.83**.
The higher price applies above 512,000 context tokens per call; the two
endpoints bound a price-only replay rather than a confidence interval.
The aggregate counters leave the share in that tier unidentified.
Using the burst cap with the base price instead would yield 25.71/week,
which spends more than twice the monthly rate. Kilo's listed M3 pricing
gives $0.3970281 for the same mean trace. Kimi K2.6 moves from $0.6078855
recorded to $0.5267499 on Kilo. In each case both results hold task
outcomes, cache hits, and tool traffic fixed.

## How each row was established

### OpenCode Go, Go Plus and Go Teams

[Official rules](https://opencode.ai/docs/console/go/) and
[console limits](https://opencode.ai/console/go): $10, $40, $20 per seat,
respectively. The first request starts a 5-hour period (20%); Monday
00:00 UTC resets the 50% weekly allowance. Each billing month resets
the 100% pool. Starting a new model spends the same pool. Collect
[public JSON](https://opencode.ai/inference/go/v1/models) entries with
`type == "chat"` and non-null `go.monthly_usage`: 27 paid routes, including
the separately priced Fast route. Copy monthly usage for each key,
`cost.text` price and cache data, context overrides and multipliers.
The console and API lists can differ: the table uses the API, excluding
free offers and endpoints such as embeddings. Regional/privacy settings
apply; Step 5's offer is temporary. DeepSeek rows have a factor of two
on weekdays 01:00–04:00 and 06:00–10:00 UTC. Go's GPT-5.6 Luna threshold
is 272k, compared with GitHub's 200k despite the same short prices.

[OpenCode Console, previously Zen](https://opencode.ai/docs/zen/) is a
prepaid alternative. Its [credit purchase fee](https://opencode.ai/docs/console/billing/)
is 4.6% + $0.31 per purchase: $52.61 funds $50 in usage. This is a spend
decision distinct from included subscription quota.

**Field check.** [Wokey](https://wokey.ai/opencode-go-limits), a commercial
reseller, reported 74 partial windows from 34 Go accounts over November
7–14, 2026. For DeepSeek V4.1 Flash, 16.9% uncached, 81.3% cached, 1.8%
output at 40,600 tokens/request gives `.169*.15 + .813*.003 + .018*.6 =
.038589` USD/M off-peak. A $20 window buys about 518M tokens or 12,766
such requests, versus about 43k in the console estimate. Peak halves
that capacity. These are **model requests**, not completed tasks.
The gateway saw a 1.6× median gap between quota movement and visible
charges over 26 off-peak segments; owner traffic and integer readings
confound it. Its historical interpretation of pools and K3.1 prices
diverges from today's official terms, so only the traffic mix is used.
An [independent October account report](https://www.reddit.com/r/opencode/comments/1xdj5se/new_to_opencode_go_hit_100_of_5hour_limit_and_40/)
describes 100% of a 5-hour window coinciding with 40% of a week, consistent
with .20/.50. Neither report supplies a population-wide correction.

### GitHub Copilot

[Paid monthly subscriptions](https://docs.github.com/en/copilot/concepts/billing-and-usage/individuals/billing):
one credit equals $0.01. Pro, Pro+ and Max pay $10/$39/$100 and currently
receive 1,500/7,000/20,000 credits including variable flex. For a base-only
scenario substitute the monthly fee as usage amount. Calendar-month
reset is at 00:00 UTC on day one. Join
[priced tokens](https://docs.github.com/en/copilot/reference/copilot-billing/models-and-pricing)
to [manual eligibility](https://docs.github.com/en/copilot/reference/ai-models/supported-models)
by model and plan, using the published matrix **and footnotes**. Exclude
annual-only Opus 4.8, Sonnet 4.6, Haiku 4.5, and extension-only GPT-5.4 nano.
The reasoning flag means the model is listed for configurable effort in
supported clients; it does not assert an exact matching effort menu.
MAI Code 2 and Flash use promotional rates ending May 17, 2027. Auto,
review and background infrastructure are separate workload choices.

### Kilo Pass

[Pass terms](https://kilo.ai/pricing/kilo-pass): Starter $19, Pro $49,
Expert $199 monthly. Rows assume a mature continuous monthly streak from
month eight, fully exhausting paid then bonus credits (1.4×). To model a
new subscriber substitute 1.1× for month one, 1.5× for the welcome month
two or qualifying annual billing; the first-year Pro calculator gives
$776.65 on $588 for 12 monthly payments, below 1.4×. Paid monthly deposits
normally last one year; unused bonus expires each cycle. Upstream limits
can apply despite [gateway metering](https://kilo.ai/docs/gateway/usage-and-billing).
Use plan sticker price; [current billing note](https://kilo.ai/docs/collaborate/teams/billing)
distinguishes historical processing fees. For 58 selected paid models,
multiply the [public gateway](https://ai-gateway.kilo.ai/api/v1/models)
`pricing` fields per token by a million. Recheck route, provider and context
before reusing; the gateway list may quote a different route from a benchmark.

### Command Code

Extract the model-specific monthly columns, rather than maximum headline
credits, from [Go](https://commandcode.ai/docs/plans/go) ($1, first-party
client only), [GOAT](https://commandcode.ai/docs/plans/goat) ($10),
[Pro](https://commandcode.ai/docs/plans/pro) ($20) and
[Max 10x/20x](https://commandcode.ai/docs/plans/max) ($100/$200).
Both [windows](https://commandcode.ai/docs/resources/usage-limits) start
on first use. Go: 30%/60%; GOAT and Pro: 20%/50%. For Max, standard
monthly $150/$300 and premium $100/$200 are model-specific ceilings.
The displayed request estimates scale by 30%/60% of the corresponding
model total. The CSV uses this as a **conditional** Max 5h/week split;
check current mixed premium debits before pooling. Proportional shares,
rather than summing both balances, are the common-pool scenario.
The [model catalog](https://commandcode.ai/models) has varying context
and peak rates. The table uses base prices before additive deal discounts,
including the temporary MiniMax M3 offer. Temporary monthly boosts are
already reflected in quoted credits. Model names ending in “(latest)”
are mutable aliases; a pinned revision takes precedence in matching.

### Native non-dollar meters

- [Kimi Code](https://www.kimi.com/en/help/kimi-code/benefits) and
  [new CN plan pricing](https://www.kimi.com/en/help/membership/membership-pricing):
  CN Max ¥699, Pro ¥199. The monthly pool also covers web use, and a
  rolling 5h quota applies. A weekly limit remains on legacy tiers.
  [Wokey's fit](https://wokey.ai/kimi-code-limits) for K3.1 Pro after
  November 6 uses `.085*uncached_input_M + .82*output_M` Max windows;
  count thinking and write-as-input, approximate hits as free. A Max
  month is about 12.5 windows, a Pro window about .278 of Max; the fit
  uses eight Pro accounts, reports roughly ±20% uncertainty on the
  input coefficient and concerns contexts up to 256k. This is **not**
  an official dollar allowance. At $2/$0.20/$10 per M, a Max window
  represents $23.53 on pure fresh input or $12.20 on pure output. For
  6.7% fresh, 93% hits and .3% output, it represents $42.92. Reasoning
  effort can therefore change the implied dollar pool itself.
- [GLM Coding CN](https://docs.bigmodel.cn/cn/coding-plan/overview):
  5h credits return five hours after each debit, weekly credits every
  seven days from order. The table stores peak **credits per million**
  (published coefficient ×100), half off outside Mon–Fri 14:00–18:00
  UTC+8. Add 1.2 credits per separately metered MCP tool call. Flash's
  promotional coefficient applies Nov 24–Dec 24, 2026, then double it
  if normal rates resume. The fee column uses
  [Wokey's Nov 14 renewal-price observation](https://wokey.ai/glm-coding-plan-limits);
  the more recent official coefficients control calculations.
  **Reversal:** for identical token counts and timing, direct GLM-5.4
  fits 1.50–1.545× as many attempts as GLM-5.3 (componentwise price
  ratios). On OpenCode Go the two models have identical token prices
  but $15 vs $200 monthly allowances, giving 5.3 a 13.33× capacity
  advantage. This contrast concerns metering alone, not model quality.

### Scope and refresh

[Cursor's public pricing link](https://cursor.com/pricing) redirects to
[Grok](https://grok.com/pricing). Current Grok Build third-party usage is
separately billed. Native Grok's 1/4/15/50 relative multipliers alone
do not establish a USD denominator; historical Cursor dollar amounts
would mix products. A [community usage-export comparison](https://forum.cursor.com/t/bug-help-other-models-hits-100-while-usage-export-at-published-api-rates-only-reconstructs-65-how-to-reconcile-the-meter/172012/1)
and support reply illustrate the issue.

To recheck the snapshot, request the public URLs above and compare
provider fields by ID, preserving prior periods if terms change. Raw
response SHA-256 prefixes from this run: Go JSON `be101ec9023c394a`,
Kilo JSON `729ce121a7ae3752`; GitHub article Markdown via
`https://docs.github.com/api/article/body?pathname=/en/copilot/...`
for billing `8d37d65c241e6f92`, pricing `22c0017b1b172ddf`, models
`4f0a77afa2215988`; Command Code HTML Go `37c072f92bde6ccb`, GOAT
`fbb3acb46ae8972e`, Pro `410798e31fdfce6c`, Max `dec1d1ffe1c8dc24`.
Live APIs and page builds can change even when rate terms do not.
