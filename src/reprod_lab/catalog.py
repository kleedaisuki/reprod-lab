"""Versioned observations. A benchmark statistic and a meter are separate facts."""

from __future__ import annotations

import csv
from collections import defaultdict
from collections.abc import Iterator, Mapping
from dataclasses import dataclass, replace
from math import isclose, isfinite
from pathlib import Path
from statistics import fmean

type Row = dict[str, str]

WEEKS_PER_MONTH: float = 365.2425 / 84
EFFORTS: tuple[str, ...] = (
    "none",
    "low",
    "medium",
    "high",
    "xhigh",
    "max",
    "persistent",
)
AA: tuple[str, ...] = ("terminal", "science", "documents", "frontier")
PANELS: tuple[str, ...] = ("native", "vals", *AA, "agents", "automation", "rebench")
PARTIAL_CREDIT: frozenset[str] = frozenset(("agents", "frontier"))
# Only merge spelling variants, never "latest" with a dated revision.
ALIASES: dict[str, str] = {
    "MiniMax-M3": "MiniMax M3",
    "MiniMax-M4": "MiniMax M4",
    "GLM 5.4": "GLM-5.4",
    "GLM-5.3 Flash": "GLM-5.3-Flash",
    "Qwen 4 Max": "Qwen4 Max",
    "Hy4 flash": "Hy4 Flash",
    "MiMo-V2.6-Pro": "MiMo V2.6 Pro",
    "MiMo-V2.6-Flash": "MiMo V2.6 Flash",
}


def canonical(model: str) -> str:
    name: str = model.removesuffix(" ($$$$)")
    return ALIASES.get(name, name)


def market_table(data: Path, stem: str) -> Path:
    """Resolve a benchmark table in grouped and pre-migration snapshots."""
    root: Path = data / "market"
    grouped: Path = root / stem.partition("_")[0] / f"{stem}.csv"
    # Resolve each table separately so an in-progress migration preserves
    # observations, headline selection and API reference cards together.
    return grouped if grouped.is_file() else root / grouped.name


def rows(path: Path) -> Iterator[Row]:
    with path.open(encoding="utf-8-sig", newline="") as stream:
        reader: csv.DictReader = csv.DictReader(stream)
        for line, row in enumerate(reader, 2):
            if None in row or None in row.values():
                raise ValueError(f"{path}:{line} — column count differs from header")
            yield row


def number(row: Mapping[str, str], key: str) -> float | None:
    raw: str = row.get(key, "")
    if not raw:
        return None
    x: float = float(raw)
    if not isfinite(x) or x < 0:
        raise ValueError(f"{row.get('id', row.get('model'))}: invalid {key} {raw}")
    return x


@dataclass(frozen=True, slots=True)
class Tokens:
    """Per-trajectory million tokens or disjoint prices per million."""

    fresh: float
    write: float
    read: float
    out: float

    def dot(self, rates: Tokens) -> float:
        return (
            self.fresh * rates.fresh
            + self.write * rates.write
            + self.read * rates.read
            + self.out * rates.out
        )

    @property
    def as_writes(self) -> Tokens:
        return Tokens(0, self.fresh + self.write, self.read, self.out)


@dataclass(frozen=True, slots=True)
class Observation:
    panel: str
    model: str
    effort: str
    harness: str
    p: float
    usd: float
    source: str
    tokens: Tokens | None = None
    seconds: float | None = None
    repeats: tuple[
        float, ...
    ] = ()  # pass@2 ... pass@K, NOT repeated independent draws.
    source_id: str = ""
    # Older snapshots only had tokens for the headline variant. Newer
    # exports carry that UI fact separately from token availability.
    headline: bool | None = None
    # A missing bill can still have complete token telemetry. Only an
    # independent price card can turn such a run into a priced route.
    token_only: bool = False

    def __post_init__(self) -> None:
        if (
            not self.panel.strip()
            or not 0 <= self.p <= 1
            or not (
                0 < self.usd < float("inf")
                or (self.token_only and self.usd == 0 and self.tokens is not None)
            )
        ):
            raise ValueError(f"Invalid observation: {self}")

    @property
    def name(self) -> str:
        return f"{self.model} / {self.effort}"


