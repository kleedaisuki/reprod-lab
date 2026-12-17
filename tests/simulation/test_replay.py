"""Reproduce the observed Plus rate policy with an independent, scalar ledger."""

from __future__ import annotations

from dataclasses import dataclass, replace
from pathlib import Path

import numpy as np
import pytest
from scipy.optimize import OptimizeResult, linprog

from reprod_lab.catalog import Catalog, Row
from reprod_lab.metering import Quote, price_actions
from reprod_lab.simulation.replay import (
    Menu,
    Samples,
    Week,
    Workload,
    _best_mixes,
    _feedback,
    _menu,
    _recover,
    _recovery_estimates,
    _run,
    samples_for_weeks,
)
from reprod_lab.study.baseline import WORKWEEK

ROOT: Path = Path(__file__).resolve().parents[2]


def test_packed_training_allocations_have_independent_budgets() -> None:
    # A full block and a partial one, including tied empirical rates and
    # overlapping resource constraints. Check against unregularized LPs.
    rng: np.random.Generator = np.random.default_rng(117)
    sample: np.ndarray = rng.uniform(0, 0.12, (263, 8, 7))
    sample[:, :, 0] = rng.integers(10, 130, size=(263, 8)) / 230
    sample[:, :, 2:4] = 0
    result: np.ndarray = _best_mixes(sample)
    np.testing.assert_allclose(result.sum(axis=1), 1)
    for j in (0, 1, 77, 164, 255, 256, 257, 262):
        bounds: np.ndarray = np.vstack((sample[j, :, 1:].T, np.full(8, 1 / 20)))
        objective: np.ndarray = sample[j, :, 0]
        lp: OptimizeResult = linprog(-objective, A_ub=bounds, b_ub=np.ones(7))
        value: float = float(objective @ result[j] / (bounds @ result[j]).max())
        assert value == pytest.approx(-lp.fun, abs=1e-7)
    # Altering other folds must not change this fold's plan.
    sample[1:, :, 0] = 1
    np.testing.assert_allclose(_best_mixes(sample)[0], result[0], atol=1e-9)


@dataclass(frozen=True)
class Trial:
    solved: int
    seconds: float
    usd: float
    hours: float


def _sol(row: Row, expert: float) -> Trial:
    cached: float = float(row["cache_read_tokens"])
    regular: float = float(row["input_tokens"]) - cached
    generated: float = float(row["output_tokens"])
    return Trial(
        int(row["reward"]),
        float(row["seconds"]),
        (regular * 2 + cached * 0.1 + generated * 10) / 1e6,
        expert,
    )


def _scalar(queue: list[Trial]) -> tuple[int, float, int, float]:
    # Work in real dollars, seconds and minutes, without the model's normalized
    # resource matrix. If either local budget binds, continue the unfinished
    # portion during the next session and forfeit the other local balance.
    clock: float = 14400
    short: float = 7.8
    wallet: float = 46.8
    window: int = 1
    wins: int = 0
    expert: float = 0
    checked: int = 0
    review: int = 0
    for run in queue:
        time_left: float = run.seconds
        cost_left: float = run.usd
        if cost_left > wallet + 1e-8:
            break
        wallet -= cost_left
        while time_left > clock + 1e-8 or cost_left > short + 1e-8:
            ratio: float = max(1 - clock / time_left, 1 - short / cost_left)
            time_left *= ratio
            cost_left *= ratio
            window += 1
            if window > 5:
                return wins, expert, checked, review / 180
            clock, short = 14400, 7.8
        clock -= time_left
        short -= cost_left
        charge: int = 3 if run.solved else 11
        if review + charge > 180:
            break
        review += charge
        checked += 1
        wins += run.solved
        expert += run.hours * run.solved
    return wins, expert, checked, review / 180


