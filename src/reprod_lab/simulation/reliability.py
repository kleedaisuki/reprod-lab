"""Recover what five repeated runs say about task difficulty and retries."""

from __future__ import annotations

from collections.abc import Iterator, Sequence
from math import comb, fsum
from typing import Any

import numpy as np
from numpy.random import Generator, default_rng
from numpy.typing import NDArray

from reprod_lab.catalog import Observation


def success_histogram(
    rates: Sequence[float], tasks: int, rounding: float = 0.00005
) -> tuple[int, ...]:
    """Recover counts of tasks with 0,...,K passes from all pass@k values.

    There are C(K-j,k) all-failure subsets on a task with j passes.
    The triangular inversion is exact when the printed figures identify
    each subset count, as on the 66 × 5 leaderboard. Reject ambiguous input.
    """
    kmax: int = len(rates)
    hist: list[int] = []
    if not rates or tasks < 1 or rounding < 0:
        raise ValueError(
            "Provide positive trial and task counts and nonnegative rounding"
        )
    for k in range(kmax, -1, -1):
        p: float = rates[k - 1] if k else 0
        denominator: int = tasks * comb(kmax, k)
        target: float = (1 - p) * denominator
        tolerance: float = rounding * denominator + 1e-8
        distance: float = abs(target - round(target))
        if not (0 <= p <= 1) or distance > tolerance or 1 - distance <= tolerance:
            raise ValueError(f"pass@{k}={p} does not identify a unique subset count")
        inferred: int = round(target) - sum(
            n * comb(kmax - j, k) for j, n in enumerate(hist)
        )
        if inferred < 0:
            raise ValueError(f"Inconsistent pass curve: {rates}")
        hist.append(inferred)
    return tuple(hist)


def recover_curves(
    observations: Sequence[Observation], seed: int
) -> Iterator[dict[str, Any]]:
    """Task bootstrap is marginal per row: cross-model pairing is unobserved."""
    rng: Generator = default_rng(seed)
    n: int = 66
    for obs in observations:
        if obs.panel != "native":
            raise ValueError("The inversion targets the 66 × 5 native board")
        hist: tuple[int, ...] = success_histogram((obs.p, *obs.repeats), n)
        k: int = len(obs.repeats) + 1
        exact: list[float] = [
            1
            - sum(count * comb(k - j, r) for j, count in enumerate(hist))
            / (n * comb(k, r))
            for r in range(1, k + 1)
        ]
        p: float = exact[0]
        counts: NDArray[np.int64] = rng.multinomial(n, np.array(hist) / n, 16384)
        means: NDArray[np.float64] = counts @ np.arange(k + 1) / (n * k)
        low, high = np.quantile(means, (0.025, 0.975))
        yield {
            "model": obs.model,
            "effort": obs.effort,
            "harness": obs.harness,
            **{f"tasks_with_{j}_passes": count for j, count in enumerate(hist)},
            **{f"pass_at_{j + 1}": v for j, v in enumerate(exact)},
            "all_5": hist[-1] / n,
            "both_of_two": 2 * p - exact[1],
            "recovered_on_second_given_failure": (exact[1] - p) / (1 - p)
            if p < 1
            else None,
            "homogeneous_overstatement_2": 1 - (1 - p) ** 2 - exact[1],
            "homogeneous_overstatement_5": 1 - (1 - p) ** 5 - exact[4],
            "starts_stop_by_5": 1 + fsum(1 - v for v in exact[:4]),
            "task_resample_p025": low,
            "task_resample_p975": high,
            "task_resample_share_at_60": np.mean(means >= 0.6),
        }
