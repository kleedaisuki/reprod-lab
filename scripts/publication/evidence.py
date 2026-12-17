"""Build the portable Evidence Companion using the Python standard library.

The atlas is a numeric projection for fast local browsing. The original CSV
and JSON files are independently hashable, byte-for-byte copies. The offline
reader can inspect any full resource from the extracted archive via File API.
"""

from __future__ import annotations

import argparse
import base64
import csv
import gzip
import hashlib
import io
import json
import re
import tomllib
from collections import defaultdict
from collections.abc import Iterator, Mapping
from dataclasses import dataclass, field
from math import isclose
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

ROOT: Path = Path(__file__).resolve().parents[2]
TEMPLATES: Path = Path(__file__).with_suffix("")
DEFAULT: Path = ROOT / "results/paper/evidence.zip"
DATE: str = "2026-12-17"
MARKET: str = "results/market/"
POOLING: str = "paper/data/pooling.csv"
POOL_FIELDS: tuple[str, ...] = ("A", "A_over_I", "premium", "kappa", "best_over_I", "h")
type Record = dict[str, Any]
type Row = dict[str, str]

# The HTML caches a projection, not a second encoded copy of the complete
# 190+ MB tables. Derived solo rates can be reconstructed from p and debit.
PROJECT: dict[str, str] = {
    "rows": (
        "panel channel plan model effort provider weights harness status p "
        "weekly_share_per_start currency monthly_fee cost_per_attempt spi "
        "method benchmark_id meter_id benchmark_url meter_url calibration use"
    ),
    "models": (
        "panel channel plan model currency monthly_fee provider weights spi "
        "raw_passes peak_p choices best_row single_pool"
    ),
    "plans": (
        "panel channel plan currency monthly_fee spi raw_passes peak_p choices "
        "models best_row single_pool"
    ),
    "coverage": (
        "panel model effort harness p priced board api hosted archive "
        "subscription_count historical_plans api_method benchmark_id url"
    ),
    "pooling": "scope panel channel plan model I R " + " ".join(POOL_FIELDS),
}
KEYS: dict[str, str] = {
    "coverage": "panel model effort",
    "rows": "panel channel plan model effort",
    "models": "panel channel plan model",
    "plans": "panel channel plan",
    "pooling": "scope panel channel plan model",
}
COLLECTIONS: dict[str, str] = {
    "data": "Inputs",
    "results/market": "Market",
    "results/tiers": "Tiers",
    "results/portfolio": "Procurement",
    "results/properties": "Transfer",
    "results/robust": "Robust menus",
    "results/baseline": "Baseline",
    "paper/data": "Paper",
}
HIGHLIGHTS: frozenset[str] = frozenset(
    {
        "results/market/cache_switches.csv",
        "results/market/panels.csv",
        "results/market/sparse_summary.csv",
        "results/portfolio/dispatch.csv",
        "results/portfolio/quality.csv",
        "results/portfolio/quality_spi.csv",
        "results/portfolio/quality_summary.csv",
        "results/portfolio/summary.csv",
        "results/properties/native_clusters.csv",
        "results/tiers/interactions.csv",
        "results/tiers/evidence.csv",
    }
)

