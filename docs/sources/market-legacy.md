# Historical coding boards and their effective cost units

2026-12-17 · reprod-lab · Python 3.14.7 · [extractor](../../scripts/sources/fetch_market_legacy.py) · [checks](../../tests/market/test_market_legacy.py)

Historical boards identify how quality and cost moved together. A historical
charge is the cost of the named job at the recorded rate, **not** a claim
that a retired model can be bought today. Holding the trials fixed while
changing the rate card answers a different question. The strongest comparison
keeps tasks, model version, harness, effort and scoring protocol fixed.

## Data contract

- [318 costed rows](../../data/market/legacy/legacy.csv), including **293 reported**
  aggregate or per-run costs and **25 explicitly reconstructed** estimates.
  The latter have `repriced:` IDs and exact price columns. The 167 display
  identities include 13 architect/editor pairs as distinct systems.
- [Two more token-only rows](../../data/market/legacy/legacy_unpriced.csv) have blank
  `api_usd`. Their reported zero supports a price transfer from token
  classes but never an infinite historical rate.
- [Panel keys](../../data/market/legacy/legacy_panels.csv) specify the nominal task
  unit. [Coverage](../../data/market/legacy/legacy_coverage.csv) records the source
  model name, configuration, reason for exclusion, and extraction details.
  Of 647 source configurations, 320 add evidence, 80 already belong to the
  [original catalog](leaderboards.md), 241 lack sufficient pricing evidence,
  four use a different task grid, and two are superseded same-protocol runs.
- [Source hashes](../../data/market/legacy/legacy_sources.csv) bind the six Harbor Hub
  result snapshots, one SWE-bench release, eight Aider result files, two
  Nebius shard manifests and 16 distinct historical price cards. For Harbor
  the SHA-256 covers client-serialized JSON, not the public HTML shell.
  For Nebius the manifests contain the 46 LFS shard digests. Source code
  retains the exact package names, revisions and methods.

Run `uv run scripts/sources/fetch_market_legacy.py` from the repository. The script's
isolated dependencies are pinned (PyArrow 26.0.1, PyYAML 6.0.5, Harbor client
0.11.0). It reads public measurement metadata and usage, leaving task text,
model output and patches out of the published files. The shared spring cache
is `.temp/benchmarks`; all other source caches are in `.temp/market-legacy`.
The committed measurements define this evaluation even if a live page is
updated. A fresh pull of live Harbor rows can differ from the snapshot.

In this schema `pass_at_1` always refers to **one execution of the specified
harness policy**. A run can include multiple model calls, test feedback,
corrective edits or an editor model. Within a panel, the denominator of
`api_usd` matches that policy, counting failed jobs as well as successes.
The editor-format tags on Aider and `config-` tags on Nebius describe
configuration variants, not inferred vendor reasoning intensities.
Absent effort metadata stays `unspecified`. Aliases use release evidence;
a generic endpoint is not silently assigned to an adjacent dated version.

| Board | New costed rows | Per-job measurement |
|---|---:|---|
| Aider Polyglot / Edit / Refactor | 51 / 32 / 11 | One exercise under the reported editing protocol |
| Aider Polyglot / Edit Architect | 2 / 15 | One exercise with both roles, combined cost |
| SWE-bench Verified v0 / v1 / v2 | 5 / 26 / 13 | One mini-SWE-agent attempt on 500 tasks, by harness major version |
| SWE-bench Multilingual | 13 | One mini-SWE-agent attempt on the multilingual suite |
| Terminal-Bench 2.1 / 2.1 Terminus / 3.0 / 4.0 | 17 / 5 / 12 / 56 | One run; five repeats per task in the nominal grid |
| Terminal-Bench-Science 0.1 | 18 | One run; 70 tasks × 3 |
| SWE-rebench, spring | 27 | 19 additional common-scaffold rows, 8 protocol-specific rows |
| SWE-rebench, July | 15 | 13 common-scaffold rows and 2 CLI rows |

### Aider: apply the same stopping rule to both axes

