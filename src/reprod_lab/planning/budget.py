"""Exact recurring purchase policy over every monthly budget for one workload."""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from decimal import Decimal
from math import isfinite

from reprod_lab.planning.portfolio import Objective, Route, standalone_actions
from reprod_lab.saturation import Spectrum


@dataclass(frozen=True, slots=True)
class BudgetBook:
    """One panel's purchased assets; spectrum labels index the original routes."""

    routes: tuple[Route, ...]
    fees: dict[str, Decimal]
    spectra: dict[str, Spectrum]

    @classmethod
    def of(cls, routes: Sequence[Route]) -> BudgetBook:
        fees: dict[str, Decimal] = {}
        for r in routes:
            amount: Decimal = Decimal(str(r.monthly_fee))
            if fees.setdefault(r.plan, amount) != amount:
                raise ValueError(f"Inconsistent monthly fee for {r.plan}")
        return cls(
            tuple(routes),
            fees,
            {name: Spectrum.of(a) for name, a in standalone_actions(routes).items()},
        )


@dataclass(frozen=True, slots=True)
class BudgetBand:
    """One lower-closed, upper-open interval where the optimal purchases persist."""

    start: float
    stop: float | None
    plans: tuple[str, ...]
    gain: float
    marginal: float

    def value(self, budget: float) -> float:
        if (
            not isfinite(budget)
            or budget < self.start
            or (self.stop is not None and budget >= self.stop)
        ):
            raise ValueError(f"{budget}: outside [{self.start}, {self.stop})")
        return self.gain + self.marginal * budget


@dataclass(frozen=True, slots=True)
class _Cart:
    fee: Decimal
    gain: float
    plans: tuple[str, ...]


def _efficient(carts: Iterable[_Cart]) -> list[_Cart]:
    """Every continuation available to a costlier prefix is available here."""
    ordered: list[_Cart] = sorted(
        carts, key=lambda x: (x.fee, -x.gain, len(x.plans), x.plans)
    )
    keep: list[_Cart] = []
    for cart in ordered:
        if not keep or cart.gain > keep[-1].gain:
            keep.append(cart)
    return keep


def budget_curve(
    routes: Sequence[Route] | BudgetBook,
    *,
    objective: Objective = "spi",
    penalty: float = 1.0,
    exclusive: Iterable[Sequence[str]] = (),
    max_plans: int | None = None,
) -> tuple[BudgetBand, ...]:
    """Return all switches, spending residual dollars on the direct API if present.

    Each subscription occurs in at most one mutually exclusive family. Supply
    one panel's eligible routes only. Cross-plan coupling, pooled quality floors
    and fixed model costs are handled by portfolio.solve rather than this DP.
    """
    if (
        objective not in ("passes", "spi", "net")
        or not isfinite(penalty)
        or penalty < 0
    ):
        raise ValueError("Select passes, spi, or net with a nonnegative finite penalty")
    if max_plans is not None and (not isinstance(max_plans, int) or max_plans < 0):
        raise ValueError("max_plans must be a nonnegative integer")
    book: BudgetBook = (
        routes if isinstance(routes, BudgetBook) else BudgetBook.of(routes)
    )
    fees: dict[str, Decimal] = book.fees
    values: dict[str, float] = {}
    for plan, menu in book.spectra.items():
        values[plan] = (
            menu.index
            if objective == "spi"
            else menu.raw
            if objective == "passes"
            else menu.at(penalty).net
        )
    marginal: float = values.pop("API", 0.0)
    families: list[tuple[str, ...]] = []
    seen: set[str] = set()
    for names in exclusive:
        if isinstance(names, str) or "API" in names:
            raise ValueError("Supply groups of subscription names in exclusive")
        group: tuple[str, ...] = tuple(sorted(set(names) & values.keys()))
        if seen.intersection(group):
            raise ValueError("Overlapping exclusive groups require portfolio.solve")
        if group:
            families.append(group)
            seen.update(group)
    families.extend((k,) for k in sorted(values.keys() - seen))
    # With a count cap, prefixes of different sizes have different residual
    # options. Keep their Pareto chains separate until all families are seen.
    limited: bool = max_plans is not None and max_plans < len(families)
    table: dict[int, list[_Cart]] = {0: [_Cart(Decimal(0), 0.0, ())]}
    for family in families:
        upgrades: list[_Cart] = [
            _Cart(fees[k], values[k] - float(fees[k]) * marginal, (k,))
            for k in family
            if values[k] > float(fees[k]) * marginal
        ]
        if not upgrades:
            continue
        choices: list[_Cart] = _efficient(upgrades)
        next_table: dict[int, list[_Cart]] = {i: list(row) for i, row in table.items()}
        for count, prior in table.items():
            if max_plans is not None and count >= max_plans:
                continue
            index: int = count + 1 if limited else 0
            next_table.setdefault(index, []).extend(
                _Cart(a.fee + b.fee, a.gain + b.gain, a.plans + b.plans)
                for a in prior
                for b in choices
            )
        table = {i: _efficient(row) for i, row in next_table.items()}
    policy: list[_Cart] = _efficient(cart for row in table.values() for cart in row)
    return tuple(
        BudgetBand(
            float(x.fee),
            float(policy[i + 1].fee) if i + 1 < len(policy) else None,
            x.plans,
            x.gain,
            marginal,
        )
        for i, x in enumerate(policy)
    )