# Some numerical extracts rely on parent tables for their provenance.
NEBIUS: str = (
    "https://huggingface.co/datasets/nebius/SWE-rebench-leaderboard-trajectories/"
)
REVISION: str = "ed7fa382d5a6bbdd1524a0fde184f76fc88982e8"
PROBE: str = "https://github.com/kongleiwork-art/codex-cost/tree/5f71655b14b63cc407c70eeb5314dd52efe47961/research"
TB: str = "https://www.tbench.ai/?efforts=all"
ZAPIER: str = "https://zapier.com/benchmarks"
EXTRA: dict[str, tuple[str, ...]] = {
    "data/benchmarks/trials.csv": (
        NEBIUS + "tree/" + REVISION,
        NEBIUS + "blob/" + REVISION + "/LEGAL.md",
    ),
    "data/benchmarks/automation.csv": (ZAPIER,),
    "data/field/cycles.csv": (
        "https://github.com/data-john/SubscriptionBench/blob/7cc2a1f9fd3433da6d94926f54d15f457ec61fc0/site/data/benchmark_data.json",
    ),
    "data/field/overlapping_meters.csv": (
        "https://github.com/simonether/skill-placebo/blob/caeb74c060f5c9523d101abc926b5a309f85d693/METHOD.md",
    ),
    "data/observations/native_trials.csv": (TB,),
    "data/observations/native_audit.csv": (TB,),
    "data/observations/vals_categories.csv": (
        "https://www.vals.ai/benchmarks/terminal-bench-4-1",
    ),
    "data/quotas/effort_probes.csv": (PROBE,),
    "data/quotas/probe_calibrations.csv": (PROBE,),
    "data/tier/claude.csv": (
        "https://tokenusage.dev/publications/oct-26-claude-vs-codex-tokens",
        "https://tokenusage.dev/data/oct-26-claude-vs-codex-tokens.csv",
        "https://wokey.ai/claude-pro-vs-max",
    ),
}
ATTRIBUTIONS: dict[str, str] = {
    "huggingface.co/datasets/nebius/SWE-rebench-leaderboard-trajectories": "Nebius · SWE-rebench trajectory compilation · CC BY 4.0; selected trials and summaries. See source notices.",
    "tokenusage.dev/": "tokenusage.dev · Research note 009 · measured Claude rows from the CC BY 4.0 CSV compilation, scaled to millions.",
    "wokey.ai/claude-pro-vs-max": "Wokey · Claude Pro vs Max vs Ultra · CC BY 4.0 dataset; selected summaries and aligned weeks.",
}


def serialized(value: object, *, indent: int | None = None) -> bytes:
    return (
        json.dumps(
            value,
            ensure_ascii=False,
            allow_nan=False,
            indent=indent,
            separators=(",", ":") if indent is None else None,
        )
        + "\n"
    ).encode()


def table(rows: list[Row]) -> bytes:
    out: io.StringIO = io.StringIO(newline="")
    writer: csv.DictWriter[str] = csv.DictWriter(
        out, list(rows[0]), lineterminator="\n"
    )
    writer.writeheader()
    writer.writerows(rows)
    return out.getvalue().encode()


def materials(root: Path) -> Iterator[tuple[str, Path]]:
    # Keep a closed input set, independent of temporary builds or the names
    # of the other distributed artifacts, including earlier evidence releases.
    for folder in ("data", "results", "paper/data"):
        for path in sorted((root / folder).rglob("*"), key=lambda p: p.as_posix()):
            name: str = path.relative_to(root).as_posix()
            if path.suffix not in (".csv", ".json") or name.startswith(
                "results/paper/"
            ):
                continue
            if path.is_file() and not any(k.startswith(".") for k in Path(name).parts):
                yield name, path


def descriptions() -> dict[str, dict[str, str]]:
    return tomllib.loads((TEMPLATES / "tables.toml").read_text(encoding="utf-8"))


def describe(name: str, titles: Mapping[str, Mapping[str, str]]) -> tuple[str, str]:
    path: Path = Path(name)
    parent: str = path.parent.as_posix()
    identity: str = path.stem
    text: str = titles.get(parent, {}).get(identity, "")
    if text:
        title, _, note = text.partition(" | ")
        return title, note
    title_fallback: str = re.sub(r"[-_]", " ", identity).capitalize()
    if parent == "results/portfolio/examples":
        return (
            title_fallback,
            "One complete constraint set for the portfolio optimizer.",
        )
    if parent.startswith("paper/data"):
        return (
            title_fallback,
            "Numerical supplement to the paper; see the column names and the associated experiment.",
        )
    raise ValueError(f"{name}: describe this resource in the evidence table index")


def check_input(path: str, payload: bytes) -> None:
    if re.search(
        rb"(?:[a-zA-Z]:[\\/](?:Users|Code|home|tmp)[\\/]|file://|/(?:Users|home)/[^/\s]+/)",
        payload,
    ):
        raise ValueError(f"{path}: contains a machine-specific location")