The [Polyglot](https://aider.chat/docs/leaderboards/),
[code edit](https://aider.chat/docs/leaderboards/edit.html) and
[refactoring](https://aider.chat/docs/leaderboards/refactor.html) suites have
225, 133 and 89 exercises. The [pinned result files](https://github.com/Aider-AI/aider/tree/cb6a152e5ee27fbc77ac499d5e628ccd74a5fa2a/aider/website/_data)
supply total spend. The [runner](https://github.com/Aider-AI/aider/blob/cb6a152e5ee27fbc77ac499d5e628ccd74a5fa2a/benchmark/benchmark.py#L519-L576)
defines completed cases and the per-case denominator. Use the **cumulative
second-try** pass count for Polyglot and Edit, and first-try count on the
single-attempt Refactor board. In the first two, the second edit can use
test feedback, unlike two independent draws. Dividing the cost by two or
pairing it with the first-try score changes the experiment. Two-role
[Architect](https://aider.chat/2024/09/26/architect.html) jobs have dedicated
`_duo` panels. They provide observed workflow costs, not single-model
entitlements.

Aider lists failed reporting or missing cases on some runs. In the nominal
suites, retain releases with up to two cases missing and disclose the actual
denominator per row (223–225, 132–133, 88–89). Use explicit pass counts
where available, otherwise recover the integer count from the reported
one-decimal percentage. Both charge and success are divided by the completed
case count. Six displayed rates differ from the reconstructed fraction by
over 0.05 percentage points (largest difference 0.38 points); both numerator
and reported rate are in the coverage file. Compare the full-count subset
when small margins matter. Repeated article references to an identical
run directory are de-duplicated. Format variants remain separate. Zero-cost
and unpriced entries are not treated as free inference.

**Worked comparison.** On the same 225 Polyglot cases, GPT-5 Low, Medium
and High produced 183, 195 and 198 passes for USD 10.3713, 17.6930 and
29.0829. Their single-row SPI per historical dollar is 14.351, 9.552 and
5.991. The integrated choice score is 14.442. Requiring 88% observed
success picks High, while raw throughput and single-row SPI pick Low. A
workload independently drawn from that grid is the interpretation of a
fractional expected weekly count.

### SWE-bench: retain the harness build

The [official aggregate](https://github.com/SWE-bench/swe-bench.github.io/blob/193160a463a435d05cf44a1fa9dc5eac832113c3/data/leaderboards.json)
contains cost-bearing bash-only mini-SWE-agent records on
[Verified](https://www.swebench.com/verified.html) and
[Multilingual](https://www.swebench.com/multilingual.html). Use `resolved/100`
and `instance_cost` from the same submission. The cost identity was checked
against `cost` divided by priced instances. Keep v0, v1 and v2 on separate
Verified panels and the exact build in `harness`. The multilingual submissions
use v2.0.0a0 or v2.0.0. MiniMax M2.5 reports 297 priced instances rather than
300; the reported rate is 68.3%. Its row and three Verified rows (Claude
3.7 Sonnet, Claude 4 Sonnet and Gemini 3 Pro) have detail-level denominators
or success counts that disagree with the headline. Use published aggregates
for these rows and avoid issue-level claims based on the conflicting detail.
For example, the Verified v2 MiniMax M2.5 High aggregate is 75.8% at USD
0.07329/start, or 7.84 quality-adjusted equivalents per historical dollar.

### Terminal-Bench: distinguish a changed verifier from a new workload

Use the [official release index](https://www.tbench.ai/benchmarks) and the
public Harbor Hub leaderboard client. The
[2.1 revision](https://www.tbench.ai/news/terminal-bench-2-1) has 89 tasks;
[3.0](https://www.tbench.ai/news/terminal-bench-3-0) has 74, and 4.0/4.1
use the same 66 tasks with revised verifiers. Preserve release-specific
success rates. The five 2.1 Terminus 2 submissions have their own panel
because other agents tested the same models and efforts. Most native
panels therefore describe deployed model–agent pairs rather than isolated
model effects. The 2.1 Opus 4.7 / Claude Code metrics use 447 trials but
445 linked trajectories; divide the aggregate spend by the 447 metric
trials. The other rows agree with the nominal grid. For the
[Science board](https://hub.harborframework.com/orgs/terminal-bench-science/datasets/terminal-bench-science/10/leaderboard),
`metrics.tasks` is 210 on all 18 submissions, even the five with no linked
trials. Use passes/210 and total cost/210 on those aggregates. The historical
2.0 board exposes 142 accuracy results with neither USD nor token evidence
in the public row summaries; the coverage ledger records them separately.

For 2.1, 4.0 and 4.1 the disjoint token split is fresh = total − output −
cached reads. The extractor reconciles published noncached-input counters
against either gross or net input. Cache creation is not separately reported.
Muse Spark 1.3 XHigh in 4.0 and 4.1 gives 48/330 and 49/330, identical token
totals and zero reported USD. At the [Meta Standard
rates](https://dev.meta.ai/docs/pricing-rate-limits) 1.25/0.15/4.25 per million
fresh/read/output tokens, both transfer to about USD 6.08268 per job.
That is an API estimate, not the benchmark's bill.

**Paired verifier check.** Join `native40.observation_id` to
[the original row IDs](../../data/observations/native_audit.csv) and then to
the 4.1 `observation_id`. All 56 priced 4.0 submissions match the same
model, agent and effort. Of these, 54 have matching costs and token classes;
Beam 1.0 and Gemini 3.1 Pro have different costs and are excluded from this
controlled comparison. For the 54 fixed-price configurations the rank
correlation (Spearman) of single-row $p^2/c$ is 0.9984. Among the 53 with
positive original SPI, the median absolute fractional change is 2.22%.
Do not count the two releases as independent samples of new task difficulty.

For example, integrated SPI per dollar over the five native GPT-6 Astra
efforts is **0.72250, 0.05672, 0.05875** on 2.1, 4.0 and 4.1. On the same
underlying grid with revised checking, the index moves +3.58%. Switching
from the older 2.1 grid to 4.0 changes the scale by a factor of 12.74.
That second contrast includes changes to the task population, agent and
metered work. Raw cross-board levels therefore depend on the work unit.

### SWE-rebench: pair by issue and preserve the price date

Source: Nebius, [SWE-rebench leaderboard trajectories](https://huggingface.co/datasets/nebius/SWE-rebench-leaderboard-trajectories/tree/ed7fa382d5a6bbdd1524a0fde184f76fc88982e8),
CC BY 4.0 compilation subject to the [source notices](https://huggingface.co/datasets/nebius/SWE-rebench-leaderboard-trajectories/blob/ed7fa382d5a6bbdd1524a0fde184f76fc88982e8/LEGAL.md).
See the [pipeline paper](https://arxiv.org/abs/2505.20411) and
[trajectory release](https://arxiv.org/abs/2611.17440). This derivative
aggregates canonical outcomes, tokens, charges and elapsed time by exact
configuration. The 18,468 spring and 8,880 July trajectories cover 52
configurations. Eight are in the [original extraction](benchmark-evidence.md);
42 add costed records, and two Cursor CLI runs have missing USD plus
ambiguous token splits.

- On the 110 spring Python tasks and 111 July multilingual tasks, average
  over available repeats *within each issue*, then give each issue equal
  weight. Two spring configurations lack four repeats, one lacks three and one lacks one;
  each still covers all 110 issues. The row repeat count is nominal; coverage
  records actual and planned trial counts. Keep scaffold-specific rows on
  their own grids. Four Claude Code Opus 4.8 efforts use the same 109
  complete-cost issues × 2 runs. Opus 4.7 uses 93 complete issues × 5;
  GLM-4.7 has 105 × 5; July Claude Code Fable 5 uses 109 × 5.
- Preserve the provider's canonical model even on the spring `swelike-py/glm-52`
  entry: the submitted model is MiMo V2.5 Pro, not the corrected GLM
  configuration. Both Opus 4.8 common-scaffold settings have null source
  effort; `config-xhigh` distinguishes one configuration ID only. Reported
  agent charges are used where present, including failed attempts. Missing
  duration remains blank. The release measures canonical runs and does not
  price earlier attempts discarded by the producer.
- **Historical price reconstruction.** Where USD is absent or reported as
  zero and usable input, cached reads and output exist, use the [2026-07-25
  price archive](https://github.com/sst/models.dev/tree/2e25bad01c845ead97c6a3404e19a0c2403a940e/providers).
  This is a fixed list-price scenario for both batches. Each `repriced:` row
  cites the exact TOML and rates; it is not a measured historical invoice.
  Treat read tokens as part of gross input, bill the residue at ordinary
  input price, and use base context rates. Total trajectory length does not
  identify per-request long-context premiums. Alibaba cards without a read
  quote use ordinary input price for reads. Laguna M.1 uses OpenRouter's
  hosted quote. Claude Code and Junie with observed charges use those
  charges directly rather than guessing the meaning of cache counters.
- **Price-only check.** On July GPT-5.6 Luna Medium the mean disjoint usage
  is 0.047349M fresh input, 0.343766M cached reads and 0.004407M output.
  The [archived card](https://raw.githubusercontent.com/sst/models.dev/2e25bad01c845ead97c6a3404e19a0c2403a940e/providers/openai/models/gpt-5.6-luna.toml)
  at 1/0.10/6 gives USD 0.10817 per start; the [December standard card](https://developers.openai.com/api/docs/models/gpt-5.6-luna)
  at 0.20/0.02/1.20 gives USD 0.02163. Holding 242 successes out of 555
  starts fixed, $p^2/c$ moves from 1.758 to 8.789 per dollar. The exact 5×
  change comes from the common price ratio, not a change in capability.
