"""Renewal ceilings and interruption losses on a permanently backlogged seat."""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass
from hashlib import sha256
from math import ceil, fsum
from pathlib import Path
from typing import Any

import numpy as np
from numpy.random import Generator, default_rng
from numpy.typing import NDArray
from scipy.fft import irfft, rfft

from reprod_lab.catalog import WEEKS_PER_MONTH, Catalog
from reprod_lab.metering import Quote, Scenario, price_actions
from reprod_lab.simulation.replay import (
    MONTH,
    SUB,
    TIME,
    WEEK,
    WIN,
    WINDOW,
    A,
    I,
    K,
    N,
    Samples,
    _trace,
)

HOURS: int = 168
SHORT: int = 5


@dataclass(frozen=True)
class Cycle:
    """Cost units are fractions of the funding period; each tranche ends at a cap."""

    weeks: float
    amounts: tuple[float, ...]
    span_hours: int


def _parts(amount: float, rate: float) -> Iterator[float]:
    if not rate:
        yield amount
        return
    full: int = int(amount * rate + 1e-12)
    for _ in range(full):
        yield 1 / rate
    leftover: float = amount - full / rate
    if leftover > 1e-12:
        yield leftover


def calendar(monthly: bool, week_rate: float, window_rate: float) -> Cycle:
    """Spend from a fresh week; leave enough time to renew before the next cycle.

    A monthly owner can wait for the first Monday of each billing month.
    Even in a 28-day month that leaves three full weeks; this avoids
    inventing extra weekly and 5h resets on the invoice date.
    """
    amounts: list[float] = []
    span: int = 0
    for j, budget in enumerate(_parts(1, week_rate)):
        windows: tuple[float, ...] = tuple(_parts(budget, window_rate))
        if window_rate and len(windows) * SHORT > HOURS:
            raise ValueError("This schedule needs overlapping short-window cycles")
        amounts.extend(windows)
        span = j * HOURS + (len(windows) * SHORT if window_rate else 0)
    if span > (3 if monthly else 1) * HOURS or abs(fsum(amounts) - 1) > 1e-10:
        raise ValueError("Calendar cannot certify the nominal pace")
    return Cycle(WEEKS_PER_MONTH if monthly else 1, tuple(amounts), span)


def _renewals(mass: A) -> A:
    """First n coefficients of 1/(1-F) for a power-of-two lattice, F = cost PGF."""
    n: int = len(mass)
    u: A = np.zeros(n)
    u[0] = 1 / (1 - mass[0])
    m: int = 1
    while m < n:
        # Newton doubling: only the high half of F*U is needed.
        # Circular aliasing from degrees >=2m lands in the discarded half.
        transformed: NDArray[np.complex128] = rfft(u[:m], 2 * m)
        residual: A = irfft(rfft(mass[: 2 * m]) * transformed, 2 * m)[m:]
        u[m : 2 * m] = irfft(rfft(residual, 2 * m) * transformed, 2 * m)[:m]
        m *= 2
    return u


@dataclass(frozen=True)
class Rates:
    wins: float
    finished: float
    started: float


def interrupted_bounds(cost: A, reward: A, cycle: Cycle) -> tuple[Rates, Rates]:
    """Round costs both ways and integrate the exact discrete renewal rewards."""
    limit: float = max(cycle.amounts)
    n: int = 1 << max(11, ceil(512 * limit / float(cost.mean())).bit_length())
    scaled: A = cost * ((n - 1) / limit)
    points: A = np.asarray(cycle.amounts) / limit * (n - 1)
    position: I = np.floor(points).astype(np.intp)
    before: I = np.ceil(points).astype(np.intp) - 1

    def expected(ticks: I) -> Rates:
        mass: A = np.bincount(ticks, minlength=n + 1)[:n] / len(cost)
        successes: A = np.bincount(ticks, weights=reward, minlength=n + 1)[:n] / len(
            cost
        )
        # One factor counts all completed prefixes; the next job's
        # reward retains its own cost dependence.
        u: A = _renewals(mass)
        values: A = irfft(rfft(u, 2 * n) * rfft(successes, 2 * n), 2 * n)[:n].cumsum()
        cumulative: A = u.cumsum()
        # A completion exactly on a boundary counts, while the next
        # start requires strictly positive remaining credit.
        return Rates(
            float(values[position].sum()) / cycle.weeks,
            float((cumulative[position] - 1).sum()) / cycle.weeks,
            float(cumulative[before].sum()) / cycle.weeks,
        )

    small: I = np.floor(np.minimum(scaled, n)).astype(np.intp)
    large: I = np.ceil(np.minimum(scaled, n)).astype(np.intp)
    return expected(large), expected(small)


