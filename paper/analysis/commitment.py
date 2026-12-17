"""Fixed-deployment SPI, uniform coverage and the value of ex post choice.

Reproduce with: uv run python paper/analysis/commitment.py

For every surviving purchase we solve the ratio problem in both coordinates.
The support calculation uses direct maxima on the lane polygons. The quality
calculation uses the independent fixed and rotation inverse costs, including
the attained endpoint of each discontinuity and any unsupported tail.
"""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass
from decimal import Decimal
from itertools import pairwise
from math import fsum, isclose
from pathlib import Path

import numpy as np
from numpy.typing import NDArray

from reprod_lab.catalog import Row, rows
from reprod_lab.market.ledger import Listing, Record, Shelf, encode, write
from reprod_lab.market.sources import market
from reprod_lab.planning.budget import BudgetBook
from reprod_lab.planning.quality import QualityBand, _Cart, _carts, _shape, at_floor
from reprod_lab.planning.rotation import rotation_hull
from reprod_lab.planning.routes import eligible_seats, from_book
from reprod_lab.research.quality_map import BUDGETS, PANELS
from reprod_lab.research.quality_summary import curve_from_rows

type Vector = NDArray[np.float64]
type Bands = tuple[QualityBand, ...]
type Families = tuple[tuple[str, ...], ...]

PAPER: Path = Path(__file__).resolve().parents[1]
DATA: Path = PAPER.parent / "data"
RESULTS: Path = PAPER.parent / "results/portfolio"
FLOOR: float = 0.60
SCOPE: str = "personal_usd_one_tier_per_family"
COVER: tuple[str, int] = ("terminal", 40)
POLICIES: tuple[str, ...] = ("spi", "uniform", "hedge", "quality")


def _universe() -> Iterator[tuple[str, BudgetBook, Families]]:
    ledger: dict[Shelf, list[Listing]] = market(DATA, panels=PANELS)
    for panel in PANELS:
        offers: dict[Shelf, list[Listing]] = {
            key: menu for key, menu in ledger.items() if key[0] == panel
        }
        groups: Families = tuple(eligible_seats(DATA, offers).values())
        allowed: set[str] = {"API"}.union(*groups)
        book: BudgetBook = BudgetBook.of(
            [r for r in from_book(offers) if r.plan in allowed]
        )
        yield panel, book, groups


def _curves() -> dict[tuple[str, int], Bands]:
    group: dict[tuple[str, int], list[Row]] = {}
    for r in rows(RESULTS / "quality.csv"):
        group.setdefault((r["panel"], int(r["budget"])), []).append(r)
    return {k: curve_from_rows(v) for k, v in group.items()}


def _hull(fixed: Bands) -> tuple[Bands, float]:
    """Interpolate the renewal inverse graph; only vertices here denote single carts."""
    p: float = 0.0
    d: float = 0.0
    pieces: list[QualityBand] = []
    scores: list[float] = []
    for b in rotation_hull(fixed):
        scores.append((b.stop - p) ** 2 / (b.cost_stop - d))
        pieces.append(
            QualityBand(p, b.stop, b.plans, b.fee, b.api_budget, d, b.cost_stop)
        )
        p, d = b.stop, b.cost_stop
    return tuple(pieces), fsum(scores)


def _grid(book: BudgetBook) -> set[float]:
    prices: set[float] = {0.0}
    for s in book.spectra.values():
        prices.update(b.marginal for b in s.bands[1:])
        if s.bands:
            # The first marginal is algebraically the highest quoted p.
            # Use that p directly to preserve equal peaks across routes.
            prices.add(s.curve.knots[-1].p)
    return prices


