"""Contracts for paired trials, deferred retries and a weekly reset."""

from pathlib import Path

import numpy as np
import pytest

from reprod_lab.frontier import Mix
from reprod_lab.simulation.paired import (
    Matrix,
    Panel,
    Row,
    _delivered,
    _draw_mix,
    _gates,
    _per_issue,
    _policies,
    _queue,
)


def test_fresh_repetition_counts_ordered_distinct_runs_only() -> None:
    # One clean and one failed run: both possible orders eventually succeed,
    # but half of them pay the expensive failure before the successful try.
    runs: Matrix = np.array([[[1, 1, 10], [0, 4, 20]]], dtype=float)
    np.testing.assert_allclose(_per_issue(runs, runs, same=True), [[1, 3, 20]])


def test_failure_conditional_cost_and_recovery() -> None:
    # Independent population marginals would predict 75% at $3.50/issue.
    # The same issue is insoluble in both arms and costs $9 to retry.
    a: Matrix = np.array([[[1, 1], [1, 1]], [[0, 1], [0, 1]]], dtype=float)
    b: Matrix = np.array([[[1, 1], [1, 1]], [[0, 8], [0, 10]]], dtype=float)
    np.testing.assert_allclose(_per_issue(a, b, same=False).mean(axis=0), [0.5, 5.5])


def test_scheduling_uses_only_spent_cost_and_stops_at_first_overrun() -> None:
    first: Matrix = np.array([[[0, 2], [1, 1], [0, 1]]], dtype=float)
    retry: Matrix = np.array([[[1, 6], [1, 1], [1, 1]]], dtype=float)
    for order, expected in [("immediate", 0), ("fifo", 1), ("cheap_first", 2)]:
        scheduled: Matrix = _queue(first, retry, order)
        assert dict(_delivered(scheduled, 5, 3))[6].item() == expected
        assert dict(_delivered(scheduled, 11, 3))[6].item() == 3


def test_mix_assigns_tickets_not_retries_and_counts_only_actual_checks() -> None:
    rank: Matrix = np.array([[0.1, 0.3, 0.5] * 5])
    failed: Matrix = np.tile([[0.0, 1.0]], (1, 15, 1))
    passed: Matrix = np.tile([[1.0, 1.0]], (1, 15, 1))
    mix: Mix = Mix(0.5, 1.5, {"low": 0.5, "high>high": 0.5})
    queue: Matrix = _draw_mix(
        mix, {"low": failed, "high": failed}, {"high": passed}, rank
    )
    assert dict(_delivered(queue, 20, 15))[20].item() == 5
    assert dict(_delivered(queue, 19, 15))[20].item() == 4


def test_gpt_panel_reproduces_recorded_run_counts_and_rescues() -> None:
    path: Path = Path(__file__).resolve().parents[2] / "data/benchmarks/trials.csv"
    panel: Panel = Panel.read(path, "gpt-5.5", "swelike-py", ("medium", "xhigh"))
    policies: dict[str, Matrix] = _policies(panel)
    assert len(panel.repositories) == 110
    assert policies["medium"][:, 0].mean() == pytest.approx(324 / 550)
    # Among all 226 * 5 possible pairings of failed medium and xhigh runs,
    # 195 are rescued. The denominator for the overall rate is 110 * 25.
    assert policies["medium>xhigh"][:, 0].mean() == pytest.approx(
        (324 * 5 + 195) / 2750
    )
    gates: dict[str, Row] = {str(r["gate"]): r for r in _gates(panel, policies)}
    status: Row = gates["status_only"]
    assert status["detect_failure"] == pytest.approx(3 / 226)
    assert status["retry_valid"] == pytest.approx(1 / 324)
    assert gates["perfect"]["pass_rate"] == pytest.approx(0.66)
    # False alarms overwrite the first answer. A valid answer can then be lost.
    assert gates["detect_80_false_10"]["pass_rate"] == pytest.approx(
        (324 * 5 + 0.8 * 195 - 0.1 * (1815 - 345 * 5)) / 2750
    )