def panel_guide(root: Path) -> list[Row]:
    details: dict[str, Row] = {}
    for source in ("aa", "legacy"):
        path: Path = root / f"data/market/{source}/{source}_panels.csv"
        with path.open(encoding="utf-8-sig", newline="") as stream:
            for r in csv.DictReader(stream):
                key: str = r["panel"]
                label: str = r["label"]
                if source == "aa":
                    label = f"AA · {label}"
                if key.startswith("native"):
                    label = f"Native board · {label}"
                details[key] = {
                    "label": label,
                    "tasks": r["tasks"],
                    "repeats": r["repeats"],
                    "notes": r["notes"],
                    "url": r["source_url"],
                }
    for key, label, tasks, repeats, note, url in (
        (
            "vals",
            "Vals · Terminal-Bench 4.1",
            "66",
            "3",
            "Independent harness runs on the shared task set.",
            "https://www.vals.ai/benchmarks/terminal-bench-4-1",
        ),
        (
            "agents",
            "AA · Coding Agent Index 2.1",
            "",
            "",
            "Equal weights on three component evaluations; includes partial credit.",
            "https://artificialanalysis.ai/agents/coding-agents",
        ),
        (
            "automation",
            "Zapier · AutomationBench 1.5.3",
            "100",
            "5",
            "Pass rate over individual workflow executions.",
            ZAPIER,
        ),
        (
            "automation_legacy",
            "Zapier · AutomationBench 1.0.6",
            "657",
            "1",
            "Older strict end-state workflow set.",
            ZAPIER,
        ),
    ):
        details[key] = {
            "label": label,
            "tasks": tasks,
            "repeats": repeats,
            "notes": note,
            "url": url,
        }
    with (root / MARKET / "panels.csv").open(
        encoding="utf-8-sig", newline=""
    ) as stream:
        return [
            {"panel": r["panel"], "metric": r["metric"], **details[r["panel"]]}
            for r in csv.DictReader(stream)
        ]


