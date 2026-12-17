"""Reproduce the fixed-cart experiments and their meter/capacity sensitivity."""

from __future__ import annotations

import json
from collections import defaultdict
from collections.abc import Iterator
from dataclasses import dataclass, replace
from decimal import Decimal
from itertools import product
from math import floor, fsum
from pathlib import Path

from reprod_lab.catalog import Row, rows
from reprod_lab.market.economics import Ledger
from reprod_lab.market.ledger import Listing, Record, Shelf, encode, write
from reprod_lab.market.sources import market
from reprod_lab.planning.budget import BudgetBand, BudgetBook, budget_curve
from reprod_lab.planning.portfolio import Route
from reprod_lab.planning.quality import (
    QualityBand,
    at_floor,
    forced_curve,
    quality_curve,
)
from reprod_lab.planning.robust_purchase import CALIBRATED
from reprod_lab.planning.rotation import Rotation, rotation_at
from reprod_lab.planning.routes import eligible_seats, from_book
from reprod_lab.pricing.calibration import Rules, lookup, reprice, rule_sets
from reprod_lab.research.quality_map import PANELS
from reprod_lab.saturation import Band, Spectrum

ROOT: Path = Path(__file__).resolve().parents[2]
DATA: Path = ROOT / "data"
OUT: Path = ROOT / "paper" / "data"
TABLES: Path = ROOT / "paper" / "tables"
CAPTIONS: dict[str, str] = {
    "terminal": "AA Terminal",
    "native": "Native",
    "vals": "Vals",
    "science": "Science",
    "documents": "GDP.pdf",
    "automation": "Automation",
}
QUALITY: float = 0.6
BUDGETS: tuple[int, ...] = (20, 40)
type Cart = tuple[str, ...]
type Families = tuple[Cart, ...]
type Curve = tuple[QualityBand, ...]
type Line = tuple[float, float]  # subscription slope and residual API intercept
type Lines = tuple[Line, ...]
type Signature = tuple[tuple[str, str, str, tuple[tuple[str, float], ...]], ...]
type CashMenu = tuple[tuple[tuple[Band, ...], ...], float]


@dataclass(frozen=True)
class State:
    panel: str
    labels: tuple[str, ...]
    pricing: BudgetBook
    groups: Families

    def key(self, plans: Cart, cash: float) -> CashMenu:
        # Within a panel and rescore radius the API curve is fixed, so cart
        # spectra and remaining cash determine the full menu at every beta.
        return tuple(self.pricing.spectra[p].bands for p in plans), cash


def states(panel: str, offers: Ledger, delta: float = 0.0) -> Iterator[State]:
    """Perturb a family jointly and deduplicate route-identical calibrations."""

    def price(rows: Ledger) -> BudgetBook:
        routes: list[Route] = from_book(rows)
        if delta:
            routes = [replace(r, p=min(1.0, max(0.0, r.p + delta))) for r in routes]
        return BudgetBook.of(routes)

    groups: dict[str, Cart] = eligible_seats(DATA, offers)
    owner: dict[str, str] = {
        plan: family for family, plans in groups.items() for plan in plans
    }
    market_rows: Ledger = {
        key: menu
        for key, menu in offers.items()
        if key[1] == "api"
        or (
            key[1] == "subscription" and key[2] in owner and menu[0].fee <= max(BUDGETS)
        )
    }
    base: BudgetBook = price(market_rows)
    families: Families = tuple(groups.values())
    regimes: dict[str, Rules] = rule_sets(DATA)
    changes: defaultdict[str, list[tuple[str, dict[str, Spectrum]]]] = defaultdict(list)
    seen: set[Signature] = set()
    for label in sorted(CALIBRATED):
        rules: Rules = regimes[label]
        priced: dict[Shelf, list[Listing]] = {}
        for key, menu in market_rows.items():
            if key[1] != "subscription":
                continue
            adjusted: list[Listing] = [reprice(r, lookup(rules, r)) for r in menu]
            if any(
                a.action.use != b.action.use
                for a, b in zip(menu, adjusted, strict=True)
            ):
                priced[key] = adjusted
        signature: Signature = tuple(
            (r.plan, r.model, r.obs.effort, tuple(sorted(r.action.use.items())))
            for entries in priced.values()
            for r in entries
        )
        if not priced or signature in seen:
            continue
        seen.add(signature)
        (family,) = {owner[name] for _, _, name in priced}
        changes[family].append((label, price(priced).spectra))
    for choice in product(*[[("base", {}), *group] for group in changes.values()]):
        spectra: dict[str, Spectrum] = dict(base.spectra)
        for _, patch in choice:
            spectra.update(patch)
        labels: tuple[str, ...] = tuple(name for name, _ in choice if name != "base")
        # Only the support curves enter purchases. Their route identifiers
        # are local to each repricing and are not dispatch instructions.
        yield State(panel, labels, BudgetBook((), base.fees, spectra), families)


