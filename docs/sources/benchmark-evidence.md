# Matched outcomes, cached costs and repeatability

2026-12-17 · reprod-lab 0.1.0 · Windows, Python 3.14.7, uv 0.12.9.

Use the **recorded cost of a start** for the measured benchmark and configuration. It includes unsuccessful trials. It is not a consumer-plan debit or the spend to guarantee a fix. Two complementary panels ask different questions:

| Panel | Unit of observation | What it identifies |
|---|---|---|
| [SWE-rebench](../../data/benchmarks/trials.csv) | One canonical agent trajectory with a binary outcome | Paired success overlap, costs after a prior failure, cost dispersion, wall time |
| [AutomationBench](../../data/benchmarks/automation.csv) | One model-effort setting with 500 outcomes summarized | Current multi-effort curves for business workflows, all-five and any-five reliability, sharp two-trial bounds |

These are separate task distributions. A high score on one is not a measured probability on the other. The CSVs are ready for offline use. To reconstruct them from their pinned public sources:

```powershell
uv run scripts/sources/fetch_benchmarks.py
uv run scripts/sources/fetch_automation.py
```

The [SWE extractor](../../scripts/sources/fetch_benchmarks.py) uses a script-local PyArrow 26.0.1 dependency and checks the LFS SHA-256 of all 37 Parquet shards (478,769,771 bytes cached under `.temp/benchmarks`). The [workflow extractor](../../scripts/sources/fetch_automation.py) reads only the leaderboard table from the linked static asset, with its SHA-256 pinned. The archived results remain usable if the host retires that asset.

## SWE-rebench, Python spring 2026

