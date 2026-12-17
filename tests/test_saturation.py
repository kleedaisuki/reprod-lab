"""Exercise the desk calculator against economics and independent allocations."""

from __future__ import annotations

from itertools import combinations, pairwise
from math import isclose, log
from random import Random

import numpy as np
import pytest
from scipy.integrate import quad
from scipy.optimize import OptimizeResult, linprog

from reprod_lab.capacity import Action
from reprod_lab.saturation import (
    Center,
    FixedMix,
    Selection,
    Shortcuts,
    Spectrum,
    board_row,
)
from reprod_lab.saturation_holdout import _evaluate, _policies


def test_hand_calculation_and_dual_utility() -> None:
    low: Action = board_row("low", 0.5, 1, 100)
    high: Action = board_row("high", 0.9, 3, 100)
    s: Spectrum = Spectrum.of([low, high])
    assert [b.marginal for b in s.bands] == pytest.approx([0.9, 0.3])
    assert s.raw == pytest.approx(50)
    assert s.index == pytest.approx(33)
    assert s.shortcuts().one == pytest.approx(27)
    assert s.shortcuts().two == pytest.approx(33)
    assert s.at(1).net == pytest.approx(80 / 3)
    assert s.at(9).shares == {}
    assert s.at(3 / 7).shares == {"high": 1}
    center: Center | None = s.center()
    assert center
    assert center.mixture.p == pytest.approx(0.66)
    assert center.mixture.shares == pytest.approx({"low": 0.6, "high": 0.4})
    assert center.frontier.solved == pytest.approx(33 / 0.9)
    # Adding a duplicate, a dominated choice and a disguised lottery
    # cannot change a measure of what the plan can do.
    expanded: Spectrum = Spectrum.of(
        [
            low,
            high,
            board_row("alias", 0.5, 1, 100),
            board_row("slower", 0.88, 4, 100),
            board_row("interpolated", 0.7, 2, 100),
        ]
    )
    assert expanded.index == pytest.approx(s.index)
    assert expanded.raw == pytest.approx(s.raw)
    assert expanded.at(0.5).net == pytest.approx(s.at(0.5).net)
    better: Spectrum = Spectrum.of([low, high, board_row("upgrade", 0.95, 2, 100)])
    assert better.index > s.index


def test_independent_subscriptions_add_shared_alternatives_do_not() -> None:
    first: Action = board_row("A", 0.7, 10, 100)
    other: Action = board_row("B", 0.5, 1, 100, pool="second")
    combined: Spectrum = Spectrum.of([first, other])
    assert combined.index == pytest.approx(10 * 0.7**2 + 100 * 0.5**2)
    assert combined.raw == pytest.approx(57)
    assert combined.quality == pytest.approx(combined.index / 57)
    assert combined.at(0.4).net == pytest.approx(57 - 0.4 * 53)
    assert combined.at(1.2).shares == {"A": 1}
    assert combined.moment(1) == pytest.approx(combined.raw)
    assert combined.moment(baseline=0.6) == pytest.approx(10 * (0.1 / 0.4) ** 2)
    assert combined.index > Spectrum.of([first, board_row("B", 0.5, 1, 100)]).index


def test_extreme_quality_and_zero_value_have_explicit_contracts() -> None:
    null: Spectrum = Spectrum.of([board_row("none", 0, 1, 100)])
    assert null.quality is None and null.index == null.raw == 0
    assert null.fixed(1) is None and null.center() is None
    perfect: Spectrum = Spectrum.of([board_row("all", 1, 1, 100)])
    assert perfect.at(1e9).net == perfect.index == 100
    locked: FixedMix | None = perfect.fixed(10)
    assert locked is not None and locked.preserved == pytest.approx(1)
    assert perfect.ratio_floor(null, 1) is None
    assert Spectrum.of([board_row("a", 0.8, 1, 1)]).at(4).net == 0
    a: Spectrum = Spectrum.of([board_row("a", 0.7, 1, 10)])
    b: Spectrum = Spectrum.of([board_row("b", 0.4, 1, 20)])
    assert a.crossings(b) == pytest.approx((1 / 9,))


def test_shortcut_bound_is_sharp_and_exposes_a_bad_menu() -> None:
    p: list[float] = [0.02, 0.04, 0.08, 0.16, 0.32, 0.64]
    s: Spectrum = Spectrum.of(board_row(str(v), v, v * v, 1) for v in p)
    pair: Shortcuts = s.shortcuts()
    assert pair.one == pytest.approx(1)
    assert pair.upper == pytest.approx(1 + 5 / 3)
    assert pair.upper == pytest.approx(s.index)
    assert pair.two < 2
    assert pair.upper <= 1 + 0.5 * log(max(p) / min(p))