@dataclass
class Inventory:
    descriptions: dict[str, dict[str, str]]
    resources: list[Record] = field(default_factory=list)
    projection: dict[str, Record] = field(default_factory=dict)
    references: defaultdict[str, set[str]] = field(
        default_factory=lambda: defaultdict(set)
    )
    preview: dict[str, list[str]] = field(default_factory=dict)
    embedded: dict[str, str] = field(default_factory=dict)
    inline_bytes: int = 0

    def add(self, name: str, raw: bytes) -> None:
        path: Path = Path(name)
        title, note = describe(name, self.descriptions)
        collection: str = next(
            label
            for prefix, label in COLLECTIONS.items()
            if name.startswith(prefix + "/")
        )
        entry: Record = {
            "name": re.sub(r"[^a-z0-9._-]", "-", name.lower()),
            "path": name,
            "title": title,
            "description": note,
            "collection": collection,
            "format": path.suffix[1:],
            "encoding": "utf-8",
            "bytes": len(raw),
            "hash": "sha256:" + hashlib.sha256(raw).hexdigest(),
        }
        check_input(name, raw)
        if path.suffix == ".csv":
            self._csv(name, raw, entry)
        else:
            data: Any = json.loads(raw)
            entry["rows"] = 1
            entry["columns"] = list(data) if isinstance(data, dict) else []
        # The paper's small numerical tables and JSON contracts are available
        # on first open. Large tables remain browsable via local file handles.
        if (
            collection == "Paper" or path.suffix == ".json" or name in HIGHLIGHTS
        ) and self.inline_bytes + len(raw) <= 5_000_000:
            self.embedded[name] = raw.decode("utf-8-sig")
            self.inline_bytes += len(raw)
        self.resources.append(entry)
        for link in EXTRA.get(name, ()):
            self.references[link].add(name)

    def _csv(self, name: str, raw: bytes, entry: Record) -> None:
        stream: io.TextIOWrapper = io.TextIOWrapper(
            io.BytesIO(raw), encoding="utf-8-sig", newline=""
        )
        reader: Iterator[list[str]] = csv.reader(stream)
        fields: list[str] = next(reader)
        entry["columns"] = fields
        item: str = (
            Path(name).stem if name.startswith(MARKET) or name == POOLING else ""
        )
        columns: list[str] = PROJECT.get(item, "").split()
        offsets: list[int] = [fields.index(k) for k in columns]
        keys: list[int] = [fields.index(k) for k in KEYS.get(item, "").split()]
        if keys:
            entry["key"] = KEYS[item].split()
        unique: set[tuple[str, ...]] = set()
        links: list[int] = [
            i
            for i, k in enumerate(fields)
            if k.endswith(("_url", "_source")) or k in ("url", "source", "reference")
        ]
        projected: list[list[str]] = []
        count: int = 0
        for row in reader:
            if not row:
                continue
            count += 1
            if len(row) != len(fields):
                raise ValueError(
                    f"{name}: record {count}: row width {len(row)} != {len(fields)}"
                )
            if count == 1:
                self.preview[name] = [
                    v if len(v) <= 200 else v[:199] + "…" for v in row
                ]
            for i in links:
                if row[i].startswith(("https://", "http://")):
                    self.references[row[i]].add(name)
            if offsets:
                key: tuple[str, ...] = tuple(row[i] for i in keys)
                if key in unique:
                    raise ValueError(f"{name}: ambiguous ledger row {key}")
                unique.add(key)
                projected.append([row[i] for i in offsets])
        entry["rows"] = count
        if offsets:
            self.projection[item] = {"fields": columns, "rows": projected}

    def attach_pooling(self) -> None:
        """Join supplemental values by menu identity, preserving the original row.

        Include six numbers per menu rather than another copy of the large
        knot and fingerprint fields. The independent browser kernel rebuilds
        the frontier from the debits before comparing the two area measures.
        """
        if "pooling" not in self.projection:
            raise ValueError(
                f"{POOLING} is required; build the pooled floor area ledger before publication"
            )
        atlas: Record = self.projection.pop("pooling")
        key: tuple[str, ...] = tuple(KEYS["pooling"].split())
        lookup: dict[tuple[str, ...], tuple[int, Row]] = {}
        for n, values in enumerate(atlas["rows"], 1):
            r: Row = dict(zip(atlas["fields"], values, strict=True))
            lookup[tuple(r[k] for k in key)] = (n, r)
        for scope in ("model", "plan"):
            table_data: Record = self.projection[scope + "s"]
            columns: list[str] = table_data["fields"]
            for record in table_data["rows"]:
                original: Row = dict(zip(columns, record, strict=True))
                identity: tuple[str, ...] = (
                    scope,
                    *(original.get(k, "") for k in key[1:]),
                )
                if identity not in lookup:
                    raise ValueError(f"{POOLING}: expected an area for {identity}")
                position, item = lookup.pop(identity)
                for published, rebuilt in (("spi", "I"), ("raw_passes", "R")):
                    if not isclose(
                        float(original[published]),
                        float(item[rebuilt]),
                        rel_tol=1e-10,
                        abs_tol=1e-12,
                    ):
                        raise ValueError(
                            f"{POOLING}:{position}: mismatched {rebuilt} for {identity}"
                        )
                record.extend(item[k] for k in POOL_FIELDS)
                record.append(str(position))
            columns.extend([*POOL_FIELDS, "pooling_record"])
        if lookup:
            raise ValueError(f"{POOLING}: unmatched menu {next(iter(lookup))}")

    def sources(self) -> list[Row]:
        return [
            {
                "domain": urlsplit(url).netloc,
                "url": url,
                "resources": " | ".join(sorted(names)),
                "attribution": next(
                    (label for key, label in ATTRIBUTIONS.items() if key in url), ""
                ),
            }
            for url, names in sorted(self.references.items())
        ]

    def audit(self, market: Record) -> None:
        keyed: dict[str, Record] = {r["path"]: r for r in self.resources}
        if len({r["name"] for r in self.resources}) != len(keyed):
            raise ValueError("Nonunique data package resource name")
        for filename, digest in market["sha256"].items():
            if keyed["data/" + filename]["hash"] != "sha256:" + digest:
                raise ValueError(f"{filename}: market and source snapshots differ")
        for slug, count in (
            ("coverage", "measurements"),
            ("rows", "rows"),
            ("plans", "shelves"),
        ):
            if keyed[f"{MARKET}{slug}.csv"]["rows"] != market[count]:
                raise ValueError(f"Market manifest disagrees on {slug}")

        def unpack(slug: str) -> Iterator[Row]:
            data: Record = self.projection[slug]
            for row in data["rows"]:
                yield dict(zip(data["fields"], row, strict=True))

        measurements: dict[tuple[str, str, str], float] = {
            (r["panel"], r["model"], r["effort"]): float(r["p"])
            for r in unpack("coverage")
            if r["priced"] == "1"
        }
        matched: set[tuple[str, str, str]] = set()
        for row in unpack("rows"):
            identity: tuple[str, str, str] = (row["panel"], row["model"], row["effort"])
            p: float = measurements[identity]
            d: float = float(row["weekly_share_per_start"])
            if float(row["p"]) != p or not isclose(
                p * p / d, float(row["spi"]), rel_tol=1e-12
            ):
                raise ValueError(
                    f"{identity}: price transfer changed the source measurement or score"
                )
            matched.add(identity)
        if (
            matched != measurements.keys()
            or len(matched) != market["priced_measurements"]
        ):
            raise ValueError(
                "Priced settings and measurement coverage have different keys"
            )


