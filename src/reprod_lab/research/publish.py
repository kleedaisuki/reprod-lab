"""Reproduce the cross-channel study and offline readers from the checked-in inputs."""

from __future__ import annotations

import hashlib
import json
import sys
from collections import Counter
from collections.abc import Mapping, Sequence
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


def publish(data: Path, destination: Path, *, studies: bool = False) -> Record:
    """Run prices before downstream experiments so each sees identical input."""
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
    market_economics.run(catalog, book, destination)
    finished("price thresholds and break-evens")
    market_shocks.run(data, catalog, book, destination)
    finished("availability, tariffs and cache repricing")
    tiers: Path = destination.parent / "tiers"
    tier_study.run(data, book, tiers)
    tier_effects.run(book, tiers)
    finished("tier subsidy and renewal choices")
    atlas.build(destination, destination / "atlas.html")
    tier_view.build(tiers, tiers / "index.html", market=destination)
    finished("offline tariff and tier readers")
    if studies:
        from reprod_lab.planning import robust_menu, robust_purchase
        from reprod_lab.readers import budget as budget_view
        from reprod_lab.research import compression as sparse_study
        from reprod_lab.research import portfolios as portfolio_study
        from reprod_lab.research import properties as spi_properties

        sparse_study.run(destination, destination)
        finished("sparse and uniform portfolios")
        analytics: Path = destination.parent / "properties"
        spi_properties.run(destination, analytics)
        spi_properties.native_clusters(data, analytics)
        finished("cross-panel, price and transfer experiments")
        robust_menu.run(destination / "rows.csv", destination.parent / "robust")
        robust_purchase.run(destination, tiers)
        finished("unknown workload portfolios")
        portfolio: Path = destination.parent / "portfolio"
        portfolio_study.run(data, portfolio)
        budget_view.build(portfolio, portfolio / "chooser.html", market=destination)
        finished("procurement, budget map and offline chooser")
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
