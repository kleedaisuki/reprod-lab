# Choosing access before observing tier-specific subsidies

2026-12-17 · Python 3.14.7 · [solver](../../src/reprod_lab/planning/robust_purchase.py) · [independent enumeration](../../tests/planning/test_robust_purchase.py) · [portfolios](../../results/tiers/purchases.csv) · [SKU thresholds](../../results/tiers/purchases_switches.csv).

A higher tier can move the relative costs of reasoning settings and models,
even within one shared pool. The [tier scenarios](../../results/tiers/scenarios.csv)
reprice affected rows and rebuild each complete menu. The purchase decision
sees those alternative schedules; it never multiplies a menu score by the
result of a probe on a single setting. Select one recurring tier per family
before observing the actual calibration, then dispatch against that
calibration's SPI curve. This is uncertainty about *billing*, separate from
[uncertainty about workload](robust-menu.md).

By default, `purchase` prices just the requested panel in memory using
the data installed with the wheel (or the global `--data DIR` override).
This works from an empty directory and writes only the JSON result to
standard output. To replay a specific publication, pass `--results DIR`
where `DIR` is the same parent supplied to `market --output`.

```powershell
uv run reprod-lab purchase --panel terminal --budget 200
uv run reprod-lab purchase --panel terminal --budget 200 --policy stress
uv run reprod-lab purchase --panel science --budget 40 --family ChatGPT --family Claude --family "Google AI"
uv run reprod-lab market --output results
uv run reprod-lab purchase --results results --panel terminal --budget 200
```

## Evidence and scope

The standard market consists of personal USD seats, standard recurring fees,
core allowances, no extra grants, and one shared direct-API cash balance.
API value per monthly dollar is weekly SPI divided by the monthly reference
spend in [the API menu](../../results/market/plans.csv). Select a binary
workload with a positive direct-API alternative. Fixed model eligibility,
common labor limits and per-class quality targets belong in the
[constrained planner](portfolio.md); the additivity here assumes independent
seats and unrestricted dispatch inside a purchased menu.

- `calibrated`: the base schedule plus alternative client measurements or
  fits, including [OpenAI](../tiers/tier-openai.md) cache-heavy and Low-only cases,
  [Claude](../tiers/tier-claude.md) matched Wokey weeks and interactive residual,
  [Google](../tiers/tier-google.md) ModelDial, fitted quantiles and Hydrogen, and
  [Kilo](../tiers/tier-aggregators.md) live-price sensitivity. Different sources
  retain their client, date and transfer assumptions. These are scenario
  alternatives, not statistical confidence limits.
