"""Exact purchase boundaries under a pooled mean pass-rate requirement.

A cart is chosen once. Its independent lanes can mix workloads; different
carts can only compete. The answer is the lower envelope of the carts'
piecewise-linear inverse costs, not the convex hull of that envelope.
"""

from __future__ import annotations

from bisect import bisect_left
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from decimal import Decimal
from itertools import pairwise
from math import isclose, isfinite
from typing import Any

import numpy as np
from numpy.typing import NDArray

from reprod_lab.market.tier_effects import Inverse, Stack, inverse
from reprod_lab.planning.budget import BudgetBook
from reprod_lab.planning.portfolio import Route
from reprod_lab.saturation import Spectrum

type Vector = NDArray[np.float64]


@dataclass(frozen=True, slots=True)
class QualityBand:
    """(start, stop], including zero on the first piece.

    value(start) evaluates the right-hand limit of this piece. Query
    at_floor to obtain the globally attained solution at any boundary.
    """

    start: float
    stop: float
    plans: tuple[str, ...]
    fee: float
    api_budget: float
    cost_start: float
    cost_stop: float

    def record(self) -> dict[str, Any]:
        """Export the segment, including the right limit at the low end."""
        return {
            "q_lo": self.start,
            "q_hi": self.stop,
            "plans": list(self.plans),
            "subscriptions": self.fee,
            "api": self.api_budget,
            "d_lo": self.cost_start,
            "d_hi": self.cost_stop,
            "passes_lo": self.value(self.start),
            "passes_hi": self.value(self.stop),
        }

    def cost(self, q: float) -> float:
        if not self.start <= q <= self.stop:
            raise ValueError(f"{q}: outside [{self.start}, {self.stop}]")
        if q == self.start:
            return self.cost_start
        if q == self.stop:
            return self.cost_stop
        return self.cost_start + (self.cost_stop - self.cost_start) * (
            (q - self.start) / (self.stop - self.start)
        )

    def value(self, q: float) -> float:
        """Expected weekly passes at this floor, not the number of attempts."""
        d: float = self.cost(q)
        if q == 0:
            return self.stop / self.cost_stop if self.stop else 0.0
        return q / d


def at_floor(bands: Sequence[QualityBand], q: float) -> QualityBand | None:
    """Select the closed upper endpoint: a cart can disappear immediately after."""
    if not 0 <= q <= 1:
        raise ValueError(f"{q}: pass-rate requirement must lie in [0,1]")
    j: int = bisect_left(bands, q, key=lambda b: b.stop)
    return bands[j] if j < len(bands) else None


@dataclass(frozen=True, slots=True)
class _Cart:
    fee: Decimal
    plans: tuple[str, ...]
    gain: Vector


