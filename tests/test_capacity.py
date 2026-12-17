"""Verify service outcomes against direct allocation, not sampled frontier knots."""

from itertools import product
from math import fsum, log
from pathlib import Path
from random import Random

import numpy as np
import pytest
from scipy.optimize import OptimizeResult, linprog

from reprod_lab.capacity import Action, Allocation, Curve, integer_week, project
from reprod_lab.catalog import Catalog
from reprod_lab.frontier import Mix, Moments, Point, hull, interpolation_mix, moments
from reprod_lab.metering import Quote, Scenario, price_actions


def _check_service(
    actions: list[Action],
    groups: dict[str, float] | None = None,
) -> None:
    """Solve each operating point from scratch in units of admitted jobs."""
    plan: Curve = project(actions, groups)
    keys: set[str] = {key for a in actions for key in a.use}
    constraints: list[list[float]] = [
        [a.use.get(k, 0) for a in actions] for k in sorted(keys)
    ]
    shares: list[list[float]] = [
        [float(a.group == g) - target for a in actions]
        for g, target in (groups or {}).items()
    ]
    for floor, demand in ((0, 5), (0.50, 20), (0.60, 100), (0.80, 200)):
        oracle: OptimizeResult = linprog(
            [-a.p for a in actions],
            A_ub=[*constraints, [1] * len(actions), [floor - a.p for a in actions]],
            b_ub=[*[1] * len(constraints), demand, 0],
            A_eq=shares or None,
            b_eq=[0] * len(shares) if shares else None,
        )
        assert oracle.success
        actual: Allocation | None = plan.choose(floor, demand)
        if actual is None:
            assert oracle.fun == pytest.approx(0, abs=1e-8)
            continue
        counts: list[float] = [actual.counts.get(a.label, 0) for a in actions]
        assert min(counts) >= 0
        assert actual.jobs == pytest.approx(fsum(counts))
        assert 0 < actual.jobs <= demand + 1e-8
        assert actual.p >= floor - 1e-8
        assert actual.solved == pytest.approx(
            fsum(a.p * n for a, n in zip(actions, counts, strict=True))
        )
        assert actual.solved == pytest.approx(-oracle.fun, abs=1e-7)
        assert np.all(np.dot(constraints, counts) <= 1 + 1e-8)
        if shares:
            assert np.allclose(np.dot(shares, counts), 0, atol=1e-8)


def test_offers_with_verification_retry_and_window_caps() -> None:
    data: Catalog = Catalog.load(Path(__file__).resolve().parents[1] / "data")
    week: Scenario = Scenario(windows=5, agent_hours=20, review_hours=3, max_tries=2)
    menu: dict[str, list[Quote]] = price_actions(data, "native", week)
    for plan in ("ChatGPT Plus", "Claude Pro", "Google AI Pro", "OpenCode Go"):
        _check_service([q.action for q in menu[plan]])


def test_strata_and_resource_tradeoffs() -> None:
    rng: Random = Random(141)
    for group_count in (1, 2, 3):
        shares: dict[str, float] = {str(i): 1 / group_count for i in range(group_count)}
        for _ in range(6):
            actions: list[Action] = [
                Action(
                    str(i),
                    rng.random(),
                    {
                        k: 10 ** rng.uniform(-3.0, -0.1)
                        for k in ("time", "quota", "review")
                    },
                    str(i % group_count),
                )
                for i in range(9)
            ]
            _check_service(actions, shares)


def test_floor_equal_to_best_rate_survives_resource_scaling() -> None:
    curve: Curve = project(
        [
            Action("high", 0.75, {"quota": 0.09, "hours": 0.045}),
            Action("low", 0.40, {"quota": 0.03, "hours": 0.072}),
        ]
    )
    at_limit: Allocation | None = curve.choose(0.75)
    assert at_limit and at_limit.counts == pytest.approx({"high": 1 / 0.09})
    assert curve.choose(0.75001) is None


def test_integer_week_can_fit_tasks_even_at_zero_success() -> None:
    options: list[Action] = [
        Action("free-tier", 0, {"week": 0.20}),
        Action("frontier", 0.95, {"week": 1.10}),
    ]
    at_zero: Allocation | None = integer_week(options)
    assert at_zero and at_zero.solved == 0 and at_zero.jobs > 0
    assert integer_week(options, floor=0.1) is None


def test_integer_schedule_by_exhaustive_enumeration() -> None:
    actions: list[Action] = [
        Action("inexpensive", 0.35, {"usage": 0.06, "review": 0.20}),
        Action("ordinary", 0.68, {"usage": 0.20, "review": 0.12}),
        Action("intensive", 0.92, {"usage": 0.45, "review": 0.08}),
    ]
    for floor in (0, 0.75, 0.9):
        attainable: list[float] = [
            (35 * i + 68 * j + 92 * k) / 100
            for i, j, k in product(range(7), repeat=3)
            if i + j + k <= 6
            and 6 * i + 20 * j + 45 * k <= 100
            and 20 * i + 12 * j + 8 * k <= 100
            and 35 * i + 68 * j + 92 * k >= 100 * floor * (i + j + k)
        ]
        solution: Allocation | None = integer_week(actions, floor, 6)
        assert solution and solution.solved == pytest.approx(max(attainable))
        assert all(n.is_integer() for n in solution.counts.values())


def test_demand_quality_and_area_answer_distinct_questions() -> None:
    low: Point = Point("low", 0.5, 0.01)
    high: Point = Point("high", 0.9, 0.03)
    curve: Curve = project(
        [Action(a.label, a.p, {"quota": a.cost}) for a in (low, high)]
    )
    for floor, demand, expected in (
        (0, 20, 18),
        (0, 50, 35),
        (0.7, 100, 35),
        (0, 200, 50),
    ):
        service: Allocation | None = curve.choose(floor, demand)
        assert service and service.solved == pytest.approx(expected)
    # Demand curve: min(.9 D, .3 D + 20, 50), integrated from 0 to 120.
    assert curve.mean_over_demand(120) == pytest.approx(625 / 18)
    region: Moments = moments(curve.knots)
    assert region.area == pytest.approx(33 + 6 * log(3))
    assert region.centroid_y and region.centroid_y < 25
    assert moments(hull([low])) == Moments(25, 0.25, 25)
    assert moments(hull([low, high, Point("redundant", 0.7, 0.025)])) == region
    assert moments(curve.knots, 0.91, 1) == Moments(0, None, None)


@pytest.mark.parametrize("by_cost", (False, True))
def test_centroid_policy_matches_direct_integration(by_cost: bool) -> None:
    tiers: list[Point] = [Point("a", 0.35, 1), Point("b", 0.80, 2), Point("c", 0.73, 9)]
    recipe: Mix = interpolation_mix(tiers, by_cost=by_cost, weight_by_success=True)
    knots: list[float] = [1, 2, 9] if by_cost else [0, 1, 2]
    samples: list[float] = [
        float(t) for i in range(2) for t in np.linspace(knots[i], knots[i + 1], 1001)
    ]
    p: np.ndarray = np.interp(samples, knots, [a.p for a in tiers])
    cost: np.ndarray = np.interp(samples, knots, [a.cost for a in tiers])
    density: float = float(np.trapezoid(p, samples))
    assert recipe.p == pytest.approx(np.trapezoid(p * p, samples) / density)
    assert recipe.cost == pytest.approx(np.trapezoid(p * cost, samples) / density)