**Attribution and changes.** Nebius, [SWE-rebench-leaderboard-trajectories](https://huggingface.co/datasets/nebius/SWE-rebench-leaderboard-trajectories/tree/ed7fa382d5a6bbdd1524a0fde184f76fc88982e8), revision `ed7fa382d5a6bbdd1524a0fde184f76fc88982e8`, subset `python_spring2026`, [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) for the compilation, subject to the [source notices](https://huggingface.co/datasets/nebius/SWE-rebench-leaderboard-trajectories/blob/ed7fa382d5a6bbdd1524a0fde184f76fc88982e8/LEGAL.md). This derivative selects 15 configurations and flattens metadata, usage and outcomes. It includes no prompts, patches, transcripts or tool output. See [Badertdinov et al. on the evaluation pipeline](https://arxiv.org/abs/2505.20411) and [Badertdinov & Golubev on the trajectories](https://arxiv.org/abs/2611.17440). The [live leaderboard](https://swe-rebench.com/) defaults to a different task window.

**Panel construction.** From 18,468 available trajectories, retain all 6,930 trials of the selected configurations on the same 110 issues from 79 repositories, created March–May 2026. Selection prioritizes within-model effort comparisons, then common-scaffold comparators for OpenAI, Google, Anthropic, GLM, Kimi and MiniMax. It is not a census of vendors. The retained configurations have complete trial grids, binary outcomes, and nonzero observed price records. E.g. GPT-5.6 Sol's 550 common-scaffold records all have zero recorded cost despite token usage; GPT-5.5 Codex CLI's 550 records have null costs. Neither supplies a zero-dollar alternative. Never pool these with `swelike-py`.

The key is `(agent_config_id, task_id, trial)`. `trial` is the source's zero-based run index, not a random seed shared across models. Pair on issue, then integrate over runs. For repeated attempts at one setting, sample **distinct** trials. For cross-effort replay, combine all within-issue trial pairs. The resulting union needs a way to recognize success and describes fresh runs, not a conversation that learns from an observed failure. For uncertainty about new tasks, resample whole issues or repositories together across policies.

| Scaffold, model | Effort | Resolved / starts, all | Resolved / starts, paired costs | Mean USD / start¹ | Mean seconds¹ |
|---|---|---:|---:|---:|---:|
| Claude Code, Opus 4.8 | low | 118/220 | 116/218 | 0.9050 | 205 |
| same | medium | 123/220 | 121/218 | 1.2611 | 276 |
| same | high (source default) | 129/220 | 127/218 | 1.5803 | 336 |
| same | xhigh | 139/220 | 137/218 | 3.0634 | 566 |
| swelike-py, GPT-5.5 | medium | 324/550 | 324/550 | 0.9754 | 336 |
| same | xhigh | 345/550 | 345/550 | 2.2460 | 618 |
| swelike-py, Gemini 3.1 Pro Preview | unspecified | 281/550 | 281/550 | 0.7509 | 695 |
| swelike-py, Gemini 3.5 Flash | unspecified | 272/550 | 272/550 | 0.7667 | 554 |

¹ Filter `complete_cost_panel=1` for arithmetic means over all attempts in each complete model/scaffold panel. Five missing result events in Claude Code (one low, two medium, two high) all belong to `mempalace__mempalace-1004`, which passed in every one of its eight runs. Keep the outcomes and leave unavailable usage blank. Complete-case comparisons remove all eight trials of that issue from Claude Code, leaving 109 issues; other panels retain 110. Use their intersection for cross-panel comparisons.

**Protocol checks.** All 880 Claude Code runs used CLI 2.1.160. The label `high` comes from Nebius; these 220 invocations omitted the explicit effort option, while low, medium and xhigh specified it. The two common-scaffold GPT-5.5 settings use `gpt-5.5-2026-04-23`, processor `default_v2_no_demo_tool_call_responses_api`. Both common-scaffold Opus 4.8 configurations have null effort metadata, even though one configuration ID contains `xhigh`. Group them by exact ID. `unspecified` means missing metadata, not disabled reasoning. Gemini 3.5 Flash and 3.1 Pro Preview are different models.

All selected outcomes match their trajectory evaluation; retain context exits and errors in the denominator. The upstream `source_retry_number` is positive in 25 GPT-5.5 medium and 41 xhigh rows. The reported cost is for the canonical record; spending before its selection cannot be recovered from this table. Restricting to the 79 issues where every GPT-5.5 row has retry number zero gives 256/395 at $0.9412 versus 269/395 at $2.1675. This changes the population; it checks sensitivity rather than correcting costs.

**Cache and failure effects.** Token columns preserve the producer's semantics. For GPT-5.5 on this scaffold, with reported input \(I\), cached reads \(C\), output \(O\), every one of 1,100 costs matches \([5(I-C)+0.5C+30O]/10^6\) to within $5×10⁻¹⁵. Cached input as a fraction of aggregate input rises from 87.99% to 93.34% going from medium to xhigh. Repricing the **same traces** at fresh-input rates for all reads raises the mean from $0.9754 to $3.7479 (3.84×) and $2.2460 to $11.0739 (4.93×), respectively. This is a metering counterfactual, not a new inference run. A single global API-equivalent multiplier can distort relative effort costs.

Claude Code's reported input can be smaller than its cached reads, and cache-creation counts are missing. Use reported cost, not the GPT formula. Even within Opus 4.8 xhigh, a failed trial costs $3.595 on average versus $2.749 for a success on the 109-issue set. Charging only solved attempts underprices the work.

## Zapier AutomationBench 1.5.3

Source: [Zapier's leaderboard](https://zapier.com/benchmarks), [methodology](https://zapier.com/blog/behind-the-scenes-automationbench-1-5/) and [GPT-6.3 Astra release report](https://zapier.com/benchmarks/gpt6_3-astra-report). The report's body identifies GPT-6.3 and version 1.5.3; its page title can refer to the prior release. Snapshot 2026-12-17. Only numeric observations and identifying labels are reproduced. The [pinned table asset](https://framerusercontent.com/sites/4WTSl4BNjd1q9QFEFibC6h/MNsf504AbrREP6SvJr34fgVxXDRwbazdBMGdg53E1is.CTTInO2w.mjs) also contains a v1.0.6 archive: exclude it, including its GPT-6.2 scores, because the task set and evaluation changed.

The leaderboard comprises 26 models, 123 configurations, **100 reviewed workflows × 5 trials per configuration**. The mix is Sales 15, Marketing 10, Operations 10, Support 10, Finance 30, HR 25. End-state checks in simulated apps evaluate completion. There are 61,500 scored runs behind the table, not 61,500 independent business tasks. Configuration-level medians below weight each published configuration once.

* `pass_at_1`: successes / 500. Use this for one fresh attempt. `pass_all_5`: fraction of 100 tasks passing all five trials. `pass_at_5`: fraction passing at least once. `mastery` is a tool-efficiency-adjusted reliability score, not a probability of success. All rates are fractions. `none` is a named effort setting. `tool_calls` is a per-run mean.
* `cost_usd`: leaderboard cached list-price estimate for **one** run, rounded to cents. `promo=1` records Zapier's asterisk; the board ranks at standard list price. In particular, take care matching Gemini Carbon to a quota priced at a different epoch. The displayed cents imply appreciable quantization at very small costs.
* Cross-check: the Astra report's xhigh means are 496.5k input tokens (91.2% cached) and 9.0k output per run. At [OpenAI's launch prices](https://openai.com/index/introducing-gpt-6-3-astra/), \([496.5(8·0.088+0.40·0.912)+9·40]/1000=0.89066\) USD. Repeating for low through max gives $0.463, $0.563, $0.725, $0.891, $1.182, within $0.006 of each published figure using rounded token counts. Multiplying by five instead prices five full executions.

### A two-trial interval from three published aggregates

The last two CSV columns are derived here. They are **sharp bounds on the observed panel under random ordering**, not confidence intervals. The distinction between any-pass and all-pass follows [Chen et al.](https://arxiv.org/abs/2107.03374) and [τ-bench](https://arxiv.org/abs/2406.12045). The problem here is that the leaderboard gives only the endpoints and mean of the per-task success-count histogram.

Let \(N=100\), \(p=\mathrm{pass@1}\), \(a=\mathrm{pass@5}\), and \(b=\mathrm{pass}^5\). Exactly \(Nb\) tasks pass five times, \(N(1-a)\) fail five times and \(M=N(a-b)\) are mixed. After assigning one success to every mixed task, \(E=5N(p-b)-M\) successes remain to distribute among them, with zero to three extras each.

On a task with \(k\) successes, there are \(k(5-k)\) ordered fail-then-pass pairs out of 20 distinct ordered pairs. This is four for \(k=1,4\), six for \(k=2,3\), zero otherwise. If \(J\) mixed tasks have two or three successes:

\[
\mathrm{pass@2}=p+\frac{4M+2J}{20N},\quad
\mathbf{1}_{E\bmod 3\ne0}\le J\le\min(M,E,3M-E).
\]

Packing extras in threes, with at most one remainder, attains the lower bound. For the upper bound distribute a single extra to as many tasks as possible when \(E<M\); when \(M\le E\le2M\), use only one or two extras per task; when \(E>2M\), apply the symmetric construction to failures. Independent enumeration of all integer mixed-count histograms for each of the 123 settings reproduced both endpoints.

**Cross-check on the issue-level panel.** Collapse each of the 11 five-trial SWE-rebench configurations to these three aggregates (\(N=110\)). The true empirical two-trial rate from the full histogram, \(1-\mathrm{mean}[\binom{5-k}{2}/10]\), lies inside the inferred interval for every configuration. The homogeneous independent approximation is above every upper endpoint. GPT-5.5 medium illustrates the scale: recovered bounds 63.73–66.00%, measured 64.55%, independent plug-in 83.12%. Its xhigh counterpart gives 66.09–67.64%, 66.64%, and 86.11%, respectively.

| Setting | USD/start | pass@1 | Two distinct trials, any pass | pass@5 | pass all 5 |
|---|---:|---:|---:|---:|---:|
| GPT-6.3 Astra low | 0.46 | 28.0% | 34.9–38.2% | 46% | 12% |
| GPT-6.3 Astra medium | 0.56 | 46.2% | 52.9–56.1% | 64% | 31% |
| GPT-6.3 Astra xhigh | 0.89 | 61.0% | 67.3–70.3% | 76% | 45% |
| Gemini 4 Neon low | 0.47 | 49.0% | 51.3–52.3% | 54% | 43% |
| Gemini 4 Neon medium | 0.75 | 54.6% | 59.3–61.5% | 68% | 45% |
| Claude Fable 5.2 max | 5.27 | 63.0% | 70.8–74.7% | 84% | 45% |

Example: treating Astra low trials as homogeneous and independent predicts \(1-0.72^2=48.16\%\), apparently beating one medium attempt. Its **upper bound** is 38.2% and two unconditional attempts cost $0.92, compared with 46.2% at $0.56 for medium. An ideal verifier makes the union usable. Stopping after a success reduces cost by the conditional spend avoided; the aggregate table does not identify that spend.

Across all 123 rows, \(1-(1-p)^5\) overshoots observed pass@5 in 120; median paired error **+28.15 percentage points**. The two-trial interval has median width **2.6 points**. The same plug-in formula for two attempts exceeds its upper endpoint in 120 rows, median signed gap **+7.95 points**. Task heterogeneity alone can cause this: even with independence conditional on task, \(1-(1-p)^k\) is concave in \(p\) for \(k\ge 2\). The plug-in calculation averages away persistent hard cases. Same-task cross-effort overlap still requires paired evidence such as the SWE panel.