def test_all_shortcuts_against_direct_area_and_actual_heldout_recipes() -> None:
    rng: Random = Random(311)
    for _ in range(20):
        rows: list[Action] = [
            board_row(str(i), rng.random(), rng.uniform(0.1, 2), 1) for i in range(8)
        ]
        s: Spectrum = Spectrum.of(rows)
        brief: Shortcuts = s.shortcuts()

        def value(menu: tuple[Action, ...]) -> float:
            prices: list[float] = [0.0, 1.0, *(r.p for r in menu)]
            for a, b in combinations(menu, 2):
                u: float = a.use["shared"]
                v: float = b.use["shared"]
                if u != v:
                    t: float = (v * a.p - u * b.p) / (v - u)
                    if 0 < t < 1:
                        prices.append(t)
            # Integrate each affine piece using a midpoint, with *all*
            # pair intersections rather than an efficient-curve solver.
            amount: float = 0.0
            for l, h in pairwise(sorted(prices)):
                amount += (h - l) * max(
                    0.0, max((2 * r.p - l - h) / r.use["shared"] for r in menu)
                )
            return amount

        assert s.index == pytest.approx(value(tuple(rows)))
        assert brief.two == pytest.approx(
            max(value(pair) for pair in combinations(rows, 2))
        )
        assert brief.one <= brief.two <= s.index + 1e-10
        assert s.index <= brief.upper + 1e-10
        assert sum(b.credit for b in s.cost_view()) == pytest.approx(s.index)
        cuts: list[Selection] = list(s.shortlist())
        assert cuts[0].score == pytest.approx(brief.one)
        assert cuts[-1].score == pytest.approx(s.index)
        if len(cuts) > 1:
            assert cuts[1].score == pytest.approx(brief.two)
        assert all(a.score <= b.score + 1e-10 for a, b in pairwise(cuts))
        center: Center | None = s.center()
        assert center and center.mixture.p == pytest.approx(s.quality)
        assert {k.endpoint.label: k.task_share for k in s.cost_view()} == pytest.approx(
            center.mixture.shares
        )
        # The Gini representation is on the induced menu, not simulated weeks.
        pair_credit: float = sum(
            a.task_share * b.task_share * min(a.endpoint.cost, b.endpoint.cost)
            for a in s.cost_view()
            for b in s.cost_view()
        )
        assert s.raw**2 * pair_credit == pytest.approx(s.index)
        assert center.mixture.solved == pytest.approx(s.index / s.curve.knots[-1].p)
        assert center.frontier.solved >= center.mixture.solved - 1e-10
        expected: dict[str, float] = {
            "all": s.index,
            "one": brief.one,
            "two": brief.two,
        }
        for method, policy in _policies(s, False):
            if method in expected:
                assert _evaluate(policy, s.curve.actions)[0] == pytest.approx(
                    expected[method]
                )


def test_resources_and_precommitment_match_direct_lp() -> None:
    records: list[Action] = [
        Action("small", 0.46, {"meter": 0.01, "time": 0.05}),
        Action("large", 0.72, {"meter": 0.06, "time": 0.025}),
        Action("very large", 0.84, {"meter": 0.24, "time": 0.02}),
        Action("alternate", 0.32, {"alt": 0.09, "time": 0.004}),
    ]
    s: Spectrum = Spectrum.of(records)
    constraints: list[list[float]] = [
        [a.use.get(k, 0) for a in records] for k in ("meter", "time", "alt")
    ]
    p: np.ndarray = np.array([r.p for r in records])
    for t in (0.0, 0.07, 0.31, 0.52, 0.71, 0.83, 0.88):
        lp: OptimizeResult = linprog(t - p, A_ub=constraints, b_ub=np.ones(3))
        assert s.support(t) == pytest.approx(-lp.fun)
    for h in (0.2, 0.6, 1.0, 2.0, 4.0, 8.0):
        fixed: FixedMix | None = s.fixed(h)
        assert fixed and fixed.preserved + 1e-9 >= fixed.best_pure
        for loss in np.linspace(0, h, 37):
            v: float = s.at(loss).net
            net: float = fixed.achieved.solved - loss * (
                fixed.achieved.jobs - fixed.achieved.solved
            )
            assert max(0, net) >= fixed.preserved * v - 1e-7
        if s.at(h).net:
            a: list[list[float]] = [[*r, 0.0] for r in constraints]
            a.extend([[*(-p), s.raw], [*(h - (1 + h) * p), s.at(h).net]])
            direct: OptimizeResult = linprog(
                [0] * 4 + [-1], A_ub=a, b_ub=[1.0] * 3 + [0.0, 0.0]
            )
            assert fixed.preserved == pytest.approx(-direct.fun)
    value: float = quad(
        lambda u: 2 * s.support(u), 0, 1, points=[b.marginal for b in s.bands]
    )[0]
    assert isclose(value, s.index, rel_tol=1e-10)


def test_one_tier_transfer_regret_is_squared_probability_error() -> None:
    source: Spectrum = Spectrum.of([board_row("one", 0.7, 2, 50)])
    target: Action = board_row("one", 0.52, 3, 60)
    deployed: float = _evaluate(dict(_policies(source, False))["all"], {"one": target})[
        0
    ]
    assert deployed == pytest.approx(20 * (0.52**2 - (0.7 - 0.52) ** 2))
