# One menu for an unknown mix of workloads

2026-12-17 · Python 3.14.7 · [optimizer](../../src/reprod_lab/planning/robust_menu.py) · [tests](../../tests/planning/test_robust_menu.py) · [menus](../../results/robust/menus.csv) · [panel witnesses](../../results/robust/panels.csv) · [coverage](../../results/robust/coverage.csv)

**Decision:** choose at most $k$ distinct models, families or providers once.
A backlog is always available. At execution time both the workflow and the
value of a failure are known, so dispatch may use any measured mode of a
selected group on that panel. The score asks **how much of each panel's
own full-menu SPI survives compression**. It compares choices on one
billing contract, not the absolute power of different subscriptions.

## 1. Normalize within each workload before comparing workloads

Let $j$ be a benchmark panel, $G$ its union of candidate groups across
workloads, and $M\subseteq G$ the shared shortlist. A quote has pass
probability $p_i$ and per-start debit $d_i$ as a fraction of a sustainable
period. At break-even price $t$ the best value from group $g$ is
$u_{jg}(t)=\max_{i\in(j,g)}[(p_i-t)/d_i]_+$. Under a common limiting pool,

$$
I_j(M)=\frac{2}{(1-b_j)^2}\int_{b_j}^1\max_{g\in M}u_{jg}(t)\,dt,
\qquad r_j(M)=\frac{I_j(M)}{I_j(G)}.
$$

The [SPI derivation](../theory/saturation.md) supplies the choice of price weighting.
The reference is the whole observed menu on the **same panel, channel and
plan**, before exclusions or eligibility filters. Per-panel changes of
cost units cancel out. A numerical average of engineering tickets and
document answers would depend on arbitrary units. The dimensionless $r_j$
does not. A model slot includes all its observed effort settings; family
and provider slots can include multiple models. Those are different
constraints.

**Missing data.** Under `available` an absent quote offers no dispatch
choice on that panel; if the entire shortlist is absent, observed
retention is zero there. Under `complete` a group must be represented on
every requested panel to be eligible. A measured zero pass rate is an
observation. The `unmeasured` column separates missing groups from measured
failures. A panel lacking a positive full-menu denominator is reported as
unsupported, as is a menu with crossed limiting resources. The ratios are
conditional on the observed opportunity set: availability of new quotes
can change the denominator as well as the best shortlist.

## 2. Two meanings of workload proportions

For $w\ge0$, $\sum_jw_j=1$, and stated lower and upper bounds on each
weight, choose one menu maximizing the minimum over feasible $w$:

| Aggregation | Objective for a given mix | What $w$ counts |
|---|---|---|
| `mean` | $\sum_j w_j r_j$ | Time shares of environments, valuing each at its fraction of local opportunity. |
| `balanced` | $1/\sum_j w_j/r_j$ | Desired shares of a work bundle in *full-menu reference production time*. |

For the second row, producing the amount that the full menu produces in
$w_j$ reference periods now takes $w_j/r_j$ periods. A positive share with
zero retention makes this bundle infeasible and gives score zero. Ignore
zero-weight terms. This is a question about standardized value and
separable periods. The [portfolio solver](../../src/reprod_lab/planning/portfolio.py)
addresses specified **raw task proportions** and joint resource constraints.

Both adversaries start at the lower bounds, then fill panels in order of
increasing retention up to their upper bounds until total weight is one.
Moving mass from a higher-retention to a lower-retention panel weakly
decreases the first objective and increases the denominator of the second.
The simultaneous endpoint construction therefore solves both exactly.
Without further information both reduce to **minimum panel retention**.
Equal weights are lower and upper bounds fixed at $1/J$. The bounded
study uses 10%–50% on every panel; these are illustrative ranges, not
estimated frequencies.

## 3. What the market snapshot shows