def candidates(state: State, budget: int) -> list[tuple[Cart, float]]:
    carts: list[tuple[Cart, Decimal]] = [((), Decimal(budget))]
    for family in state.groups:
        carts.extend(
            [
                (plans + (plan,), residual - state.pricing.fees[plan])
                for plans, residual in carts
                for plan in family
                if plan in state.pricing.fees and state.pricing.fees[plan] <= residual
            ]
        )
    return [(tuple(sorted(plans)), float(cash)) for plans, cash in carts]


def support_lines(book: BudgetBook, plans: Cart, cash: float, q: float) -> Lines:
    """Conditional throughput is the minimum over affine capacity functions."""
    seats: list[Spectrum] = [book.spectra[plan] for plan in plans]
    api: Spectrum = book.spectra["API"]
    active: list[Spectrum] = seats + ([api] if cash else [])
    knots: set[float] = {
        0.0,
        *(b.marginal for s in active for b in s.bands if b.marginal < q),
    }
    return tuple(
        (
            q / (q - t) * fsum(s.support(t) for s in seats),
            q / (q - t) * cash * api.support(t),
        )
        for t in sorted(knots)
    )


def breakpoint(incumbent: Lines, rival: Lines) -> float:
    """Supremum below one where a rival strictly improves on this incumbent."""
    cutoff: float = 0.0
    for a, b in incumbent:
        lo: float = 0.0
        hi: float = 1.0
        for x, y in rival:
            # A single focal line must be below every rival line.
            if x > a:
                lo = max(lo, (b - y) / (x - a))
            elif x < a:
                hi = min(hi, (y - b) / (a - x))
            elif y <= b:
                hi = 0.0
            if lo >= hi:
                break
        if hi > lo + 1e-12:
            cutoff = max(cutoff, hi)
    return cutoff


def interval(curve: Curve, q: float) -> tuple[float, float]:
    """Connected component of the optimal purchase containing q."""
    i: int = next(i for i, b in enumerate(curve) if b.stop >= q)
    j: int = i
    while i and curve[i - 1].plans == curve[i].plans:
        i -= 1
    while j + 1 < len(curve) and curve[j + 1].plans == curve[j].plans:
        j += 1
    return curve[i].start, curve[j].stop


