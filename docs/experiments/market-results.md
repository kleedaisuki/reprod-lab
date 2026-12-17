# What changes when the same job is billed differently?

2026-12-17 · Python 3.14 · [Offline market atlas](../../results/market/atlas.html) · [Snapshot manifest](../../results/market/manifest.json) · [Observation coverage](../../results/market/coverage.csv) · [Per-effort ledger](../../results/market/rows.csv)

**Recommendation.** Compare one model across channels first to estimate the
effective price change. Then compare the complete menus at equal spend to
decide what to buy. Finally, if the work has a quality requirement, compare
passes at that requirement. These three comparisons can have three different
winners. The terminal experiments below identify where and why they change.

## What a number buys

A start is a fresh job, with a specific workload, harness, model and effort.
Its mean cost includes failures. The queue stays full, and jobs are drawn from
the measured population; the sample size estimates performance rather than
setting a demand cap. One accounting month averages $W=365.2425/84$ weeks.
With a USD 20 monthly API budget and a price $c_i$ per start, weekly starts
are $N_i=20/(W c_i)$. A subscription instead gives a measured or estimated
debit $d_i$ per start as a fraction of a sustainable week, so $N_i=1/d_i$.
For several simultaneous limits, project the feasible starts and passes
jointly before evaluating the menu.

- **Actual output:** $R=\max_i N_i p_i$ weekly passes in a single pool,
  or $F(q)$ when the *mean across starts* must be at least $q$. A per-job
  minimum is stricter: filter out every inadmissible route first.
- **Reliability-adjusted capacity:** $H_i=N_i p_i^2$ for a fixed setting.
  For a menu, [SPI](../theory/saturation.md) integrates over the efficient
  choices: $I=2\int_0^1\max(0,\max_i N_i(p_i-t))\,dt$ in a single pool.
  $I_{20}=20I/P$ expresses a monthly USD price $P$ in comparable units.
  A purchase still incurs the whole fee. An integrated score measures
  perfect-job equivalents per week; a pass count answers a different question.
- **Known failure loss:** if one failure costs $\lambda$ successes,
  choose the best nonnegative weekly $N_i[p_i-\lambda(1-p_i)]$. This
  corresponds to $t=\lambda/(1+\lambda)$. SPI uses uniform weight on $t$,
  an explicit reference convention. A known operating loss supersedes it.

The [45 panels](../../results/market/panels.csv) include 43 binary outcomes
and two partial-credit scores (`frontier`, `agents`). Only the binary panels
support a literal count of successes and failures. The snapshot contains
5,506 measurements across 593 labels; 4,870 measurements across 438 labels
have at least one priced route. The remaining 636 preserve the measured
outcome and the pricing gap. Repricing the same outcome creates routes,
not independent trials.

| Channel | Priced rows | Interpretation |
|---|---:|---|
| `api` | 2,708 | Direct API: 2,114 token-card replays, 594 benchmark cost proxies on matched services; 114 model labels, 35 open-weight |
| `subscription` | 42,614 | 78 active plans; each projection uses its own menu and meter |
| `hosted` | 930 | Third-party service estimates for 118 labels, 115 open-weight |
| `board` | 4,387 | Original benchmark economics: 4,362 reported prices and 25 reconstructions |
| `archive` | 1,009 | Historical tariffs or bills, 225 labels |
| `retired` | 1,795 | 22 historical subscription offers, kept separate from purchase candidates |

The [rate ledger](../pricing/api-rates.md) distinguishes a still-listed
`legacy` model from an archived transaction. In [rows.csv](../../results/market/rows.csv),
`benchmark_usd_per_attempt` is the original bill. On a subscription,
`usd_per_attempt` is the **amortized seat price** at full use of that row;
`weekly_share_per_start` and `use` describe consumption. Treating the
amortized amount as an extra marginal charge would count the seat twice.
The market ledger keeps CNY and USD separate; the [tier comparison](../tiers/economics.md)
adds an explicit exchange-rate scenario.

## One task distribution, three price questions

