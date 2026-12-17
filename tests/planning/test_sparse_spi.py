"""Check shortlist value and feasibility against independent price integration."""

from __future__ import annotations

from itertools import combinations, pairwise
from math import fsum
from pathlib import Path
from random import Random

import pytest

from reprod_lab.capacity import Action, Allocation
from reprod_lab.catalog import Catalog
from reprod_lab.metering import Quote, Scenario, price_actions
from reprod_lab.planning.sparse_spi import (
    Retention,
    SparseChoice,
    UniformChoice,
    retention_bound,
    robust_tiers,
    select_spi,
    uniform_retention,
)
from reprod_lab.saturation import Spectrum, board_row


def _area(menu: tuple[Action, ...]) -> float:
    # Enumerate *all* crossings, even those below the true optimum. Between
    # crossings each net line is affine; trapezoids give its exact integral.
    lines: list[tuple[float, float]] = [(0.0, 0.0)]
    for a in menu:
        d: float = max(a.use.values())
        lines.append((a.p / d, 1 / d))
    knots: set[float] = {0.0, 1.0}
    for (a0, a1), (b0, b1) in combinations(lines, 2):
        if a1 != b1:
            t: float = (a0 - b0) / (a1 - b1)
            if 0 < t < 1:
                knots.add(t)
    heights: list[tuple[float, float]] = [
        (u, max(i - s * u for i, s in lines)) for u in sorted(knots)
    ]
    return fsum((b - a) * (x + y) for (a, x), (b, y) in pairwise(heights))


def test_joint_caps_against_all_subsets() -> None:
    rng: Random = Random(838)
    groups: dict[str, str] = {str(i): str(i % 4) for i in range(8)}
    for _ in range(16):
        actions: list[Action] = [
            board_row(label, rng.randrange(11) / 10, rng.randrange(1, 30), 50)
            for label in groups
        ]
        exhaustive: list[tuple[int, int, float]] = [
            (r, len({groups[a.label] for a in subset}), _area(subset))
            for r in range(1, 9)
            for subset in combinations(actions, r)
        ]
        for n_rows, n_models in [
            (1, 2),
            (4, 1),
            (3, 2),
            (4, 2),
            (8, 2),
            (7, 3),
            (4, 4),
            (8, 4),
        ]:
            answer: SparseChoice = select_spi(
                actions, max_rows=n_rows, max_models=n_models, model_by_label=groups
            )
            assert len(answer.labels) <= n_rows
            assert len(answer.models) <= n_models
            assert set(answer.models) == {groups[a] for a in answer.labels}
            assert answer.index == pytest.approx(
                max(v for i, j, v in exhaustive if i <= n_rows and j <= n_models)
            )
            assert answer.greedy_index <= answer.index + 1e-10
            if n_rows == 8:
                assert (
                    answer.greedy_index
                    >= (1 - (1 - 1 / n_models) ** n_models) * answer.index - 1e-10
                )


def test_effective_rows_and_hidden_models() -> None:
    menu: list[Action] = [
        board_row("fast", 0.5, 0.25, 1),
        board_row("sure", 1, 1, 1),
        board_row("hidden-a", 0.5, 0.26, 1),
        board_row("hidden-b", 1, 1.04, 1),
    ]
    brands: dict[str, str] = {
        "fast": "X",
        "sure": "Y",
        "hidden-a": "Z",
        "hidden-b": "Z",
    }
    assert select_spi(menu).labels == ("fast", "sure")
    answer: SparseChoice = select_spi(menu, max_models=1, model_by_label=brands)
    assert answer.models == ("Z",)
    assert answer.index == pytest.approx((4 / 3) / 1.04)
    assert answer.spectrum.at(0).shares == {"hidden-a": 1.0}
    assert answer.spectrum.at(3).shares == {"hidden-b": 1.0}


def test_nonnested_and_no_submodularity_after_truncation() -> None:
    rows: list[Action] = [
        board_row(str(i), p, i, 1) for i, p in enumerate((0.4, 0.7, 0.9, 1), start=1)
    ]
    assert select_spi(rows, max_rows=1).labels == ("3",)
    best: SparseChoice = select_spi(rows, max_rows=2)
    assert best.labels == ("2", "4")
    assert best.index == pytest.approx(0.29)
    assert best.greedy_index == pytest.approx(0.285)
    for indices in [(0, 2), (0, 1, 2), (0, 2, 3)]:
        assert select_spi(
            [rows[i] for i in indices], max_rows=2
        ).index == pytest.approx(0.285)
    # Force the bundled search with the same four modes in three models.
    grouped: SparseChoice = select_spi(
        rows, max_models=2, model_by_label={"1": "A", "2": "B", "3": "A", "4": "D"}
    )
    assert grouped.index == pytest.approx(0.295)
    assert grouped.models == ("A", "D")


