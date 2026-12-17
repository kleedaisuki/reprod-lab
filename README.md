# reprod-lab · How much work does a subscription buy?

**Start with the [offline readers](results/index.html)** · [Research map](docs/README.md) · [Data and provenance](data/README.md) · [Snapshot inventory](results/market/manifest.json)

**Paper** · [What Does an AI Subscription Buy? Mathematical Principles of Model Selection](results/paper/principles.pdf)
· [Editable ACM source](results/paper/acmart-source.zip)
· [Evidence Companion](results/paper/evidence.zip)
· [Reproduction Kit](results/paper/replication.zip)

**2026-12-17.** Compare a continuously busy subscription with direct API
spend, hosted endpoints and earlier offers. Measure attempts, passes and
reliability-adjusted capacity separately. The frozen market has **45 panels,
5,506 evaluated settings, 78 current subscription products** and 22 retired
offers. [Coverage](results/market/coverage.csv) records the gaps: 4,870 settings
have a defensible price in at least one ledger. The two partial-credit panels
count score equivalents; binary panels count successful tasks.

| Decision | Open locally in a browser | Read the experiment |
|---|---|---|
| Which models and efforts benefit from a subscription? | [Price atlas](results/market/atlas.html) | [Price and access channels](docs/experiments/market-results.md) |
| Upgrade or keep the lower tier and spend the difference on API calls? | [Tier comparison](results/tiers/index.html) | [Economics of the upgrade](docs/tiers/economics.md) |
| What should I buy under a monthly cap? | [Budget and dispatch](results/portfolio/chooser.html) | [Constrained planning](docs/planning/portfolio.md) · [Uncertain quotas](docs/planning/robust-purchase.md) |
| Which purchase meets my required pass rate? | [Quality frontier](results/portfolio/chooser.html#quality?panel=terminal&budget=40&floor=60) · [Print decision card](results/portfolio/decision-card.pdf) | [Fixed vs rotating seats](docs/planning/quality.md) |
| Will a winner on one board transfer to another? | [Cross-board rankings](results/properties/index.html) | [Controlled comparisons](docs/experiments/spi-properties.md) |
| Which small set handles a changing workload? | [Robust menu explorer](results/robust/chooser.html) | [Guarantees and alternatives](docs/planning/robust-menu.md) |
| How do I read another leaderboard? | [Calculator](results/calculator.html) · [Desk card](results/saturation-card.pdf) | [Derivation](docs/theory/saturation.md) · [Transfer across boards](docs/experiments/spi-properties.md) |

The Chinese readers are self-contained files. Open a local checkout to use them.
The [original calculator and experiments](docs/experiments/baseline-guide.md)
retain their 29-plan population for reproducibility.

## Reading a row

Let $p$ be the pass fraction, $c$ the mean charge over **all** attempts and
$B$ the sustainable weekly allowance on the **same meter**. With fresh work
always available, attempts are $N=B/c$, expected passes are $Np$, and
single-setting SPI (saturated productivity index) is $Np^2$. For a shared
pool, draw the increasing upper concave envelope of $(c/B,p)$ including the
origin and sum $(\Delta p)^2/\Delta(c/B)$. Each segment contributes its own
marginal yield. Shared quotas are spent once.

SPI averages the best net outcome over a reference range of admission costs.
If a minimum quality or a failure loss is known, optimize that operating point
directly. Compare the same task distribution, harness and scoring convention.
`spi20` expresses weekly SPI at a USD 20 monthly spending rate, useful for
efficiency. Purchase decisions use integer subscriptions at their actual fees.
[Billing assumptions and evidence](docs/README.md#prices-and-meters) distinguish
receipts, calibrated projections, proxies and historical records.

**A decision that changes with the objective.** On AA Terminal-Bench 4.1
at USD 40/month, the highest SPI among personal USD purchases belongs to
OpenCode Go Plus. If the admitted tasks must average at least 60% success,
that purchase delivers an estimated 7.33 passes/week. Optimizing the purchase
for this target gives **71.83** with ChatGPT Plus, Google AI Pro and one cent
of API cash. A third purchase, ChatGPT Plus, Command Code GOAT and
OpenCode Go, guarantees 64.40% of the best output at every attainable
quality floor. All three choose from the same market and optimize dispatch
after purchase. [Compare the 42 budget and workload cases](results/portfolio/quality_summary.csv).

## Run locally

[uv](https://docs.astral.sh/uv/), Python 3.14. The package includes the input
snapshots. Calculations run offline.

```powershell
uv sync --locked
uv run reprod-lab --version
uv run reprod-lab read --row Low 50% 1 100 --row High 90% 3 100 --bands
uv run reprod-lab prices --panel terminal --channel api --weights open --by effort --limit 8
uv run reprod-lab price-gap "GPT-6.3 Astra" "GPT-6.2 Sol" --plan "ChatGPT Plus"
uv run reprod-lab pick --plan "ChatGPT Plus" --model "GPT-6.2 Sol" --model "GPT-6.2 Astra" --max-rows 2 --criterion uniform
uv run reprod-lab robust --panel terminal --panel science --panel documents --panel automation --channel subscription --plan "ChatGPT Plus" --k 2
uv run reprod-lab purchase --budget 100
uv run reprod-lab quality --panel terminal --budget 40 --floor 60%
uv run reprod-lab quality --panel terminal --budget 20 --floor 67% --rotation
uv run reprod-lab plan results/portfolio/examples/mixed-compact-passes.json
```

Use `--help` on any command. Set `--data DIR` before the command to read
another snapshot. The [examples](results/portfolio/examples/) are editable
purchase and routing contracts. For an account ledger or a finite backlog,
see [observed, weekly and compare](docs/experiments/baseline-guide.md).
With `quality`, omit `--floor` for the whole purchase frontier. Use
`--rotation` only when the quality target pools work across renewals.
`--realization 90%` scales success probabilities at fixed debits;
`--usd-per-cny 0.15` adds yuan-denominated seats at an illustrative
exchange rate. Supply your own eligible plans via repeated `--plan` flags.

## Read or reproduce the paper

The [paper](results/paper/principles.pdf) presents the production model,
proofs, empirical study and record of discovery in one document. Start with
Figure 1 for the purchase, Figures 3–5 for the mathematics, and the linked
appendix guide for the proofs and numerical atlas.

* To follow a price back to its source, extract the
  [Evidence Companion](results/paper/evidence.zip) and open `index.html`.
  Its browser calculator rederives each menu from the raw debits.
* To rebuild the table fragments, figures and numerical results from the
  observations, extract the [Reproduction Kit](results/paper/replication.zip).
  Run `uv run --locked python run.py` there. The optional `--lean` checks
  the [formal certificate](paper/checks/README.md).
* To typeset the paper independently, extract the
  [source archive](results/paper/acmart-source.zip) and run
  `latexmk -pdf main.tex`. The [manuscript guide](paper/README.md) includes
  a manual recipe. In this repository, `uv run python scripts/publication/paper.py`
  builds the PDF and source archive. The sibling `evidence.py` and
  `replication.py` assemble the two numerical supplements.

## Reproduce the market and readers

```powershell
uv run reprod-lab market --studies
uv run reprod-lab study --seed 117
uv run pytest -q
uv run ruff check src scripts tests
uv run ruff format --check src scripts tests
uv build
```

`market --studies` rebuilds the market, tier, property, robust-menu and
portfolio tables and readers. Use `--output DIR` to keep these together
in a separate folder; `--jobs 1` runs the [parallel pipeline](docs/experiments/publication.md)
serially. `study` rebuilds the [baseline](results/baseline/)
and calculator. The [research map](docs/README.md) links each method to its
source package and output. The [input map](data/README.md) identifies source
extractors, permissions and pricing dates. Rebuild the figures and the two
desk cards with the [publication tools](scripts/publication/) on Windows.

The 0.2.0 wheel contains the source snapshots and templates. Install with
`uv tool install dist/reprod_lab-0.2.0-py3-none-any.whl` after building.
The source archive ships the inputs and regenerates the market study on
demand during the reader and purchase checks.