def _efficient(
    options: list[_Cart], limited: bool, *, complete: bool = False
) -> list[_Cart]:
    """Retain undominated fee, slot and full support-function prefixes."""
    if complete:
        # With no remaining family, future affordability and slots have
        # no value. A dearer cart can dominate after accounting for API.
        options.sort(key=lambda c: (-c.gain[0], c.fee, len(c.plans), c.plans))
    else:
        options.sort(key=lambda c: (c.fee, len(c.plans), -c.gain[0], c.plans))
    kept: list[_Cart] = []
    width: int = len(options[0].gain)
    values: NDArray[np.float64] = np.empty((len(options), width))
    # Pressure extremes are often in conflict. Fast contiguous rejection
    # before comparing every breakpoint avoids large, repeated 2-D gathers.
    corners: list[int] = sorted({0, width // 2, 3 * width // 4, 15 * width // 16})
    probes: NDArray[np.float64] = np.empty((len(corners), len(options)))
    counts: NDArray[np.int32] = np.empty(len(options), dtype=np.int32)
    for cart in options:
        n: int = len(kept)
        mask: NDArray[np.bool_] = probes[0, :n] >= cart.gain[0]
        for i, col in enumerate(corners[1:], 1):
            mask &= probes[i, :n] >= cart.gain[col]
        if limited and not complete:
            mask &= counts[:n] <= len(cart.plans)
        if mask.any() and (values[:n][mask] >= cart.gain).all(axis=1).any():
            continue
        kept.append(cart)
        counts[n] = len(cart.plans)
        values[n] = cart.gain
        for i, col in enumerate(corners):
            probes[i, n] = cart.gain[col]
    return kept


def _carts(
    book: BudgetBook,
    budget: Decimal,
    exclusive: Iterable[Sequence[str]],
    max_plans: int | None,
) -> list[_Cart]:
    eligible: dict[str, Spectrum] = {
        k: v for k, v in book.spectra.items() if k != "API" and book.fees[k] <= budget
    }
    groups: list[tuple[str, ...]] = []
    seen: set[str] = set()
    for names in exclusive:
        if isinstance(names, str) or "API" in names:
            raise ValueError("Supply groups of subscription names in exclusive")
        group: tuple[str, ...] = tuple(sorted(eligible.keys() & set(names)))
        if seen.intersection(group):
            raise ValueError("Overlapping exclusive groups require portfolio.solve")
        if group:
            groups.append(group)
            seen.update(group)
    groups.extend((k,) for k in sorted(eligible.keys() - seen))
    groups.sort(key=lambda g: -max(eligible[k].raw for k in g))
    limited: bool = max_plans is not None and max_plans < len(groups)
    api: Spectrum | None = book.spectra.get("API")
    # Piecewise-linear support differences attain their extrema on this grid.
    # A skip option preserves the fee to spend on the API lane.
    points: list[float] = sorted(
        {0.0, *(b.marginal for s in book.spectra.values() for b in s.bands)}
    )
    direct: Vector = np.array([api.support(t) if api else 0.0 for t in points])
    gains: dict[str, Vector] = {
        k: np.array([s.support(t) for t in points]) - float(book.fees[k]) * direct
        for k, s in eligible.items()
    }
    states: list[_Cart] = [_Cart(Decimal(0), (), np.zeros_like(direct))]
    for family in groups:
        options: list[_Cart] = list(states)
        for k in family:
            if not np.any(gains[k] > 0):
                continue
            for state in states:
                amount: Decimal = state.fee + book.fees[k]
                if amount > budget:
                    break
                if max_plans is None or len(state.plans) < max_plans:
                    options.append(
                        _Cart(amount, (*state.plans, k), state.gain + gains[k])
                    )
        if len(options) > len(states):
            states = _efficient(options, limited)
    return _efficient(states, limited, complete=True)


type Piece = tuple[float, QualityBand]  # clipped upper endpoint and original line


def _shape(book: BudgetBook, cart: _Cart, budget: Decimal) -> list[Piece]:
    cash: float = float(budget - cart.fee) if "API" in book.spectra else 0.0
    stack: Stack = tuple((1.0, book.spectra[plan]) for plan in cart.plans)
    if cash:
        stack = (*stack, (cash, book.spectra["API"]))
    points: Inverse = inverse(stack)
    if len(points) < 2:
        return []
    # The last attainable quality is a quoted vertex, not the floating-point
    # product and quotient used to accumulate the horizontal widths.
    points[-1] = (max(s.curve.knots[-1].p for _, s in stack), points[-1][1])
    return [
        (b, QualityBand(a, b, tuple(sorted(cart.plans)), float(cart.fee), cash, l, r))
        for (a, l), (b, r) in pairwise(points)
        if b > a
    ]


def _merge(left: list[Piece], right: list[Piece]) -> list[Piece]:
    """Merge lower envelopes using exactly one affine crossing per overlap."""
    merged: list[Piece] = []

    def append(stop: float, line: QualityBand) -> None:
        if merged and merged[-1][1] is line:
            merged[-1] = (stop, line)
        else:
            merged.append((stop, line))

    i: int = 0
    j: int = 0
    start: float = 0.0
    while i < len(left) and j < len(right):
        x, a = left[i]
        y, b = right[j]
        stop: float = min(x, y)
        a0, a1 = a.cost(start), a.cost(stop)
        b0, b1 = b.cost(start), b.cost(stop)
        # Independent carts often expose an identical active subset up
        # to a different clipping point. Rounding on such coincident
        # lines must not invent a third cart for a one-ulp interval.
        d0: float = 0.0 if isclose(a0, b0, rel_tol=1e-12) else a0 - b0
        d1: float = 0.0 if isclose(a1, b1, rel_tol=1e-12) else a1 - b1
        if d0 * d1 < 0:
            cross: float = start + (stop - start) * (d0 / (d0 - d1))
            if start < cross < stop:
                append(cross, a if d0 < 0 else b)
            # A theoretical intersection can round all the way to either
            # endpoint. Choose the sign on the interior, not on the shorter
            # side whose representable width just vanished.
            sign: float = d0 if cross >= stop else d1
            winner: QualityBand = a if sign < 0 else b
        elif d0 == d1 == 0:
            winner = min((a, b), key=lambda c: (c.fee, len(c.plans), c.plans))
        else:
            winner = a if d0 + d1 < 0 else b
        append(stop, winner)
        start = stop
        if stop == x:
            i += 1
        if stop == y:
            j += 1
    for end, line in left[i:] + right[j:]:
        append(end, line)
    return merged


def forced_curve(
    book: BudgetBook, budget: float, plans: Sequence[str]
) -> tuple[QualityBand, ...]:
    """Reoptimize dispatch as q varies, keeping the specified purchases fixed."""
    if not isfinite(budget) or budget < 0:
        raise ValueError("Monthly budget must be nonnegative and finite")
    if isinstance(plans, str) or len(set(plans)) != len(plans) or "API" in plans:
        raise ValueError(
            "Supply each fixed subscription name once; API uses the residual"
        )
    missing: set[str] = set(plans) - book.fees.keys()
    if missing:
        raise ValueError(f"Unknown subscriptions: {sorted(missing)}")
    amount: Decimal = Decimal(str(budget))
    fee: Decimal = sum((book.fees[k] for k in plans), Decimal(0))
    if fee > amount:
        raise ValueError(f"Purchases cost {fee}, above budget {budget}")
    cart: _Cart = _Cart(fee, tuple(plans), np.empty(0))
    parts: list[Piece] = _shape(book, cart, amount)
    if not parts:
        cash: float = float(amount - fee) if "API" in book.spectra else 0.0
        if plans or cash:
            return (
                QualityBand(0.0, 0.0, tuple(sorted(plans)), float(fee), cash, 0.0, 0.0),
            )
    return tuple(line for _, line in parts)


def quality_curve(
    routes: Sequence[Route] | BudgetBook,
    budget: float,
    *,
    exclusive: Iterable[Sequence[str]] = (),
    max_plans: int | None = None,
) -> tuple[QualityBand, ...]:
    """Optimize across all hard quality floors, with one monthly dollar budget.

    The caller supplies eligible routes on one workload, grouping alternative
    subscriptions into disjoint families. An absent API leaves cash unspent.
    """
    if not isfinite(budget) or budget < 0:
        raise ValueError("Monthly budget must be nonnegative and finite")
    if max_plans is not None and (not isinstance(max_plans, int) or max_plans < 0):
        raise ValueError("max_plans must be a nonnegative integer")
    if not isinstance(routes, BudgetBook) and not routes:
        return ()
    book: BudgetBook = (
        routes if isinstance(routes, BudgetBook) else BudgetBook.of(routes)
    )
    amount: Decimal = Decimal(str(budget))
    candidates: list[_Cart] = _carts(book, amount, exclusive, max_plans)
    envelopes: list[list[Piece]] = [_shape(book, cart, amount) for cart in candidates]
    while len(envelopes) > 1:
        envelopes = [
            _merge(envelopes[i], envelopes[i + 1])
            if i + 1 < len(envelopes)
            else envelopes[i]
            for i in range(0, len(envelopes), 2)
        ]
    result: list[QualityBand] = []
    start: float = 0.0
    for stop, line in envelopes[0]:
        result.append(
            QualityBand(
                start,
                stop,
                line.plans,
                line.fee,
                line.api_budget,
                line.cost(start),
                line.cost(stop),
            )
        )
        start = stop
    if not result:
        if "API" in book.spectra and budget > 0:
            return (QualityBand(0.0, 0.0, (), 0.0, budget, 0.0, 0.0),)
        if max_plans != 0:
            viable: list[str] = [
                k for k in book.spectra if k != "API" and book.fees[k] <= amount
            ]
            if viable:
                plan: str = min(viable, key=lambda k: (book.fees[k], k))
                return (
                    QualityBand(
                        0.0, 0.0, (plan,), float(book.fees[plan]), 0.0, 0.0, 0.0
                    ),
                )
    return tuple(result)
