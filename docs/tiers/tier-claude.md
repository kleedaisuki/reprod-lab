# Claude: the tier effect, separated from workload and timing

2026-12-17 · US consumer web prices · [80-row evidence ledger](../../data/tier/claude.csv) · [offline reproduction](../../scripts/meters/tier_claude.py) · [base meter](../pricing/claude-quota-evidence.md).

**Use 1 : 5 : 10 as the contractual weekly baseline, then test matched
weeks and model-dependent debits.** The three complete simultaneous
gateway observations imply Max / Pro of 4.610–5.173, Ultra / Pro of
9.345–9.776. The effective subsidy per dollar changes order across weeks.
Neither a plan name nor a model's API price fixes its real-life multiplier.

## 1. Product and generation

[Official consumer pricing](https://claude.com/pricing) and the separate
[Pro](https://support.claude.com/en/articles/8325606-what-is-the-pro-plan),
[Max](https://support.claude.com/en/articles/11049741-what-is-the-max-plan)
and [Ultra](https://support.claude.com/en/articles/17728952-what-is-the-ultra-plan)
articles establish the billing unit. Free is $0 with chat, distinct from
the paid Claude Code entitlement. Pro is $20 monthly or $200 prepaid per
year ($16.67/month at full-year use, a 20% gain in units per dollar at
fixed capacity). Max and Ultra are monthly, $100 and $200. The weekly
baseline is 1×, 5× and 10× Pro. The short-window baseline is 1×, 5× and
uncapped on verified Ultra accounts. The [wrap-up allowance](https://support.claude.com/en/articles/11145838-use-claude-code-with-your-pro-max-or-ultra-plan)
at a session boundary applies once per week on Pro and once per session on
Max; it still spends the week. Other Claude activity and IDE use share the
account's limits.

The [Fable rules](https://support.claude.com/en/articles/15424964-claude-fable-models-on-your-plan)
are nonlinear: Max and Ultra may spend at most 50% of their shared week on
**all** Fable versions together. Pro uses paid credits for Fable. The
[Pro launch promotion](https://support.claude.com/en/articles/17506494-claude-fable-5-2-launch-offers)
ended Nov 16 PT. Temporary resets are separate from steady-state supply.
The [claimable monthly API credit](https://support.claude.com/en/articles/17154008-monthly-api-credits-for-max-ultra-and-team-plans)
is $0 / $100 / $200, subject to eligibility, seven days on plan and a
linked Console organization. Divide it by 4.348125 for a sustained separate
API lane; keep its own compatible menu and costs.

Max 5x and Max 20x designate historical accounts at the observation date.
The present $200 plan is named Ultra. The historical 20× label described a
short-window multiple, not its weekly entitlement. The [2026 seasonal
weekly increase](https://support.claude.com/en/articles/15910845-claude-code-may-august-2026-weekly-limits-promotion)
was 50% May 13–Sep 13 and 25% above the original level starting Sep 14.
Historical findings here use periods after that transition. USD amounts
are API equivalents, not vendor cost, net subsidy expenditure or cash
redeemable by the subscriber.

## 2. Compare the same seven days

[Wokey](https://wokey.ai/claude-usage-limits) estimates a seven-day
capacity using observed usage-meter spans. Each span needs ≥10 points and
≥10 gateway requests, with coverage and boundary filters. The study first
aggregates by account, then takes account medians. It values usage at a
common token split (about 92% reads), adjusting Fable separately. Model
mix, account selection and outside use still vary. Wokey is a commercial
gateway; these are **fitted capacities**, not independent controlled
single-model tests. See [tier histories and method](https://wokey.ai/claude-pro-vs-max).

| Window ending UTC | Pro, USD [accounts] | Max, USD [accounts] | Ultra, USD [accounts] | Max / Pro | Ultra / Pro | Ultra / Max |
|---|---:|---:|---:|---:|---:|---:|
| Nov 23 22:45 | 163.16 [134] | 843.99 [14] | 1,569.53 [56] | 5.173 | 9.620 | 1.860 |
| Nov 30 04:27 | 163.51 [147] | 842.07 [8] | 1,598.57 [58] | 5.150 | 9.776 | 1.898 |
| Dec 7 04:36 | 170.19 [138] | 784.54 [10] | 1,590.36 [115] | 4.610 | 9.345 | 2.027 |
| Dec 14 04:18 | 204.99 [49] | — | 1,973.97 [25] | — | 9.630 | — |

The exact endpoints match across tiers within each line. Consecutive
windows can overlap and the accounts can repeat. The displayed latest Max
value is a week older than latest Pro and Ultra. The mixed-date Max / Pro
ratio 784.54 / 204.99 = **3.83** therefore differs from the synchronized
Dec 7 ratio of **4.61**. The Dec 14 Pro cohort's reported Opus 5.5 share
rose from 72.1% to 85.7%; Ultra's listed Fable share rose from 12.6% to
39.5%. These shifts can accompany changes in dollar valuation without
a change to contractual limits.

At monthly-equivalent utilization (4.348125 weeks), the **API-equivalent
dollars per subscription dollar** were:

| Ending | Pro | Max | Ultra |
|---|---:|---:|---:|
| Nov 23 | 35.47 | 36.70 | 34.12 |
| Nov 30 | 35.55 | 36.61 | 34.75 |
| Dec 7 | 37.00 | 34.11 | 34.58 |

The incremental Dec 7 effective week bought by the $80 upgrade is
$614.35; the next $100 buys $805.82. Price-normalized yields for the
upgrades are therefore 33.39× and 35.04×, distinct from the total yields
at the endpoints. Converting to *delivered* work further requires the
actual per-task debit, effective model menu, and the same value function.

For Dec 7 the account interquartile ranges were $156.68–176.48,
$741.12–825.60 and $1,428.47–1,720.88. Stressing numerator and denominator
at opposite quartiles gives Max / Pro 4.20–5.27 and Ultra / Max 1.73–2.32.
These illustrate account dispersion, not confidence intervals for ratios
or a forecast for the next renewal.

### Propagating the relative differences

The [Atlas a5v5 table](https://atlas-ade.dev/docs/plan-usage-burn-data/)
explicitly marks **only Ultra** as directly measured. Pro and Max are
transferred by plan-size ratios, as are the two five-hour limits. Taking
the Ultra token exchange as the anchor preserves the workload-specific
burn rates. For a fitted weekly value $B_{jt}$, official weekly multiplier
$s_j$ (1, 5, 10), and the same period $t$, set

$$
m_{jt}=\frac{B_{jt}/B_{\mathrm{Ultra},t}}{s_j/10},\qquad
a'_{ji}=a_{ji}/m_{jt}.
$$

Apply a common multiplier to each selected tier's weekly rates. Scale an
affected model's contribution to its Fable subcap consistently, not the
50% cap itself. Keep separately claimed API credits outside this scaling.
The multiplier does **not** identify five-hour or per-effort rate changes.

| Ledger scenario | Pro | Max | Ultra |
|---|---:|---:|---:|
| `claude_wokey_1123` | 1.03954 | 1.07547 | 1 |
| `claude_wokey_1130` | 1.02286 | 1.05353 | 1 |
| `claude_wokey_1207` | 1.07014 | 0.98662 | 1 |

The Dec 14 row remains evidence only. A pooled average of these three
scenarios would assign arbitrary weights to changes in the account mix.

## 3. Within a tier, the model and execution channel matter

**Pro, same account and week.** The [Dec 6–8 A–B–A experiment](https://raw.githubusercontent.com/Fei-Craft/real-api-pricing/69a351b8c4306fe5fcf09c78330d2e1abfd5959a/data/research/claude-pro-sonnet55-maintainer-2026-12-08.json)
used Claude Desktop's Claude Code sessions, standard speed, with 1h writes.
The A blocks primarily used Opus 5.5 and B primarily used Sonnet 5.5:

| Block | Calls | Weekly meter used | List price | Extrapolated week |
|---|---:|---:|---:|---:|
| Opus A1 | 272 | 0 → 9 | $26.971 | $299.68 |
| Sonnet B | 930 | 9 → 31 | $44.088 | $200.40 |
| Opus A2 | 168 | 31 → 36 | $15.453 | $309.05 |

Pooling A by meter points gives $303.03. Per API dollar, B used
**1.51×** the weekly budget of A. A separate 55-call Sonnet session inside B
reads $24.76 per five hours. That session is a cross-check, not additional
weekly evidence. A1 had one Sonnet call, B one Opus call. A1 is priced as
Opus in the token prediction; the B record permits the exact token split.

Applying the original interactive transfer rates to those recorded vectors
predicts 14.856 and 21.803 weekly points against 14 and 22 observed. The
`claude_pro_aba` scenario therefore uses 1.06114 for Opus and 0.99107 for
Sonnet. This transfers the **residual**, not the dollar allowances. If each
integer endpoint is rounded to the nearest point, varying A by ±1.5 points
and B by ±1 gives factors 0.958–1.188 and 0.948–1.038. The shared endpoints
couple their errors. Applying those residuals to headless work assumes the
mode ratio is stable.

**Max, model-specific stress.** In [Nov 25–Dec 12 automated
usage](https://github.com/anthropics/claude-code/issues/116642) a Max
subscriber reported roughly $14 of Opus-heavy work per weekly point and
$5.60 on Fable 5.2. The author corrected an earlier apparent change to a
Nov 23 upgrade/reset. If those are *shared* points, a capped Fable-only
week is $280 vs $1,400 Opus-heavy, or a 0.20 ratio. The
`claude_max_fable` projection changes only Fable by
$0.20/(233.47/963.27)=0.82518$ relative to the headless reference mixture.
The account's specific fee, exact token mix, mode and which bar is used
are less certain than for the Pro A–B–A study. This is a relative stress,
not the default Max tariff. A [Dec 7 Max
report](https://github.com/anthropics/claude-code/issues/114796)
records $81.86 for one exhausted session with 98% Fable, 28% of the Fable
bar and 15% of the shared bar. Its subtotal classes and 97 searches cannot
reconcile list spend precisely; the meter ratio is the informative part.

**Ultra.** [Vapor's published account
totals](https://vapor.town/blog/subscription-yield-measured-locally)
give $514 for the whole Fable sublimit with 51% of the general meter spent,
and $2,076 on a separate full shared week with about 15% Fable by API value.
The $5,309 group includes the $2,076 account and one Max seat; it supplies
neither another independent week nor a separately measured Max yield. The
[Dec 5 Atlas probes](https://atlas-ade.dev/docs/how-we-measured-the-meter/)
found Sonnet cost 0.69× and Fable 3.5× as much *per token* as Opus on their
test, headless work 1.25× interactive per week, and two Fable-specific points
per shared weekly point.

## 4. Diagnostics that should not become universal tier multipliers

* [Two Pro accounts, Sep 22–27](https://github.com/Fei-Craft/real-api-pricing/issues/52):
  Opus 5.5 high logged 1,010.28M tokens for 128 weekly points; xhigh
  logged 148.73M for 21. That is 789M vs 708M tokens/week. Pricing the
  writes between 5m and 1h gives overlapping $291–331 and $292–321/week.
  The two columns support adjusting for token composition before inferring
  an additional effort tariff. The medium subset had only two points.
* [Pro headless, Oct 2](https://raw.githubusercontent.com/phuryn/experiments/d4fe93ddc80281a0ed843269ed5f496935f4e9b7/subscription-multipliers/05-claude-pro/README.md):
  same high-effort coding task, $11.4–11.9 peak and $15.8–16.0 off-peak
  per session, $193/week pooled over 13 complete steps. [Max 20x, Oct 1](https://raw.githubusercontent.com/phuryn/experiments/d4fe93ddc80281a0ed843269ed5f496935f4e9b7/subscription-multipliers/02-claude-max/README.md):
  $2,041–2,129 over a four-point extrapolation; different parallel workload,
  with Sonnet subagents. [Three historical Max 20x accounts](https://github.com/jonathanavis96/claude-usage-tracker/blob/main/docs/findings/2026-10-05-headless-repro/PROOF.md)
  gave a headless 5h multiplier of 1.53 *per weekly point*, not per
  dollar or per token. This is distinct from the 1.25 weekly factor.
* [Former Max 5x, Oct 3](https://github.com/Fei-Craft/real-api-pricing/issues/98):
  controlled headless low-effort cold text/output segments yield $67.7
  and $68 per 5h vs $124.7 cached. Medium image requests yielded $63.2
  on a fit with concurrent interactive work; including that work gave a
  $68–76 range. Six weekly steps underpin a cold-work $750–830 estimate.
  The session readout is not a permanent comparison of reasoning levels.
* [Former Max 20x, Sep 21–Oct 2](https://github.com/Fei-Craft/real-api-pricing/issues/96):
  two windows covered 94% and 39%, one account on two machines. Pricing
  all writes at the 5m price instead of actual TTL moves the weekly
  extrapolations from $2,920 to $2,578 and $2,826 to $2,484. The same
  source fits 36 uncapped 5h windows, $754 vs $662.
* [tokenusage.dev, note 009](https://tokenusage.dev/publications/oct-26-claude-vs-codex-tokens),
  [CSV](https://tokenusage.dev/data/oct-26-claude-vs-codex-tokens.csv),
  [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/): two Pro runs
  averaged 71.05 million coding tokens per week, one Oct 29 former Max 20x
  run gave 655 million. We retained only measured Claude rows and divided
  by one million. Their Max 5x row is a projection. Raw tokens are
  workload-specific, as the orders-of-magnitude variation above illustrates.
* [High-cache outlier on Pro](https://github.com/Fei-Craft/real-api-pricing/issues/124):
  98.96% cache reads by token, $1,266.15 for 0 → 100%. Rechecking the
  [public meter](https://gist.github.com/ganpei777/e2dd64cd73578ebc09b3e6769e00c223)
  finds 1,670 rows, nondecreasing weekly utilization, first 100% on
  Oct 13 16:10:02 UTC and a 45% peak five-hour reading. The exported
  meter has no companion itemized tokens; treat the value as an outlier.
* [Haiku 5.5 is selectable in Claude Code](https://code.claude.com/docs/en/model-config).
  The [Phoebis tariff projection](https://raw.githubusercontent.com/phoebis-project/phoebis/0fe5b177d475bb25feb1298495fbde89df1d3b4d/crates/ledger/subscription_costs.yaml)
  assigns it weight 0.1. On the [native board](../../data/observations/leaderboards.csv)
  its max-effort mean per-start usage, repriced at 0.025 per cache-read
  token, 1–1.25 per residual input and 5 per output before model weight,
  consumes 0.388–0.407% of a headless Pro week of 90M tariff units. That
  suggests 98–103 passes/week at 40% pass under pure quota saturation.
  The [published API tariff](https://www.anthropic.com/claude-haiku-5-5)
  changes above 100k tokens per prompt; Atlas explicitly left Haiku untested.
  This large, unconfirmed projection belongs outside the core menu. A
  projection based on the [plan subsidy display](https://www.mypriors.com/models/claude-haiku-5.5)
  cannot independently confirm it: a measured token mix and a measured
  conversion from subscription points to tokens are separate observations.

## Reproduction and lineage

Use `uv run python scripts/meters/tier_claude.py` to regenerate the ledger offline.
The inputs are numeric snapshots in that program, [Claude reference rows](../../data/quotas/claude.csv),
[their token coefficients](../../data/quotas/claude_rates.csv) and the
[benchmark ledger](../../data/observations/leaderboards.csv). For the weekly
gateway entries we read the published HTML's embedded `history` series
by plan slug and exact UTC interval, keeping six decimal places of each
USD median and quartile and reporting model shares in notes. Wokey's page
declares [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
The fetched HTML SHA-256 starts `42f4e33bf4ab78ac`; all eleven
tier/period medians, quartiles, account counts and start/end dates were
compared with the embedded records. Other snapshot SHA-256 prefixes:
A–B–A JSON `e213b83ebc041026`, Phoebis YAML `cf19da7fc5996d26`,
tokenusage.dev CSV `fcba5b6b5c6e7b20`, Vapor JSON `c25bef1bf3779e79`.
The source sites may update their historical tables. A current refresh
should preserve the dated scenarios and verify the week alignment again.
