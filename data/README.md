# Input snapshots

2026-12-17 · Python 3.14 · CSV, UTF-8. The package ships this directory; the
study and market commands read it offline. Each row retains the observation
date or snapshot defined in the linked source notes.

| Question | Inputs | Provenance and interpretation |
|---|---|---|
| What was evaluated? | [observations](observations/) | [Original panels, source IDs and reported spend](../docs/sources/leaderboards.md) · [expert-hour weights](../docs/sources/expert-hours.md) |
| What happened on the same tasks? | [benchmarks](benchmarks/) | [Matched SWE-rebench runs and AutomationBench outcomes](../docs/sources/benchmark-evidence.md) |
| Which other models and efforts have evidence? | [market/aa](market/aa/) · [market/legacy](market/legacy/) · [market/automation](market/automation/) | [Full-effort AA panels](../docs/sources/market-aa.md) · [coding archives](../docs/sources/market-legacy.md) · [AutomationBench 1.0.6](../docs/sources/automation-legacy.md) |
| What would a direct or hosted API charge? | [api](api/) | [Tariff basis, endpoint status and repricing](../docs/pricing/api-rates.md) · [additional providers](../docs/pricing/api-challengers.md) |
| Which meter pays for an attempt? | [quotas](quotas/) · [market/subscriptions](market/subscriptions/) | [Weekly allowances](../docs/pricing/weekly-quota-evidence.md) · [expanded subscriptions and historical cards](../docs/pricing/subscription-expansion.md) |
| How does each tier change the terms? | [tier](tier/) | [OpenAI](../docs/tiers/tier-openai.md) · [Claude](../docs/tiers/tier-claude.md) · [Google](../docs/tiers/tier-google.md) · [aggregators](../docs/tiers/tier-aggregators.md) |
| Which traces join verified outcomes to actual meter changes? | [field](field/) | [Measurement windows, overlap and extrapolation](../docs/sources/end-to-end-evidence.md) |

Keep the task distribution, harness, model version, effort and source ID
together when transferring prices. Token counts are per attempt; fields
ending in `_m` use millions. A blank bill can preserve a usable token trace;
pricing that trace requires an independent tariff. A weekly API-equivalent
amount is tied to a workload and meter, while a monthly fee buys the seat.

New source extracts go into the folders above. The
[snapshot reader](../src/reprod_lab/catalog.py) also accepts older archives
with AA, legacy and automation CSVs directly under `market/`. During a mixed
migration, a grouped file wins over the flat copy of the same table.
The [source extractors](../scripts/sources/) and [meter replays](../scripts/meters/)
reconstruct the inputs from the cited records.
