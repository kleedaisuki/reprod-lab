"""Use exact small renewal processes as independent controls for charge truncation."""

from functools import cache
from statistics import mean

import numpy as np
import pytest

from reprod_lab.saturated_clocks import (
    Cycle,
    Rates,
    _replay,
    calendar,
    interrupted_bounds,
)


def test_fresh_monday_with_three_simultaneous_clocks() -> None:
    # One open monthly balance; half per week; one fifth per five hours.
    go: Cycle = calendar(True, 2, 5)
    assert go.amounts == pytest.approx((0.2, 0.2, 0.1, 0.2, 0.2, 0.1))
    assert go.span_hours == 168 + 15
    assert sum(go.amounts) / go.weeks == pytest.approx(84 / 365.2425)
    assert len(calendar(False, 1, 1.53 / 0.126).amounts) == 13


def test_lattice_brackets_direct_renewal_including_failed_and_oversize_jobs() -> None:
    costs: tuple[int, ...] = (1, 3, 7, 11, 45)
    reward: tuple[int, ...] = (1, 0, 1, 0, 1)

    @cache
    def expected(left: int) -> Rates:
        if not left:
            return Rates(0, 0, 0)
        outcomes: list[Rates] = []
        for cost, passed in zip(costs, reward, strict=True):
            if cost > left:
                outcomes.append(Rates(0, 0, 1))
            else:
                tail: Rates = expected(left - cost)
                outcomes.append(
                    Rates(passed + tail.wins, 1 + tail.finished, 1 + tail.started)
                )
        return Rates(
            mean(y.wins for y in outcomes),
            mean(y.finished for y in outcomes),
            mean(y.started for y in outcomes),
        )

    cycle: Cycle = Cycle(1, (31, 9), 10)
    lower, upper = interrupted_bounds(
        np.array(costs, dtype=float), np.array(reward, dtype=float), cycle
    )
    for field in ("wins", "finished", "started"):
        direct: float = sum(getattr(expected(int(k)), field) for k in cycle.amounts)
        assert getattr(lower, field) - 1e-10 <= direct <= getattr(upper, field) + 1e-10
    _, estimate, error = _replay(
        np.array(costs, dtype=float),
        np.array(reward, dtype=float),
        cycle,
        np.random.default_rng(16),
        4096,
    )
    assert abs(estimate - (expected(31).wins + expected(9).wins)) < 4 * error


def test_aggregate_score_and_cost_do_not_identify_interruption_direction() -> None:
    cycle: Cycle = calendar(False, 1, 1)
    # Both policies score 50% and spend 2.05 credits per attempt. A full
    # successful attempt that needs four credits can never finish here.
    cost: np.ndarray = np.array([0.1, 4.0])
    lower, _ = interrupted_bounds(cost, np.array([1.0, 0.0]), cycle)
    _, upper = interrupted_bounds(cost, np.array([0.0, 1.0]), cycle)
    assert lower.wins > 0.5 / cost.mean()
    assert upper.wins == pytest.approx(0, abs=1e-12)
    # The number started at this boundary excludes an attempt with zero credit.
    fixed: Rates = interrupted_bounds(np.ones(1), np.ones(1), cycle)[0]
    assert fixed.started == pytest.approx(1)
    assert fixed.finished == pytest.approx(1)
