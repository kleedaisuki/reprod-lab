"""The rule should work by symmetry, not only on a particular set of plans."""

from __future__ import annotations

import json
from itertools import combinations
from math import exp
from pathlib import Path
from statistics import mean

import numpy as np
import pytest
from scipy.stats import spearmanr

from reprod_lab.capacity import Action
from reprod_lab.catalog import WEEKS_PER_MONTH, rows
from reprod_lab.market.ledger import write
from reprod_lab.research.properties import (
    Anchors,
    Board,
    Cell,
    Matrix,
    Record,
    _across,
    _billing,
    _block,
    _exchange,
    _pair_counts,
    _pilots,
    _retained,
    _rho,
    _swaps,
    _within,
    native_clusters,
    run,
)
from reprod_lab.saturation import Spectrum, board_row


def cell(cost: float, expensive: float, p: float = 0.5, q: float = 0.75) -> Cell:
    return Cell(
        "test",
        Spectrum.of(
            [board_row("low", p, cost, 1.0), board_row("max", q, expensive, 1.0)]
        ),
    )


def test_identical_efforts_different_billing() -> None:
    a: Cell = cell(1.0, 6.0)
    b: Cell = cell(0.1, 0.6)
    tilted: Cell = cell(1.0, 0.75)
    record: Record = _exchange(a, b)
    assert record["ratio"] == pytest.approx(10)
    assert record["parallel"]
    assert record["lower"] == pytest.approx(record["upper"])
    assert _exchange(a, tilted)["sub_best"] == "max"
    # Both original wins must reverse; a third unmatched winner should have no impact.
    api: Board = {"A": a, "B": b, "C": cell(0.001, 0.002)}
    sub: Board = {"A": b, "B": a}
    details: list[Record] = []
    row: Record | None = _billing(api, sub, {}, details)
    assert row is not None
    assert row["n"] == 2
    assert row["flips"] == row["robust_flips"] == 1
    assert row["api_pick_on_sub"] == pytest.approx(0.1)
    assert row["changed_mode"] == 0
    assert len(details) == 2
    # Pure replacement of the plan price can also bring a hidden row back.
    with pytest.raises(ValueError):
        _exchange(a, cell(1.0, 6.0, p=0.3))


def test_balanced_rank_and_swap_order() -> None:
    a: Board = {"cheap": cell(1, 5), "strong": cell(2, 7), "drop": cell(0.01, 0.1)}
    b: Board = {"cheap": cell(1, 5, 0.25, 0.375), "strong": cell(1, 3.5)}
    table: list[Record] = []
    directions: list[Record] = list(
        _swaps(
            a,
            b,
            {
                "plan": "Test",
                "currency": "USD",
                "channel": "api",
                "panel_a": "first",
                "panel_b": "last",
            },
            table,
        )
    )
    assert len(directions) == 2
    assert [r["model"] for r in table] == ["cheap", "strong"]
    assert table[0]["pass_factor"] == pytest.approx(0.25)
    assert table[0]["cost_factor"] == pytest.approx(1)
    assert table[1]["pass_factor"] == pytest.approx(1)
    assert table[1]["cost_factor"] == pytest.approx(2)
    for r in directions:
        assert r["cov_pass"] + r["cov_cost"] == pytest.approx(1)
    assert directions[0]["kept_target_p"] == pytest.approx(1)
    assert directions[0]["kept"] == pytest.approx(
        (0.25**2 + 0.125**2 / 4) / (0.5**2 + 0.25**2 / 2.5)
    )
    raw: Record | None = _across(a, b, "shared")
    assert raw and raw["n"] == 2 and raw["rho"] == pytest.approx(-1)
    within: Record = _within(b)
    assert sum(
        within["cov_" + key] for key in ("peak", "capacity", "joint")
    ) == pytest.approx(1)
    assert 0 < within["median_joint_fraction"] <= 1


def test_non_scalar_meter_and_ties() -> None:
    a: Cell = Cell(
        "test",
        Spectrum.of([Action("a", 0.8, {"1": 1.0}), Action("b", 0.8, {"2": 1.0})]),
    )
    assert a.cheap == pytest.approx(0.5)
    assert _within({"m": a})["median_joint_fraction"] == pytest.approx(1.0)
    assert _exchange(a, a)["lower"] is None
    training: Matrix = np.array([2.0, 1.0, 1.0, 1.0, 1.0, 0.0])
    test: Matrix = np.array([0.6, 0.8, 0.4, 0.7, 0.5, 1.0])
    expected: float = mean(
        max(0.6, *subset) for subset in combinations([0.8, 0.4, 0.7, 0.5], 2)
    )
    assert _retained(training, test, 3) == pytest.approx(expected)
    assert _rho(test, training) == pytest.approx(spearmanr(test, training).statistic)
    assert _rho(test[:1], training[:1]) is None
    assert _rho(test, np.ones_like(test)) is None
    assert (
        _pair_counts(np.array([1.0, 1.0, 3.0]), np.array([3.0, 1.0, 2.0]))["strict"]
        == 2
    )


