# Terminal-Bench 4.1: matched value weights and trial accounting

2026-12-17 · Python 3.14.7 · Harbor Framework client 0.11.0 · public result metadata only

**What these hours mean.** The [task template](https://github.com/harbor-framework/terminal-bench/blob/4070d6cef56a7d20cb5dc98d5e10ada88a6b9440/docs/task-template.toml)
asks the contributor to estimate best-case hours for a focused domain expert.
This is a fixed workload weight, neither an observed human completion time
nor the user's net time saved. It can value a solved 10-hour issue more
than a solved 1-hour issue, but it does not measure review effort, displaced
manual work, acceptance in production, or monetary value.

## Reproduce the join

From the project root:

```powershell
uv run scripts/sources/fetch_hours.py
uv run scripts/sources/fetch_native_trials.py
```

The [first extractor](../../scripts/sources/fetch_hours.py) reads only the 66 metadata
files in [v4.1.0, commit 4070d6ce](https://github.com/harbor-framework/terminal-bench/tree/4070d6cef56a7d20cb5dc98d5e10ada88a6b9440/tasks).
All 66 have positive estimates, ranging from 0.75 to 60 hours, median 4,
sum 431.8, mean 6.5424. Software 18, Science 14, ML 11, Operations 9,
Hardware 5, Security 5, Media 4. [expert_hours.csv](../../data/observations/expert_hours.csv)
links each row to its published metadata.

The [second extractor](../../scripts/sources/fetch_native_trials.py) starts from the
72 priced rows of the [4.1 leaderboard](https://hub.harborframework.com/orgs/terminal-bench/datasets/terminal-bench/6/leaderboard?leaderboard=4-1-0)
in [leaderboards.csv](../../data/observations/leaderboards.csv), not the ranking
of each task's top ten agents. It uses the official [public SDK](https://pypi.org/project/harbor-framework-client/0.11.0/)
with no account or API token. See the [linked-trials contract](https://github.com/harbor-framework/harbor/blob/main/docs-mintlify/harbor-hub/leaderboards.mdx).
For each entry, the SDK lists its exact trial IDs, identifies their job(s)
and returns trial summaries. Extra job runs outside the listed IDs never
enter the extract. Example: [Astra 6.3 Max](https://hub.harborframework.com/orgs/terminal-bench/datasets/terminal-bench/6/leaderboards/4-1-0/entries/4dea6dbd-2b7a-4805-844d-819d0b86187e/trials).
Only numerical outcomes and provenance identifiers are retained, with a
scratch cache in `.temp/hours/`. The GitHub submission manifests are
[pinned](https://github.com/harbor-framework/terminal-bench/tree/71788847648a05b97493c29a954574376b6a968c/leaderboard/submissions);
the Hub summaries are live, and the tracked CSV files freeze this observation.

The result is [native_trials.csv](../../data/observations/native_trials.csv),
23,760 trials, each entry exactly 66 × 5 with the same 66 task keys.
Join on `observation_id` for leaderboard attributes and `id` for hours.
There is no shared random seed implied by trial order. Use all runs within
each task to estimate one-attempt success; do not treat five tries as five
distinct incoming tickets. For a uniform draw from the benchmark, the
value-weighted reward per start is `sum(hours * reward) / 330`.

## Which results reconcile?

Following the [scoring implementation](https://github.com/harbor-framework/terminal-bench/blob/71788847648a05b97493c29a954574376b6a968c/leaderboard/src/leaderboard/core/metrics.py),
a positive reward counts as a pass; missing rewards count as failures.
The published disqualification IDs (current or linked original) zeroed
28 positive trial outcomes without erasing any of their costs. Both
`reward_raw` and the reconstructed `reward` are retained.

[native_audit.csv](../../data/observations/native_audit.csv) identifies **62
of 72 entries** for which this reconstruction matches the official total
and all four reported pass@2 ... pass@5 to display precision. For k trials
on a task with j passes, the any-pass frequency is
`1 - choose(5-j,k) / choose(5,k)`. The 62 matching entries (20,460 trials)
recover the complete published histogram of five-repeat outcomes. This
check does not guarantee identity of every individual verdict.

Use `matched=1` for the reconciled analysis. For the other ten,
the Hub trial summaries form a separate reconstruction; the full board
remains the source for aggregate scores. For example, Opus 5.5 and Fable
5.2 each reconstruct 216 vs 217 passes, Neon xhigh 193 vs 202. The
[regrade report](https://www.tbench.ai/news/terminal-bench-4-1)
explains why some older scores were retained. Even direct 4.1 jobs
show differences, so that explanation alone cannot establish cause.
Do not silently impute which tasks changed. A discrepancy of one in the
total is not proof that exactly one trial changed.

| Model / effort | Passes / 330 | Weighted expert-hours/start | Hours per passing run |
|---|---:|---:|---:|
| GPT-6.3 Astra max | 225 | 4.7205 | 6.9233 |
| GPT-6.2 Sol max | 203 | 4.6186 | 7.5081 |
| Claude Sonnet 5.5 max | 211 | 4.6058 | 7.2033 |
| Gemini 4 Carbon high | 213 | 4.4970 | 6.9671 |
| Gemini 4 Hydrogen high | 186 | 4.1033 | 7.2801 |
| DeepSeek V4.1 Flash 1214 max | 188 | 4.0594 | 7.1255 |
| Kimi K3.1 Pro max | 197 | 3.7192 | 6.2302 |
| Muse Ember 1.1 xhigh | 156 | 3.4167 | 7.2276 |

This distinction changes a decision: on this fixed task set Astra passes
10.8% more often than Sol, but the hours attached to those passes rise by
only 2.2% per start. Averaging the weights before multiplying by pass rate
would suppress precisely that difference. Assess generalization by
resampling the same task indices across every model, with the estimates
and all five results attached.

## Meter and elapsed time

- The trial summaries report token counts rather than millions. The input
  field includes cache reads. If writes are distinguished, ordinary input
  is input minus reads minus writes. Read/write/ordinary costs are disjoint.
  Blank fields are unavailable: the absence of a write column does not
  imply that every non-read token was an ordinary token. The check
  `input >= read + write` holds on the supplied counts, treating omitted
  classes as zero only for this check. Input telemetry is missing on 480
  trials, including seven Neon and ten Ember 1.1 trials. Input sums for
  Opus 5 max, GPT-5.6 Sol, Gemini 3.1 Pro and DeepSeek V4.1 Flash 1017
  differ from the leaderboard-derived inputs; the last lacks all 330 input
  counts. Use aggregate figures or explicitly matched rows for repricing.
  The optional trial `cost_usd` is the Hub's own pricing observation, not
  a guarantee of matching the board's later price or a subscription meter.
- For the [4.0 predecessor board](https://hub.harborframework.com/orgs/terminal-bench/datasets/terminal-bench/6/leaderboard?leaderboard=4-0-0),
  55 entries link by exact total tokens and model, and Gemini 3.1 Pro
  additionally links by all 330 identical per-task token signatures.
  These jobs executed the same original tasks; 4.1 sometimes records a
  fresh **verification** time. Use `original_seconds` from the audit for
  the mean full-trial duration, not a pure model latency. This changes
  18 published averages, e.g. Kimi K3.1 Pro max 123.2 → 4,047.2 seconds.
- Per-trial `seconds` measures finish minus start, including harness costs.
  It uses 5,280 direct runs plus 18,057 uniquely linked original runs
  within a model via (task, input, output, cached input), requiring nonzero
  input and a one-to-one signature. The remaining 423 are left blank.
  The `original_trial_id` is this metadata-based inference rather than
  a guarantee of artifact identity. No duration is inferred by equating
  trial position across versions. The published original mean and the
  linked subset's mean can differ, especially under missing telemetry.
