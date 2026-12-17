# Research map

2026-12-17 · [Start here](../README.md) · [Offline readers](../results/index.html) · [Input map](../data/README.md) · [Versioned inventory](../results/market/manifest.json)

**Question.** How much useful work can one continually busy subscription
supply, and which mix of models, effort settings and cash makes the most of
that supply? First choose a task distribution and a billing contract. Then
compare a point on the service frontier (passes, loss or quality target), or
the integral over the frontier (SPI). A short queue is a separate demand
model. Every command in these notes runs from the repository root.

## Read the results

[Research manuscript](../results/paper/principles.pdf) ·
[Typesetting guide](../paper/README.md) ·
[Interactive evidence](../results/paper/evidence.zip) ·
[Reproducible experiments and formal proof](../results/paper/replication.zip)

| Question | Worked results | Numerical evidence |
|---|---|---|
| Can changing the bill reverse the model ranking? | [Direct, hosted, subscription and legacy](experiments/market-results.md) | [Models](../results/market/models.csv) · [paired prices](../results/market/api_pairs.csv) · [break-even points](../results/market/break_even.csv) |
| What does my upgrade actually buy? | [Tier gains, access and cash top-ups](tiers/economics.md) | [Matched levels](../results/tiers/levels.csv) · [upgrades](../results/tiers/upgrades.csv) · [top-up switches](../results/tiers/topups.csv) |
| Which performance properties transfer? | [Within and across leaderboards](experiments/spi-properties.md) · [interactive comparison](../results/properties/index.html) | [Balanced cohorts](../results/properties/balanced.csv) · [model profiles](../results/properties/profiles.csv) · [holdout probes](../results/properties/pilots.csv) |
| How can I reproduce a short calculation? | [Original guide](experiments/baseline-guide.md) · [Sol vs Astra and the desk rule](experiments/saturation-results.md) | [Baseline saturated outputs](../results/baseline/saturation/) |
| What changes if work arrives intermittently? | [Queue experiments](experiments/experiments.md) · [paired retries](experiments/paired-study.md) | [Workload](../results/baseline/workload/) · [replay](../results/baseline/replay/) · [paired](../results/baseline/paired/) |

## Choose a strategy

1. **One pool, few settings.** [Optimal sparse menus](planning/sparse-spi.md)
   derive the dynamic program for individual settings and the exact search
   for bundles of settings. [Read the compression results](../results/market/sparse.csv).
2. **Workload shares are uncertain.** [Robust selection](planning/robust-menu.md)
   compares fixed menus against each board's attainable performance.
   [Explore the choices](../results/robust/chooser.html) · [menus](../results/robust/menus.csv) · [per-board witnesses](../results/robust/panels.csv).
3. **Buy seats once and dispatch repeatedly.** [Portfolio optimization](planning/portfolio.md)
   separates integer purchases, API cash and quality-constrained routing.
   [Editable examples](../results/portfolio/examples/) · [decisions](../results/portfolio/summary.csv) · [allocations](../results/portfolio/dispatch.csv).
4. **Allowance estimates disagree.** [Robust purchasing](planning/robust-purchase.md)
   holds the purchase fixed across evidence scenarios. [Alternative calibrations](../results/tiers/scenarios.csv)
   · [break-even retention](../results/tiers/purchases_switches.csv).
5. **The minimum acceptable success rate matters.** [Quality-aware procurement](planning/quality.md)
   separates fixed purchases from alternating whole seats at renewal.
   [Interactive decision](../results/portfolio/chooser.html#quality?panel=terminal&budget=20&floor=67)
   · [all floors](../results/portfolio/quality.csv) · [SPI reference](../results/portfolio/quality_spi.csv)
   · [42 comparisons](../results/portfolio/quality_summary.csv).

## Mathematical model

- [Saturated production](theory/saturation.md): desk calculation, integral,
  centroid, price interpretation, pooling premium and attainable bounds.
- [Operating decisions](theory/saturated-choice.md): mixtures and the cost of failure.
- [Task difficulty and expert work](theory/saturated-work.md): what a unit of work means.
- [Clocks and interruptions](theory/saturated-clocks.md): renewal and lost quota.
- [Finite-demand model](theory/model.md) and [policy theory](theory/policy-theory.md):
  review capacity, retries and the service curve of an actual weekly ledger.

## Prices and meters

| Scope | Contracts, measurements and assumptions |
|---|---|
| API | [Rate cards and historical prices](pricing/api-rates.md) · [additional providers](pricing/api-challengers.md) |
| Codex | [Weekly meter and cache mix](pricing/weekly-quota-evidence.md) · [tier evidence](tiers/tier-openai.md) |
| Claude | [Meter calibration](pricing/claude-quota-evidence.md) · [matched-week comparisons](tiers/tier-claude.md) |
| Google | [Observed meters](pricing/google-evidence.md) · [Pro and Ultra](tiers/tier-google.md) |
| Gateways and other plans | [OpenCode and coding plans](pricing/opencode-evidence.md) · [additional subscriptions](pricing/subscription-expansion.md) · [tier interactions](tiers/tier-aggregators.md) |

Quoted allowances belong to a particular route, workspace, billing period
and observation date. Check [evidence rows](../results/tiers/evidence.csv)
before transferring them to another account. Independently claimed API
credits are separate resources in the [planner](planning/portfolio.md).

## Benchmark provenance

[Original panels](sources/leaderboards.md) · [full-effort Artificial Analysis](sources/market-aa.md)
· [legacy coding boards](sources/market-legacy.md) · [AutomationBench versions](sources/automation-legacy.md)
· [paired outcomes](sources/benchmark-evidence.md) · [account traces with grading](sources/end-to-end-evidence.md)
· [expert hours](sources/expert-hours.md). The [coverage ledger](../results/market/coverage.csv)
records pricing gaps separately from measured zero outcomes.

## Where a change belongs

| Layer | Package | Durable outputs |
|---|---|---|
| Observations, allowances and frontier geometry | [catalog](../src/reprod_lab/catalog.py) · [metering](../src/reprod_lab/metering.py) · [capacity](../src/reprod_lab/capacity.py) · [SPI](../src/reprod_lab/saturation.py) | [Input snapshots](../data/) |
| Tariffs, matching and counterfactual prices | [pricing](../src/reprod_lab/pricing/) · [market](../src/reprod_lab/market/) | [Market](../results/market/) · [tiers](../results/tiers/) |
| Selection, purchase and dispatch | [planning](../src/reprod_lab/planning/) | [Portfolio](../results/portfolio/) · [robust](../results/robust/) |
| Reproducible experiments | [research](../src/reprod_lab/research/) · [baseline study](../src/reprod_lab/study/) · [simulation](../src/reprod_lab/simulation/) | [Properties](../results/properties/) · [baseline](../results/baseline/) |
| User interfaces | [CLI](../src/reprod_lab/cli/) · [HTML templates and builders](../src/reprod_lab/readers/) | [Local readers](../results/index.html) |

The [publication pipeline](experiments/publication.md) schedules independent
studies in parallel from one immutable set of prices.
[Source extractors](../scripts/sources/) and [meter replays](../scripts/meters/)
produce input snapshots. [Publication tools](../scripts/publication/) draw
the static figures and desk card. The installed package reads the snapshots
directly. [Tests](../tests/) mirror the implementation domains.
