# Buying once, routing repeatedly: constrained SPI portfolios

2026-12-17 · reprod-lab 0.1.0 · Python 3.14.7, NumPy 2.5.5, SciPy 1.18.1.
[Planner](../../src/reprod_lab/planning/portfolio.py) · [all-budget algorithm](../../src/reprod_lab/planning/budget.py) · [scenario generator](../../src/reprod_lab/research/portfolios.py) · [tests](../../tests/planning/test_portfolio.py).

**Decision.** Buy an integer set of subscriptions and enable models and effort
settings once. Then continuously assign new work subject to shared quotas and
a pay-as-you-go API meter. An initial budget counts dollars per month; outputs
count jobs or equivalents per sustainable week. A fractional number of weekly
starts is a long-run rate, never a fractional subscription. The supply of
new jobs is unbounded. Benchmarks define the estimated distribution of work
and the treatment (model, effort, harness); they do not cap demand.

## Use it

Open the [budget and dispatch browser](../../results/portfolio/chooser.html),
or run any of these specifications from the checkout:

```powershell
uv run reprod-lab plan results/portfolio/examples/gpt62-seat-q625-passes.json
uv run reprod-lab plan results/portfolio/examples/mixed-compact-passes.json
uv run reprod-lab plan results/portfolio/examples/mixed-compact-spi.json
uv run reprod-lab plan results/portfolio/examples/owned-time-spi.json
uv run reprod-lab plan results/portfolio/examples/xcurrency-spi.json
```

A compact example of the [two-class problem](../../results/portfolio/examples/mixed-compact-passes.json), restricted to two brands plus direct API:

```json
{
  "workload": {"terminal": 60, "science": 40},
  "budget": 50,
  "objective": "passes",
  "floors": {"terminal": 0.60, "science": 0.60},
  "plans": ["ChatGPT Plus", "Google AI Pro", "API"],
  "max_plans": 2,
  "max_models": 2,
  "max_modes": 4
}
```

The calculation lets each task class route differently. Of every 100 incoming
jobs, 60 are terminal and 40 science; a floor of 60% **within each class** is
stronger than 60% across the two. A single physical plan serves both classes.

| Input | Meaning |
|---|---|
| `workload`, `budget` | Required. A map of nonnegative weights by observable task class, normalized by their sum. Budget is incremental monthly spending in USD; zero is meaningful with owned assets. |
| `objective` | `passes` (default) maximizes passes per week. `net` maximizes passes minus `penalty` × failures (default penalty 1). `spi` selects the fixed menu with greatest integrated value, with optional nonnegative `spi_tolerance` relative to the incumbent (default 0, e.g. 0.001 for 0.1%). |
| `floor`, `floors` | Pooled minimum mean pass fraction and panel-specific mean floors; accept fractions or percentage strings. These are constraints on every active operating point, including each SPI price interval. |
| `plans`, `models`, `efforts`, `modes` | Optional exact-name allowlists, intersected. A mode is a pair such as `["GPT-6.2 Sol", "high"]`. Prefix a field with `exclude_` for a denylist. Use `"plans":["API"]` for direct spending alone, `"exclude_plans":["API"]` for subscriptions alone. |
| `max_plans`, `max_models`, `max_modes` | Caps on used subscriptions, distinct models, distinct (model, effort) pairs. The same model used on two plans or tasks consumes one model slot. API consumes cash rather than a plan slot. |
| `owned`, `model_fees` | Sunk subscription fees and incremental monthly activation overhead per model; the latter is charged once across all plans, panels and settings. An owned plan counts toward the plan cap if used. |
| `exclusive` | List of plan groups, at most one active plan in each. For instance `[["ChatGPT Plus","ChatGPT Pro 100"]]`. Without groups, separate named subscriptions represent independently available seats. The solver allows overlapping groups. |
| `api_cap` | Additional monthly dollar limit on variable API spending. |
| `agent_hours`, `max_latency` | Total weekly slot-hours across parallel workers and mean seconds per start, respectively. A time-constrained solution uses only routes with measured times; the result includes a count of excluded rows. A mean-latency cap is not a tail-latency guarantee. |
| `review_hours` | Weekly reviewer-hours. Charge `review_minutes` per job (default 3) plus `failure_minutes` per failure (default 8). If these minutes are already monetized in `penalty`, treat the hard cap as capacity rather than another monetary debit. |
| `channel`, `weights`, `api_methods`, `include_archived`, `usd_per_cny`, `meter` | [Market adapter](../../src/reprod_lab/planning/routes.py). Cash source defaults to `api`; alternatives are `board` (historical evaluation USD), `hosted` (third-party inference), `api+hosted` (both live cash channels) or `none`. The pay-per-start channel keeps the identifier `API`; the returned basis records the scenario. `"weights":["open"]` filters by documented weight availability. An explicit USD-per-CNY rate enables cross-currency comparison. Meter options include usable windows, peak-share assumptions, calibration source and burn multipliers. |
| `grants` | Optional top-level boolean. Set `"grants":true` for an eligible account with an activated [provider API credit benefit](../../src/reprod_lab/pricing/benefits.py). The `claimed-api` lane shares the subscription purchase and uses its own monthly credit meter at provider rates. A separate `API` purchase uses additional cash. |