def test_discrete_concavity_and_bound() -> None:
    rng: Random = Random(1117)
    for size in (1, 3, 7, 24, 80):
        q: float = 0.0
        d: float = 0.0
        steps: list[tuple[float, float]] = []
        for j in range(1, size + 1):
            width: float = rng.uniform(0.1, 2.0)
            d += width
            q += width / j
            steps.append((q, d))
        full: Spectrum = Spectrum.of(
            board_row(str(i), v / q, c, 50) for i, (v, c) in enumerate(steps)
        )
        scores: list[float] = [0.0] + [z.score for z in full.shortlist()]
        assert len(scores) == size + 1
        assert scores[-1] == pytest.approx(full.index)
        for k in range(1, len(scores)):
            assert scores[k] >= full.index * retention_bound(full, k) - 1e-10
            if k >= 2:
                assert scores[k] + scores[k - 2] <= 2 * scores[k - 1] + 1e-10
        # Independent quadratic dynamic program on all small-chain paths.
        previous: list[float] = [q1 * q1 * 50 / (q * q * c) for q1, c in steps]
        for k in range(2, size + 1):
            previous = [0.0] * (k - 1) + [
                max(
                    previous[i]
                    + (steps[j][0] - steps[i][0]) ** 2
                    * 50
                    / (q * q * (steps[j][1] - steps[i][1]))
                    for i in range(k - 2, j)
                )
                for j in range(k - 1, size)
            ]
            assert max(previous) == pytest.approx(scores[k])


def test_meter_boundary_and_zero() -> None:
    zero: SparseChoice = select_spi([board_row("x", 0, 3, 10)])
    assert zero.index == 0 and zero.retained == 1
    assert retention_bound(zero.spectrum, 1) == 1
    with pytest.raises(ValueError, match="positive"):
        select_spi([board_row("x", 1, 1, 10)], max_models=0)
    with pytest.raises(ValueError, match="model_by_label"):
        select_spi([board_row("x", 1, 1, 10)], model_by_label={})
    with pytest.raises(ValueError, match="common limiting pool"):
        select_spi([board_row("x", 1, 1, 10), board_row("y", 1, 1, 10, pool="two")])
    actions: list[Action] = [
        Action("a", 1, {"u": 1, "v": 1}),
        Action("b", 1, {"u": 1, "v": 0.25}),
        Action("c", 1, {"u": 0.25, "v": 1}),
    ]
    for i in range(1, 3):
        assert select_spi([actions[0], actions[i]]).index == pytest.approx(1)
    assert Spectrum.of(actions).index == pytest.approx(1.6)


def test_group_count_can_break_discrete_concavity() -> None:
    groups: tuple[tuple[int, ...], ...] = (
        (0, 1, 2),
        (3, 4, 5),
        (6, 7, 8),
        (0, 1, 3, 4, 6, 7),
    )
    actions: list[Action] = []
    model: dict[str, str] = {}
    for i, group in enumerate(groups):
        for j in group:
            p: float = 100.0 ** (j - 8)
            label: str = f"{i}:{j}"
            actions.append(board_row(label, p, p * p, 1))
            model[label] = str(i)
    menus: list[SparseChoice] = [
        select_spi(actions, max_models=k, model_by_label=model) for k in (1, 2, 3)
    ]
    assert menus[0].index + menus[2].index > 2 * menus[1].index
    assert set(menus[2].models) == {"0", "1", "2"}
    assert menus[2].greedy_index < menus[2].index


def test_plus_two_models_dispatch_after_selection() -> None:
    data: Path = Path(__file__).resolve().parents[2] / "data"
    models: set[str] = {"GPT-6.2 Sol", "GPT-6.2 Astra"}
    quotes: list[Quote] = [
        q
        for q in price_actions(Catalog.load(data), "terminal", Scenario())[
            "ChatGPT Plus"
        ]
        if q.obs.model in models
    ]
    assert len(quotes) == 10
    chosen: SparseChoice = select_spi(
        (q.action for q in quotes),
        max_rows=3,
        max_models=2,
        model_by_label={q.action.label: q.obs.model for q in quotes},
    )
    assert chosen.labels == (
        "GPT-6.2 Sol / low",
        "GPT-6.2 Sol / high",
        "GPT-6.2 Astra / xhigh",
    )
    assert chosen.retained == pytest.approx(0.999809619)
    assert chosen.spectrum.at(1).shares == {"GPT-6.2 Sol / high": 1.0}
    assert chosen.spectrum.at(1.5).shares == {"GPT-6.2 Astra / xhigh": 1.0}
    safe: UniformChoice = robust_tiers((q.action for q in quotes), max_rows=2)
    assert safe.labels == ("GPT-6.2 Sol / high", "GPT-6.2 Astra / xhigh")
    assert safe.retained == pytest.approx(0.696533726)
    assert safe.index_retained == pytest.approx(0.863961273)


