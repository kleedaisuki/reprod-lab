"""Reproduce a purchase and its operating recipe from the CLI alone."""

from __future__ import annotations

import json
import sys
from math import fsum, nextafter

import pytest

from reprod_lab.cli.app import main
from reprod_lab.market.ledger import Record


def _read(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    *args: str,
) -> Record:
    monkeypatch.setattr(sys, "argv", ["reprod-lab", "quality", *args])
    main()
    return json.loads(capsys.readouterr().out)


def test_switch_from_an_upgrade_to_api_topups(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    opts: tuple[str, ...] = (
        "--panel",
        "terminal",
        "--budget",
        "40",
        "--plan",
        "OpenCode Go",
        "--plan",
        "OpenCode Go Plus",
    )
    curve: Record = _read(monkeypatch, capsys, *opts)
    segments: list[Record] = curve["segments"]
    assert curve["breakpoints"] == [0, *(row["q_hi"] for row in segments)]
    assert segments[0]["plans"] == ["OpenCode Go Plus"]
    selected: Record = _read(monkeypatch, capsys, *opts, "--floor", "60%")
    piece: Record = next(r for r in segments if r["q_lo"] < 0.6 <= r["q_hi"])
    assert selected["segment"] == piece
    assert selected["plans"] == ["OpenCode Go"]
    assert selected["api_spend"] == pytest.approx(30)
    assert selected["spend"] == pytest.approx(40)
    assert selected["quality"] == pytest.approx(0.6)
    t: float = (0.6 - piece["q_lo"]) / (piece["q_hi"] - piece["q_lo"])
    assert selected["passes"] == pytest.approx(
        0.6 / (piece["d_lo"] + t * (piece["d_hi"] - piece["d_lo"]))
    )
    choices: list[Record] = selected["choices"]
    assert {r["channel"] for r in choices} == {"api", "subscription"}
    assert all(r["source"] and r["benchmark"] for r in choices)
    assert fsum(r["task_share"] for r in choices) == pytest.approx(1)
    assert fsum(r["passes"] for r in choices) == pytest.approx(selected["passes"])


def test_peak_is_attained_and_its_successor_is_unattainable(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    opts: tuple[str, ...] = (
        "--max-plans",
        "0",
        "--model",
        "GPT-6.2 Sol",
        "--effort",
        "high",
    )
    curve: Record = _read(monkeypatch, capsys, *opts)
    peak: float = curve["max_floor"]
    point: Record = _read(monkeypatch, capsys, *opts, "--floor", str(peak))
    assert point["plans"] == [] and point["attainable"]
    assert point["passes"] == pytest.approx(curve["segments"][-1]["passes_hi"])
    assert point["api_spend"] == pytest.approx(20)
    beyond: Record = _read(
        monkeypatch, capsys, *opts, "--floor", str(nextafter(peak, 1))
    )
    assert not beyond["attainable"]
    assert beyond["passes"] is None and beyond["choices"] == []


def test_claimed_api_is_part_of_the_seat(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    point: Record = _read(
        monkeypatch,
        capsys,
        "--family",
        "ChatGPT",
        "--budget",
        "100",
        "--channel",
        "none",
        "--floor",
        "60%",
        "--grants",
    )
    assert point["plans"] == ["ChatGPT Pro 100"]
    assert point["subscriptions"] == point["spend"] == 100
    assert point["api_spend"] == point["api_budget"] == 0
    assert {row["lane"] for row in point["choices"]} == {"main", "claimed-api"}
    assert all(
        row["grant_source"] for row in point["choices"] if row["lane"] == "claimed-api"
    )


def test_renewal_periods_use_different_time_and_task_shares(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    hull: Record = _read(monkeypatch, capsys, "--rotation")
    point: Record = _read(monkeypatch, capsys, "--rotation", "--floor", "67%")
    assert point["passes"] > 2 * point["fixed_passes"]
    phases: list[Record] = point["phases"]
    assert len(phases) == 2
    assert [r["q"] for r in phases] == [r["q"] for r in hull["vertices"][-2:]]
    for phase in phases:
        assert phase["spend"] <= point["budget"] + 1e-10
        assert phase["time_share"] != pytest.approx(phase["task_share"])
        for field in ("starts", "passes"):
            assert fsum(r[field] for r in phase["choices"]) == pytest.approx(
                phase[field]
            )
    assert fsum(r["time_share"] for r in phases) == pytest.approx(1)
    assert fsum(r["task_share"] for r in phases) == pytest.approx(1)
    assert fsum(r["task_share"] * r["q"] for r in phases) == pytest.approx(0.67)
    assert point["passes"] / point["starts"] == pytest.approx(0.67)
    for field in ("starts", "passes", "spend"):
        assert fsum(r["time_share"] * r[field] for r in phases) == pytest.approx(
            point[field]
        )
    schedule: list[int] = point["first_twelve_phase_indices"]
    assert len(schedule) == 12
    expected: float = 0.0
    admitted: float = 0.0
    for index in schedule:
        expected += phases[index]["passes"]
        admitted += phases[index]["starts"]
        assert expected / admitted >= point["floor"] - 1e-12


def test_zero_pass_measurement_differs_from_an_unattainable_target(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    point: Record = _read(
        monkeypatch,
        capsys,
        "--rotation",
        "--plan",
        "API",
        "--model",
        "Claude Haiku 4.5",
        "--effort",
        "reasoning",
        "--floor",
        "0%",
    )
    assert point["attainable"] and point["passes"] == point["fixed_passes"] == 0
    assert point["phases"] == point["first_twelve_phase_indices"] == []


def test_realized_quality_uses_the_same_debits_at_a_tighter_operating_point(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    actual: Record = _read(
        monkeypatch, capsys, "--floor", "60%", "--realization", "90%"
    )
    nominal: Record = _read(monkeypatch, capsys, "--floor", str(0.60 / 0.90))
    assert actual["plans"] == nominal["plans"]
    assert actual["starts"] == pytest.approx(nominal["starts"])
    assert actual["passes"] == pytest.approx(nominal["passes"] * 0.9)
    for row in actual["choices"]:
        assert row["p"] == pytest.approx(row["benchmark_p"] * 0.9)


def test_yuan_fee_and_cash_balance_share_one_monthly_budget(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    point: Record = _read(
        monkeypatch,
        capsys,
        "--plan",
        "Alibaba Token Lite CN",
        "--budget",
        "6",
        "--usd-per-cny",
        "0.15",
        "--floor",
        "50%",
    )
    assert point["pricing"]["usd_per_cny"] == 0.15
    assert point["plans"] == ["Alibaba Token Lite CN"]
    assert point["subscriptions"] == pytest.approx(39 * 0.15)
    assert point["api_spend"] == pytest.approx(0.15)
    assert point["spend"] == pytest.approx(6)
