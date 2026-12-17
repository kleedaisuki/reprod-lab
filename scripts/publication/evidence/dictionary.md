# Evidence Companion · Data dictionary

**Snapshot: 17 December 2026.** The experiment models a saturated stream of new jobs.
Prices, included allowances and settings are dated inputs. The Evidence Atlas is an
offline reader of these same data. The separate Reproduction Kit contains the
experimental procedures. CSV is UTF-8, comma-delimited, with a header and standard
double-quoted text. JSON fields inside CSV cells retain brackets and quotes.
Empty cells mean missing or inapplicable. Zero is observed or calculated.

## The join that reproduces a result

1. **Measurement coverage** identifies a setting by *panel, model, effort*. Keep its
   harness, benchmark identifier, source, scoring rule and release attached. More than
   one harness for a release can correspond to separate labels or panels. The
   valid keys below refer to this snapshot, not arbitrary future leaderboards.
2. **Priced settings** adds *channel, plan* to that key. Every repeated price refers to
   the same outcome. Select a channel before summing anything. The full set of keys
   agrees with the positively marked rows in coverage. Some settings have observed
   outcomes and usage yet lack an applicable price.
3. **Model menus** drops effort and optimizes over its eligible settings; **Purchase
   menus** drops the model as well. A menu is a set of choices competing for shared
   capacity, so its score is not the sum of the constituent scores. A plan with
   multiple independent meters uses the joint system of constraints.
4. **Product, model and effort levels** adds a product-family grouping and the
   scope (plan/model/effort); model and effort are empty where the scope has already
   combined them. **Tier evidence** gives the source, period, unit and transfer
   assumptions for independent allowance observations. A billing family differs
   from the model family in the priced ledger.
5. **Optimization outcomes** joins to **Dispatch allocations**, **Achieved workload
   targets** and **Procurement requests** by scenario and objective. Keep a purchased
   product, a billing lane and the underlying model separate. The line labeled API
   spends cash. The claimed-api lane draws only on a product's separate eligible grant.
6. **Quality-optimal purchases** joins to **Fixed and rotating decisions** by panel
   and monthly budget. Its dimensional axes are quality and weeks per start. Adjacent
   pieces may name the same cart but operate it at different settings.
7. **Pooled floor area** uses *scope, panel, channel, plan, model*. The model field
   is blank at plan scope. Each entry matches exactly one Model menus or Purchase
   menus record. The Atlas exposes these values in both menu views; pooling_record
   is the one-based data record in the area ledger, excluding the header.

## Observation and price columns

| Field | Meaning |
| --- | --- |
| panel / harness | Work distribution, scoring version and agent implementation. Panel definitions distinguish repeated job populations. |
| model / effort | Published configuration or explicitly named composite system and its inference setting. An effort name is a label, not a standardized amount of compute. |
| metric / p / reward | In binary panels p is mean acceptance per start; in agents and frontier it is mean normalized credit. Credit yields score equivalents. |
| tasks / repeats | Distinct tasks and planned executions per task. Some archival reports have fewer realized runs; retain the sample in the source row. |
| observation_id / benchmark_id | Link to the release, submission or component observation. Use the panel to disambiguate a reused source key. |
| source_url / detail_url / benchmark_url | Upstream source, supporting detail or benchmark result. Citation Register aggregates references. |
| meter_id / meter_url / calibration | Meter identifier, source reference and transformation from usage to account debit. |
| provider / family / weights / status | Publisher, release family, weight-availability classification and lifecycle or offer status. An open-weight release can still be priced through a hosted provider. |
| fresh_m / write_m / read_m / output_m | Mean millions of newly read, cache-written, cache-read and generated tokens per start. An output reasoning subset is already part of output. |
| fresh / write / read / out | On rate cards: currency per million tokens of each class. Raw probe tables label token counts instead. |
| benchmark_usd_per_attempt / benchmark_cost_basis | Original mean charge in USD over successful and failed starts. Reported, reconstructed and token-only records are distinguished. |
| api_short_usd / api_write_bound_usd | API short-context replay and alternative input/write convention where identifiable. |
| method / api_method / api_status | Basis of the selected charge; method and availability of its API reference. For a seat these can differ. |
| cost_per_attempt / usd_per_attempt | Effective local outlay at full utilization; equivalent USD column is populated for USD-denominated rows. A seat outlay is inferred, not a marginal invoice. |
| currency / monthly_fee | Billing currency and standard recurring price for one offered product. Pay-as-you-go comparisons use USD 20 per month as an intensity. |
| weekly_share_per_start / use | Largest normalized weekly debit of the action; JSON object with the full pool-specific debit vector. The keys describe simultaneous caps. |
| starts / raw_passes | Expected weekly starts and output when a route operates alone. On menus raw_passes is the maximum unconstrained weekly output. |
| cost_per_pass | Effective charge per start divided by the pass fraction, when positive. |
| agent_seconds | Reported or reconstructed execution time when identified. Missing time differs from zero time. |
| *_pp | Meter percentage points on a 0–100 scale. Divide by 100 for a fraction. Shared time intervals require joint treatment. |

