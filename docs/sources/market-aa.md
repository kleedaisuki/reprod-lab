# Full-effort AA market panel and a same-task verifier comparison

2026-12-17 · reprod-lab 0.1.0 · Python 3.14.7 · Windows x64 · recorded USD per start.
[Original observation contract](leaderboards.md) · [new extractor](../../scripts/sources/fetch_market_aa.py) ·
[replication checks](../../tests/market/test_market_aa.py) · [component definitions](../../data/market/aa/aa_panels.csv) ·
[public source digests](../../data/market/aa/aa_sources.csv).

## Result: high rank stability can hide a change at the optimum

[Terminal-Bench 4.1](https://artificialanalysis.ai/evaluations/terminalbench-4-1)
retains [4.0](https://artificialanalysis.ai/evaluations/terminalbench-4-0)'s
66 tasks while revising the verifiers. Both use mini-swe-agent and three
runs per task. The result is a useful near-controlled comparison of a
grading change. Match AA variant slugs, require the same four token totals
and benchmark dollar cost per start (relative tolerance 1e−8; all retained
token totals are identical). Of 240 common priced variants, 226 qualify,
spanning 123 model releases; 38 retain multiple variations each.
Matching totals do not establish an identical trace, so the interpretation
is conditional on stable generation. Never count the two boards as
independent task samples.

Using the recorded chart spend, apply the [SPI definition](../theory/saturation.md)
per USD, first at a fixed setting, then across each model's retained
menu. Pass fractions rose on 51 variants, fell on 41 and stayed equal on
134. The sum of successes moved from 9,805 to 9,839 over the same 44,748
task attempts. The Spearman correlations are 0.99856 for $p^2/c$ and
0.99853 for integrated model SPI. Yet the ordered set of frontier vertices
changes on nine releases, and the best single row changes on two:
GPT-5.6 Sol Max → High and GPT-6.2 Sol Medium → High.

| GPT-6.2 Sol | 4.0 successes | 4.1 successes | USD/start | 4.0 single-row SPI | 4.1 single-row SPI |
|---|---:|---:|---:|---:|---:|
| Medium | 111/198 | 106/198 | 0.67749 | 0.46389 | 0.42304 |
| High | 116/198 | 115/198 | 0.77057 | 0.44543 | 0.43778 |

Medium is between Low and High on the old upper hull and just below their
chord after the regrade. The full model's SPI moves from 0.51814 to 0.50773.
A policy committed to the old best single row still retains 96.63% of the
new best single-row score. This distinguishes **argmax stability** from
**value stability**. The highest single-row choice and the grade changes
are measured facts about these configurations; a population statement
would require the paired task outcomes. See
`test_regrade_isolates_a_policy_change_at_unchanged_usage` for the match and
reconstruction. The numbers here use the AA cost basis and a common dollar,
rather than the separately requoted API or plan channels.

## Universe and join

The original four AA components contained 86 variants per component,
selected from 23 releases. Calling the public model selector on the
[AA evaluation pages](https://artificialanalysis.ai/evaluations) loads
one public table per benchmark. The historical variant table and model
page give distinct pieces of evidence: task-specific tokens/costs and
the model's displayed rate card. The extractor scans all returned variants,
including retired ones and every available effort. Across the 17 costed
panels, 3,642 observations have a positive component cost, covering 460
distinct configurations of 260 releases. Of these observations 1,392
belong to 139 releases AA flags as open-weight, and 2,084 to 163 releases
AA flags as deprecated. These categories overlap. Open weights do not
establish serving access or a specific open-source license. As of this
snapshot the binary subset has 3,476 priced observations.

| Panel selector | Task unit | Priced variants | Releases | Usage but unpriced |
|---|---|---:|---:|---:|
| `terminal` | Terminal-Bench 4.1 | 264 | 142 | 8 |
| `science` | Terminal-Bench-Science 0.1 | 176 | 82 | 5 |
| `documents` | GDP.pdf, all criteria | 269 | 145 | 50 |
| `frontier` | FrontierCode-AA 2.0, **partial credit** | 166 | 80 | 5 |
| `hle` | HLE-Diamond | 200 | 105 | 31 |
| `critpt` | CritPt v2 Hard | 169 | 82 | 4 |
| `tb21` | Terminal-Bench 2.1 / Terminus 2 | 162 | 109 | 8 |
| `tb40` | Terminal-Bench 4.0 | 240 | 132 | 8 |
| `tau3` | τ³-Banking | 156 | 106 | 8 |
| `scicode` | SciCode subproblem | 209 | 121 | 44 |
| `ifbench` | IFBench prompt | 243 | 157 | 206 |
| `gpqa` | GPQA Diamond | 323 | 206 | 293 |
| `mmmu` | MMMU-Pro | 242 | 127 | 74 |
| `lcr` | AA-LCR v1.1 | 357 | 200 | 172 |
| `hle_text` | HLE text, current grid | 354 | 192 | 201 |
| `physics` | FrontierPhysics blocking pass | 89 | 37 | 0 |
| `vials` | VIALS-AA single-run average | 23 | 23 | 0 |

Use `(panel, observation_id)` as the primary observation key. Normalize
the display name only after identifying the release and the variant.
The following files are additive inputs to the market analysis; a data
consumer should use either the old or replacement row for a common key.

* [aa.csv](../../data/market/aa/aa.csv): 3,298 additional priced rows.
  [aa_tokens.csv](../../data/market/aa/aa_tokens.csv): all 344 prior AA rows with
  every previously populated field preserved and 273 previously missing
  token splits supplied. The previous study stays reproducible.
* [aa_unpriced.csv](../../data/market/aa/aa_unpriced.csv): 1,117 additional rows
  with usable token counts but blank `api_usd`. This includes rows whose
  chart price is zero. Only a separate, compatible rate card can price them.
  A reconstruction licenses a cost scenario, not an observed upstream bill.
* [aa_models.csv](../../data/market/aa/aa_models.csv): release identity, source
  variant, public metadata, model-page tariffs when available and
  `default_effort` where reported. A missing effort with `isReasoning`
  set is labeled `reasoning`; `none` captures the unlabelled non-reasoning
  alternative. Forty old releases would otherwise collide on the same key.
  The detailed AA variant name retains fallback and reasoning qualifiers.
  `price_write` is supplied only when observed cost per written million
  is consistent across measured evaluations for that variant. A premium
  applied by the board is not automatically a provider fee.
* [aa_coverage.csv](../../data/market/aa/aa_coverage.csv): one disposition per
  public chart row. `headline=1` means the variant is actually shown in
  the default chart on that evaluation. This is distinct from both the
  release slug and the provider's default effort. Example: the 4.1 chart
  selected 6.2 Astra XHigh; the bare release slug names Max.
  Across priced panels 480 defaults agree with the full table, of which
  446 have usable positive costs. The 17 chart payloads contain 5,239
  total rows. The remaining 343 rows without separable usage and 137
  rows off the specified score grid stay visible.
* The same log tracks 1,165 score-only variants from [AIME
  2025](https://artificialanalysis.ai/evaluations/aime-2025),
  [LiveCodeBench](https://artificialanalysis.ai/evaluations/livecodebench),
  [MATH-500](https://artificialanalysis.ai/evaluations/math-500) and
  [MMLU-Pro](https://artificialanalysis.ai/evaluations/mmlu-pro). These
  historical panels supplied neither per-evaluation costs nor token totals.
  Their `no_panel_prices` rows are inventory only.

## Units and applicability

Per-attempt provider-equivalent dollars are `evalCost.total / tasks`.
The extractor checks input count against the sum of ordinary, cache-write
and cache-read tokens. The output count includes reasoning. It independently
checks the fee total against those four monetary components. The same
division by the number of tasks applies to each token class. Repeats are
already averaged. Cross-checking against the per-model breakdown of the
[AA Intelligence Index v5.0.2](https://artificialanalysis.ai/methodology/intelligence-benchmarking)
recovers the exact intended unit in 984 matched cases (164 variants × six
components, relative tolerance 1e−5). The four original panels apply weights
of 10%, 15%, 5% and 15%; HLE-Diamond and CritPt v2 Hard each apply 10%.
For independent, non-index panels the same AA average-run convention is
a transfer assumption. The chart's speed-derived time field is not a
measured agent runtime. It is intentionally excluded from execution-clock
constraints.

* [FrontierPhysics](https://artificialanalysis.ai/evaluations/frontierphysics)
  supplies a separate `passAt1` field (verifier and every blocking criterion).
  [VIALS-AA](https://artificialanalysis.ai/evaluations/vials-aa) supplies
  `averagePassRate` over three runs. Their headlines are respectively a
  partial rating and an all-three consistency score. The panel uses the
  binary fields; [FrontierCode](https://artificialanalysis.ai/evaluations/frontiercode-2-0)
  retains a separate partial-credit label.
* [CritPt v2](https://artificialanalysis.ai/evaluations/critpt-v2) publishes
  both the full and hard-subset charts on one page. Only the 40-problem
  hard subset is used, confirmed against its component cost.
  [SciCode](https://artificialanalysis.ai/evaluations/scicode) is marked
  **under review** by AA. [HLE-Diamond](https://artificialanalysis.ai/evaluations/hle-diamond)
  and [HLE text](https://artificialanalysis.ai/evaluations/humanitys-last-exam)
  are related but use different task populations and prompts.
* Repeats on historic rows without an explicit count indicate the common
  **compatible integer grid**, not proof of the contributing sample size.
  The GPQA grid is compatible with five repeats except GPT-5 Medium (three).
  The public [GPQA](https://artificialanalysis.ai/evaluations/gpqa-diamond)
  and [MMMU](https://artificialanalysis.ai/evaluations/mmmu-pro)
  protocols have four and ten options respectively. When valuing knowledge
  above random guesses, apply the corresponding 25% or 10% baseline before
  a cross-board comparison. Heterogeneous units and guessing opportunities
  make pooling the raw number of solves across boards misleading.
* [aa_archive.csv](../../data/market/aa/aa_archive.csv) gives **sensitivity only**
  for all 48 positive-price observations incompatible with the study grid.
  For 44 older HLE prices the source reports coarse scores from models
  released by May 2025; the published 2,158-question text grid fails to
  reconstruct counts reliably. Show counterfactual divisors 2,000, 2,158
  and 2,500 (the current full set includes images). For four earlier
  [AA-LCR](https://artificialanalysis.ai/evaluations/artificial-analysis-long-context-reasoning)
  quotes, input totals are 2.85M or 5.72M versus about 9.44M in the
  central group. Show divisors 30, 60 and 100 at constant observed cost.
  These test proportional task coverage vs the full chart convention.
  The 30/60 scenarios are hypotheses about usage mass, not measured task
  counts. The relative SPI sensitivity to this divisor is exactly one:
  $H(n)=np^2/C$ for total fee $C$. GPT-5 Medium is on the LCR score grid
  but also has the smaller input total; treat such older point estimates
  as lower-confidence workload transfers.

## Historical price reconstructions

[Historical cards](../../data/api/historical.csv) cover 33 exact published
model names and 34 rows, matching 118 AA observations that carry usage
without a fee. They are an alternate short-context historical-API
valuation, not today's access promise. OpenAI cards link to the original
model documents, e.g. [o3](https://developers.openai.com/api/docs/models/o3).
The original [Claude 2 list](https://www-cdn.anthropic.com/1b1ea2c43d8dd058f6a331a8097e05ea40d626c6/model_pricing_nov2023.pdf)
and [Claude 4 announcement](https://www.anthropic.com/news/claude-4)
are historical prices. For models with no cache terms, a missing discount
maps to the ordinary input rate; those older AA rows carry no reads. The
[Google Cloud tariff](https://cloud.google.com/model-garden/pricing) records
the 3.7 Flash introductory rate before the turn of 2027. The
[November 2025 LiteLLM registry](https://github.com/BerriAI/litellm/blob/a2e3b942dc12547581c3305f2cbc2f745d2c7910/model_prices_and_context_window.json)
distinguishes Gemini Developer API tariffs from Vertex token-equivalent
fields. For April 2025 Gemini 2.5 Flash Preview the output prices for
thinking and non-thinking are separate. Likewise, [Mistral's price
announcement](https://mistral.ai/news/devstral-2-vibe-cli/) distinguishes
the temporary free launch from later list rates. A zero-cost trial period
does not define a sustainable SPI per dollar.

## Reproduction

Run `uv run scripts/sources/fetch_market_aa.py` to fetch the public chart selector
tables, page defaults and release pages; `--offline` uses a populated
`.temp/market-aa` cache. The cache is disposable; the committed CSVs
define the dated study and are sufficient for all downstream calculations.
A digest-indexed page parse avoids repeatedly decoding unchanged pages.
`uv run pytest -q tests/market/test_market_aa.py` checks the archived cost and
token ledger, preserved row identity and regrade comparison from the CSVs
alone. A change to the original 344 observed score/cost pairs requires a
new snapshot rather than overwriting them in place.