def _support(
    book: BudgetBook, carts: list[_Cart], amount: Decimal, prices: Vector
) -> Vector:
    # Form positive lane supports directly; subtracting API opportunity costs
    # and adding them back can cancel the tiny last operating interval.
    table: dict[str, Vector] = {
        plan: np.maximum.reduce(
            [np.maximum(0, (k.p - prices) / k.cost) for k in s.curve.knots]
        )
        for plan, s in book.spectra.items()
    }
    return np.vstack(
        [
            sum((table[k] for k in c.plans), float(amount - c.fee) * table["API"])
            for c in carts
        ]
    )


def _passes(curve: Bands, q: float) -> float:
    chosen: QualityBand | None = at_floor(curve, q)
    return chosen.value(q) if chosen else 0.0


def _inverse_check(chosen: Bands, fixed: Bands, rotating: Bands, rho: float) -> float:
    # Ratios of affine inverse costs are monotone between knots. At a fixed
    # cart's peak the endpoint is attained. Immediately to its right the
    # optimal denominator can only drop. If the chosen cart itself runs out
    # of support, the global peak supplies an attained zero witness instead.
    knots: set[float] = {0.0, *(b.stop for b in fixed), *(b.stop for b in chosen)}
    assert chosen[-1].stop <= fixed[-1].stop == rotating[-1].stop
    fixed_min: float = float("inf")
    rot_min: float = float("inf")
    for q in sorted(knots):
        value: float = _passes(chosen, q)
        fixed_min = min(fixed_min, value / _passes(fixed, q))
        rot_min = min(rot_min, value / _passes(rotating, q))
    return max(abs(fixed_min - rho), abs(rot_min - rho))


@dataclass(frozen=True)
class Evaluation:
    curve: Bands
    spi: float
    rho: float
    price: float
    rival: QualityBand
    support: float
    optimum: float

    @property
    def plans(self) -> tuple[str, ...]:
        return self.curve[0].plans

    def summary(
        self, best: float, ideal: float, fixed600: float, rot600: float
    ) -> Record:
        own: QualityBand = self.curve[0]
        q: float = self.rival.stop
        passes: float = _passes(self.curve, FLOOR)
        return {
            "plans": encode(self.plans),
            "subscriptions": own.fee,
            "api": own.api_budget,
            "I": self.spi,
            "over_E": self.spi / best,
            "over_J": self.spi / ideal,
            "rho": self.rho,
            "t": self.price,
            "q": q,
            "peak_q": self.curve[-1].stop,
            "R": own.value(0.0),
            "p0": own.stop,
            "F600": passes if fixed600 else None,
            "p600": max(FLOOR, own.stop) if passes else None,
            "retained600": passes / fixed600 if fixed600 else None,
            "rot_retained600": passes / rot600 if rot600 else None,
            "U_at_t": self.support,
            "optimal_U_at_t": self.optimum,
            "F_at_q": _passes(self.curve, q),
            "optimal_F_at_q": self.rival.value(q),
            "rival_plans": encode(self.rival.plans),
            "rival_api": self.rival.api_budget,
        }


def _crossings(rotating: Bands) -> set[float]:
    kinks: set[float] = {0.0, rotating[-1].stop}
    for l, r in pairwise(rotating):
        kinks.add(
            (l.stop * r.cost_stop - r.stop * l.cost_stop) / (r.cost_stop - l.cost_stop)
        )
    return kinks


