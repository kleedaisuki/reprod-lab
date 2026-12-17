"""Reproduce the fixed-menu study from a priced market ledger."""

from __future__ import annotations

import json
from collections import defaultdict
from collections.abc import Iterator
from pathlib import Path
from statistics import median

from reprod_lab.capacity import Action, single_pool
from reprod_lab.catalog import Row, rows
from reprod_lab.market.ledger import Record, encode, write
from reprod_lab.planning.sparse_spi import (
    Retention,
    SparseChoice,
    UniformChoice,
    retention_bound,
    robust_tiers,
    select_spi,
    uniform_retention,
)
from reprod_lab.saturation import Spectrum


def _scopes(block: list[Row]) -> Iterator[tuple[str, list[Row]]]:
    yield "all", block
    subsets: defaultdict[str, list[Row]] = defaultdict(list)
    for r in block:
        if r["model"] in ("GPT-6.2 Sol", "GPT-6.2 Astra"):
            subsets["gpt-6.2"].append(r)
        if r["channel"] in {"api", "board"}:
            if r["weights"] == "open":
                subsets["open"].append(r)
            if r["provider"] in {"OpenAI", "Google", "Anthropic"}:
                subsets[r["provider"]].append(r)
    for key, subset in subsets.items():
        if len(subset) < len(block) and len({r["model"] for r in subset}) > 1:
            yield key, subset


def _caps(h: int, brands: int, n: int) -> Iterator[tuple[int | None, int | None]]:
    # Include the count that achieves the full menu and a two-choice reading,
    # even if a single option already saturates the envelope.
    for count in range(1, min(n, max(2, h)) + 1):
        yield count, None
    for count in range(1, min(brands, max(2, h)) + 1):
        yield None, count
    if n >= 3 and brands > 2 and n > brands:
        yield 3, 2


def _scenario(scope: str, block: list[Row]) -> Iterator[Record]:
    actions: list[Action] = []
    brand: dict[str, str] = {}
    groups: defaultdict[str, list[Action]] = defaultdict(list)
    for r in block:
        label: str = f"{r['model']} / {r['effort']}"
        option: Action = Action(label, float(r["p"]), json.loads(r["use"]))
        brand[label] = r["model"]
        actions.append(option)
        groups[r["model"]].append(option)
    if not single_pool(actions):
        # The portfolio solver values sublimits and complementary slack.
        return
    full: Spectrum = Spectrum.of(actions)
    h: int = len(full.curve.knots)
    ranked: list[str] = sorted(groups, key=lambda m: -Spectrum.of(groups[m]).index)
    solo: list[Action] = sorted(
        actions, key=lambda a: -(a.p * a.p / max(a.use.values()))
    )
    base: Row = block[0]
    for cap, models in _caps(h, len(groups), len(actions)):
        exact: SparseChoice = select_spi(
            actions, max_rows=cap, max_models=models, model_by_label=brand
        )
        selected: set[str] = set(ranked[:models])
        baseline: list[Action] = [a for a in solo if brand[a.label] in selected][:cap]
        limit: int = min(cap or h, models or h)
        worst: Retention = uniform_retention(exact.spectrum, full)
        # A full-envelope SPI choice is already the optimal uniform choice:
        # there is no missing price region for another branch to restore.
        robust: UniformChoice = (
            UniformChoice(
                worst.retained,
                worst.quality_floor,
                worst.failure_penalty,
                exact.spectrum,
                exact.retained,
            )
            if worst.retained == 1.0
            else robust_tiers(
                actions, max_rows=cap, max_models=models, model_by_label=brand
            )
        )
        yield {
            "panel": base["panel"],
            "metric": base["metric"],
            "channel": base["channel"],
            "plan": base["plan"],
            "scope": scope,
            "rows": len(actions),
            "models": len(groups),
            "bands": len(full.bands),
            "max_rows": cap,
            "max_models": models,
            "spi": exact.index,
            "full_spi": full.index,
            "retention": exact.retained,
            "greedy_spi": exact.greedy_index,
            "ranked_spi": Spectrum.of(baseline).index,
            "guarantee": retention_bound(full, limit),
            "states": exact.states,
            "selected_rows": encode(exact.labels),
            "selected_models": encode(exact.models),
            "uniform_retention": worst.retained,
            "uniform_floor": worst.quality_floor,
            "uniform_penalty": worst.failure_penalty,
            "robust_retention": robust.retained,
            "robust_spi": robust.spectrum.index,
            "robust_floor": robust.quality_floor,
            "robust_penalty": robust.failure_penalty,
            "robust_rows": encode(robust.labels),
        }


