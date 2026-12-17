# Subscription meters × externally graded work

2026-12-17 · Reanalysis of published independent runs, not new paid agent calls.
The [extractor](../../scripts/meters/field.py) reproduces the three numerical
tables with Python 3.14: `uv run python scripts/meters/field.py` from the root.
The first run downloads ~333 MB of pinned public material into `.temp/field`.
The extracts contain numbers, run labels and provenance; no model transcripts.

**Use a measured quota fraction per solved task when available.** Holding
the exact same trial outcomes and token costs fixed, replacing measured
quota with a common dollar budget changes which option wins below.
Subscription entitlement, harness, benchmark version, calendar and verification
rule are part of the treatment. A result from a small repeated task set is a
local calibration check, not an estimate of all software work.

## 1. Issue resolution under the actual subscription

[SubscriptionBench snapshot](https://github.com/data-john/SubscriptionBench/blob/7cc2a1f9fd3433da6d94926f54d15f457ec61fc0/site/data/benchmark_data.json)
→ [cycles.csv](../../data/field/cycles.csv). Only the 16 `measured_cycles`
cells enter (83 valid slots, 66 resolved, including repeated issues across
configurations). The site's separate 32 projections, synthetic effort rows,
and AA attempted-task counts are not measured resolutions. The
[six-issue suite](https://github.com/data-john/SubscriptionBench/blob/7cc2a1f9fd3433da6d94926f54d15f457ec61fc0/suites/verified-core-6.json)
contains two SWE-bench Verified issues per difficulty band, six Python repos.
[Neon Low](https://github.com/data-john/SubscriptionBench/blob/7cc2a1f9fd3433da6d94926f54d15f457ec61fc0/experiments/neon-low.yaml),
[Neon Medium](https://github.com/data-john/SubscriptionBench/blob/7cc2a1f9fd3433da6d94926f54d15f457ec61fc0/experiments/neon-medium.yaml)
and [Hydrogen Medium](https://github.com/data-john/SubscriptionBench/blob/7cc2a1f9fd3433da6d94926f54d15f457ec61fc0/experiments/hydrogen-medium.yaml)
name the same suite, one pass, 60 minutes and the same prompt template.
The [grader](https://github.com/data-john/SubscriptionBench/blob/7cc2a1f9fd3433da6d94926f54d15f457ec61fc0/subbench/grading.py#L90-L177)
invokes SWE-bench, parses its per-instance results or summary and records
resolution. The [export](https://github.com/data-john/SubscriptionBench/blob/7cc2a1f9fd3433da6d94926f54d15f457ec61fc0/subbench/aa.py#L690-L789)
includes completed cycles and valid attempts with both snapshots, counts
the final valid grade per (instance, pass), and codes absent grades as failures.
It measures net consumption over contiguous runs with handling for recredits.
Public aggregate grades are author-reported test outcomes; per-task run DB,
patches and test reports are absent from this snapshot. Individual failed
issues and cross-model rescue probabilities thus remain unidentified.

**Meter definition.** `burn_pp` is the exported consumption in percentage
points of a full period, not percent of the balance remaining. The
[default CLI](https://github.com/data-john/SubscriptionBench/blob/7cc2a1f9fd3433da6d94926f54d15f457ec61fc0/subbench/cli.py#L450-L457)
and [ratios](https://github.com/data-john/SubscriptionBench/blob/7cc2a1f9fd3433da6d94926f54d15f457ec61fc0/subbench/aa.py#L508-L511)
convert a five-hour meter change to a weekly fraction by dividing by 3.5
for Gemini and 2 for the separate Claude-in-Google pool. Treat these rows
as `5h_scaled_default`; the public JSON lacks a per-run flag proving that
the optional override was off. `proxy_5h_pp` reverses this default, not an
independently observed short-window value. Period-only meters use
`period_meter_aggregate`. Clarifying this matters: changing a common
3.5 factor to 4 multiplies all corresponding weekly capacities by 8/7,
leaving within-pool relative performance intact. The dated snapshot
supplies historical evidence, not current contractual limits.

### A direct test of the exchange-rate assumption

Nov 19, 2026 · Google AI Pro · Antigravity · six tasks each.
Let S be the number resolved, C the total logged API-equivalent spend over
all six, and d the published pool depletion in percentage points.
The independent same-day Pro logs below yield ~$105/week on either model.

| Model / effort | S | C ($) | d (pp) | Starts per pool | Solves via 105 S/C | Solves via 100 S/d |
|---|---:|---:|---:|---:|---:|---:|
| Hydrogen medium | 4 | 1.29091 | 2.66574 | 225.08 | 325.35 | 150.05 |
| Neon low | 5 | 1.93792 | 3.20113 | 187.43 | 270.91 | 156.20 |
| Neon medium | 5 | 3.77443 | 5.58596 | 107.41 | 139.09 | 89.51 |

These are **linearly extrapolated rates**, not observed full weeks. First,
counting starts favors Hydrogen. Second, even after charging for failures,
assigning the same USD allowance favors Hydrogen over Neon Low by 20.1%.
Measured burn favors Neon Low by 4.1%. The break-even allowance ratio
(Neon Low / Hydrogen Medium) is 1.201. The logged effective ratio is
60.54/48.43 ≈ 1.25. One different outcome or modest differential
meter error could reverse this narrow result. Neon Medium and Low both
resolved five; Low used 42.7% less pool for the same count. The comparison
identifies an accounting discrepancy, not its source: harness side calls,
unreported tokens, meter settlement and account differences are plausible.
All 16 logged token totals reproduce the source API costs, using each
row's own price coefficients, including the zero recorded write count.

Follow-up data show why dates and sampling matter: on Dec 13 the Neon
Medium aggregate records 4/5 and 2.6081 pp ($110.87 per effective pool),
Hydrogen Medium 2/2 and 0.4813 pp ($105.01). These are partial cells;
there is no paired full-six comparison or basis for treating missing
tasks as successes. Restrict conclusions to valid slots. See
[Google evidence](../pricing/google-evidence.md) for the contemporaneous independent
December account estimates and calibration changes.

### A real two-effort illustration

Nov 18 [Codex Free High](https://github.com/data-john/SubscriptionBench/blob/7cc2a1f9fd3433da6d94926f54d15f457ec61fc0/experiments/codex-free-luna-high.yaml)
and [XHigh](https://github.com/data-john/SubscriptionBench/blob/7cc2a1f9fd3433da6d94926f54d15f457ec61fc0/experiments/codex-free-luna-xhigh.yaml)
used 3 and 6 pp of the **30-day** GPT-6 Luna pool, solving 5/6 and
6/6. Assuming these means, a 90% floor needs 40% of starts on XHigh.
Mean spend = 0.7 pp/start, so the mix yields 128.57 solves/30 days,
or 30/7-day equivalent. Drawing the straight chord between 166.67 and
100 solves yields 140 instead. With one-point display resolution, changing
each total by up to one point (a single contiguous rounded interval,
fixed outcomes) gives 103.85–168.75 solves/30 days. This is a rounding
sensitivity, not a confidence interval. There is only one observed
failure in the pair. The two Claude rows (cycles 8 and 11) measure
Google's **third-party** allowance, not a Claude subscription.

A same-suite comparison can be made without converting anything to USD:
Codex Free High and Google AI Pro Neon Low each solved 5/6 in adjacent-day
cycles. Their rates normalized to seven days are 38.89 and 156.20,
respectively, about 4.02× apart. The former starts from a rounded 30-day
meter, the latter from the five-hour conversion above. This compares a
historical free offer to a paid plan at one shared outcome count; it
cannot establish Plus equivalence or agreement on which five issues passed.

## 2. Same model, very different tasks

[Pro](https://www.subvalue.app/plans/google-ai-pro/) and
[Ultra 5×](https://www.subvalue.app/plans/google-ai-ultra-5x/) published
CSV logs on Nov 19 (Antigravity CLI 1.5.12). The [JS table](../../data/field/js.csv)
uses the `raw_week_deltas` of **all** 79 calls with a recorded solved flag.
The author used three small JavaScript tasks in fresh folders and required
unchanged tests to pass. All 79 passed, so this is a ceiling-effect
workload. Three Pro calls included suspected outside usage; retaining
them charges the whole observed account drop. The monthly index on the
site uses a different model; these numbers come directly from task rows.
Among 44 linked plan pages checked on Dec 17 only those two linked such
CSVs. Claude calls in these logs are token probes, not graded JS tasks.

Hydrogen High on Pro ran nine times, spent 0.7774 pp of a week and took
409 seconds. The projected rate is 1,158 test passes per quota. In contrast
the Nov 21 SubscriptionBench Hydrogen High ran six issues with five
resolutions for 7.2797 pp, or 68.69 per normalized pool. The **16.9×**
difference includes the task mix, execution and accounting differences,
not solely task difficulty. On the same JS workload Ultra 5× recorded
9/9, 0.1285 pp and 373 seconds, suggesting 7,006 per pool. Even if that
rate held on an endless stream of distinct equivalent jobs, 40 serial
agent-hours would cap Ultra at 3,475 vs Pro at 1,158 (quota binds on Pro).
An observed 6.05× quota-rate ratio thus becomes 3.00× before human review.
Each numerator counts repeated tests, not nine distinct deliverables.

## 3. Why account meters cannot be summed over parallel jobs

[Skill Placebo](https://github.com/simonether/skill-placebo/blob/caeb74c060f5c9523d101abc926b5a309f85d693/METHOD.md)
ran actual subscription CLIs with concurrency two. We matched scrubbed
[release telemetry](https://github.com/simonether/skill-placebo/releases/tag/v0.1.0)
to public verifier results by run path; a timed-out run counts as failure
even if the post-run verifier passed. [Extract](../../data/field/overlapping_meters.csv):
`raw_account_levels_overlap` is the **level** of the weekly meter observed
within each job, not its attributed spend. Both cohorts have a single
weekly reset epoch apiece.

* **ChatGPT Plus**, Codex GPT-6 Sol medium, Sep 29: 50 released pilot
  experimental trials on five tasks, 47 passes, $12.95296 in reported API
  costs; 1,005 readings span 21% to 37%, short-window ranges 18–47,
  0–50 and 0–24%. Summing job-level max minus min gives 21 pp instead of
  the 16 pp span (+31.25%). Whole-span effective allowance ~$80.96, or
  ~$76.19–86.35 under a ±1 pp rounding sensitivity. The [larger pilot](https://github.com/simonether/skill-placebo/blob/caeb74c060f5c9523d101abc926b5a309f85d693/results/pilot/SUMMARY.md)
  reports $20.5 for 97 task trials within 25 pp including calibration
  traffic and retries. The two estimates overlap in observations.
* **Claude Max 20×**, Opus 5.5 medium, Sep 29–30: 450 main trials on 15
  tasks, 389 passes, $114.11 in reported API costs. Across main, appendix
  and excluded logs (485 jobs, 563 readings), per-job differences sum to
  12 pp, yet the weekly account span is 18–39%, or 21 pp. Concurrent
  personal use is documented in the study protocol. Main-run attribution
  would require a separate measurement. The cohorts differ in tasks and
  arms; neither their pass counts nor their pool spans establish a
  cross-provider productivity ranking.

**Operational implication.** Keep one ledger per account, shared pool
and reset epoch. Use settled pre/post readings for isolated batches, retain
all charged restarts, separately mark outside usage and unavailable grades,
and count each accepted work item once. Whole-account intervals can bound
total charges; per-job attribution needs finer billing events or isolated
randomized blocks. For a finite week, additionally report accepted distinct
items divided by arriving items, unattempted backlog and human follow-up.