def _coverage(
    book: BudgetBook, chosen: Bands, rotating: Bands, ideal: float
) -> tuple[float, float]:
    """Mass of prices with >=90% retention, under opportunity and uniform weights."""
    peak: float = rotating[-1].stop
    grid: Vector = np.asarray(
        sorted({x for x in _grid(book) if x < peak} | _crossings(rotating))
    )

    def support(curve: Bands) -> Vector:
        return np.maximum.reduce(
            [np.maximum(0, (k.stop - grid) / k.cost_stop) for k in curve]
        )

    actual: Vector = support(chosen)
    target: Vector = support(rotating)
    gap: Vector = actual - 0.90 * target
    gap[np.isclose(actual, 0.90 * target, rtol=1e-12, atol=0)] = 0
    if np.all(gap >= 0):
        return 1.0, 1.0
    # Both functions are affine on each interval. Clip to the favorable
    # side of their unique crossing and integrate twice the target there.
    spans: list[float] = []
    areas: list[float] = []
    for j in range(len(grid) - 1):
        a: float = float(gap[j])
        b: float = float(gap[j + 1])
        if max(a, b) < 0:
            continue
        left: float = a / (a - b) if a < 0 else 0.0
        right: float = a / (a - b) if b < 0 else 1.0
        span: float = float(grid[j + 1] - grid[j]) * (right - left)
        spans.append(span)
        areas.append(
            span * float(2 * target[j] + (target[j + 1] - target[j]) * (left + right))
        )
    return fsum(areas) / ideal, fsum(spans) / peak


def _evaluate(
    book: BudgetBook,
    families: Families,
    budget: int,
    fixed: Bands,
    rotating: Bands,
    ideal: float,
) -> tuple[list[Evaluation], float]:
    amount: Decimal = Decimal(budget)
    carts: list[_Cart] = _carts(book, amount, families, None)
    # A dominated prefix can improve neither criterion after the same
    # continuation. For any surviving C, U_C is affine between lane knots.
    # Since max_D U_D is convex, endpoint dominance by U_C also holds
    # throughout the interval, including a final zero denominator.
    grid: Vector = np.asarray(sorted(_grid(book)))
    matrix: Vector = _support(book, carts, amount, grid)
    oracle: Vector = matrix.max(axis=0)
    active: NDArray[np.bool_] = oracle > 0
    assert np.array_equal(active, grid < fixed[-1].stop)
    ratios: Vector = matrix[:, active] / oracle[active]
    # Check the ex post integral a second way. Every change of the optimal
    # support line is a crossing of consecutive renewal vertices.
    extra: Vector = np.asarray(sorted(_crossings(rotating)))
    upper: Vector = _support(book, carts, amount, extra).max(axis=0)
    assert isclose(float(2 * np.trapezoid(upper, extra)), ideal, rel_tol=2e-10)
    assert np.allclose(
        oracle,
        np.maximum.reduce(
            [np.maximum(0, (k.stop - grid) / k.cost_stop) for k in rotating]
        ),
        rtol=1e-10,
        atol=1e-11,
    )
    check: float = 0.0
    evaluations: list[Evaluation] = []
    for idx, cart in enumerate(carts):
        chosen: Bands = tuple(line for _, line in _shape(book, cart, amount))
        spi: float = fsum(
            [
                *(book.spectra[p].index for p in cart.plans),
                float(amount - cart.fee) * book.spectra["API"].index,
            ]
        )
        assert isclose(float(2 * np.trapezoid(matrix[idx], grid)), spi, rel_tol=1e-10)
        pos: int = int(ratios[idx].argmin())
        rho: float = float(ratios[idx, pos])
        price: float = float(grid[pos])
        check = max(check, _inverse_check(chosen, fixed, rotating, rho))

        # One rival certifies all three comparisons. Take an exposed renewal
        # vertex at the minimizing price t; it is a whole-cart optimum at
        # its own mean q>t. Any F_C(q)>rho*S* would yield
        # U_C(t)>rho*S*(1-t/q)=rho*U*(t), a contradiction. This works
        # even when rho=0 and the chosen purchase has a strictly lower peak.
        rival: QualityBand = max(rotating, key=lambda k: (k.stop - price) / k.cost_stop)
        q: float = rival.stop
        assert q > price
        assert isclose(_passes(fixed, q), rival.value(q), rel_tol=1e-10)
        assert isclose(float(oracle[pos]), (q - price) / rival.cost_stop, rel_tol=1e-9)
        assert isclose(_passes(chosen, q) / rival.value(q), rho, abs_tol=1e-9)
        evaluations.append(
            Evaluation(
                chosen,
                spi,
                rho,
                price,
                rival,
                float(matrix[idx, pos]),
                float(oracle[pos]),
            )
        )
    assert check < 1e-9, (budget, check)
    return evaluations, check


