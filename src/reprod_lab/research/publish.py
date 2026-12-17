"""Reproduce the cross-channel study and offline readers from the checked-in inputs."""

from __future__ import annotations

import hashlib
import json
import os
import sys
from collections import Counter
from collections.abc import Callable, Mapping, Sequence
from concurrent.futures import Future, ProcessPoolExecutor, as_completed
from contextlib import ExitStack
from pathlib import Path
from time import perf_counter

from reprod_lab.catalog import WEEKS_PER_MONTH, Catalog
from reprod_lab.market import economics as market_economics
from reprod_lab.market import shocks as market_shocks
from reprod_lab.market import tier_effects
from reprod_lab.market import tiers as tier_study
from reprod_lab.market.ledger import (
    BUDGET,
    PARTIAL,
    REFERENCE_USD_PER_CNY,
    Listing,
    Record,
    Shelf,
    export,
)
from reprod_lab.market.sources import market, snapshot
from reprod_lab.readers import atlas
from reprod_lab.readers import tiers as tier_view
from reprod_lab.research import _init_worker


def inventory(book: Mapping[Shelf, Sequence[Listing]]) -> Record:
    """Count named products, measurements and options at their own grains."""
    counts: Record = {}
    for channel in sorted({s[1] for s in book}):
        rows: list[Listing] = [
            i for key, menu in book.items() if key[1] == channel for i in menu
        ]
        counts[channel] = {
            "rows": len(rows),
            "plans": len({x.plan for x in rows}),
            "panels": len({x.obs.panel for x in rows}),
            "models": len({x.model for x in rows}),
            "open_weight_models": len(
                {x.model for x in rows if x.api.weights == "open"}
            ),
            "by_method": dict(sorted(Counter(x.method for x in rows).items())),
        }
    return counts


def _properties(data: Path, market: Path) -> None:
    from reprod_lab.readers import transfer
    from reprod_lab.research import properties

    analytics: Path = market.parent / "properties"
    properties.run(market, analytics)
    properties.native_clusters(data, analytics)
    transfer.build(market.parent)


def _sparse(_data: Path, market: Path) -> None:
    from reprod_lab.research import compression

    compression.run(market, market)


def _portfolio(data: Path, market: Path) -> None:
    from reprod_lab.readers import budget
    from reprod_lab.research import portfolios, quality_map

    portfolio: Path = market.parent / "portfolio"
    portfolios.run(data, portfolio)
    quality_map.run(data, portfolio)
    budget.build(portfolio, portfolio / "chooser.html", market=market)


def _robust(_data: Path, market: Path) -> None:
    from reprod_lab.planning import robust_menu
    from reprod_lab.readers import robust

    robust_menu.run(market / "rows.csv", market.parent / "robust")
    robust.build(market.parent)


def _atlas(_data: Path, market: Path) -> None:
    atlas.build(market, market / "atlas.html")


type Study = tuple[str, Callable[[Path, Path], None]]


def _run(study: Study, data: Path, market: Path) -> None:
    label, run = study
    start: float = perf_counter()
    try:
        run(data, market)
    except Exception as error:
        error.add_note(f"market | {label}, data={data}, market={market}")
        raise
    print(
        f"market | {label}: {perf_counter() - start:.2f}s", file=sys.stderr, flush=True
    )


def publish(
    data: Path, destination: Path, *, studies: bool = False, jobs: int | None = 1
) -> Record:
    """Run prices before downstream experiments so each sees identical input.

    The process budget includes the caller. The CLI passes None for automatic
    scheduling; direct callers keep serial behavior in interactive sessions.
    """
    if jobs is not None and jobs < 1:
        raise ValueError("jobs must be positive")
    last: float = perf_counter()

    def finished(label: str) -> None:
        nonlocal last
        now: float = perf_counter()
        print(f"market | {label}: {now - last:.2f}s", file=sys.stderr, flush=True)
        last = now

    catalog: Catalog = snapshot(data)
    book: dict[Shelf, list[Listing]] = market(data, catalog=catalog)
    export(book, destination)
    finished("published rates and frontiers")
    # Each worker gets only immutable input paths. The multi-MB object graph
    # stays local to the parent, including all work that reuses it. Start the
    # longest jobs first for small pools; the readers follow their own inputs.
    independent: list[Study] = []
    if studies:
        independent.extend(
            [
                ("cross-panel, price and transfer experiments", _properties),
                ("sparse and uniform portfolios", _sparse),
                ("procurement, budget map and offline chooser", _portfolio),
                ("unknown workload portfolios", _robust),
            ]
        )
    independent.append(("offline tariff reader", _atlas))
    workers: int = min(
        len(independent), (jobs or min(5, os.process_cpu_count() or 1)) - 1
    )
    with ExitStack() as stack:
        pending: list[Future[None]] = []
        if workers:
            pool: ProcessPoolExecutor = stack.enter_context(
                ProcessPoolExecutor(workers, initializer=_init_worker)
            )
            pending = [
                pool.submit(_run, task, data, destination) for task in independent
            ]

        market_economics.run(catalog, book, destination)
        finished("price thresholds and break-evens")
        market_shocks.run(data, catalog, book, destination)
        finished("availability, tariffs and cache repricing")
        tiers: Path = destination.parent / "tiers"
        tier_study.run(data, book, tiers)
        tier_effects.run(book, tiers)
        finished("tier subsidy and renewal choices")
        tier_view.build(tiers, tiers / "index.html", market=destination)
        finished("offline tier reader")
        if studies:
            from reprod_lab.planning import robust_purchase

            robust_purchase.run(destination, tiers)
            finished("robust purchases")

        if workers:
            for future in as_completed(pending):
                future.result()
        else:
            for task in independent:
                _run(task, data, destination)
    stats: Record = {
        "snapshot": "2026-12-17",
        "panels": len(catalog.observations),
        "binary_panels": len(set(catalog.observations) - PARTIAL),
        "measurements": sum(len(c) for c in catalog.observations.values()),
        "measured_labels": len(
            {x.model for c in catalog.observations.values() for x in c}
        ),
        "priced_measurements": len(
            {(x.obs.panel, x.obs.name) for menu in book.values() for x in menu}
        ),
        "priced_labels": len({x.obs.model for menu in book.values() for x in menu}),
        "shelves": len(book),
        "rows": sum(map(len, book.values())),
        "channels": inventory(book),
    }
    details: Record = {
        **stats,
        "studies": studies,
        "units": {
            "spi": "reference success-equivalents per saturated week",
            "spi20": "week normalized to USD 20 per month, not fractional purchase",
            "weeks_per_month": WEEKS_PER_MONTH,
            "api_budget": BUDGET,
        },
        "assumptions": {
            "windows": "sufficient",
            "peak_share": 0.0,
            "claude_mode": "headless",
            "grant": "separate opt-in resource",
            "monthly": "standard recurring price",
            "tier_comparison_usd_per_cny": REFERENCE_USD_PER_CNY,
            "reference_fx_date": "2026-12-16",
            "availability": "all listed routes, conditional on client, workspace and region",
        },
        "sha256": {
            file.relative_to(data).as_posix(): hashlib.sha256(
                file.read_bytes()
            ).hexdigest()
            for file in sorted(data.rglob("*.csv"))
        },
    }
    (destination / "manifest.json").write_text(
        json.dumps(details, indent=2, ensure_ascii=False, allow_nan=False) + "\n",
        encoding="utf-8",
        newline="\n",
    )
    return stats
