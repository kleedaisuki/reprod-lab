"""The fixed monthly purchase must be feasible on both sides of every switch."""

import json
from itertools import pairwise
from math import nextafter
from random import Random

import pytest

from reprod_lab.catalog import WEEKS_PER_MONTH
from reprod_lab.planning.budget import BudgetBook
from reprod_lab.planning.portfolio import Request, Route, Solution, solve
from reprod_lab.planning.quality import (
    QualityBand,
    _merge,
    at_floor,
    forced_curve,
    quality_curve,
)


def _seat(
    name: str, p: float, n: float, fee: float = 10.0, effort: str = "main"
) -> Route:
    return Route("jobs", name, name, effort, p, monthly_fee=fee, use={"week": 1 / n})


def test_jump_is_closed_on_the_left_cart() -> None:
    offers: list[Route] = [_seat("volume", 0.45, 100), _seat("quality", 0.8, 10)]
    bands: tuple[QualityBand, ...] = quality_curve(offers, 10)
    assert len(bands) == 2
    cheap, accurate = bands
    assert at_floor(bands, 0.45) is cheap
    assert cheap.value(0.45) == pytest.approx(45)
    assert accurate.value(0.45) == pytest.approx(8)
    assert at_floor(bands, nextafter(0.45, 1.0)) is accurate
    assert at_floor(bands, nextafter(0.8, 1.0)) is None
    assert accurate.record()["plans"] == ["quality"]
    # Extra seats let the two streams coexist, not fractional purchases
    # at $10. A mutually exclusive family or a seat cap removes that option.
    together: tuple[QualityBand, ...] = quality_curve(offers, 20)
    pick: QualityBand | None = at_floor(together, 0.625)
    assert pick is not None
    assert pick.value(0.625) == pytest.approx(12.5)
    assert pick.fee == 20
    assert quality_curve(offers, 20, max_plans=1) == bands
    assert quality_curve(offers, 20, exclusive=[["volume", "quality"]]) == bands


def test_a_cart_can_return_and_a_forced_cart_uses_only_remaining_api_cash() -> None:
    offers: list[Route] = [
        _seat("A", 0.30, 100),
        _seat("A", 0.7, 5, effort="high"),
        _seat("B", 0.5, 40),
    ]
    curve: tuple[QualityBand, ...] = quality_curve(offers, 10)
    assert [b.plans for b in curve] == [("A",), ("A",), ("B",), ("A",)]
    crossover: float = curve[1].stop
    assert 0.3 < crossover < 0.5
    assert curve[1].value(crossover) == pytest.approx(20)
    assert curve[2].value(crossover) == pytest.approx(20)
    assert at_floor(curve, 0.5) is curve[2]
    assert at_floor(curve, 0.51) is curve[3]
    book: BudgetBook = BudgetBook.of(
        [*offers, Route("jobs", "API", "cash", "x", 0.75, api_usd=1 / WEEKS_PER_MONTH)]
    )
    only: tuple[QualityBand, ...] = forced_curve(book, 15, ["B"])
    assert only[0].api_budget == 5
    assert only[0].value(0) == pytest.approx(20 + 3.75)
    assert only[-1].value(0.75) == pytest.approx(3.75)
    with pytest.raises(ValueError, match="above budget"):
        forced_curve(book, 15, ["A", "B"])
    with pytest.raises(ValueError, match="once"):
        forced_curve(book, 25, ["B", "B"])
    api: tuple[QualityBand, ...] = quality_curve(book, 20, max_plans=0)
    assert api[0].plans == () and api[0].value(0.5) == pytest.approx(15)


def test_disappearing_crossing_cannot_reverse_a_whole_interval() -> None:
    # Two lines cross within a fraction of one representable q before
    # their right endpoint. The end sign alone picks the wrong full line.
    end: float = 0.50000001
    a: QualityBand = QualityBand(0.5, end, ("a",), 1, 0, 0.1, 0.4)
    b: QualityBand = QualityBand(0.5, end, ("b",), 1, 0, 0.2, 0.4 - 1e-11)
    left: QualityBand = QualityBand(0, 0.5, ("a",), 1, 0, 0, 0.1)
    right: QualityBand = QualityBand(0, 0.5, ("b",), 1, 0, 0, 0.2)
    assert 0.5 + (end - 0.5) * (0.1 / (0.1 + 1e-11)) == end
    assert _merge([(0.5, left), (end, a)], [(0.5, right), (end, b)]) == [
        (0.5, left),
        (end, a),
    ]


def test_random_multiple_resource_markets_against_raw_optimizer() -> None:
    rng: Random = Random(529)
    groups: tuple[tuple[str, ...], ...] = (("A", "B"), ("C", "D"))
    for budget in (8.0, 21.0, 32.0):
        menu: list[Route] = []
        for name in "ABCDE":
            price: float = rng.choice([5.0, 7.99, 10.0, 11.0, 15.0])
            menu.append(
                _seat(name, rng.uniform(0.25, 0.55), rng.uniform(10, 45), price)
            )
            menu.append(
                Route(
                    "jobs",
                    name,
                    name,
                    "high",
                    rng.uniform(0.55, 0.95),
                    price,
                    {"week": rng.uniform(0.02, 0.12), "high": rng.uniform(0.08, 0.2)},
                )
            )
        menu.append(
            Route("jobs", "API", "Y", "main", 0.75, api_usd=1.42 / WEEKS_PER_MONTH)
        )
        bands: tuple[QualityBand, ...] = quality_curve(
            menu, budget, exclusive=groups, max_plans=2
        )
        assert all(lo.stop == hi.start for lo, hi in pairwise(bands))
        assert all(
            len(b.plans) <= 2 and b.fee + b.api_budget == pytest.approx(budget)
            for b in bands
        )
        for q in sorted(
            {
                0.0,
                0.5,
                0.65,
                0.8,
                1.0,
                *((b.start + b.stop) / 2 for b in bands),
                *(b.stop for b in bands),
            }
        ):
            oracle: Solution = solve(
                menu,
                Request({"jobs": 1}, budget, exclusive=groups, max_plans=2, floor=q),
            )
            choice: QualityBand | None = at_floor(bands, q)
            if choice is None:
                assert oracle.status == "infeasible"
            else:
                assert choice.value(q) == pytest.approx(oracle.passes, rel=1e-7)
                json.dumps(choice.record(), allow_nan=False)


def test_no_purchase_and_zero_reward_are_different() -> None:
    offers: list[Route] = [_seat("empty", 0, 10)]
    assert quality_curve(offers, 9) == ()
    only: tuple[QualityBand, ...] = quality_curve(offers, 10)
    assert at_floor(only, 0) is only[0]
    assert only[0].value(0) == 0
    assert at_floor(only, 1e-9) is None
    assert quality_curve([_seat("owned", 0.7, 10, 0)], 0)[0].value(0) == pytest.approx(
        7
    )
    assert quality_curve([], 0) == ()
    with pytest.raises(ValueError, match="Overlapping"):
        quality_curve(offers, 10, exclusive=[["empty"], ["empty"]])
