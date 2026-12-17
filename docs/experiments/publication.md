# Rebuilding the market study in parallel

2026-12-17 · [publisher](../../src/reprod_lab/research/publish.py) ·
[worker configuration](../../src/reprod_lab/research/__init__.py) ·
[frozen inputs and dimensions](../../results/market/manifest.json)

## Reproduction

```sh
uv run reprod-lab market --studies --output .temp/market-auto
uv run reprod-lab market --studies --jobs 1 --output .temp/market-serial
```

Compare the relative file sets and SHA-256 digests in the two output roots.
Both builds produce the market, tier, portfolio, properties and robust
directories. The static landing page and earlier baseline are independent.
A regular `market` build publishes only market and tier calculations plus their
readers. The CLI's `--jobs` limit includes the calling process; the automatic
budget is the smaller of five and the count of usable logical processors.
`publish(data, destination, studies=True)` keeps serial library semantics;
`jobs=None` requests CLI scheduling from a spawn-safe main program.

## One writer per result

The parent exports the priced ledger before starting any downstream work.
Workers receive paths, not a serialized catalogue or shared mutable records.
The parent keeps the object graph for economics, price shocks and tier
analysis. It publishes the tier reader and the robust purchases after their
inputs are complete. Independently, the pool takes the longest studies first:
cross-panel comparisons and native resampling, sparse menus, procurement and
its budget reader, uncertain workload menus, then the price atlas. The last
step in the parent publishes the manifest after all results have succeeded.
This keeps each CSV, seed, row order and numerical solve local to one process.

A fresh process can otherwise bring several dense numerical thread pools
to each small model fit. The spawned worker defaults their thread counts to
one before importing numerical packages; explicit host choices take priority.
See [Python multiprocessing guidance](https://docs.python.org/3.14/library/multiprocessing.html#programming-guidelines),
[SciPy parallel execution](https://docs.scipy.org/doc/scipy/tutorial/parallel_execution.html)
and [OpenBLAS runtime settings](https://www.openmathlib.org/OpenBLAS/docs/runtime_variables/).

## Measurement on the 45-panel snapshot

Windows x64, i9-12900H (14 cores, 20 logical processors), 32 GiB RAM,
CPython 3.14.7, NumPy 2.5.5, SciPy 1.18.1. Each row is one fresh Python
process invoking the full publisher, with an empty destination on local
storage. Wall time includes Python startup and process shutdown; OS caches
were left warm. Peak working set is the sum of RSS across the process tree,
including shared pages more than once, sampled approximately every 100 ms
using psutil. Thread count includes idle library threads. Hash comparison
was performed after timing.

| Execution | Wall time | Peak working set | Peak threads | Identical outputs |
|---|---:|---:|---:|---:|
| Original serial publisher | 135.93 s | 416 MiB | 58 | 56/56 |
| Parent plus four workers, host BLAS defaults | 58.61 s | 1,197 MiB | 248 | 56/56 |
| Parent plus four workers, bounded nested pools | 52.34 s | 1,168 MiB | 97 | 56/56 |

The automatic build took 38.5% of the original wall time at about 2.8 times
the sampled working set. Its longest independent stage was the cross-panel
study (43.61 s), after the 6.13 s ledger export. The large difference between
serial and parallel execution motivates the default; small differences
between parallel runs also depend on background work and CPU power limits.
Use `--jobs 1` on memory-constrained hosts or when nesting in another
process-level scheduler.