**Channel is part of the price.** API uses current first-party pricing, distinguishing
list-price token replay and a benchmark-cost proxy on a matched service. Hosted uses
third-party deployment estimates. Board uses the evaluation's historical economics.
Archive uses historical API rates or proxies. Subscription uses the named current
product and its meter. Retired uses an earlier subscription contract. 'Current'
always means at this snapshot. Some plans are restricted by client, region, account
class or routing policy; the evidence rows specify these conditions.

## Productivity and selection columns

| Field | Meaning |
| --- | --- |
| spi | Weekly perfect-job equivalents. For one route H = N p². For a menu I = 2 times the area under the best attainable positive S − tN over t from 0 to 1. |
| spi20 | Weekly SPI per USD 20 of recurring monthly spend: 20 I / fee. This is a unit comparison; procurement pays for whole seats. |
| spi_per_currency / passes_per_currency | Corresponding week value times W divided by monthly fee; W = 365.2425 / 84 = 4.348125 weeks/month. |
| chance / anchored_spi | Optional panel reference rate and SPI above that reference. Each marginal yield m becomes max(m − chance, 0) / (1 − chance) before squaring. For a single action m = p. |
| choices / models / efforts | Number of constituent routes, number of labels and the available setting names. |
| peak_p / bands | Highest attainable mean acceptance and number of exposed marginal-yield intervals. |
| quality | In the menu ledger, SPI divided by maximal raw passes. In an allocation, passes divided by actual starts. |
| single_pool | A common resource attains every action's largest debit. This is sufficient to reproduce the frontier with a single scalar debit. |
| best_row / one_mode / two_modes | Best individual route by H and best one- or two-vertex scores on the efficient frontier. Multi-resource vertices may already mix routes. |
| frontier / *_recipe / two_recipes | JSON task-share recipes at exposed vertices or named operating points. Shares of jobs, not of time or budget. |
| net_at_one | Optimal passes minus failures, allowing idle capacity. |
| center_passes / optimized_center_passes | Output from the integrated mixture and from reoptimizing for its induced quality floor. |
| fee_basis / fee_usd | Type of purchaser and monthly price after the exchange-rate convention used only in the tier comparison. |
| api_same_gain | Efficiency multiple relative to direct pricing on shared choices; at effort scope the same-start price ratio. |
| api_all_gain | Efficiency multiple relative to the full direct menu at equal spending intensity. |
| api_equivalent_monthly / api_market_equivalent_monthly | Direct monthly dollars equating matched-menu or full-menu SPI, respectively. |
| grant_usd / spi_with_grant | Independently claimable monthly provider credit and score with that resource included. Baseline comparisons use the ordinary allowance. |
| fee_ratio / capacity_ratio / unit_ratio | Higher-to-lower fee and SPI ratios, followed by their quotient capacity_ratio / fee_ratio. |
| incremental_vs_api | Extra SPI from upgrading divided by the extra SPI available from spending the fee difference on direct access. |
| q_lo / q_hi | A fixed-cart quality interval is open on the left and closed on the right. The first interval includes zero. The low value is the right limit. |
| d_lo / d_hi | Affine endpoint values of D(q) = q / F(q). For positive q, interpolate D then divide q by D. At zero use the constant-throughput first segment. |
| passes_lo / passes_hi | Expected weekly passes at the interval's lower right limit and its attained upper endpoint. Discontinuities matter. |
| subscriptions / api | In the quality ledgers: total recurring fee of the selected cart and available monthly cash for direct API use. |
| task_share / time_share | Fraction of attempts versus fraction of billing periods. A rotating policy weights starts and outputs by time, then takes their ratio. |
| price_from / price_to | Endpoints of the dimensionless admission-price variable t. A failure penalty λ corresponds to t = λ/(1+λ). |
| base_multiplier | Alternative calibrated resource scale tied to the indicated scenario, plan, model and effort. Distinct from a probability or confidence level. |
| scope / policy / objective | Comparison population, decision rule and optimized quantity. Read together before comparing any two rows. |

