# AutomationBench 1.0.6: an earlier domain for the two GPT-6.2 models

2026-12-17 · reprod-lab, Python 3.14 · [extractor](../../scripts/sources/fetch_automation_legacy.py) · [market inputs](../../data/market/automation/automation_legacy.csv) · [archive reconciliation](../../data/market/automation/automation_legacy_audit.csv) · [replication tests](../../tests/market/test_automation_legacy.py)

[Zapier's leaderboard](https://zapier.com/benchmarks) publishes an older
1.0.6 archive alongside 1.5.3. The 1.0.6 unit is one strict end-state pass
on a simulated company workflow, **657 tasks per effort**, including failed
runs. The current [1.5.3 panel](benchmark-evidence.md) has a different task
set and five executions per task. Keep these workload populations separate.
The archive fills a genuine gap: the two 6.2 models have detailed 1.0.6
reports while the 1.5.3 snapshot has neither.

## What is actually priced?

* Of 151 settings, 150 have a usable reported cost across 45 named systems.
  The explicit Claude Fable 5.1 + Opus 5 option includes rescues on 260
  of 657 tasks while its price excludes the fallback. The audit retains
  the published rate and price. An operator needs Opus-side usage to value
  the combination.
* 21 settings with default fallbacks are separate routed systems. The
  Fireworks DeepSeek and dedicated Gemma rows have deployment-specific
  costs. The source § marker identifies launch-version Haiku 5.5;
  The asterisk marks promotional Gemini conditions. Preserve these source flags in
  the audit. Missing effort names stay `unspecified`. For 119 historical
  observations the archive provides prices without complete token splits.
* For every displayed percentage, the extractor recovers the unique
  integer pass count on the 657-task grid at the published precision.
  The active status of the underlying endpoint is a separate question.

## What the archive rounds away

The [Sol](https://zapier.com/benchmarks/gpt6_2-sol-report) and
[Astra](https://zapier.com/benchmarks/gpt6_2-astra-report) reports include a
50-step cap, run dates of Nov 3 and Oct 30 respectively, exact pass counts
per effort, and four-decimal prices behind the two-decimal display.
The reports also record mean input $x$, cache reads $r$, writes $w$ and
output $o$ in tokens. Reasoning is included in $o$. Let $b$ be 2 for Sol
or 8 for Astra in USD per million fresh input tokens. Their launch
estimate is

$$
c=10^{-6} b\,[(x-r-w)+1.25w+0.05r+5o].
$$

For example Sol High used 338,493 input tokens including 300,576 reads
and 37,259 writes, plus 8,531 output. That leaves 658 ordinary input tokens.
The estimate is $0.2098311, agreeing with the listed $0.2098. All ten
reconstructions agree to the last displayed decimal in the detailed data.
These are launch-card estimates including unsuccessful attempts. The source
uses short-context pricing; Sol did not model long requests and Astra
reported none above the pricing threshold.

| Effort | Sol passes | Sol USD | Astra passes | Astra USD |
|---|---:|---:|---:|---:|
| Low | 205 | 0.1282 | 244 | 0.4408 |
| Medium | 264 | 0.1786 | 288 | 0.5502 |
| High | 271 | 0.2098 | 315 | 0.6668 |
| XHigh | 267 | 0.2339 | 310 | 0.6992 |
| Max | 270 | 0.2705 | 344 | 0.8291 |

On this workload, both 6.2 models maximize the one-row $p^2/c$ at **Medium**.
At equal monthly spend of USD 20 and 4.348125 weeks/month, the direct API
SPI values are **4.2465 and 1.7497** per week. The [Plus scenario](../pricing/weekly-quota-evidence.md)
uses effective weeks of USD 46.80 and 35.00: **43.20 and 13.31**. Compare
[the terminal example](../experiments/saturation-results.md), where the single-row choices
are Sol High and Astra Low. The subscription-to-API lift scales all settings
almost uniformly within each model; changing the task population moves the
optimal effort for both.

## Refresh

Run `uv run python scripts/sources/fetch_automation_legacy.py`. The pinned
[archive asset](https://framerusercontent.com/sites/4WTSl4BNjd1q9QFEFibC6h/MNsf504AbrREP6SvJr34fgVxXDRwbazdBMGdg53E1is.CTTInO2w.mjs)
is shared with `fetch_automation.py`. The two per-model report assets are
also pinned by SHA-256, with URLs in the ledger's `detail_url` field.
The extractor reads the published numerical tables only; the bundled
assets remain outside version control.