def test_two_pilots_identify_a_new_slope_without_reading_it() -> None:
    # Log I = model effect + panel effect + one signed interaction.
    m: Matrix = np.arange(11, dtype=float)
    u: Matrix = np.sin(m)
    y: Matrix = np.exp(
        m[:, None] / 10
        + np.array([1.0, -2.0, 0.3])
        + u[:, None] * np.array([0.5, -1.0, 2.0])
    )
    target: Matrix = np.exp(m / 10 + 1.3 + u * 0.88)
    probe: Anchors = Anchors.fit(y)
    assert probe.estimate(target[probe.low], target[probe.high])[
        "contrast"
    ] == pytest.approx(target)
    # A true zero is retained in rank and regret. It cannot change pilot identity.
    names: list[str] = [str(k) for k in range(len(m))]
    withheld: int = next(k for k in range(len(m)) if k not in (probe.low, probe.high))
    target[withheld] = 0
    trials: list[Record] = list(
        _pilots(np.column_stack([y, target]), names, ["a", "b", "c", "target"], {})
    )
    forecasts: list[Record] = [r for r in trials if r["target"] == "target"]
    assert len(forecasts) == 3
    for result in forecasts:
        assert result["anchor_low"] == str(probe.low)
        assert result["anchor_high"] == str(probe.high)
        assert result["tests"] == 9 and result["positive_tests"] == 8
    block: dict[str, list[Cell]] = {
        str(k): [cell(exp(-v), 5 * exp(-v)) for v in group]
        for k, group in enumerate(np.log(y))
    }
    projection: Record = _block(block, ("a", "b", "c"), {"scope": "menu"}, [], [])
    assert projection["axis1_share"] == pytest.approx(1)
    assert projection["axis1_factor_error"] == pytest.approx(1)
    assert projection["model_share"] + projection["panel_share"] + projection[
        "interaction_share"
    ] == pytest.approx(1)


def test_same_spend_in_the_input_ledger(tmp_path: Path) -> None:
    raw: list[Record] = []
    products: list[Record] = []
    for channel, fee, debit in [("api", 20, 0.2), ("subscription", 100, 0.02)]:
        row: Record = {
            "panel": "terminal",
            "metric": "binary",
            "channel": channel,
            "plan": channel,
            "model": "left",
            "provider": "test",
            "currency": "USD",
            "monthly_fee": fee,
        }
        raw.append(
            {**row, "effort": "high", "use": json.dumps({"budget": debit}), "p": 0.6}
        )
        products.append(
            {**row, "spi_per_currency": 0.6**2 / debit * WEEKS_PER_MONTH / fee}
        )
    write(tmp_path / "rows.csv", raw)
    write(tmp_path / "models.csv", products)
    run(tmp_path, tmp_path / "out")
    result: dict[str, str] = next(rows(tmp_path / "out/exchange.csv"))
    assert float(result["ratio"]) == pytest.approx(2)


def test_orthogonal_third_model_identifies_the_second_interaction() -> None:
    m: Matrix = np.arange(12, dtype=float)
    u: Matrix = np.sin(m)
    v: Matrix = np.cos(m)
    y: Matrix = np.exp(
        m[:, None] / 10
        + np.array([0.2, 0.7, 0.1])
        + u[:, None] * np.array([0.2, 0.6, -0.1])
        + v[:, None] * np.array([0.3, -0.25, 0.04])
    )
    target: Matrix = np.exp(m / 10 + 1.3 + u * 0.88 - v * 0.51)
    probe: Anchors = Anchors.fit(y)
    assert probe.third is not None
    predicted: dict[str, Matrix] = probe.estimate(
        target[probe.low], target[probe.high], target[probe.third]
    )
    assert predicted["triangle"] == pytest.approx(target)
    assert np.abs(predicted["contrast"] - target).max() > 0.1
    attempts: list[Record] = list(
        _pilots(
            np.column_stack([y, target]),
            list(map(str, m)),
            ["a", "b", "c", "target"],
            {},
            compare_third=True,
        )
    )
    assert {r["tests"] for r in attempts} == {9}
    assert len(attempts) == 16


def test_native_repeated_trials_stay_paired(tmp_path: Path) -> None:
    data: Path = Path(__file__).resolve().parents[2] / "data"
    native_clusters(data, tmp_path)
    observed: list[dict[str, str]] = list(rows(tmp_path / "native_clusters.csv"))
    assert len(observed) == 14
    assert sum(len(row["efforts"].split("|")) for row in observed) == 21
    assert sum(float(row["winner_share"]) for row in observed) == pytest.approx(1)
    assert all(
        float(row["winner_share"]) <= float(row["top_three_share"]) for row in observed
    )
    assert observed[0]["gap_q025"] == observed[0]["gap_q975"] == "0.0"
    # The nearest challenger wins some draws; the paired difference straddles zero.
    assert float(observed[1]["gap_q025"]) < 0 < float(observed[1]["gap_q975"])