The unanchored `api` comparison uses the [market ledger](../../results/market/rows.csv)
of measured panels repriced under the direct-API scenario, including
the stated price proxies. The [AA terminal](https://artificialanalysis.ai/evaluations/terminalbench-4-1),
[science](https://artificialanalysis.ai/evaluations/terminal-bench-science)
and [document](https://artificialanalysis.ai/evaluations/gdp-pdf) panels
form `aa3`. Adding [Zapier workflows](https://zapier.com/benchmarks)
gives `work4`. Adding HLE-Diamond and CritPt to `work4` gives `domain6`.
The table reports the worst retention under arbitrary weights and observed
availability. Each cell optimizes one menu **jointly** for its columns of
work, not one menu per benchmark.

| Model slots | AA3 | Work4 | Domain6 | Work4 choice |
|---:|---:|---:|---:|---|
| 1 | 65.28% | 8.18% | 8.18% | GPT-6.1 Terra |
| 2 | 98.85% | 65.29% | 65.29% | GPT-6 Luna, Muse Ember 1.1 |
| 3 | 99.74% | 88.62% | 81.71% | Luna, Ember, GPT-6.3 Astra |
| 4 | 99.99% | 94.45% | 93.60% | Luna, Ember, GPT-6.2 Sol, Gemini 4 Hydrogen |
| 5 | 99.99% | 98.87% | 98.87% | Luna, Ember, Sol, Terra, Gemini 4 Neon |

**Why the answer moves.** On AA3 the best pair is Sol and Ember.
Adding automation changes the pair to Luna and Ember. Its four retentions
are 99.71% on terminal, 65.29% on science, 99.69% on documents and
76.31% on automation. Equal time yields 85.25%; equal reference production
yields 82.51%. Allowing any 10%–50% mix gives 75.48% and 73.56%,
respectively. Requiring every model to have measurements on every board
retains just 22.52% in the worst case for the best eligible pair. These
are decisions under different evidence requirements, not proof of how a
missing model would perform on that task. Two *family* slots, GPT-6 and
Muse Ember, preserve 97.01% even on Domain6; the family slot buys access
to several individually named releases.

**Re-optimize the whole shortlist.** On the ChatGPT Plus subscription
at Work4, the strongest singleton by the worst-case criterion is GPT-6.1
Sol (24.59%). Adding one model to that singleton only reaches 25.05%.
The optimal pair instead chooses GPT-6 Luna and GPT-6.3 Astra, reaching
99.25% (the document panel binds). Both are measured on all four panels.
Astra supplies the terminal and science frontiers; Luna contributes to
documents and automation. The best third slot brings 6.1 Sol back. This
is a direct example of optimal menus failing to nest.

**A retention score compares a seat to itself.** On Work4, the best
two-model compression retains 100% of Claude Pro's two-model offering,
99.996% of Google AI Pro using Hydrogen and Neon, and 91.13% of OpenCode
Go using Kimi K3.1 Pro and Ember. The first is automatic with two model
slots. Compare actual `full_spi` and `selected_spi` only within a panel.
Check [OpenCode eligibility](../pricing/opencode-evidence.md) and [API transfer
assumptions](../pricing/api-challengers.md) before turning the result into a
deployment.

The additional `harness6` suite uses Work4 plus native and Vals terminal
measurements to test implementation dependence. It reuses terminal tasks,
so an equal-panel mix would give terminal work extra weight. `choice6`
uses Work4 plus GPQA Diamond and MMMU Pro. Its `chance=1` scenario
subtracts the respective 25% and 10% guessing rates on those panels,
retaining zero elsewhere. A separate Work4 sensitivity uses the same
20% reference on every panel. Neither adjustment changes the price scale.

**Inverse decision.** How many model integrations preserve at least 95%
on each Work4 panel? By monotonicity, the first qualifying slot budget
is minimal. It is two on ChatGPT Plus, ChatGPT Pro 100, Claude Pro and
Google AI Pro; three on OpenCode Go and GitHub Copilot Pro+; five on
the direct API and Command Code Pro; and six on Kilo Pass Starter, Pro
and Expert. The direct-API four-model optimum already preserves 94.45%,
so changing the requirement to 94% saves one integration.

The [panel breakdown](../../results/robust/panels.csv) shows why the
Kilo result differs. Its five-model optimum includes Inkling 2 Mini
on documents and binds at 94.45% on automation. The six-slot solve
below retains Inkling, GPT-6 Luna, GPT-6.2 Sol and Muse Ember 1.1,
replacing Gemini 4 Hydrogen with GPT-6.1 Terra and Gemini 4 Neon.
That reaches 98.87% on the weakest panel for all three Kilo tiers.
Command Code Pro instead moves from 82.28% at four slots to 98.85%
at five with DeepSeek V4.1 Flash 1214, GPT-6 Luna, GPT-6.2 Sol,
Kimi K3.1 Pro and Muse Ember 1.1. These are thresholds on recorded
opportunities; sampling error in the benchmark rows is a separate
sensitivity.

## 4. Exact search: why it is tractable here

**Dominance first.** For two group envelopes $A,B$, it suffices to check
$A\ge B$ at the endpoints and switching prices of $A$: $A-B$ is concave
between those switches. A group can replace another if it dominates it
at every price in every panel. Apply exclusions and complete-case filters
before deciding which replacements are legal. Keep required groups.
Using *only* full-menu winners would be incorrect: two specialists with
retention vectors $(1,0),(0,1)$ dominate a generalist $(0.6,0.6)$ on
their respective panels, yet only the generalist attains positive worst
retention for $k=1$.

**An exact shared integration grid.** After this reduction, for each
panel take $b_j$, 1, all remaining hit rates above $b_j$, and every
pairwise line intersection inside the interval with both lines positive.
For *every subset*, the maximizing line is constant in identity between
successive prices, up to exact ties. Trapezoidal quadrature is exact on
each such segment. Including the two endpoint half-weights gives
nonnegative coefficients $a_{jg\ell}$ for which

$$
r_j(M)=\sum_\ell\max_{g\in M}a_{jg\ell}.
$$

Each coefficient is the group value at event $\ell$ times its adjacent
interval widths divided by $(1-b_j)^2 I_j(G)$. The solver normalizes by
the original full menu using the independent spectrum representation.
There is no discretization step size or smoothed price interpolation.

**Branch and bound.** Each panel's retention has diminishing returns:
adding a group raises a pointwise maximum less when it starts higher.
The worst across panels need not have this property. Search all remaining
choices in a dynamically ordered suffix, evaluating the greedy prefix
first. Given selected $M$, chosen child $i$ and $h$ further slots, bound
each panel's descendant values by the smaller of:

1. retention using the child and **all** remaining groups $R$;
2. $r_j(M+i)$ plus the largest $h$ values of $r_j(M+g)-r_j(M)$ for
   $g\in R$.

The second bound permits different best additions on different panels.
Both objectives are coordinatewise monotone, so applying the same weight
adversary to the componentwise bound is safe. Break equal objectives by
the unweighted arithmetic mean; the comparison tolerance is $10^{-12}$.
The reported greedy control uses the same secondary rule and legal groups.
`evaluated` counts partial menus scored, including the required root.

With $n_j$ retained rows per panel the event count is $O(\sum_j n_j^2)$
and the dense matrix has one row per surviving group. Worst-case search
is combinatorial: assigning a unit-capacity row to each covered panel of
a group turns full worst-case retention into set cover. Unlike an
approximation that relaxes the slot budget, this solver enforces $k$.
See [Krause et al.](https://www.jmlr.org/papers/v9/krause08b.html) for
robust submodular selection, [Nemhauser et al.](https://doi.org/10.1007/BF01588971)
for marginal greedy on an ordinary monotone submodular objective, and
[the single-panel study](sparse-spi.md) for the faster tier-specific path
algorithm.

## 5. Reproduce or supply another ledger

The CLI can read the packaged market in memory or a previously exported
CSV specified by `--rows`. The first three commands use Work4; the third
extends the five-slot export for the 95% threshold calculation:

```powershell
uv run reprod-lab robust --k 3
uv run reprod-lab robust --k 2 --channel subscription --plan "ChatGPT Plus"
uv run reprod-lab robust --rows results/market/rows.csv --channel subscription --plan "Kilo Pass Starter" --k 6
uv run reprod-lab robust --k 2 --group-by family --chance --aggregation balanced --lower gpqa=0.1 --upper mmmu=0.6 --panel terminal --panel science --panel documents --panel automation --panel gpqa --panel mmmu
```

```python
from pathlib import Path
from reprod_lab.planning.robust_menu import DEFAULT_PANELS, Result, choose, run

source: Path = Path("results/market/rows.csv")
case: Result = choose(
    source, channel="api", plan="API", panels=DEFAULT_PANELS, k=2,
    aggregation="balanced", lower=dict.fromkeys(DEFAULT_PANELS, 0.1),
    upper=dict.fromkeys(DEFAULT_PANELS, 0.5),
)
print(case.selected, case.score, case.adversary)
run(source, Path("results/robust"))
```

`choose` also accepts an iterable of market row mappings, including
`Listing.record()`. `required` consumes slots, `excluded` removes options,
and `missing="complete"` applies to the selected grouping key. All three
preserve the original denominator. `group_by` is `model`, `family` or
`provider`. An unclassified provider is represented separately for each model.
For partial-credit panels explicitly set `metric="partial"`; the reward then
means the board's bounded credit, with no interpretation as a binary pass.
Uniform `baseline` and `chance=True` are alternative conventions.

The study exports five slot budgets for the main API, board, archive and
hosted ledgers where comparable, and Work4 for active subscriptions.
The broader suites include selected subscription checks. Coverage
diagnostics identify missing references and crossed binding pools. A
Claude plan with an active model subcap, for example, needs the joint
resource method.

**Validation.** The tests compare exact search with exhaustive subset
enumeration using `Spectrum.moment` for the integral and an independent
linear program for the adversarial weights. They include scaling,
non-nesting, missing and measured-zero rows, per-panel chance,
required/excluded alternatives and infeasible weights. A separate
development sweep with seed 11672 checked 144 four-panel cases against
4,566 subsets at three weight regimes and two aggregation rules;
maximum absolute score discrepancy was $6.7\times10^{-16}$. On an
expanded six-panel market prototype with 150 models, evaluating $k=1$
through 5 from memory took 7.70 seconds with all pairwise intersections
built before dominance versus 0.20 seconds using within-group knots
first (single runs, same Windows Python environment, same optima). The
latter retained 26 candidate models. This is a solver measurement, not a
claim about model inference speed.