For a private workload pass a top-level `routes` list instead of the market
adapter fields. One subscription row could be
`{"panel":"patch","plan":"My seat","model":"X","effort":"high","p":0.68,"monthly_fee":20,"use":{"week":0.012,"premium":0.025},"seconds":570}`;
an API alternative might be
`{"panel":"patch","plan":"API","model":"Y","effort":"low","p":0.51,"api_usd":0.23,"seconds":280}`.
Each `use` entry is a fraction of a resource *per start*, already expressed
on a weekly basis. Reuse an identical meter name within a seat for shared
consumption, including across workloads; different seats own separate meters.
Model names must refer to the same deployment wherever a shared activation
is intended. Each (panel, plan, model, effort, lane) tuple must identify one row.
The optional `lane` defaults to `main`. A bundled API grant can use a separate
lane under the same plan and mode: keep one monthly fee and name its actual
resource in `use`. Distinct resource names create distinct capacity, while
matching names draw from the same pool. The standard study uses primary
access only. For example, `{"workload":{"terminal":1},"budget":20,"plans":["Google AI Pro"],"grants":true,"objective":"spi"}`
isolates a Google subscription with its claimed provider benefit. Its API
credit can buy API starts, not extra login capacity or another vendor's service.
The CLI accepts `-` for JSON on stdin and `--output` for a JSON result.

[Summary](../../results/portfolio/summary.csv) · [dispatch](../../results/portfolio/dispatch.csv) · [panel outcomes](../../results/portfolio/panels.csv) · [price intervals](../../results/portfolio/frontier.csv) · [all inputs](../../results/portfolio/scenarios.json).
Every entry of `scenarios.json` is a request before adding the objective.
For `passes` and `net`, `choices` is the actual maximizing allocation. For
`spi`, each `frontier` entry is a dispatch for one range of pressures;
`choices` and spending describe their uniform active-price centroid. Use
`panel_task_share` as the dispatch frequency conditional on a recognized
class, and `task_share` for the fleet-wide share. `resources` reports active
limits in their own units. `idle` means work was feasible but had zero
optimal reward; `infeasible` means no positive throughput satisfies the
request. `bounded` retains both a feasible incumbent and an upper bound;
the gap is relative to the incumbent. Bounds concern the optimization with
fixed quoted inputs, not uncertainty in quotas, task distributions or prices.

## Why this optimization differs from sorting the leaderboard

Let $r$ index routes and $x_r\ge0$ their weekly starts. Set
$N=\sum x_r$, $S=\sum p_r x_r$, $F=N-S$. Menu decisions $y_b,z_m,e_k$ are
binary for seats, models and modes. Let $w=365.2425/84$ be weeks/month;
$c_r$ is a marginal API price per start (zero on seats), $f_b$ the incremental
seat fee, $h_m$ the setup overhead. For each subscription resource $j$, let
$a_{bjr}$ denote the weekly fraction consumed by one start. The feasible set is

$$
\begin{aligned}
 \sum_b f_b y_b+\sum_m h_m z_m+w\sum_r c_r x_r&\le B,\\
 \sum_{r\in b}a_{bjr} x_r&\le y_b\quad\text{for every }(b,j),\\
 \sum_{r\in g} x_r&=\pi_g N,\\
 \sum_{r\in g}(p_r-q_g)x_r&\ge0,\qquad S\ge qN,\\
 x_r&\le M_r z_{m(r)},\qquad x_r\le M_r e_{k(r)}.
\end{aligned}
$$

There are also cardinalities, group exclusions, and optional cost and time
constraints. The model uses the tight standalone resource bound $M_r$,
not a hand-chosen big M. With $u_r=x_r/M_r$, routes sharing the same limiting
resource and activation can be linked collectively by $\sum u_r\le z_m$ or
$\le e_k$. Each unit of $u$ consumes a full limiting resource, strengthening
the relaxation. Solve the LP when the activated set is fixed, or the MILP
when charging for availability. The operational objectives are linear in $x$.