def results(panel: str, offers: Ledger) -> Iterator[Record]:
    """Fitted comparisons; prices held fixed except the named meter changes."""
    cache: dict[CashMenu, Lines] = {}
    for state in states(panel, offers):
        book: BudgetBook = state.pricing
        policy: tuple[BudgetBand, ...] = budget_curve(book, exclusive=state.groups)
        for budget in BUDGETS:
            curve: Curve = quality_curve(book, budget, exclusive=state.groups)
            winner: QualityBand | None = at_floor(curve, QUALITY)
            if winner is None:
                continue
            spi: BudgetBand = next(b for b in reversed(policy) if b.start <= budget)
            fixed: Curve = forced_curve(book, budget, spi.plans)
            ref: QualityBand | None = at_floor(fixed, QUALITY)
            rotation: Rotation | None = rotation_at(curve, QUALITY)
            assert rotation is not None
            low, high = interval(curve, QUALITY)
            decision: Record = {
                "panel": panel,
                "budget": budget,
                "q": QUALITY,
                "calibration": "+".join(state.labels) or "base",
                "plans": encode(winner.plans),
                "api": winner.api_budget,
                "q_low": low,
                "q_high": high,
                "passes": winner.value(QUALITY),
                "peak": curve[-1].stop,
                "rotation": rotation.passes,
                "spi_plans": encode(sorted(spi.plans)),
                "spi": spi.value(budget),
                "spi_passes": ref.value(QUALITY) if ref else 0.0,
                "cart_count": None,
                "beta": None,
                "alternative": None,
            }
            if panel == "terminal":
                incumbent: Lines = support_lines(
                    book, winner.plans, winner.api_budget, QUALITY
                )
                rivals: list[tuple[Cart, float]] = candidates(state, budget)
                answer: float = 0.0
                witness: Cart = ()
                for plans, cash in rivals:
                    if plans == winner.plans:
                        continue
                    key: CashMenu = state.key(plans, cash)
                    if key not in cache:
                        cache[key] = support_lines(book, plans, cash, QUALITY)
                    coeff: Lines = cache[key]
                    assert min(s + c for s, c in coeff) <= winner.value(QUALITY) + 1e-8
                    critical: float = breakpoint(incumbent, coeff)
                    if critical > answer:
                        answer, witness = critical, plans
                decision.update(
                    cart_count=len(rivals), beta=answer, alternative=encode(witness)
                )
            yield decision


def resolution(offers: Ledger, experiments: list[Record], h: int) -> Iterator[Record]:
    """Uniform deterministic rescore bound; all users of one score share it."""
    cache: dict[CashMenu, float] = {}
    fixed: dict[tuple[str, int], Cart] = {
        (r["calibration"], r["budget"]): tuple(json.loads(r["plans"]))
        for r in experiments
        if r["panel"] == "terminal"
    }
    nominal_spi: dict[tuple[str, int], Cart] = {
        (r["calibration"], r["budget"]): tuple(json.loads(r["spi_plans"]))
        for r in experiments
        if r["panel"] == "terminal"
    }
    for low, high in zip(
        states("terminal", offers, -h / 198),
        states("terminal", offers, h / 198),
        strict=True,
    ):
        assert low.labels == high.labels
        label: str = "+".join(low.labels) or "base"
        for budget in BUDGETS:
            choice: Cart = fixed[label, budget]
            baseline: Cart = nominal_spi[label, budget]
            left: QualityBand | None = at_floor(
                forced_curve(low.pricing, budget, choice), QUALITY
            )
            right: QualityBand | None = at_floor(
                forced_curve(high.pricing, budget, baseline), QUALITY
            )
            assert left is not None and right is not None
            lower: float = left.value(QUALITY)
            upper: float = 0.0
            competitor: Cart = ()
            spi_alt: float = 0.0
            for plans, cash in candidates(high, budget):
                if plans != baseline:
                    spi_alt = max(
                        spi_alt,
                        fsum(high.pricing.spectra[p].index for p in plans)
                        + cash * high.pricing.spectra["API"].index,
                    )
                if plans == choice:
                    continue
                key: CashMenu = high.key(plans, cash)
                if key not in cache:
                    cache[key] = min(
                        a + b
                        for a, b in support_lines(high.pricing, plans, cash, QUALITY)
                    )
                if cache[key] > upper:
                    upper = cache[key]
                    competitor = plans
            spi_min: float = (
                fsum(low.pricing.spectra[p].index for p in baseline)
                + right.api_budget * low.pricing.spectra["API"].index
            )
            yield {
                "panel": "terminal",
                "budget": budget,
                "q": QUALITY,
                "calibration": label,
                "h": h,
                "choice": encode(choice),
                "min_passes": lower,
                "alternative": encode(competitor),
                "max_alternative": upper,
                "retention_bound": min(1.0, lower / upper),
                "spi_choice": encode(baseline),
                "min_spi": spi_min,
                "max_other_spi": spi_alt,
                "spi_stable": int(spi_min >= spi_alt),
                "max_spi_cart_passes": right.value(QUALITY),
            }