@dataclass(frozen=True, slots=True)
class Meter:
    row: Row
    rates: Tokens | None
    five_hour_rates: Tokens | None = None

    @property
    def plan(self) -> str:
        return self.row["plan"]

    @property
    def model(self) -> str:
        return canonical(self.row["model"])

    @property
    def pool(self) -> str:
        return self.row["pool"]

    @property
    def key(self) -> str:
        return self.row["id"]

    @property
    def price(self) -> tuple[str, float]:
        if self.row.get("monthly_fee_cny"):
            return "CNY", float(self.row["monthly_fee_cny"])
        return "USD", float(self.row["monthly_fee_usd"])


def benchmark(row: Row) -> Observation:
    """Parse a board row. The owning snapshot supplies its panel registry."""
    tokens: Tokens | None = None
    if row["read_m"]:
        tokens = Tokens(
            float(row["fresh_m"]),
            float(row["write_m"] or 0),
            float(row["read_m"]),
            float(row["output_m"]),
        )
    return Observation(
        row["panel"],
        canonical(row["model"]),
        row["effort"],
        row["harness"],
        float(row["reward"]),
        float(row["api_usd"] or 0),
        row["source_url"],
        tokens,
        number(row, "agent_seconds"),
        tuple(float(row[f"pass_at_{k}"]) for k in range(2, 6) if row[f"pass_at_{k}"]),
        row["observation_id"],
        token_only=not row["api_usd"],
    )


def _automation(row: Row) -> Observation:
    return Observation(
        "automation",
        canonical(row["model"]),
        row["effort"],
        "Zapier",
        float(row["pass_at_1"]),
        float(row["cost_usd"]),
        "https://zapier.com/benchmarks",
        source_id=f"{row['version']} / {row['model']} / {row['effort']}",
    )


def _rebench(path: Path) -> Iterator[Observation]:
    """The subset with a verified three-class reconstruction of billed spend."""
    rates: dict[str, tuple[str, Tokens]] = {
        "gpt-5.5": ("GPT-5.5", Tokens(5, 5, 0.5, 30)),
        "gpt-5.4": ("GPT-5.4", Tokens(2.5, 2.5, 0.25, 15)),
        "gemini-3.1-pro-preview": ("Gemini 3.1 Pro Preview", Tokens(2, 2, 0.2, 12)),
        "gemini-3.5-flash": ("Gemini 3.5 Flash", Tokens(1.5, 1.5, 0.15, 9)),
        "glm-5.1": ("GLM-5.1", Tokens(1.4, 1.4, 0.26, 4.4)),
        "kimi-k2.6": ("Kimi K2.6", Tokens(0.95, 0.95, 0.16, 4)),
        "minimax-m3": ("MiniMax M3", Tokens(0.6, 0.6, 0.12, 2.4)),
    }
    groups: defaultdict[str, list[Row]] = defaultdict(list)
    for r in rows(path):
        if r["scaffold"] == "swelike-py" and r["model"] in rates:
            groups[r["agent_config_id"]].append(r)
    for key, block in groups.items():
        name, card = rates[block[0]["model"]]
        for r in block:
            read: float = float(r["cached_input_tokens"]) / 1e6
            tokens: Tokens = Tokens(
                float(r["reported_input_tokens"]) / 1e6 - read,
                0,
                read,
                float(r["output_tokens"]) / 1e6,
            )
            if not isclose(tokens.dot(card), float(r["cost_usd"]), abs_tol=1e-8):
                raise ValueError(f"{key} / {r['task_id']}: rate card no longer matches")

        def mean(column: str, items: list[Row] = block) -> float:
            return fmean(float(x[column]) for x in items)

        cached: float = mean("cached_input_tokens") / 1e6
        yield Observation(
            "rebench",
            name,
            block[0]["effort"],
            "swelike-py",
            mean("success"),
            mean("cost_usd"),
            "https://huggingface.co/datasets/nebius/SWE-rebench-leaderboard-trajectories",
            Tokens(
                mean("reported_input_tokens") / 1e6 - cached,
                0,
                cached,
                mean("output_tokens") / 1e6,
            ),
            mean("duration_s"),
            source_id=key,
        )


