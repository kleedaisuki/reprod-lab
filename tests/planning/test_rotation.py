"""Renewals pool quality and accepted work, never spending across periods."""

from itertools import product
from math import fsum, nextafter

import numpy as np
import pytest
from numpy.typing import NDArray
from scipy.optimize import OptimizeResult, linprog

from reprod_lab.catalog import WEEKS_PER_MONTH
from reprod_lab.planning.portfolio import Route
from reprod_lab.planning.quality import QualityBand, at_floor, quality_curve
from reprod_lab.planning.rotation import Rotation, rotation_at, rotation_hull

type Vector = NDArray[np.float64]


def test_short_and_careful_months_have_different_task_counts() -> None:
    offers: list[Route] = [
        Route("work", "bulk", "A", "low", 0.4, 1, {"week": 0.01}),
        Route("work", "careful", "B", "high", 0.9, 1, {"week": 0.05}),
    ]
    curve: tuple[QualityBand, ...] = quality_curve(offers, 1)
    fixed: QualityBand | None = at_floor(curve, 0.65)
    assert fixed and fixed.value(0.65) == pytest.approx(18)
    choice: Rotation | None = rotation_at(curve, 0.65)
    assert choice and choice.quality == pytest.approx(0.65)
    assert len(choice.phases) == 2
    fast, slow = choice.phases
    assert fast.task_share == pytest.approx(slow.task_share)
    assert fast.time_share == pytest.approx(1 / 6)
    assert choice.passes == pytest.approx(40 / 6 + 18 * 5 / 6)
    total: float = 0
    solved: float = 0
    for n, index in enumerate(choice.schedule(120), 1):
        total += choice.phases[index].starts
        solved += choice.phases[index].passes
        assert solved >= 0.65 * total - 1e-10
        assert n * choice.passes - solved < fast.passes - slow.passes + 1e-10
    assert choice.record()["first_twelve_phase_indices"] == choice.schedule(12)
    start: Rotation | None = rotation_at(curve, 0)
    assert start and start.quality == pytest.approx(0.4)
    assert start.schedule(4) == (0, 0, 0, 0)
    assert rotation_at(curve, nextafter(curve[-1].stop, 1.0)) is None


def _oracle(offers: list[Route], budget: int, q: float) -> OptimizeResult:
    """Independent LP: use separate route and time variables for every cart."""
    carts: list[tuple[str, ...]] = [
        tuple(k for k in pair if k) for pair in product(("", "a", "b"), ("", "c"))
    ]
    fees: dict[str, float] = {r.plan: r.monthly_fee for r in offers}
    carts = [cart for cart in carts if sum(fees[k] for k in cart) <= budget]
    width: int = 1 + len(offers)
    columns: int = len(carts) * width
    success: Vector = np.zeros(columns)
    quality: Vector = np.zeros(columns)
    time: Vector = np.zeros(columns)
    rows: list[Vector] = []
    for i, cart in enumerate(carts):
        idx: int = i * width
        time[idx] = 1
        cash: float = budget - fsum(fees[k] for k in cart)
        for plan in fees:
            row: Vector = np.zeros(columns)
            row[idx] = -cash if plan == "API" else -float(plan in cart)
            for j, r in enumerate(offers, 1):
                if r.plan == plan:
                    success[idx + j] = r.p
                    quality[idx + j] = q - r.p
                    row[idx + j] = (
                        r.api_usd * WEEKS_PER_MONTH if plan == "API" else r.use["week"]
                    )
            rows.append(row)
    rows.append(quality)
    return linprog(-success, A_ub=rows, b_ub=np.zeros(len(rows)), A_eq=[time], b_eq=[1])


def test_hull_matches_timed_whole_cart_dispatch_at_switches_and_between() -> None:
    offers: list[Route] = [
        Route("work", "API", "basic", "high", 0.62, api_usd=0.2),
        Route("work", "API", "strict", "max", 0.96, api_usd=1.5),
        Route("work", "a", "large", "low", 0.43, 3, {"week": 0.02}),
        Route("work", "a", "large", "high", 0.66, 3, {"week": 0.06}),
        Route("work", "b", "judge", "high", 0.86, 5, {"week": 0.055}),
        Route("work", "c", "extra", "low", 0.51, 2, {"week": 0.13}),
    ]
    for budget in (3, 5, 6, 8):
        bands: tuple[QualityBand, ...] = quality_curve(
            offers, budget, exclusive=[("a", "b")]
        )
        for band in bands:
            for q in (band.start, (band.start + band.stop) * 0.5, band.stop):
                answer: Rotation | None = rotation_at(bands, q)
                check: OptimizeResult = _oracle(offers, budget, q)
                assert check.success and answer
                assert answer.passes == pytest.approx(-check.fun, abs=1e-8)
                assert answer.quality >= q - 1e-12
                assert fsum(a.task_share for a in answer.phases) == pytest.approx(1)
                for phase in answer.phases:
                    assert phase.band.fee + phase.band.api_budget <= budget
                    assert phase.time_share * phase.starts == pytest.approx(
                        phase.task_share * answer.starts
                    )


def test_rotation_keeps_one_cart_when_dispatch_alone_can_mix() -> None:
    offers: list[Route] = [
        Route("work", "seat", "A", "low", 0.4, 5, {"week": 0.01}),
        Route("work", "seat", "B", "high", 0.9, 5, {"week": 0.05}),
    ]
    choice: Rotation | None = rotation_at(quality_curve(offers, 5), 0.65)
    assert choice and len(choice.phases) == 1
    assert choice.passes == pytest.approx(65 / 3)
    zeros: list[Route] = [Route("work", "empty", "C", "high", 0, 1, {"week": 0.1})]
    curve: tuple[QualityBand, ...] = quality_curve(zeros, 1)
    assert rotation_hull(curve) == ()
    assert rotation_at(curve, 0) is None
