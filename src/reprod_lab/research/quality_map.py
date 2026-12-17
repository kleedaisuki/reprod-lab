"""Publish exact procurement decisions for every pooled quality requirement."""

from __future__ import annotations

from math import fsum
from pathlib import Path

from reprod_lab.market.economics import Ledger
from reprod_lab.market.ledger import Record, encode, write
from reprod_lab.market.sources import market
from reprod_lab.planning.budget import BudgetBand, BudgetBook, budget_curve
from reprod_lab.planning.quality import QualityBand, forced_curve, quality_curve
from reprod_lab.planning.routes import eligible_seats, from_book
from reprod_lab.research import quality_summary

PANELS: tuple[str, ...] = (
    "terminal",
    "science",
    "documents",
    "automation",
    "native",
    "vals",
)
BUDGETS: tuple[int, ...] = (10, 20, 40, 50, 100, 200, 500)


def segment(panel: str, budget: float, book: BudgetBook, band: QualityBand) -> Record:
    """Export the inverse-cost line, preserving jumps when a seat reaches its peak.

    Intervals close on the right. The lower pass count is the right-hand
    limit; only the first interval owns its left endpoint (zero).
    """
    # This is the cart's *unconstrained* SPI. Its dispatch at the specified
    # quality floor is instead evaluated by the inverse-cost line above.
    spi: float = fsum(book.spectra[p].index for p in band.plans)
    if band.api_budget:
        spi += band.api_budget * book.spectra["API"].index
    return {
        "panel": panel,
        "budget": budget,
        **band.record(),
        "plans": encode(band.plans),
        "spi": spi,
    }


def comparisons(data: Path, book: Ledger) -> tuple[list[Record], list[Record]]:
    """Compare procurement objectives on the exact same candidate universe."""
    optimum: list[Record] = []
    reference: list[Record] = []
    for panel in PANELS:
        offers: Ledger = {key: menu for key, menu in book.items() if key[0] == panel}
        groups: dict[str, tuple[str, ...]] = eligible_seats(data, offers)
        allowed: set[str] = {plan for plans in groups.values() for plan in plans}
        allowed.add("API")
        selected: Ledger = {
            key: menu for key, menu in offers.items() if key[2] in allowed
        }
        pricing: BudgetBook = BudgetBook.of(from_book(selected))
        # Choose the SPI benchmark once. At execution time both policies can
        # redistribute traffic across their purchased seats and API balance.
        policy: tuple[BudgetBand, ...] = budget_curve(
            pricing, objective="spi", exclusive=groups.values()
        )
        for budget in BUDGETS:
            optimum.extend(
                segment(panel, budget, pricing, band)
                for band in quality_curve(pricing, budget, exclusive=groups.values())
            )
            chosen: BudgetBand = next(
                band for band in reversed(policy) if band.start <= budget
            )
            reference.extend(
                segment(panel, budget, pricing, band)
                for band in forced_curve(pricing, budget, chosen.plans)
            )
    return optimum, reference


def run(data: Path, out: Path) -> None:
    optimum, reference = comparisons(data, market(data, panels=PANELS))
    write(out / "quality.csv", optimum)
    write(out / "quality_spi.csv", reference)
    quality_summary.run(out)