[Artificial Analysis Terminal-Bench 4.1](https://artificialanalysis.ai/evaluations/terminalbench-4-1)
uses mini-swe-agent, 66 tasks and three trials per task. The following
comparisons reprice those **same outcomes**, using the
[API cards](../pricing/api-rates.md) and a
[Plus account study](https://www.reddit.com/r/codex/comments/1yj2zmz/astra_63_allowance_measured_its_good_gpt_models/).
The study's [six-window estimates](../../data/quotas/weekly.csv) give weekly USD-equivalent volumes of
46.80, 35.00 and 106.80 for the three models, respectively. These volumes
describe alternative uses of one pool. [Other account measurements](../tiers/tier-openai.md)
help distinguish a quota estimate from a contractual entitlement.

| Model | Best fixed effort, $H$ | API $H$ | API $I_{20}$ | Plus $I_{20}$ | Same-model gain |
|---|---|---:|---:|---:|---:|
| GPT-6.2 Sol | High | 2.014 | 2.335 | 23.762 | 10.17× |
| GPT-6.2 Astra | Low | 1.505 | 1.556 | 11.843 | 7.61× |
| GPT-6.3 Astra | Low | 1.964 | 2.069 | 48.033 | 23.22× |

**1. Hold the model fixed.** At constant scaling within a model, all
efforts receive the same capacity multiplier. The best setting and the
relative value of mixing settings survive. The market's
[model table](../../results/market/models.csv) reports the full envelope,
while its `best_row` names just one setting. Reading the 2.335 as the
score for High alone would overstate the fixed choice by 16%.

**2. Choose between models.** For 6.3 Astra against 6.2 Sol let $g$ be
the ratio of their capacity multipliers relative to equal-spend API.
If each model scales uniformly, its required $g$ for a tie in SPI is
$I_{\rm Sol}/I_{\rm Astra}$. A tie in raw output replaces $I$ by $R$.
To cover every service level, use
$\sup_{q:F_{\rm Sol}(q)>0}F_{\rm Sol}(q)/F_{\rm Astra}(q)$, taking a
positive numerator over zero as infinity. This also covers every
nonnegative failure price by the support-function representation
[derived here](../planning/sparse-spi.md).

| Workload | $g$ for SPI | $g$ for raw passes | $g$ to cover every floor | Plus SPI, Sol / 6.3 Astra |
|---|---:|---:|---:|---:|
| Terminal 4.1 · AA | 1.129 | 1.229 | 1.440 | 23.76 / 48.03 |
| [Terminal-Bench-Science](https://artificialanalysis.ai/evaluations/terminal-bench-science) | 1.304 | 1.375 | 1.627 | 20.44 / 35.79 |
| [GDP.pdf](https://artificialanalysis.ai/evaluations/gdp-pdf) | 3.205 | 3.651 | 3.651 | 11.98 / 8.53 |

Here $g=106.80/46.80=2.282$. The same subsidy ratio makes Astra
dominant at every common floor on the first two populations and leaves Sol ahead
on integrated document productivity. Astra still reaches a higher
document pass rate (33.4% versus 30.0%). At a floor above 30%, that
advantage is decisive within this pair. Raw scores across these rows
measure different kinds of work; the ratios compare within each row.
See [pair thresholds](../../results/market/api_pairs.csv) and
[matched cross-board experiments](spi-properties.md).

At equal API spend, the preferred terminal model for increasing failure
loss changes **Sol → Astra → Sol → Astra**, at $\lambda$ = 0.2402,
0.3239 and 1.1776, up to the point where even Astra's best net yield
reaches zero. The models each change their own optimal effort as the
loss rises. Across 77 API labels, 66 have positive terminal SPI. Of
their 2,145 unordered pairs, 508 change winner at least once, 26 at
least twice and three exactly three times. For 170 pairs the raw-pass
and integrated order differ. These counts use `switches` and the sign
of the product of the two tie-scale deviations from 1. They describe
the observed menus, rather than a probability for a new model.

**3. Choose between purchases.** Give the API all 186 priced terminal
settings. Its $I_{20}$ is 9.681. Comparing Plus to the same 43 settings
on API gives 19.68×; allowing all 186 API settings brings that advantage
to 4.96×. This is the opportunity cost of treating a preferred vendor
as mandatory. Both are different from the 23.22× for 6.3 Astra alone.

| One full seat | USD/month | SPI/week | $I_{20}$ | Gain vs matched API | Gain vs all API | Passes/week at $q=60\%$ |
|---|---:|---:|---:|---:|---:|---:|
| OpenCode Go | 10.00 | 29.015 | 58.029 | 6.00× | 5.99× | 3.600 |
| ChatGPT Plus | 20.00 | 48.033 | 48.033 | 19.68× | 4.96× | 52.469 |
| Claude Pro | 20.00 | 14.251 | 14.251 | 32.71× | 1.47× | 12.503 |
| Google AI Pro | 19.99 | 13.955 | 13.962 | 26.31× | 1.44× | 18.608 |

The matched comparison optimizes both sides over their intersection.
The unrestricted comparison optimizes each complete menu. These are
base estimates for continuous use, with the main seat pool, headless
Claude, median Google and off-peak charging where applicable. All ten
matched Claude rows use API workflow cost proxies, including evaluated
fallbacks. Consult [Claude](../tiers/tier-claude.md),
[Google](../tiers/tier-google.md) and [aggregator](../tiers/tier-aggregators.md)
evidence before treating a small gap as an upgrade reason. The
[matched accounting](../../results/market/economics.csv) and
[quality-specific comparison](../../results/market/break_even.csv)
use the *same* measurement ledger.

At 60%, API spends USD 20/month for 2.421 passes/week via 24% Sol High
and 76% 6.3 Astra Medium. Plus uses 5% 6.3 Astra Low and 95% Medium.
These percentages are **shares of starts**, not dollars. At this quality,
matching the full Plus throughput on API would cost about USD 433.45/month;
matching Plus's integrated score costs USD 99.23/month. Conversely, at the
same quality a demand of 10.53 passes per average month spends about USD 20
on API. This break-even concerns the same stream and proportional thinning
of capacity; quality targets, traffic bursts and meter resets change it.

## Open weights and legacy models expose different kinds of option value

The [open-weight filter](../pricing/api-challengers.md) selects 30 terminal
settings from 25 models with a first-party API. It describes checkpoint
availability; the quoted costs are for service rather than self-hosting.

- For unconstrained pass **volume**, MiMo V2.6 Flash leads with 4.744/week
  at 23.74%. For **fixed-effort SPI**, DeepSeek V4.1 Flash 1214 Max leads
  at 2.057. The optimized menu adds MiMo Flash and Kimi K3.1 Pro Max and
  reaches 2.139. At a 60% floor, mix 54% [DeepSeek](https://api-docs.deepseek.com/quick_start/pricing/)
  and 46% [Kimi](https://platform.kimi.ai/docs/pricing/chat) for 0.999
  passes/week. The task share follows directly from interpolating 53.03%
  and 68.18%; price determines the volume purchased at that mix.
- With $h$ the share of otherwise identical DeepSeek token volume priced
  at peak, its charge is $0.62874(1+h)$ USD/start. The best fixed row
  switches to MiMo V2.6 Pro when $2.05734/(1+h)<1.31241$, i.e. above
  **56.76%** peak share. At all-peak pricing, open-menu SPI falls to 1.626,
  while the same 60% recipe still leads at 0.890 passes/week. A switch
  in the fixed winner need not change the dispatch for a specified floor.
- Restricting *all* terminal API models to `current` leaves 96 settings.
  SPI changes only from 9.68126 to 9.68116. But at $q=65\%$,
  [6.2 Astra XHigh](https://developers.openai.com/api/docs/models/gpt-6.2-astra)
  takes 79.09% of starts in the unrestricted optimum, with 6.3 Astra
  Medium taking the remainder. The older model raises weekly passes from
  1.154 to 1.177. A small change in an integral can hide a route that
  carries much of the work at a particular operating point.
- In the [July SWE-rebench](../sources/market-legacy.md) observations,
  GPT-5.6 Luna Medium passed 242 of 555 starts. Its reconstructed historical
  USD 0.10817/start becomes 0.02163 at the
  [December tariff](https://developers.openai.com/api/docs/models/gpt-5.6-luna).
  Fixed $I_{20}$ rises from 8.085 to 40.425 entirely through pricing.
  The historical result remains attached to its original harness.

## Stress test: losing cache reads can change the purchase

For an observed number $r_i$ of cached input tokens, reprice a fraction
$x$ of **previously cached reads** as fresh. Keep the trajectory, output
tokens and pass fraction fixed. At consistent token units,

$$
c_i(x)=c_i(0)+x r_i(\pi_{\rm fresh}-\pi_{\rm read}).
$$

A 10% loss here means 10% of observed reads, rather than a ten percentage
point decline in overall hit rate. The alternative `spi20_rewrite_all`
prices those reads as writes. [OpenAI's cache guide](https://developers.openai.com/api/docs/guides/prompt-caching/)
explains how prefix reuse and writes are metered. [Lumer et al.](https://arxiv.org/abs/2601.06007)
measure different prompt layouts on multi-turn agent workloads. Those
experiments motivate perturbing this component separately, while the
following calculations use the local terminal traces.

On the 135 direct rows with token-card replays, [Muse Ember 1.1](https://dev.meta.ai/docs/pricing-rate-limits)
has 98.34% of its measured input in cache reads. Its reconstructed price
is $0.13915+1.72642x$ USD/start. It remains the best fixed choice across
the entire shock interval even as **menu SPI** drops from 9.681 at zero
loss to 4.327 at 10% and 0.725 at complete loss. In a separate availability
experiment that removes *all* Muse rows from the 186-setting menu,
baseline SPI falls to 2.452 while 60%-floor throughput stays at 2.421.
See [cache scenarios](../../results/market/cache.csv),
[fixed-winner intervals](../../results/market/cache_switches.csv) and
[availability experiments](../../results/market/shocks.csv).

For [6.2 Sol](https://developers.openai.com/api/docs/models/gpt-6.2-sol)
versus [6.3 Astra](https://developers.openai.com/api/docs/models/gpt-6.3-astra),
the crossover depends on what is being selected. The best single efforts
tie at **5.06%** loss; the integrated menus tie at **15.87%**. At 10%
the fixed-setting comparison favors Astra (1.316 vs 1.295), but the
menu comparison still favors Sol (1.422 vs 1.384). The first threshold
compares two optimized single rows. The second reprices every frontier
edge; menu flexibility has a measurable value even with identical pass
fractions before and after the price change.

<details>
<summary>Reproduce the two cache crossovers from the pinned token split</summary>

Run with `uv run python` from the repository root. The root finder
rebuilds each menu at every trial; the output is `(fixed, loss, tie SPI)`.

```python
from pathlib import Path
from scipy.optimize import brentq
from reprod_lab.market.ledger import Listing
from reprod_lab.market.shocks import CachePrice
from reprod_lab.market.sources import market
from reprod_lab.pricing.api_rates import RateBook
from reprod_lab.saturation import Spectrum

data: Path = Path("data")
rates: RateBook = RateBook.load(data)
api: list[Listing] = market(data, panels=["terminal"])["terminal", "api", "API"]
prices: list[CachePrice] = [
    c for row in api if (c := CachePrice.from_quote(row, rates)) is not None
]

def score(model: str, x: float, fixed: bool) -> float:
    menu: Spectrum = Spectrum.of(c.at(x) for c in prices if c.model == model)
    return menu.shortcuts().one if fixed else menu.index

def gap(x: float, fixed: bool) -> float:
    return score("GPT-6.2 Sol", x, fixed) - score("GPT-6.3 Astra", x, fixed)

for fixed in (True, False):
    cut: float = brentq(gap, 0.0, 1.0, args=(fixed,))
    print(fixed, cut, score("GPT-6.2 Sol", cut, fixed))
```

</details>

## Transfer to a real purchase

The model and the harness form one treatment. On the [native terminal board](https://www.tbench.ai/?efforts=all)
both 6.2 Sol and 6.3 Astra have only Codex Max here. Their Plus SPI values
are 17.55 and 10.52, respectively, compared with 23.76 and 48.03 for their
complete AA menus. Native rows use proxy bills, five runs per task and a
different harness. The contrast changes the available efforts as well as
the agent; it cannot identify a causal harness effect. Likewise,
[Srinivasan and Menzies](https://arxiv.org/abs/2611.21515) find substantial
uncertainty in measured performance and billing when comparing agent
frontiers. Our thresholds are exact or numerically solved **conditional on
the estimated inputs**. Sampling uncertainty remains at the task level;
three repetitions of each task do not create 198 distinct tasks.

For a concrete [constrained purchase](../planning/portfolio.md), the
[USD 50 example](../../results/portfolio/examples/mixed-compact-spi.json)
requires a 60/40 terminal/science mix, 60% mean success on each, at most
two subscriptions, two models and four modes. The solver buys ChatGPT Plus
and Google AI Pro, leaves USD 10.01 for API and selects GPT-6.3 Astra and
Gemini 4 Neon. It retains 39.291 of the 42.318 SPI available after relaxing
the model and mode limits (92.85%). The [scenario summary](../../results/portfolio/summary.csv)
also reports the pass-maximizing and loss-aware allocations. Use the
[tier analysis](../tiers/economics.md) to compare an upgrade with retaining
a lower tier and spending the difference on API; use the
[robust planner](../planning/robust-purchase.md) when the meter itself is
uncertain.

## Reproduce the comparisons

From the repository root, `uv run reprod-lab market --studies` rebuilds
the stock outputs using the pinned data. Each query also works directly
from the observation and pricing ledgers:

```sh
uv run reprod-lab prices --panel terminal --plan API --plan "ChatGPT Plus" --model "GPT-6.2 Sol" --model "GPT-6.2 Astra" --model "GPT-6.3 Astra"
uv run reprod-lab price-gap "GPT-6.3 Astra" "GPT-6.2 Sol" --panel terminal
uv run reprod-lab pick --panel terminal --plan API --weights open --floor 0.6
uv run reprod-lab pick --panel terminal --plan API --weights open --peak-share 1 --floor 0.6
uv run reprod-lab prices --panel rebench_july --plan Board --plan API --model "GPT-5.6 Luna" --effort medium --by effort
uv run reprod-lab plan results/portfolio/examples/mixed-compact-spi.json
```

The [pair file](../../results/market/api_pairs.csv) sorts model names
alphabetically. Its multipliers apply to the **left** model. The CLI
accepts the desired orientation explicitly; reversing a pair reciprocates
its tie multipliers and interchanges the two coverage endpoints while reciprocating their values.