- `stress` also includes the staff multiplier, applying a
  [Low input probe](https://github.com/openai/codex/issues/67942) to all
  efforts, Fable-specific transfer, Google's advertised ratios, peak rates,
  GitHub base-only capacity and Command/GLM list-rate reversions. Keep
  introductory offers, prepayments, welcome credits, expired promotions,
  CNY market access and team entitlements outside the default comparison.
- A family selects one entire schedule including its unchanged tiers.
  Several simultaneous tier readings stay together. The same label in
  two independent families can be selected separately: a conservative
  product set, e.g. different providers' workloads can hit different peaks.
  Equal schedules on affordable options collapse. Missing scenarios leave
  a plan at base; this is a modeling assumption, not measured certainty.
- `scope=three` admits only ChatGPT, Claude and Google AI subscriptions;
  `personal` admits all eligible personal plans. Both use the same unrestricted
  API residual. The optional `include_teams` switch assumes access to the
  quoted units; team or workspace pricing is a different purchase scope.

## Three decisions and a separation oracle

Let $B$ be the monthly budget, $\eta$ the API value per dollar, $A=B\eta$,
and $g_{jks}=I_{jks}-\eta f_{jk}$ the incremental weekly value of buying
tier $k$ of family $j$ in local regime $s$ at fee $f_{jk}$. Include a
zero-fee skip with zero gain. For an affordable fixed cart $y$ and a world
$s$, $V_s(y)=A+\sum_j g_{j,y_j,s_j}$ and $O_s=\max_z V_s(z)$.

1. **Nominal** maximizes $V_{base}$.
2. **Maximin** maximizes $\min_s V_s(y)$, equal to a grouped knapsack with
   each tier's local minimum gain. This protects absolute weekly volume.
3. **Robust** maximizes $\min_s V_s(y)/O_s$ — equivalently minimizes the
   worst relative regret. A score of one means the same purchase wins every
   world, even when its absolute capacity varies substantially.

To test a candidate fraction $\rho$, maximize the violation
$\rho O_s-V_s(y)$ over all worlds. The rival's budget is the only
cross-family coupling:

$$
 (\rho-1)A + \max_{z:\sum f_{j,z_j}\le B}
 \sum_j \max_{s_j}\{\rho g_{j,z_j,s_j}-g_{j,y_j,s_j}\}.
$$

One grouped knapsack therefore recovers a violating world without expanding
the product. The rival's skip action still pays the local subtraction. Solve
the ordinary oracle in that world and update $\rho=V_s(y)/O_s$. Starting
at the base ratio, each strict update decreases through a finite set of
ratios. This is a finite [Dinkelbach iteration](https://doi.org/10.1287/mnsc.13.7.492);
compare [relative regret under interval data](https://www.sciencedirect.com/science/article/pii/S157252860500040X).

The outer master reveals worlds only as needed. Its optimum on a subset of
worlds upper-bounds attainable retention; the assessed incumbent gives a
lower bound. To solve the master exactly, branch by family. At each prefix,
relax the requirement of one common completion: optimize the suffix for each
revealed world separately using precomputed fee/gain Pareto chains. The
smallest resulting ratio bounds every common completion. Prune against the
incumbent, breaking retention ties by baseline performance. The procedure
stops when the bounds agree (numerical tolerance $10^{-10}$). Knapsack fees
are in cents; residual API cash retains the original dollar precision. Worst
case exponential behavior remains possible. The tests independently expand
every feasible purchase and joint scenario for two restricted real markets
and a hand-priced example. The published 848 comparisons required at most
three revealed worlds per master. Of 256 personal-market calibrated
comparisons, 246 nominal purchases stayed optimal in every covered world;
only one saw a strictly better worst-case retention ratio from switching.
The broader stress set changed that latter count to 39. The panel and budget
grid defines these frequencies; they are descriptive counts, not probabilities.

## What changes the actual purchase?

For a chosen or prospective SKU $k$, recompute the best portfolio including
it ($P_k$) and the best portfolio excluding it ($E_k$), with every other
family and the API residual reoptimized. As only this tier's SPI moves,
all including portfolios shift equally. The critical score is exactly
$I_k+E_k-P_k$. Divide by $I_k$ for a critical multiplier: transferring
that to quota assumes proportional debits across all settings of the SKU.
By contrast, `joint_min_margin` and `joint_max_margin` move the **entire**
family through each calibrated scenario. A positive margin means enforcing
this purchase beats every alternative under that schedule.

| Terminal-Bench 4.1 (AA), personal USD | Base SPI | Critical SPI | Critical fraction |
|---|---:|---:|---:|
| $20, Plus | 48.03 | 39.39 | 82.01% |
| $100, Pro 100 | 450.10 | 194.01 | 43.10% |
| $200, Pro 200 | 900.20 | 610.12 | 67.78% |

At $200 the lowest calibrated Pro 200 value is 629.86 and its purchase
remains optimal throughout the 75 distinct covered worlds. The smallest margin under
a joint repricing of the ChatGPT family is 11.05. In the broader stress
set its guaranteed value falls to 564.17; the best absolute floor is 609.45
using Pro 100, Command Code GOAT, Kilo Pass Pro and OpenCode Go Plus with
$1 left for API calls. The best **relative** defense across the 1,800
stress worlds still picks Pro 200,
retaining 92.22% or more of an informed purchaser's value. This reversal
relies on extrapolating beyond the measured Low setting.

On the science panel at $40 with the three leading vendors, buying Plus
and Google AI Pro retains 98.47% of informed value. Plus and Claude Pro
slightly improve the *absolute* floor (42.71 vs 42.53) but retain only
97.20% in their most adverse relative case. This is why the CSV separates
`minimum_world` from `witness`: an oracle's advantage and a customer's
absolute shortage can peak under different calibrations.

Rebuild after regenerating the tier and market ledgers from the same
snapshot:

```python
from pathlib import Path
from typing import Any
from reprod_lab.planning.robust_purchase import choose, run

market: Path = Path("results/market")
tiers: Path = Path("results/tiers")
run(market, tiers)
published: dict[str, Any] = choose(market, tiers, panel="terminal", budget=200, policy="stress")
assert published == choose(Path("data"), panel="terminal", budget=200, policy="stress")
```