def usd_rates(r: Row) -> Tokens | None:
    if not r.get("input_per_m") or not r.get("output_per_m"):
        return None
    fresh: float = float(r["input_per_m"])
    write: float = number(r, "cached_write_per_m") or fresh
    # Some gateways list explicit *storage* in this slot, e.g. Gemini per hour.
    # An implicit cache miss still incurs at least the fresh-input price.
    return Tokens(
        fresh,
        max(fresh, write),
        float(r["cached_read_per_m"] or fresh),
        float(r["output_per_m"]),
    )


def _claude_rates(r: Row, window: str) -> Tokens | None:
    if not r[f"{window}_input"]:
        return None
    return Tokens(
        *(
            float(r[f"{window}_{k}"])
            for k in ("input", "cache_write", "cache_read", "output")
        )
    )


@dataclass(slots=True)
class Catalog:
    observations: dict[str, list[Observation]]
    meters: dict[str, Meter]
    reference: dict[str, Tokens]
    grants: dict[str, float]

    @classmethod
    def load(cls, data: Path) -> Catalog:
        obs: dict[str, list[Observation]] = {panel: [] for panel in PANELS}
        reference: dict[str, Tokens] = {}
        audit_path: Path = data / "observations/native_audit.csv"
        # A regrade can time the verifier alone. With identical token totals
        # and a matched release, carry forward the original execution time.
        original_time: dict[str, float] = (
            {
                r["observation_id"]: float(r["original_seconds"])
                for r in rows(audit_path)
                if r["original_seconds"] and r["original_row_id"]
            }
            if audit_path.is_file()
            else {}
        )
        for r in rows(data / "observations/leaderboards.csv"):
            x: Observation = benchmark(r)
            if x.panel == "native" and x.source_id in original_time:
                x = replace(x, seconds=original_time[x.source_id])
            obs[x.panel].append(x)
            if r["price_in"] and r["price_read"] and r["price_out"]:
                base: float = float(r["price_in"])
                write: float = base * (
                    1.25 if x.model.startswith(("GPT-", "Claude ")) else 1
                )
                reference[x.model] = Tokens(
                    base, write, float(r["price_read"]), float(r["price_out"])
                )
        obs["automation"] = [
            _automation(r) for r in rows(data / "benchmarks/automation.csv")
        ]
        obs["rebench"] = list(_rebench(data / "benchmarks/trials.csv"))
        for panel, items in obs.items():
            if len({x.name for x in items}) != len(items):
                raise ValueError(
                    f"{panel}: distinguish multiple harnesses for a model and effort"
                )
        quotas: Path = data / "quotas"
        rates: dict[tuple[str, str, str], Row] = {
            (r["plan"], r["model"], r["mode"]): r
            for r in rows(quotas / "claude_rates.csv")
        }
        meters: dict[str, Meter] = {}
        grants: dict[str, float] = {}
        for file in ("weekly", "google", "claude", "others"):
            for r in rows(quotas / f"{file}.csv"):
                if r["id"] in meters:
                    raise ValueError(f"Duplicate meter: {r['id']}")
                if file == "claude" and r["basis"] == "token_model":
                    key: tuple[str, str, str] = (
                        r["plan"],
                        r["model"],
                        r["id"].rsplit("-", 1)[1],
                    )
                    rate: Row = rates[key]
                    meter: Meter = Meter(
                        r,
                        _claude_rates(rate, "weekly"),
                        _claude_rates(rate, "five_hour"),
                    )
                    grants[meter.plan] = float(rate["monthly_api_credit_usd"])
                else:
                    meter = Meter(r, usd_rates(r))
                meters[meter.key] = meter
        return cls(obs, meters, reference, grants)