type Shape = tuple[str, str, tuple[tuple[str, str, str, str], ...]]


def _shape(block: list[Row]) -> Shape:
    """Same panel, lane and empirical rows up to a common credit multiplier."""
    unit: float = min(float(r["weekly_share_per_start"]) for r in block)
    return (
        block[0]["panel"],
        block[0]["channel"],
        tuple(
            sorted(
                (
                    r["model"],
                    r["effort"],
                    r["p"],
                    format(float(r["weekly_share_per_start"]) / unit, ".8g"),
                )
                for r in block
            )
        ),
    )


def _comparison(cases: list[Record], unit: str, channel: str, count: int) -> Record:
    # One denominator for all three tier limits. Exclude menus already
    # exhausted at two tiers, which mechanically retain 100% of value.
    sample: list[Record] = [
        r
        for r in cases
        if r["max_rows"] == count and (channel == "pooled" or r["channel"] == channel)
    ]
    near: list[Record] = [r for r in sample if r["retention"] >= 0.99]
    return {
        "unit": unit,
        "channel": channel,
        "max_rows": count,
        "cases": len(sample),
        "median_retained": median(r["retention"] for r in sample) if sample else None,
        "minimum_retained": min((r["retention"] for r in sample), default=None),
        "ranked_below_optimum": sum(
            r["ranked_spi"] < r["spi"] * (1 - 1e-10) for r in sample
        ),
        "greedy_below_optimum": sum(
            r["greedy_spi"] < r["spi"] * (1 - 1e-10) for r in sample
        ),
        "zero_uniform": sum(r["uniform_retention"] == 0 for r in sample),
        "at_least_99pct": len(near),
        "at_least_99pct_but_zero_uniform": sum(
            r["uniform_retention"] == 0 for r in near
        ),
        "median_best_uniform": median(r["robust_retention"] for r in sample)
        if sample
        else None,
        "median_spi_at_best_uniform": median(
            r["robust_spi"] / r["full_spi"] for r in sample
        )
        if sample
        else None,
    }


def run(market: Path, destination: Path) -> None:
    """Compare exact, marginal-greedy and top-individual policies on each shelf."""
    blocks: defaultdict[tuple[str, str, str], list[Row]] = defaultdict(list)
    for row in rows(market / "rows.csv"):
        blocks[(row["panel"], row["channel"], row["plan"])].append(row)
    primary: list[Record] = []
    unique: list[Record] = []

    def plans() -> Iterator[Record]:
        seen: set[Shape] = set()
        for block in blocks.values():
            for scope, subset in _scopes(block):
                records: list[Record] = list(_scenario(scope, subset))
                if (
                    records
                    and scope == "all"
                    and records[0]["bands"] >= 3
                    and block[0]["metric"] == "binary"
                    and block[0]["channel"] in {"api", "subscription"}
                ):
                    matched: list[Record] = [
                        r
                        for r in records
                        if r["max_models"] is None and r["max_rows"] <= 3
                    ]
                    primary.extend(matched)
                    shape: Shape = _shape(block)
                    if shape not in seen:
                        seen.add(shape)
                        unique.extend(matched)
                yield from records

    write(destination / "sparse.csv", plans())
    write(
        destination / "sparse_summary.csv",
        (
            _comparison(cases, unit, channel, k)
            for unit, cases in (("shelf", primary), ("shape", unique))
            for channel in ("pooled", "api", "subscription")
            for k in (1, 2, 3)
        ),
    )
