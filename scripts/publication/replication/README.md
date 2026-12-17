# Reproduction Kit · 17 December 2026

This archive reproduces the numerical study of saturated model productivity.
Start in an empty directory, extract the ZIP, and run from its root:

~~~sh
uv run --locked python run.py --verify-only
uv run --locked python run.py
~~~

The only required launcher is [uv](https://docs.astral.sh/uv/). The release
uses CPython 3.14 and uv 0.12.9. The first run may install Python and public
software dependencies. All evaluation records, prices, meter estimates and
field extracts are local. The driver consumes the frozen observations: it
makes no model calls, retrieves no new measurements and uses no account.
For a completely disconnected run with cached interpreters and packages:

~~~sh
uv run --offline --locked python run.py --offline
~~~

## Choose the starting point

| Starting point | Command |
|---|---|
| Input measurements and code (full reconstruction) | `uv run --locked python run.py` |
| Companion ZIP, beside this directory | `uv run --locked python run.py --evidence ../evidence.zip` |
| Extracted companion with `SHA256SUMS` at its root | `uv run --locked python run.py --evidence ../companion` |
| Previously generated local ledgers | `uv run --locked python run.py --reuse` |

The companion paths copy only the published base CSV and JSON files after
checking each companion checksum. Both modes recalculate the paper-specific
analyses, including the field checks and constrained choices. Comparisons
consistently use the kit's dated observations and code.

Optional flags may be combined:

* `--jobs 1` uses serial operation. The default runs up to four workers.
* `--tests` runs the bundled engine and reader tests.
* `--lean` checks the formal polygon certificate with an installed Lean
  4.36.0, using the versioned elan toolchain or an existing binary on PATH.
  See [the certificate](paper/checks/README.md).
* `--strict` requires byte-identical published outputs. Scientific
  calculations can agree across systems while PDF rendering or floating-point
  reductions change the final bytes.

## Outputs and computational order

1. `study` reconstructs the original workload, saturation, paired and
   replay ledgers with seed 117. `market --studies` builds the repriced
   market, tier comparisons, portfolio and quality solutions, transfer
   experiments and robust menus. The results are under `results/`.
2. [The analysis scripts](paper/analysis/) read those ledgers and the
   original [input snapshot](data/README.md). Two external inputs are
   already compact extracts: `paper/data/field-calls.csv` and
   [the VulcanBench release summaries](paper/data/practice-vulcan/README.md).
   The separate upstream extraction and refresh procedures are provenance
   records; the driver never selects those refresh modes.
3. The finite-horizon figure consumes the finite-cycle solutions. The
   decision, certificate and meter figures use the commitment, quality
   and practice results. The commitment and exposure tables consume the
   respective studies. The two pooling figures consume the full menu
   reconstruction. Independent scripts can run concurrently.
4. The paper's numerical extracts, vector figures and typeset table
   fragments appear in `paper/data/`, `paper/figures/` and `paper/tables/`.
   The manuscript source kit is separate. To typeset it with regenerated
   material, copy the latter two directories into its matching source root.

`SHA256SUMS` covers the distributed files except itself. `REFERENCE.json`
lists the expected base and paper outputs with SHA-256 digests. The driver
requires every listed output to be present and nonempty. It writes any
byte-level differences and stage timings to `reproduction.json`. Individual
command logs are in `.temp/logs/`. Source attribution and transformations
are documented in [SOURCES.md](SOURCES.md) and the [research notes](docs/).
The root `uv.lock` pins the engine, numerical dependencies and tests.
Scripts with inline dependencies use their own `.py.lock` files, keeping
the plotting environments independent.

## Reference run

On 17 December 2026, a fresh Windows x64 environment used CPython 3.14.7,
uv 0.12.9 and four workers. A clean offline reconstruction took 287
seconds including the 139 engine tests and Lean certificate. Its 105
base ledger files matched the release byte for byte. A companion-based
run skips the baseline and market stages (175 and 54 seconds respectively).
A companion-based run took 54.64 seconds and regenerated all
53 paper outputs byte for byte: 25 numerical extracts, 17 vector PDFs
and 11 TeX tables.