## Pooled floor area and the quarter-circle comparison

The [Pooled floor area ledger](paper/data/pooling.csv) holds one menu fixed
and reoptimizes dispatch separately at each mean quality floor q. The pooled
floor area A integrates that weekly output F(q) over q from 0 to 1, assigning
zero output above the menu's peak. I instead integrates the positive net
output over admission prices with the SPI normalization. A single productive
vertex gives A = I. These are weekly area measures; a known operating target
calls for F(q) itself.

| Field | Meaning |
| --- | --- |
| scope / choices / h | Model or purchase menu, count of measured settings, count of positive efficient edges. |
| knots | Ordered JSON pairs [d,p], with d = 1/N weeks per start and p = S/N. The initial origin is implicit. |
| raw_p / peak_p | Greatest mean attaining maximum output R, and highest attainable mean, respectively. |
| R / I / A | Weekly maximum unconstrained output, SPI, and pooled floor area. Partial-credit workloads retain their score units. |
| I20 / A20 | Weekly I and A per USD 20 of monthly spend, using fee_usd and the dated currency conversion in this ledger. |
| I_over_R / A_over_R / A_over_I | Literal dimensionless ratios on positive-output menus. |
| premium / excess | Pooling premium A/I − 1, and its absolute counterpart A − I in weekly units. |
| best_over_I | H/I where H is the largest S²/N over fixed operating points, equivalently max p²/d over the displayed vertices. A single pool permits the best individual setting. With multiple resources a vertex may already mix settings. |
| kappa | Shape parameter κ = peak_p × √(Nf/I), where Nf = R/raw_p is the fewest starts attaining R. |
| log_span | Natural logarithm of Nf divided by the smallest efficient start count, i.e. ln(Nf/Nmin). |
| frontier_id / shape_id | Grouping fingerprints of ordered knots, respectively before and after replacing d by R × d. Coordinates are written with 12 significant digits and hashed with SHA-256, retaining the first 20 hexadecimal digits. All numerical scores use the underlying unrounded data. |

For zero-output menus h = 0, the knot array is empty, the areas are zero
and ratios, κ and log_span are blank. Among positive-output menus the quarter-circle
bound is (H/I)² + (A/I − 1)² ≤ 1. Its axes are dimensionless. Coincident
points in the Atlas can represent the same shape priced on different scales.

To check the integral, use the same increasing frontier in d as for SPI.
The first segment contributes p₁²/d₁ to each area. On a later segment from
(d₀,p₀) to (d₁,p₁), put w = p₁ − p₀, r = (d₁ − d₀)/d₀ and L = ln(1+r)/r.
The area's contribution is w [p₀ L + w (1 − L)/r] / d₀, obtained by
integrating q/d(q) with affine d. The Atlas computes this independently
from the raw resource vectors. It enumerates intersections of two resources
where necessary. Its all-menu check uses the published results only for comparison.

## Independent numerical check