def guide(inventory: Inventory) -> bytes:
    sections: list[str] = [
        (TEMPLATES / "dictionary.md").read_text(encoding="utf-8").rstrip()
    ]
    for group in COLLECTIONS.values():
        members: list[Record] = [
            r for r in inventory.resources if r["collection"] == group
        ]
        if members:
            sections.append("### " + group)
        for entry in members:
            columns: str = ", ".join(f"`{k}`" for k in entry["columns"])
            title: str = f"**[{entry['title']}]({entry['path']})** — {entry['rows']:,} {'rows' if entry['format'] == 'csv' else 'document'}. {entry['description']}"
            sections.append(title + ("  \n" + columns if columns else ""))
    return ("\n\n".join(sections) + "\n").encode()


def atlas(inventory: Inventory, panels: list[Row], sources: list[Row]) -> bytes:
    payload: bytes = serialized(
        {
            "ledgers": inventory.projection,
            "tables": inventory.resources,
            "sources": sources,
            "samples": inventory.preview,
            "inline": inventory.embedded,
            "panels": panels,
        }
    )
    packed: str = base64.b64encode(
        gzip.compress(payload, compresslevel=6, mtime=0)
    ).decode("ascii")
    template: str = (TEMPLATES / "atlas.html").read_text(encoding="utf-8")
    if any(template.count(marker) != 1 for marker in ("{{PAYLOAD}}", "{{KERNEL}}")):
        raise ValueError("Missing or repeated atlas payload or kernel marker")
    kernel: str = (TEMPLATES / "rebuild.js").read_text(encoding="utf-8")
    return (
        template.replace("{{PAYLOAD}}", packed).replace("{{KERNEL}}", kernel).encode()
    )


def readme(files: int, observations: int, routes: int, citations: int) -> bytes:
    return f"""EVIDENCE COMPANION  |  17 DECEMBER 2026

Extract the entire archive and open index.html in a current desktop browser.
The Atlas's ledger search, worked example and citation register run locally.
Pooled floor area joins each menu to its area A, SPI I, pooling premium
A/I − 1 and best-point share H/I. Rebuild a menu for the independent
integral, the quarter-circle comparison and the all-menu check.
Its full-table reader can open an extracted CSV or JSON of your choice.
The Evidence Atlas uses the browser's built-in Compression Streams API.
Any spreadsheet, text editor or data analysis tool can read the original files.

{observations:,} measured settings · {routes:,} priced route records
{files:,} numerical resources · {citations:,} source references

DATA_DICTIONARY.md    Units, joins, attribution, examples and ordered fields
PANELS.csv            Task populations, scoring units and source links
SOURCES.csv           Citation Register; vertical bars separate resource names
datapackage.json      Machine-readable resource catalog and hashes
SHA256SUMS            SHA-256 for each uncompressed member except this list

data/                 Dated measurements, tariff cards and metering evidence
results/market/       One record per route, menu, whole purchase or listed gap
results/tiers/        Product grades, matched prices and allowance scenarios
results/portfolio/    Cost-constrained decisions, dispatch and exact boundaries
results/properties/   Comparisons within and across workload populations
results/robust/       Selection under changing workloads
results/baseline/     Original population and auxiliary service experiments
paper/data/           Numerical exhibits and additional paper experiments
paper/data/pooling.csv All menu areas, dimensionless ratios and frontier knots

Original CSV and JSON files retain their relative names and original bytes.
JSON objects inside CSV are encoded in standard double-quoted cells.
Local references to analysis programs in the extract notes are relative
to the source distribution in the separate Reproduction Kit.
No private account, network access or software installation is needed.
Following a cited source is optional and opens the publisher's site.
For third-party attribution and transformations see DATA_DICTIONARY.md,
section 'Reuse and attribution'. The separate Reproduction Kit contains
the complete experimental procedures for generating the tables.
""".encode()


