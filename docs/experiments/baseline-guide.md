# Baseline guide · the original 29-plan study

[Current market and commands](../../README.md) · [Research map](../README.md) · [Offline readers](../../results/index.html)

Paths in commands are relative to the repository root. This guide preserves the
initial panel set so the desk card and the finite-demand experiments can be reproduced.

**How much work can one seat supply when there is always another job?**
This 2026-12-17 snapshot evaluates 29 coding plans on seven binary
leaderboard panels. The main model saturates the sustainable subscription
budget. A separate finite-queue study limits demand, time and review.

- [Open the offline calculator](../../results/calculator.html) · [Print the one-page desk card](../../results/saturation-card.pdf) (Simplified Chinese). Use the default saturated tab, inspect a model inside a plan, paste a leaderboard or change the relative cost of a failed job.
- [Compare two models on a shared allowance](../../results/calculator.html#pair) · [GPT-6.2 Sol vs Astra](../../docs/experiments/saturation-results.md#11-when-the-cheaper-model-wins-gpt-62-sol-and-gpt-62-astra). The model-pair tab opens this example. Move the minimum mean pass rate to inspect standalone and joint allocations.
- [The formula and proofs](../../docs/theory/saturation.md) · [worked experiments](../../docs/experiments/saturation-results.md) · [all plan scores](../../results/baseline/saturation/saturation.csv) · [per-model scores](../../results/baseline/saturation/saturation_models.csv).
- [Operating decisions and robust effort mixes](../../docs/theory/saturated-choice.md) · [task difficulty vs expert work](../../docs/theory/saturated-work.md) · [renewal and interruption](../../docs/theory/saturated-clocks.md).
- [Finite-demand slice](../../docs/experiments/experiments.md) · [scorecard](../../results/baseline/replay/scorecard.csv) · [clock and queue](../../docs/theory/model.md) · [service-curve proof](../../docs/theory/policy-theory.md).
- [Check actual subscription measurements](../../docs/sources/end-to-end-evidence.md) · [benchmark ledger](../../docs/sources/leaderboards.md) · [saturated study inputs](../../results/baseline/saturation/saturation.json) · [full study metadata](../../results/baseline/workload/study.json).

**Desk rule.** For pass fraction p, charge c averaged over all attempts,
and sustainable allowance B, physical throughput is Bp/c. The single-row
reliability-adjusted index is Bp²/c. For a menu, set d = c/B, take the
increasing upper concave envelope of (d,p) beginning at zero and sum
(Δp)²/Δd. Its slope drops give a realizable allocation. The index is in
perfect-job equivalents under a common price convention, distinct from
predicted passes or human hours. Evidence combines measured public
trajectories with subscription-specific debits and documented transfer
assumptions.

![From a leaderboard to a saturation index](../../results/baseline/figures/saturation-inputs.png)

## Run from the checkout

Python 3.14 and [uv](https://docs.astral.sh/uv/). All study inputs are
present. No provider account, network inference, or credentials are required.

```powershell
uv sync --locked
uv run reprod-lab read --row Low 50% 1 100 --row High 90% 3 100 --bands
uv run reprod-lab saturate --plan "ChatGPT Plus" --plan "OpenCode Go" --penalty 1 --bands
uv run reprod-lab saturate --plan "Claude Pro" --by-model --claude-mode interactive --format json
uv run reprod-lab study --saturated-only --seed 117
uv run reprod-lab compare --panel terminal --plan "ChatGPT Plus" --plan "Google AI Pro" --demand 20 --floor 60%
uv run reprod-lab compare --panel native --personal --tries 2 --format json
uv run reprod-lab compare --panel vals --personal --atomic-windows --floor 0.60
uv run reprod-lab compare --panel terminal --unlimited --floor 0.60 --exclude "Muse Ember 1.1"
uv run reprod-lab observed results/baseline/workload/measured_example.csv --floor 80%
uv run reprod-lab study --seed 117
uv run scripts/publication/figures.py
```

`saturate` is the default bare command. It accepts a reproducible panel,
plan filters and the same resource knobs as `compare`. `read` needs no
snapshot; repeat `--row LABEL PASS COST BUDGET` once per option in a
shared pool. Use `--cost-per-pass` if COST is total spend divided by the
number of successes. `--penalty` is the additional cost of one failure in
units of one success. `--hedge H` finds a fixed mix for possible penalties
from zero to H. `--bands` shows the exact integral, switch prices,
centroid mix and robust mix. `--baseline` is the optional lower reservation
rate for an alternative anchored index. The default table still reports
the unanchored index separately from the net operating value.

`compare` solves the **mean-resource** model (default: 20 incoming jobs,
one attempt, no floor, enough active windows). `--personal` uses five active
windows, 20 aggregate agent-hours, 3 human review hours and 3 minutes per
check plus 8 for each failure. Only the panels with measured times allow a
slot-hour constraint. `--tries` uses the official observed pass@k curve and
assumes a constant cost per attempt. `study` separately replays actual paired
cost, duration and outcome vectors; its predicted weekly count can be quite
different. The calculator makes this separation visible.

- Use `--panel native` for the official Terminal-Bench 4.1 board, `terminal`
  for more effort settings on a common harness, and `vals` for another
  implementation of the same suite. `science`, `documents`, `automation`
  and `rebench` have their own job populations. `frontier` and `agents`
  give partial-credit equivalents, not binary deliveries. [Panel definitions](../../docs/sources/leaderboards.md).
- `--unlimited` removes the demand cap. `--floor` is a minimum mean on
  admitted jobs. `--integer` limits counts to whole jobs at mean charges;
  `--atomic-windows` additionally requires whole policies to fit individual
  usage and time windows. `--burst` starts with a full billing month.
- `--claude-mode interactive`, `--peak-share 50%`, `--available 0.75`,
  `--load "GPT-6.3 Astra=1.2"`, `--extras`, `--starter` and `--github-base`
  vary assumptions. Use `compare --help` for the full list and
  `--format csv` or `--format json` for machine-readable results.
- `study --output <directory>` regenerates the data tables and standalone
  calculator. `calculator --output <file>` builds the calculator alone,
  including the weekly view when a sibling `replay.csv` exists or is passed
  via `--replay`. Figures have a separate, pinned Matplotlib dependency.
  On Windows with Microsoft YaHei installed, `uv run scripts/publication/reader_card.py`
  prints the one-page reference from the saturation tables.
- `uv build` packages the CSV snapshot, documentation and calculator
  template inside the wheel. An installed `reprod-lab` works from outside
  the checkout. Use `reprod-lab --data <directory> compare ...` to replace
  the bundled inputs.

## Measure a different account directly

Use the [historical example](../../results/baseline/workload/measured_example.csv) as the CSV
template for `observed`. Each row is a non-overlapping account block for
one workload and one policy. Required fields: `workload,plan,policy,admitted,accepted`
and at least one metered resource. `admitted` counts new jobs (not calls),
`accepted` counts distinct accepted jobs, and all failed attempts and
retries belong in the resource totals. Capture a common acceptance horizon.

Use **percentage points consumed** in `week:pool-name`, `window:pool-name`
or `month:pool-name`; equal names imply shared budgets. A 94% → 90%
remaining balance contributes 4, not 4/94. Track resets separately and
attribute concurrent jobs once at account level. A window column is active
with `--windows`. Supply `agent_hours` and `review_minutes` totals to enable
the corresponding time limits. Optional `currency,monthly_fee` support
amortized unit costs. Pool more blocks before fitting a reading that never
moved a whole tick. The estimator sums admissions, passes and debits before
forming ratios, rather than averaging noisy per-block ratios.

### Measure delivered volume directly

For a complete weekly ledger, use `uv run reprod-lab weekly weeks.csv --target 12`.
This needs **no conversion from tokens, requests or API prices**. One row
records a single seat's seven-day cohort, all incoming jobs, and how many
distinct jobs passed by the deadline. Include weeks with zero output. Give
seats, materially different workloads or changing offers different group
labels. This illustrative ledger shows the format, not a provider estimate:

```csv
workload,plan,policy,week_start,arrivals,accepted,currency,monthly_fee
bugfixes,example,reviewed,2026-11-02,20,10,USD,20
bugfixes,example,reviewed,2026-11-09,20,14,USD,20
```

The mean is 12, half the weeks reach 12, and the expected gap to 12 is one
job. The expected lower of two independent draws is 11, while the observed
adjacent pair has a lower week of 10. Dates with gaps count only in the
marginal distribution. A [derivation](../../docs/theory/policy-theory.md#6-a-centroid-with-an-interpretation-in-completed-work)
relates these quantities to the area and centroid of the service curve.

## Evidence and output map

| Question | Results | Derivation and sources |
|---|---|---|
| What is the sustainable supply? | [Plan](../../results/baseline/saturation/saturation.csv), [model](../../results/baseline/saturation/saturation_models.csv), [raw settings](../../results/baseline/saturation/saturation_rows.csv), [marginal bands](../../results/baseline/saturation/saturation_bands.csv) | [Two equivalent integrals](../../docs/theory/saturation.md) |
| How much does a short lookup miss? | [Optimal shortlists](../../results/baseline/saturation/saturation_shortlist.csv), [compression errors](../../results/baseline/saturation/saturation_compression.csv), [held-out decisions](../../results/baseline/saturation/saturation_holdout.csv) | [Saturated experiments](../../docs/experiments/saturation-results.md) |
| What changes a purchasing decision? | [Thresholds](../../results/baseline/saturation/saturation_pairs.csv), [meter assumptions](../../results/baseline/saturation/saturation_stress.csv), [implementation effects](../../results/baseline/saturation/saturation_transfer.csv), [task resampling](../../results/baseline/saturation/saturation_resampling.csv) | [Net benefit and robust mixes](../../docs/theory/saturated-choice.md) |
| What counts as useful work? | [Value by plan](../../results/baseline/saturation/saturation_value.csv), [difficulty calibration](../../results/baseline/saturation/saturated_work.csv), [renewal corrections](../../results/baseline/saturation/saturated_clocks.csv) | [Workload](../../docs/theory/saturated-work.md), [clocks](../../docs/theory/saturated-clocks.md) |
| What was measured? | [Configurations](../../data/observations/leaderboards.csv), [trials](../../data/observations/native_trials.csv), [audit](../../data/observations/native_audit.csv) | [Leaderboard ledger](../../docs/sources/leaderboards.md), [expert weights and corrections](../../docs/sources/expert-hours.md) |
| What does one attempt debit? | [Charge ledger](../../results/baseline/workload/charges.csv), [matched meter checks](../../results/baseline/workload/meter_check.csv) | [Codex](../../docs/pricing/weekly-quota-evidence.md), [Claude](../../docs/pricing/claude-quota-evidence.md), [Google](../../docs/pricing/google-evidence.md), [other plans](../../docs/pricing/opencode-evidence.md) |
| What is the feasible mix? | [Plan summaries](../../results/baseline/workload/plans.csv), [knots](../../results/baseline/workload/knots.csv), [policies](../../results/baseline/workload/policies.csv), [demand switches](../../results/baseline/workload/breakpoints.csv) | [Model](../../docs/theory/model.md), [analytic results](../../docs/theory/policy-theory.md) |
| Can I count on 12 successes? | [Every threshold](../../results/baseline/replay/service.csv), [minimum monthly fee by currency](../../results/baseline/replay/service_cost.csv) | [Service curves](../../docs/theory/policy-theory.md#6-a-centroid-with-an-interpretation-in-completed-work) |
| What does a second model rescue? | [Paired same-task rescues](../../results/baseline/replay/rescue_pairs.csv), [redraws and deployment shifts](../../results/baseline/replay/recovery_stress.csv) | [Recovery policy](../../docs/theory/model.md#6-the-finite-week-experiment) |
| Does a centroid work? | [Fitted ladders](../../results/baseline/workload/ladders.csv), [held-out comparison](../../results/baseline/workload/centroid_holdout.csv), [figure](../../results/baseline/figures/centroid.png) | [Method and findings](../../docs/experiments/experiments.md) |
| Can the same jobs be delivered on time? | [Clock stress](../../results/baseline/workload/week.csv), [weekly policies](../../results/baseline/replay/replay.csv), [paired differences](../../results/baseline/replay/replay_differences.csv), [calibration](../../results/baseline/replay/calibration.csv) | [Replay design](../../docs/theory/model.md#6-the-finite-week-experiment), [choices](../../results/baseline/replay/replay_choices.csv) |
| What changes a ranking? | [Renewals](../../results/baseline/replay/calendar.csv), [volume](../../results/baseline/replay/volume.csv), [domain shift](../../results/baseline/replay/domain_shift.csv), [sensitivity](../../results/baseline/workload/sensitivity.csv), [upgrade attribution](../../results/baseline/workload/upgrades.csv) | [Empirical interpretation](../../docs/experiments/experiments.md) |
| How transferable are the numbers? | [Cross-harness](../../results/baseline/workload/transfer.csv), [robust plans](../../results/baseline/workload/implementation_risk.csv), [class routing](../../results/baseline/workload/routing.csv), [workload bounds](../../results/baseline/workload/vals_work_bounds.csv) | [Evidence bridge](../../docs/sources/leaderboards.md) |
| Which failures are recovered? | [Histograms](../../results/baseline/workload/reliability.csv), [paired policies](../../results/baseline/paired/policies.csv), [verifier sensitivity](../../results/baseline/paired/gates.csv), [weekly queues](../../results/baseline/paired/weeks.csv) | [SWE-rebench and Zapier](../../docs/sources/benchmark-evidence.md), [paired study](../../docs/experiments/paired-study.md) |

Empty result cells denote unsupported or infeasible scenarios where indicated.
Product families share inputs; treat plan counts as coverage, not an
independent sample size. The frozen inputs take precedence over live pages
for numerical reproduction. For current terms, start from the linked
provider documentation and preserve historical releases as separate cases.

## Checks

```powershell
uv run pytest -q -W error --basetemp .temp/pytest
uv run ruff check src scripts data tests
uv run ruff format --check src scripts data tests
uvx ty@1.4.0 check src
```

Tests compare the projected frontier with direct linear programs, pack
integer jobs, replay the raw Plus token ledger independently, and check
the browser implementation against Python when Node is available. The
data include numeric derivatives from the [Nebius CC BY 4.0 release](../../docs/sources/benchmark-evidence.md)
and public benchmark/provider observations; attribution, extraction dates
and known changes are documented per source.