def _replay(
    cost: A, reward: A, cycle: Cycle, rng: Generator, count: int
) -> tuple[float, float, float]:
    """Simulate as many attempts as needed to deplete every period; no job cutoff."""
    limits: A = np.tile(cycle.amounts, count)
    size: int = ceil(1.05 * count / float(cost.mean())) + len(limits)
    stream: I = rng.integers(len(cost), size=size)
    prefix: A = np.r_[0.0, np.cumsum(cost[stream])]
    accepted: A = np.r_[0.0, np.cumsum(reward[stream])]
    wins: A = np.zeros(len(limits))
    start: int = 0
    for j, limit in enumerate(limits):
        end: float = prefix[start] + limit
        while prefix[-1] <= end:
            extra: I = rng.integers(len(cost), size=max(1024, size // 8))
            prefix = np.r_[prefix, prefix[-1] + np.cumsum(cost[extra])]
            accepted = np.r_[accepted, accepted[-1] + np.cumsum(reward[extra])]
        crossed: int = int(prefix.searchsorted(end, side="right"))
        wins[j] = accepted[crossed - 1] - accepted[start]
        # A terminally interrupted job is charged the remaining balance.
        # A trial that exactly fits is charged and finished. Only a
        # strictly crossing trial is discarded before the next renewal.
        start = crossed - 1 if prefix[crossed - 1] == end else crossed
    rates: A = wins.reshape(count, -1).sum(axis=1) / cycle.weeks
    continuous: int = int(prefix.searchsorted(float(count), side="right")) - 1
    return (
        float(accepted[continuous] / (count * cycle.weeks)),
        float(rates.mean()),
        float(rates.std(ddof=1) / np.sqrt(count)),
    )


def _evaluate(q: Quote, trace: A, seed: int) -> dict[str, Any]:
    # _trace with unit budgets reports hours, single-window charges,
    # and a monthly charge normalized to the long-run weekly flow.
    t: A = trace.reshape(-1, trace.shape[-1])
    means: A = t.mean(axis=0)
    weekly: float = max(means[WEEK], means[SUB])
    outer: float = max(weekly, means[MONTH])
    monthly: bool = bool(means[MONTH] > weekly)
    if not monthly and means[MONTH]:
        raise ValueError(
            f"{q.meter.plan}: nested partial month needs separate scheduling"
        )
    index: int = int(np.argmax(means[WEEK:WINDOW])) + WEEK
    scalar: A = t[:, index] / outer
    if not np.allclose(
        t[:, WEEK:TIME], scalar[:, None] * means[WEEK:TIME], rtol=1e-10, atol=1e-14
    ):
        raise ValueError(f"{q.meter.plan}: task-dependent relative burn rates")
    cycle: Cycle = calendar(
        monthly,
        weekly * WEEKS_PER_MONTH / outer if monthly else 1,
        means[WINDOW] * (WEEKS_PER_MONTH if monthly else 1) / outer,
    )
    cost: A = t[:, index] / cycle.weeks
    reward: A = t[:, WIN]
    fluid: float = float(means[WIN] / outer)
    hours: float = float(means[TIME] / outer)
    boundaries: float = len(cycle.amounts) / cycle.weeks
    credit_cv: float = float(cost.std() / cost.mean())
    share: float = float(cost @ reward / cost.sum())
    excess: float = 0.5 * (1 + credit_cv**2)
    correction: float = means[WIN] * excess - share
    fragility: float = boundaries * outer
    lower, upper = interrupted_bounds(cost, reward, cycle)
    count: int = 1024
    token: int = int(sha256(q.obs.source_id.encode()).hexdigest()[:12], 16)
    resume, abort, se = _replay(cost, reward, cycle, default_rng([seed, token]), count)
    return {
        "plan": q.meter.plan,
        "action": q.action.label,
        "source_id": q.obs.source_id,
        "p": means[WIN],
        "attempts_per_week": 1 / outer,
        "meter_only_successes": fluid,
        "needed_5h_equivalents_per_week": means[WINDOW] / outer,
        "physical_5h_pace_per_week": HOURS / SHORT,
        "clock_successes_with_resume": means[WIN]
        / max(outer, means[WINDOW] * SHORT / HOURS),
        "agent_hours_per_week": hours,
        "min_parallel_slots_24x7": ceil(hours / HOURS),
        "serial_success_ceiling": min(fluid, means[WIN] * HOURS / means[TIME]),
        "cycle": "month" if monthly else "week",
        "tranches": len(cycle.amounts),
        "burst_span_hours": cycle.span_hours,
        "boundaries_per_week": boundaries,
        "boundaries_per_attempt_equivalent": fragility,
        "abort_p_floor_from_means": max(0.0, means[WIN] - fragility),
        "abort_floor_from_means": max(0.0, fluid - boundaries),
        "abort_ceiling_with_cv": fluid + 2 * boundaries * means[WIN] * excess,
        "abort_lower": lower.wins,
        "abort_upper": upper.wins,
        "abort_ratio_midpoint": (lower.wins + upper.wins) / (2 * fluid)
        if fluid
        else None,
        "abort_finished_midpoint": (lower.finished + upper.finished) / 2,
        "abort_started_midpoint": (lower.started + upper.started) / 2,
        "abort_p_lower": lower.wins / upper.started,
        "abort_p_upper": upper.wins / lower.started,
        "cost_cv": credit_cv,
        "success_share_of_cost": share,
        "asymptotic_per_boundary": correction,
        "asymptotic_abort_raw": fluid + boundaries * correction,
        "replay_cycles": count,
        "resume_replay": resume,
        "abort_replay": abort,
        "abort_mc_se": se,
    }


def run(catalog: Catalog, data: Path, seed: int) -> Iterator[dict[str, Any]]:
    """Enumerate all single-setting, fully metered native-panel policies."""
    logs: Samples = Samples.load(data / "observations")
    units: Scenario = Scenario(windows=1, agent_hours=1, review_hours=1)
    for _, quotes in sorted(price_actions(catalog, "native", units).items()):
        records: list[dict[str, Any]] = []
        for q in quotes:
            key: str = q.obs.source_id
            audit: dict[str, str] = logs.status[key]
            if audit["missing_usage"] != "0" or audit["linked_durations"] != str(N * K):
                continue
            trace: A | None = _trace(catalog, q, logs.records[key], units, fill=False)
            if trace is not None:
                records.append(_evaluate(q, trace, seed))
        if records:
            best: float = max(r["meter_only_successes"] for r in records)
            for record in records:
                yield {
                    **record,
                    "top_single": int(record["meter_only_successes"] == best),
                }