def test_heldout_overlap_and_raw_plus_ledger() -> None:
    logs: Samples = Samples.load(ROOT / "data/observations")
    schedule: Workload = samples_for_weeks(logs, 117, rounds=1, copies=4)
    train, test = schedule.train, schedule.test
    assert np.all(np.sort(np.hstack((train, test))) == np.arange(66))
    assert np.all(np.bincount(test.ravel()) == 20)
    assert np.array_equal(
        np.sort(schedule.order, axis=1), np.repeat(np.sort(test, axis=1), 4, axis=0)
    )
    catalog: Catalog = Catalog.load(ROOT / "data")
    quotes: list[Quote] = price_actions(catalog, "native", WORKWEEK)["ChatGPT Plus"]
    menu: Menu | None = _menu(catalog, logs, quotes, WORKWEEK, "base", schedule)
    assert menu
    sol: int = menu.labels.index("GPT-6.2 Sol / max")
    key: str = menu.observations[sol]
    trials: list[Trial] = [
        _sol(row, logs.hours[logs.ids.index(row["id"])]) for row in logs.records[key]
    ]
    assert sum(r.solved for r in trials) == 203
    assert sum(r.hours * r.solved for r in trials) / 330 == pytest.approx(
        4.6186, abs=5e-5
    )
    run = schedule.draws[schedule.index[key]]
    second = (run + schedule.offsets[schedule.index[key]]) % 5
    assert np.all(run != second)
    oracle: list[tuple[int, float, int, float]] = []
    for issues, first, again in zip(
        schedule.order.tolist(), run.tolist(), second.tolist(), strict=True
    ):
        primary: list[Trial] = [
            trials[5 * i + j] for i, j in zip(issues, first, strict=True)
        ]
        retries: list[Trial] = [
            trials[5 * i + j]
            for i, j, r in zip(issues, again, primary, strict=True)
            if not r.solved
        ]
        oracle.append(_scalar(primary + retries))
    actions = np.full_like(schedule.order, sol)
    initial = menu.draw(actions, schedule.order, run)
    retry = menu.draw(actions, schedule.order, second) * (1 - initial[:, :, :1])
    simulated = _run(
        np.concatenate((initial, retry), axis=1),
        np.tile(logs.hours[schedule.order], (1, 2)),
        5,
    )
    np.testing.assert_allclose(np.column_stack(simulated), np.array(oracle), atol=1e-9)

    # A conditional chooser with a single eligible setting must obtain
    # exactly the scalar ledger's same-issue, different-trial result.
    alone: Menu | None = _menu(
        catalog,
        logs,
        [q for q in quotes if q.obs.source_id == key],
        WORKWEEK,
        "base",
        schedule,
    )
    assert alone
    recovered, shares = _recover(
        alone,
        schedule,
        5,
        np.zeros_like(actions),
        initial,
        *_recovery_estimates(alone.traces, train),
    )
    repeated = _run(
        np.concatenate((initial, recovered), axis=1),
        np.tile(logs.hours[schedule.order], (1, 2)),
        5,
    )
    assert shares == {alone.labels[0]: 1.0}
    np.testing.assert_allclose(np.column_stack(repeated), np.array(oracle), atol=1e-9)

    # Enumerate ordered A-fail -> B pairs. Check transformed resource
    # moments as well as recoveries; paired work is generally more costly.
    recovery, spread = _recovery_estimates(menu.traces, train[:1])
    for action in (sol, menu.labels.index("GPT-6.3 Astra / max")):
        pairs: np.ndarray = np.array(
            [
                menu.traces[action, d, k]
                for d in train[0]
                for j in range(5)
                if not menu.traces[sol, d, j, 0]
                for k in range(5)
                if (action != sol or j != k)
            ]
        )
        np.testing.assert_allclose(
            pairs.mean(axis=0), recovery[0, sol, action], atol=1e-10
        )
        np.testing.assert_allclose(
            pairs[:, 1:].std(axis=0), spread[0, sol, action], atol=1e-10
        )

    # Perturb every Sol result and billed cost on the held-out first fold.
    # The initial decision has access only to the 46 training tasks.
    changed = logs.records.copy()
    hidden: set[str] = {logs.ids[j] for j in test[0]}
    changed[key] = [
        {**r, "reward": str(1 - int(r["reward"])), "output_tokens": "999999999"}
        if r["id"] in hidden
        else r
        for r in logs.records[key]
    ]
    other: Menu | None = _menu(
        catalog, replace(logs, records=changed), quotes, WORKWEEK, "base", schedule
    )
    assert other
    np.testing.assert_allclose(other.means[0], menu.means[0])
    np.testing.assert_allclose(other.sd[0], menu.sd[0])
    assert np.array_equal(
        _feedback(menu, schedule, 5, 1)[:4, 0],
        _feedback(other, schedule, 5, 1)[:4, 0],
    )

    # Remove a measured usage on each of the 5 trials of one held-out issue.
    # The answer must be the mean of the 230 training records, not all 325.
    withheld: str = logs.ids[schedule.order[0, 0]]
    changed[key] = [
        {**r, "input_tokens": ""} if r["id"] == withheld else r for r in changed[key]
    ]
    filled: Menu | None = _menu(
        catalog, replace(logs, records=changed), quotes, WORKWEEK, "fill", schedule
    )
    assert filled
    draw = filled.draw(
        np.full(len(actions), filled.observations.index(key)),
        schedule.order[:, 0],
        run[:, 0],
    )
    expected: float = sum(trials[5 * i + j].usd for i in train[0] for j in range(5)) / (
        46 * 5 * 46.8
    )
    assert draw[0, 1] == pytest.approx(expected)


def test_exact_reset_updates_both_resources_before_feedback() -> None:
    clock: Week = Week(1, 2, True)
    assert clock.serve(np.array([[1.0, 0.1, 0.0, 0.0, 0.1, 0.5, 0.02]])).item()
    # One session finished: neither its time nor its 80% idle meter carries.
    assert clock.remaining()[0, 3:5] == pytest.approx([0.5, 0.5])


def test_last_interrupted_job_consumes_only_execution_fraction() -> None:
    clock: Week = Week(1, 1, True)
    assert not clock.serve(np.array([[1.0, 0.2, 0.0, 0.0, 0.1, 2.0, 0.02]])).item()
    assert clock.cumulative[0, 0] == pytest.approx(0.1)
    assert not clock.serve(np.array([[1.0, 0.2, 0.0, 0.0, 0.1, 0.02, 0.02]])).item()