def _floor_ratio(candidate: Spectrum, target: Spectrum, q: float) -> float:
    target_choice: Allocation | None = target.curve.choose(q)
    assert target_choice is not None
    active: Allocation | None = candidate.curve.choose(q)
    return active.solved / target_choice.solved if active else 0.0


def test_uniform_all_prices_equivalent_to_all_floors() -> None:
    rng: Random = Random(625)
    for _ in range(24):
        pair: list[Spectrum] = [
            Spectrum.of(
                board_row(str(i), rng.randint(1, 10) / 10, rng.randrange(1, 30), 1)
                for i in range(7)
            )
            for _ in range(2)
        ]
        for first, second in (pair, pair[::-1]):
            actual: Retention = uniform_retention(first, second)
            assert actual.retained == pytest.approx(
                min(_floor_ratio(first, second, v.p) for v in second.curve.knots)
            )
            assert _floor_ratio(first, second, actual.quality_floor) == pytest.approx(
                actual.retained
            )
            assert first.at(actual.failure_penalty).net == pytest.approx(
                actual.retained * second.at(actual.failure_penalty).net
            )
    a: Spectrum = Spectrum.of([board_row("a", 0.8, 1, 1)])
    b: Spectrum = Spectrum.of([board_row("b", 0.8, 3, 1)])
    assert uniform_retention(a, b).retained == pytest.approx(3)


def test_uniform_optimum_against_exhaustive_enumeration() -> None:
    rng: Random = Random(312)
    for _ in range(18):
        menu: list[Action] = [
            board_row(str(i), i / 10, rng.uniform(1, 1.3) * i**2, 10)
            for i in range(1, 9)
        ]
        full: Spectrum = Spectrum.of(menu)
        for cap in (1, 2, 3):
            options: list[tuple[float, float]] = []
            for group in combinations(menu, cap):
                current: Spectrum = Spectrum.of(group)
                options.append(
                    (
                        min(_floor_ratio(current, full, v.p) for v in full.curve.knots),
                        current.index,
                    )
                )
            winner: float = max(v for v, _ in options)
            for cutoff in (None, 0.0, winner * 0.8):
                best: UniformChoice = robust_tiers(
                    menu, max_rows=cap, min_retained=cutoff
                )
                threshold: float = winner if cutoff is None else cutoff
                assert best.retained + 1e-10 >= threshold
                assert best.spectrum.index == pytest.approx(
                    max(score for v, score in options if v + 1e-10 >= threshold)
                )


def test_uniform_compromise_can_be_below_full_hull() -> None:
    menu: list[Action] = [
        board_row(str(x), y, x, 1) for x, y in [(1, 0.5), (2, 0.6), (3, 0.8), (7, 0.9)]
    ]
    assert select_spi(menu).labels == ("1", "3", "7")
    best: UniformChoice = robust_tiers(menu, max_rows=2)
    assert best.labels == ("2", "7")
    assert best.retained == pytest.approx(9 / 16)
    with pytest.raises(ValueError, match="0.5625"):
        robust_tiers(menu, max_rows=2, min_retained=0.6)
    # Tied guarantees at 2/3: choose the larger integral, not the first path.
    tie: list[Action] = [
        board_row(str(x), y, x, 1) for x, y in [(1, 0.3), (2, 0.4), (3, 0.6), (7, 0.8)]
    ]
    assert robust_tiers(tie, max_rows=2, min_retained=2 / 3).labels == ("3", "7")


def test_uniform_branches_share_one_reference() -> None:
    rng: Random = Random(621)
    models: dict[str, str] = {str(i): str(i % 4) for i in range(8)}
    for _ in range(10):
        population: list[Action] = [
            board_row(str(i), (i + 1) / 8, rng.uniform(0.8, 1.3) * (i + 1) ** 2, 1)
            for i in range(8)
        ]
        target: Spectrum = Spectrum.of(population)
        for slots, capacity in ((1, 3), (2, 4), (3, 5)):
            scores: list[tuple[float, float]] = []
            for r in range(1, capacity + 1):
                for subset in combinations(population, r):
                    if len({models[a.label] for a in subset}) > slots:
                        continue
                    test: Spectrum = Spectrum.of(subset)
                    scores.append(
                        (
                            min(
                                _floor_ratio(test, target, v.p)
                                for v in target.curve.knots
                            ),
                            test.index,
                        )
                    )
            maximum: float = max(x for x, _ in scores)
            for floor in (None, 0.0, maximum * 0.7):
                required: float = maximum if floor is None else floor
                chosen: UniformChoice = robust_tiers(
                    population,
                    max_rows=capacity,
                    max_models=slots,
                    model_by_label=models,
                    min_retained=floor,
                )
                assert chosen.retained >= required - 1e-10
                assert len(chosen.labels) <= capacity
                assert len({models[label] for label in chosen.labels}) <= slots
                assert chosen.spectrum.index == pytest.approx(
                    max(v for x, v in scores if x >= required - 1e-10)
                )