This solves a population allocation problem with observed task categories.
[RouteLLM](https://arxiv.org/abs/2406.18665) estimates query-level preferences,
[FrugalGPT](https://arxiv.org/abs/2305.05176) explores cascades and
[AgentRouter](https://arxiv.org/abs/2609.22951) distinguishes steps within a
workflow. Each supplies a different routing signal. A chart with only aggregate
means supports random allocation within each observed class. A measured cascade
or learned classifier can instead supply class-conditional end-to-end rows,
including overhead. Substituting unconditional success probabilities for
conditional rescue rates creates fictitious work; see the [paired experiment](../experiments/paired-study.md).
Production systems such as [LiteLLM](https://docs.litellm.ai/docs/proxy/users/)
also meter multiple scopes. Here those scopes consume resource vectors together;
the fluid planning result assumes sufficient windows and continuity, whereas a
live router must track depletion and fallback. See [renewal sensitivity](../theory/saturated-clocks.md).

## Fixed deployment SPI: a finite upper/lower algorithm

Write $Y$ for the complete binary menu, $\mathcal X_Y$ for its dispatch
polytope, and $t=\lambda/(1+\lambda)$. Define

$$
U_Y(t)=\max_{x\in\mathcal X_Y}(S-tN),\qquad
I^*=\max_Y 2\int_0^1 U_Y(t)\,dt .
$$

Price is revealed **after** purchase but **before** dispatch. The order of
maximum and integral matters. For example, among the ten GPT-6.2 settings
on Plus, committing to a single mode gives 20.49 SPI (Sol High). Allowing
the choice of *which* single mode to depend on $t$ gives 23.83, the same
score as enabling all ten. Using this latter value to price a one-mode
commitment would overstate it by 16.3%.

1. Start with $T=\{0,\sum_g\pi_g\max_{r\in g}p_r\}$. Every support function
   is convex, piecewise linear and zero beyond the last point. For adjacent
   prices $a,b$ the quantity $(b-a)[U_Y(a)+U_Y(b)]$ bounds twice the integral
   on that interval from above. Maximize the sum of these chords with **one**
   shared set of binaries and a separate continuous dispatch for each price.
   This yields an upper bound for **all** menus at once.
2. Fix the winning menu and recover its true support curve by LP. For
   neighboring candidate operating points $A,B$ in decreasing-start order,
   their lines intersect at $t=(S_A-S_B)/(N_A-N_B)$. Optimize at that $t$.
   An improvement inserts a new point; otherwise the lines meet on the upper
   envelope. Repeating recovers all active linear pieces. Compute the exact
   area using $(b-a)[2S-(a+b)N]$ per piece. It is an attainable lower bound.
3. Insert all newly found pressure breakpoints into $T$. The winning menu's
   interpolation error is now zero. If the incumbent has not attained the
   global bound, the next strict gap must involve another menu. A finite
   set of activation patterns therefore suffices in exact arithmetic.
   In practice solutions expose the measured upper/lower gap. The planner
   stops at a relative tolerance of $\max(10^{-8},\texttt{spi_tolerance})$
   or a numerically stationary grid and reports any residual gap.

For wide catalogs, one extra LP per active paid seat checks whether a menu
excluding it could beat the incumbent, even after relaxing integrality. When
that upper bound falls below the incumbent, the seat can be pinned in every
remaining search. Fixed-price subproblems are re-solved after rounding the
binary decisions to avoid charging a full additional seat for a small MILP
residual. The [SciPy HiGHS MILP](https://docs.scipy.org/doc/scipy/reference/generated/scipy.optimize.milp.html)
reports a dual objective bound, and [HiGHS LP](https://docs.scipy.org/doc/scipy/reference/optimize.linprog-highs.html)
solves the fixed support queries. These are floating-point optimizers.

## All monthly budgets in one pass

If tasks come from one panel, quality and labor do not couple assets, and
the model inventory is unrestricted, the feasible dispatch set factors
across paid seats and the API residual. For fixed purchases $Y$, linear
support values add. Their integrals also add. This applies to passes, known
net value and SPI; use the corresponding per-seat value $v_b$ and API value
$\eta$ per dollar of monthly spend. For any budget $B$,

$$
\boxed{V^*(B)=\eta B+
 \max_{Y:\sum_{b\in Y} f_b\le B}\sum_{b\in Y}(v_b-\eta f_b).}
$$

Thus every optimal purchase interval has the **same slope** $\eta$, plus
steps when a better set of indivisible seats becomes affordable. Buying a
plan gives up its fee's worth of API capacity. Compare its incremental gain,
not merely its listed allowance. This also exhibits the embedded knapsack
problem. Independent identical accounts require distinct route/plan labels;
each supplied subscription is an indivisible asset available once.

The [budget DP](../../src/reprod_lab/planning/budget.py) processes disjoint
brands as multiple-choice groups (one tier or none). Keep only prefixes
undominated in total fee and gain. With a seat limit, retain a separate
chain per seat count. Dominated states can never help a continuation, since
all future groups are independent. In the worst case the frontier itself
has exponentially many intervals. Fees are accumulated as decimal amounts;
no budget grid or arbitrary horizon is needed. The fixed-budget solver
also accepts overlapping exclusion groups via a knapsack MILP. Unrestricted
single-pool settings with mode or model caps use the
[separate sparse-menu algorithm](sparse-spi.md). A pooled quality
requirement, common reviewer, mixed task workload or shared model activation
returns the problem to the coupled solver.

[Budget intervals](../../results/portfolio/budgets.csv) use the base USD market
and one active tier per brand, with brand defined by the first word of the
plan label in this snapshot. Pick the row satisfying
`monthly_from_inclusive ≤ B < monthly_to_exclusive` (blank end: infinity).
Its subscriptions cost the left endpoint. Spend remaining dollars on the
API lane if it has positive marginal value. The [lane table](../../results/portfolio/lanes.csv)
records each seat and one monthly dollar of API access. Select the piece
covering the desired $t$ for each lane, scale the API counts by the residual
money and add the counts. Above the last supported interval, idle. For the
joint SPI centroid average the combined policies over their **common**
active pressure span rather than summing separately normalized centroids.


## Decision examples on the December snapshot

Each cell below optimizes its own objective. Net uses $\lambda=1$.
API and subscription figures assume the same benchmark outcomes transfer
between billing contracts. Charges include failed runs. Meter projections
depend on the documented client, price basis and access region; see
[benchmark joins](../sources/leaderboards.md), [OpenAI measurements](../pricing/weekly-quota-evidence.md),
[Google measurements](../pricing/google-evidence.md) and [other channels](../pricing/opencode-evidence.md).

**AA Terminal-Bench 4.1, USD 20/month.** The extra value of adding Astra 6.3
to the pair of 6.2 models is about **0.22% on direct API** and **101.58% on
Plus**. This isolates an access contract's effect on the choice of models:
6.2 Sol remains the cheap workhorse on this three-model API menu. The 6.3
seat exchange rate lets it carry the full seat's effective frontier.

| Eligible menu | Max passes/week | Net/week | Fixed-menu SPI |
|---|---:|---:|---:|
| 6.2 Sol + 6.2 Astra, API | 4.98 | 0.96 | 2.346 |
| Same, plus 6.3 Astra, API | 4.98 | 0.96 | 2.351 |
| 6.2 Sol + 6.2 Astra, Plus | 50.64 | 9.82 | 23.829 |
| Same, plus 6.3 Astra, Plus | 94.04 | 18.03 | 48.033 |
| All direct API routes | 17.86 | 2.67 | 9.681 |
| All direct API routes, two modes | 17.86 | 2.67 | 9.678 |
| Verified open weights, direct API | 4.74 | 0.44 | 2.139 |
| Verified open weights, all channels | 55.68 | 4.43 | 22.131 |
| Legacy, direct API | 3.47 | 0.52 | 1.667 |
| Legacy, all channels | 40.04 | 3.93 | 19.236 |

Here “all channels” means current USD subscriptions plus direct API. The
API denominator includes the ledger's explicitly marked pricing proxies.
The open slice means weights classified as open, not necessarily a specific
software license. Legacy means older models with a live API price, distinct
from archived quotes. The eligible models are materialized in
[scenarios.json](../../results/portfolio/scenarios.json). In the full API menu,
Muse Ember 1.1 Max and GPT-6.3 Astra XHigh together preserve over 99.9% of
the integrated value. In the open-weight API slice the highest throughput
comes from MiMo V2.6 Flash Reasoning; pricing a failure at one success
instead chooses DeepSeek V4.1 Flash 1214 Max. The SPI menu also retains
Kimi K3.1 Pro Max for the most expensive failures. The best open-weight
subscription pair for SPI is OpenCode Go + Command Code GOAT at these
off-peak rates. The throughput objective instead selects OpenCode Go +
OpenDesign Go for Hy4 Flash High. This comparison assumes access to the
quoted workspace in the latter offer. For a single
subscription overall, Plus alone wins the USD 20 example. Under the
[ECB Dec 16 reference-rate scenario](https://www.ecb.europa.eu/stats/policy_and_exchange_rates/euro_reference_exchange_rates/html/index.en.html),
$1.0704/7.1843$ USD per CNY, both USD 20 winners persist when compatible
Chinese offers are also accessible. The `xcurrency` cases assume regional
eligibility; currency conversion itself confers no eligibility.

**AA terminal + science, 60:40 by incoming jobs.** Here USD 50/month buys
at most two subscriptions with at most one tier per brand, and each class
must individually reach 60%. The frontiers reveal different choices than
the single-panel ranking:

| Allowed channels | Max passes/week | Net/week | Fixed-menu SPI |
|---|---:|---:|---:|
| API only | 6.32 | 2.35 | 3.897 |
| Subscriptions only | 62.57 | 26.72 | 39.338 |
| Both | 67.52 | 28.36 | 42.318 |
| Both, at most two models and four modes | 62.73 | 27.15 | 39.291 |

The compact deployment buys Plus and Google AI Pro for USD 39.99 and leaves
up to USD 10.01 to pay per API start. It uses GPT-6.3 Astra and Gemini 4
Neon. Maximizing passes sends 62.73 terminal and 41.82 science jobs per
week (104.55 starts total); both classes average 60%. This small menu retains
92.85% of the unconstrained-model SPI. The best integrated menu is a different
decision from maximizing a particular realized throughput. Outside these
chosen class shares and common success values, the comparison should be
recomputed with the desired mix.

**Purchasing shape.** `all-120` gives independent access to all distinct
seats, including multiple tiers of a provider. The optimizer chooses Plus
and Pro 100 in that hypothetical inventory, for 498.14 SPI. The
`all-120-exclusive` case restricts each brand to one tier and instead gives
489.50 via Pro 100, Command Code GOAT and OpenCode Go. The examples describe
what is economically possible given the specified availability, not a way to
combine mutually exclusive consumer entitlements. In the same single-brand
tier regime, the terminal budget frontier has genuine discontinuities:
USD 30 gives 77.05 SPI with Plus and Go; USD 40 gives 115.95 with Go Plus;
USD 100 gives 450.10 with Pro 100. The latter uses an extrapolated allowance,
so the large modeled jump is particularly sensitive to that calibration.
The [tier uncertainty analysis](robust-purchase.md) measures the additional
loss needed to change the purchase, under the narrower personal-seat menu.

## Reproduction and performance

```powershell
uv run python -c "from pathlib import Path; from reprod_lab.research.portfolios import run; run(Path('data'),Path('results/portfolio'))"
uv run pytest -q tests/planning/test_portfolio.py
```

Tests cover a counterexample to price-dependent purchasing, a matched
multi-panel floor, shared subcaps, sunk fees, numeric cutoffs,
independent enumeration of all allowed two-mode deployments on random
mixed ledgers, direct comparison of budget bands with the optimizer, and
the real GPT-6.2 Sol + Astra example. In the December 17 measurement on
Windows 11 x86-64, Python 3.14.7, an in-memory terminal sample of 3,109
routes (186 API, 56 subscription plans) gave 203 SPI intervals. Five
independent constructions of all those intervals took a median 50 ms,
including assembly of the per-plan spectra. Across 13 budget probes
(USD 1, 10, 15, 20, 30, 39.99, 40, 50, 99.99, 100, 120, 200, 500) and
the three objectives, the largest absolute discrepancy from separate
fixed-budget solves was $3.42\times10^{-13}$ or less.

With the same in-memory source snapshot, median of three solves:

| Specification | Eligible routes | Passes optimization | SPI optimization | SPI upper-bound solves |
|---|---:|---:|---:|---:|
| `all-exclusive` | 1,376 | 24 ms | 33 ms | 1 (knapsack) |
| `all-120-exclusive` | 2,398 | 31 ms | 73 ms | 1 (knapsack) |
| `mixed-compact` | 3,366 | 611 ms | 2.31 s | 3 |
| `three-panels` | 6,629 | 2.83 s | 3.98 s | 3 |

Timings exclude market ingestion and writing files. Solver time depends on
relative prices, coupling constraints, degeneracy and catalog size rather
than route count alone. Use the realized gap in each run for numerical
accuracy, and compare alternative calibrations for deployment uncertainty.