def print_grid() -> None:
    """Render the common-support and renewal extrema for all 42 problems."""
    summary: dict[tuple[str, int], Row] = {
        (r["panel"], int(r["budget"])): r
        for r in rows(ROOT / "results/portfolio/quality_summary.csv")
    }
    amounts: list[int] = sorted({b for _, b in summary})
    lines: list[str] = [
        "Panel & " + " & ".join(r"\$" + str(b) for b in amounts) + r" \\",
        r"\midrule",
    ]
    for panel, caption in CAPTIONS.items():
        cells: list[str] = [caption]
        for budget in amounts:
            row: Row = summary[panel, budget]
            retention: float = float(row["shared_min_retained"])
            factor: float = float(row["rotation_max_factor"])
            flag: str = (
                "^{+}" if float(row["peak_q"]) > float(row["spi_peak_q"]) else ""
            )
            cells.append(f"${retention:.3f}/{factor:.2f}{flag}$")
        lines.append(" & ".join(cells) + r" \\")
    lines.append(r"\bottomrule")
    TABLES.mkdir(parents=True, exist_ok=True)
    (TABLES / "experiments-grid.tex").write_text(
        "\n".join(lines) + "\n", encoding="ascii", newline="\n"
    )


def print_calibration(experiments: list[Record]) -> None:
    labels: dict[Cart, str] = {
        ("ChatGPT Plus",): "P",
        ("Google AI Pro",): "G",
        ("ChatGPT Plus", "Google AI Pro"): "P+G",
        ("ChatGPT Plus", "Command Code GOAT", "OpenCode Go"): "P+D",
    }
    lines: list[str] = []
    for panel, caption in CAPTIONS.items():
        scope: list[Record] = [r for r in experiments if r["panel"] == panel]
        if not scope:
            continue
        count: int = len({r["calibration"] for r in scope})
        cells: list[str] = [caption, str(count)]
        for b in BUDGETS:
            fits: list[Record] = [r for r in scope if r["budget"] == b]
            assert len(fits) == count
            (choice,) = {tuple(json.loads(r["plans"])) for r in fits}
            values: list[float] = [r["passes"] for r in fits]
            low: float = max(r["q_low"] for r in fits)
            high: float = min(r["q_high"] for r in fits)
            # The first floor interval includes zero. A general left
            # boundary is open: keep the printed percent strictly inside.
            lower: float = (floor(1e4 * low) + 1) / 100 if low else 0
            upper: float = floor(1e4 * high) / 100
            passes: str = f"{min(values):.2f}"
            if max(values) - min(values) > 1e-8:
                passes += f"--{max(values):.2f}"
            cells.extend((labels[choice], passes, f"{lower:.2f}--{upper:.2f}"))
        lines.append(" & ".join(cells) + r" \\")
    lines.append(r"\bottomrule")
    (TABLES / "experiments-calibrations.tex").write_text(
        "\n".join(lines) + "\n", encoding="ascii", newline="\n"
    )


def main() -> None:
    base: Ledger = market(DATA, panels=PANELS)
    experiments: list[Record] = [
        r
        for panel in PANELS
        for r in results(panel, {k: v for k, v in base.items() if k[0] == panel})
    ]
    write(OUT / "experiments-calibrations.csv", experiments)
    terminal: Ledger = {k: v for k, v in base.items() if k[0] == "terminal"}
    assert all(
        abs(198 * x.obs.p - round(198 * x.obs.p)) < 1e-8
        for menu in terminal.values()
        for x in menu
    )
    write(
        OUT / "experiments-rescoring.csv",
        (r for h in (1, 3) for r in resolution(terminal, experiments, h)),
    )
    print_grid()
    print_calibration(experiments)


if __name__ == "__main__":
    main()