Use **Terminal-Bench 4.1 (Artificial Analysis), GPT-6.2 Sol, direct API**. With
USD 20 per month, the High setting has p = 115/198, c = 0.770567311826925 USD and
d = W c / 20 = 0.16752614963687243. It buys 5.969217 starts, 3.466970 expected
passes and 2.013644 perfect-job equivalents per week. In the fitted Plus example the
same setting uses d = 0.016465113500575317. This changes weekly SPI to 20.488047.

For the full five-setting API menu, sort points by d, start with the origin and
retain the increasing concave upper boundary. Its active settings are Low, High and
Max. The sum of squared changes in p divided by changes in d is 2.3353894410;
the identically constructed Plus menu gives 23.7616825992. The Atlas implements
this calculation from p and d alone, separately from the reported menu values.
For the API menu the pooled floor area is 2.7533664172, the pooling premium is
17.8975%, and H/I is 86.2230%. The shape parameter κ is 1.425634.
For a fixed target q between adjacent efficient vertices, the task fraction on
the upper vertex equals (q − p_low) / (p_high − p_low). Combine debits at these
task shares to obtain expected starts, then multiply by q for expected passes.

**Example with a hard requirement.** For the same workload, at USD 20 per month
with personal USD products, one tier per family and direct cash available,
q = 0.60 selects ChatGPT Plus. The quality interval brackets 0.60 with
q_lo = 0.5415024945504849, q_hi = 0.6060606060606061, d_lo = 0.008245187086682215
and d_hi = 0.011765935000514543. Linear interpolation of d gives 52.468590
passes/week. The operating mixture is 5% GPT-6.3 Astra Low and 95% Medium by
starts. This is a pass target, distinct from optimizing integrated SPI.

## Reuse and attribution

* Nebius, [SWE-rebench leaderboard trajectories](https://huggingface.co/datasets/nebius/SWE-rebench-leaderboard-trajectories/tree/ed7fa382d5a6bbdd1524a0fde184f76fc88982e8),
  revision ed7fa382d5a6bbdd1524a0fde184f76fc88982e8. The compilation is
  [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) subject to the
  [source notices](https://huggingface.co/datasets/nebius/SWE-rebench-leaderboard-trajectories/blob/ed7fa382d5a6bbdd1524a0fde184f76fc88982e8/LEGAL.md).
  The extracts select configuration subsets, flatten numeric usage, time and graded
  outcomes, and aggregate by effort and workload. The compilation license and the
  rights in underlying material are distinct.
* Wokey, [Claude Pro vs Max vs Ultra: real weekly limits compared](https://wokey.ai/claude-pro-vs-max),
  data updated 14 December 2026. The published dataset metadata specifies
  [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). The tier evidence
  selects dated summaries, matches weekly intervals and computes relative changes.
* tokenusage.dev, [Claude vs Codex: tokens per dollar by plan tier](https://tokenusage.dev/publications/oct-26-claude-vs-codex-tokens),
  research note 009, 30 October 2026. The source [CSV compilation](https://tokenusage.dev/data/oct-26-claude-vs-codex-tokens.csv)
  is [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). The extract selects
  measured Claude rows and converts counts to millions.
* [VulcanBench](https://github.com/morganlinton/VulcanBench/tree/ac06dc815d3fd053bae334d838d34b19fa0158b2),
  copyright 2026 The VulcanBench Authors. Numeric comparisons use selected
  September and November results. The [Apache 2.0 license](paper/data/practice-vulcan/LICENSE)
  and [original notice](paper/data/practice-vulcan/NOTICE) accompany the extracts.
* Each other observation and tariff retains its source attribution in the original
  row or the Citation Register. Source terms apply to the corresponding material.
  The companion makes no collective license claim for third-party data. Source links
  describe provenance; calculations use the records in this dated release.

## What is in the manifest?

The package catalog describes each numerical resource, its grain, row count,
ordered fields, file type and SHA-256 digest. The checksums list covers all payloads
including the catalog and reader, excluding itself. Digests refer to the uncompressed
bytes. CSV counts omit the header; a JSON object is one document. The frozen market
manifest also fixes a second, independent set of digests for the input snapshots.
The baseline population is preserved separately. Finite arrivals, retry tests and
calendar scenarios apply only to their own experiments.

## Resource index