def publish(root: Path, destination: Path) -> Record:
    inventory: Inventory = Inventory(descriptions())
    market: Record = json.loads((root / MARKET / "manifest.json").read_bytes())
    if market["snapshot"] != DATE:
        raise ValueError("Review date-specific findings against the new snapshot")
    checksums: dict[str, str] = {}
    destination.parent.mkdir(exist_ok=True, parents=True)
    with ZipFile(
        destination, "w", compression=ZIP_DEFLATED, compresslevel=6
    ) as archive:

        def add(name: str, raw: bytes) -> None:
            if name in checksums:
                raise ValueError(f"Duplicate evidence member {name}")
            member: ZipInfo = ZipInfo(name, (2026, 12, 17, 0, 0, 0))
            member.create_system = 3
            member.external_attr = 0o100644 << 16
            archive.writestr(member, raw, compress_type=ZIP_DEFLATED, compresslevel=6)
            checksums[name] = hashlib.sha256(raw).hexdigest()

        for name, path in materials(root):
            raw: bytes = path.read_bytes()
            inventory.add(name, raw)
            add(name, raw)
        for notice in sorted(
            (root / "paper/data").rglob("*"), key=lambda p: p.as_posix()
        ):
            if notice.is_file() and notice.stem.upper() in {
                "LICENSE",
                "NOTICE",
                "COPYING",
                "CITATION",
                "README",
            }:
                add(notice.relative_to(root).as_posix(), notice.read_bytes())
        inventory.audit(market)
        inventory.attach_pooling()
        sources: list[Row] = inventory.sources()
        panels: list[Row] = panel_guide(root)
        add(
            "README.txt",
            readme(
                len(inventory.resources),
                market["measurements"],
                market["rows"],
                len(sources),
            ),
        )
        add("SOURCES.csv", table(sources))
        add("PANELS.csv", table(panels))
        add("DATA_DICTIONARY.md", guide(inventory))
        add(
            "datapackage.json",
            serialized(
                {
                    "profile": "data-package",
                    "name": "spi-evidence",
                    "title": "Evidence Companion",
                    "snapshot": DATE,
                    "resources": inventory.resources,
                },
                indent=2,
            ),
        )
        html: bytes = atlas(inventory, panels, sources)
        add("index.html", html)
        add(
            "SHA256SUMS",
            "".join(
                f"{digest}  {name}\n" for name, digest in sorted(checksums.items())
            ).encode(),
        )
    with ZipFile(destination) as check:
        for name, digest in checksums.items():
            if hashlib.sha256(check.read(name)).hexdigest() != digest:
                raise ValueError(f"Failed publication check: {name}")
        expanded: int = sum(member.file_size for member in check.infolist())
    with destination.open("rb") as stream:
        digest_zip: str = hashlib.file_digest(stream, "sha256").hexdigest()
    return {
        "resources": len(inventory.resources),
        "sources": len(sources),
        "panels": len(panels),
        "bytes": destination.stat().st_size,
        "expanded_bytes": expanded,
        "atlas_bytes": len(html),
        "sha256": digest_zip,
    }


def main() -> None:
    parser: argparse.ArgumentParser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=DEFAULT)
    args: argparse.Namespace = parser.parse_args()
    print(json.dumps(publish(ROOT, args.output), indent=2))


if __name__ == "__main__":
    main()