def _case(
    panel: str,
    book: BudgetBook,
    families: Families,
    budget: int,
    fixed: Bands,
    cover: list[Record],
) -> Record:
    rotating, ideal = _hull(fixed)
    evaluations, check = _evaluate(book, families, budget, fixed, rotating, ideal)
    rows_by_spi: list[Evaluation] = sorted(
        evaluations, key=lambda e: (-e.spi, -e.rho, e.curve[0].fee, e.plans)
    )
    best: float = rows_by_spi[0].spi
    rho: float = max(e.rho for e in evaluations)
    # A cart attaining the maximum at every knot attains it on every
    # interval by convexity. Use the same area for the identical support;
    # this avoids a one-ulp discrepancy from summing widths in reverse.
    if rho == 1.0:
        assert isclose(best, ideal, rel_tol=1e-12)
        ideal = best
    target: QualityBand | None = at_floor(fixed, FLOOR)
    fixed600: float = _passes(fixed, FLOOR)
    rot600: float = _passes(rotating, FLOOR)
    selected: dict[str, Evaluation | None] = {
        "spi": rows_by_spi[0],
        "uniform": next(e for e in rows_by_spi if e.rho >= rho - 1e-12),
        "hedge": next(e for e in rows_by_spi if e.rho >= 0.90 * rho - 1e-12),
        "quality": next(
            (e for e in rows_by_spi if target and e.plans == target.plans), None
        ),
    }
    assert bool(selected["quality"]) == bool(target)
    result: Record = {
        "panel": panel,
        "budget": budget,
        "case_id": f"{panel}-usd-{budget}",
        "scope": SCOPE,
        "peak_q": fixed[-1].stop,
        "E": best,
        "J": ideal,
        "E_over_J": best / ideal,
        "fixed600": fixed600 or None,
        "rot600": rot600 or None,
        "survivors": len(evaluations),
        "max_ratio_discrepancy": check,
    }
    for policy in POLICIES:
        pick: Evaluation | None = selected[policy]
        values: Record = (pick or rows_by_spi[0]).summary(best, ideal, fixed600, rot600)
        values["value90"], values["span90"] = _coverage(
            book, (pick or rows_by_spi[0]).curve, rotating, ideal
        )
        # Under dμ=2U*(t)dt/J, the normalized SPI is mean retention.
        # Each price outside the favorable set loses at least 10% there.
        assert (1 - values["over_J"]) + 1e-10 >= 0.1 * (1 - values["value90"])
        result.update({f"{policy}_{k}": v if pick else None for k, v in values.items()})
        if (panel, budget) == COVER and policy != "hedge" and pick:
            for band in pick.curve:
                cover.append(
                    {"policy": policy, **band.record(), "plans": encode(band.plans)}
                )
    return result


def main() -> None:
    curves: dict[tuple[str, int], Bands] = _curves()
    summary: dict[tuple[str, int], Row] = {
        (r["panel"], int(r["budget"])): r for r in rows(RESULTS / "quality_summary.csv")
    }
    cover: list[Record] = []
    study: list[Record] = []
    for panel, book, families in _universe():
        for budget in BUDGETS:
            record: Record = _case(
                panel, book, families, budget, curves[panel, budget], cover
            )
            prior: Row = summary[panel, budget]
            assert isclose(record["E"], float(prior["spi"]), rel_tol=1e-10)
            assert isclose(
                record["spi_rho"], float(prior["min_retained"]), abs_tol=1e-10
            )
            study.append(record)
    assert len(study) == len(curves) == len(summary)
    write(PAPER / "data/commitment.csv", study)
    write(PAPER / "data/commitment-cover.csv", cover)


if __name__ == "__main__":
    main()
