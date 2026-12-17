# VulcanBench numerical extracts

2026-12-17 · Reproduction for the appendix on effort advice · Python 3.14,
NumPy 2.5.5 · [replication code](../../analysis/practice.py).

This directory contains **modified numerical extracts** of
[VulcanBench](https://github.com/morganlinton/VulcanBench),
Copyright 2026 The VulcanBench Authors, under the [Apache License
2.0](LICENSE). See the [upstream NOTICE](NOTICE), which is shared by
all four pinned commits. Each source key in the CSVs resolves to its exact
release URL and SHA-256 digest in [sources.csv](sources.csv). The extracts
are for evaluation and contain no prompts, patches, outputs or transcripts.

Changes relative to the upstream tables:

* [september.csv](september.csv) selects the GPT-6 Astra Low and GPT-5.6
  Sol High rows from the September 19 family release and joins their
  functional pass counts to standard API-equivalent costs at the same
  attempt count. It also retains all five Claude Opus 5.5 settings from
  the September 26 joint comparison. The latter is a policy including
  fallback. High has 23 attempts, 22 judged, 22 full passes. We use the
  published inclusive denominator and the cost per attempt on the same
  summary, not a separately priced per-model reconstruction.
* [november.csv](november.csv) projects both November GPT-6.2 releases
  onto model, effort, task and issue hashes, UTC date, the predicate
  functional score = 1, elapsed seconds, API-equivalent solver spend and
  usage counters. Names are shortened, dates truncated to day, scores
  binarized, and the product names and provenance keys attached. The
  23 tasks and issues agree by hash across all ten alternatives.
* [practice-hours.csv](../practice-hours.csv) solves the two-resource
  problem for a replenishment rate of USD 10 per serial hour. Use the
  same 4,096 random task-mass vectors for every route, in sorted
  task/issue hash order, with generator seed 117. The fixed share uses
  the original mix on every draw; the reoptimized statistic solves each
  resampled market separately. Neither substitutes for prospective data
  from new repositories. [practice-effort.csv](../practice-effort.csv)
  applies the paper's single-row measures to the September extract.
* [practice-panels.csv](../practice-panels.csv) is a separate calculation
  from the paper's own recorded-price ledger. It selects all panels with
  two comparable binary outcomes under an identical harness identifier.
  These data are not VulcanBench observations.

From the repository root, run `uv run python paper/analysis/practice.py`
for the offline calculation or include `--fetch` to refresh the upstream
extracts from the pinned commits. The latter verifies each source digest
before writing. No model execution is used.
