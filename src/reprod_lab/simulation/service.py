"""A service curve for distinct, on-time weekly completions, regardless of the meter."""

from __future__ import annotations

import itertools
from collections import defaultdict
from collections.abc import Iterator, Sequence
from dataclasses import dataclass
from datetime import date, timedelta
from math import fsum
from pathlib import Path
from statistics import fmean
from typing import Any

import numpy as np
from numpy.typing import NDArray

from reprod_lab.catalog import WEEKS_PER_MONTH, Row, number, rows


@dataclass(frozen=True, slots=True)
class WeeklyOutput:
    """Entry k-1 counts weeks that delivered at least k jobs. Zero weeks stay in n."""

    n: int
    reaches: tuple[int, ...]

    @classmethod
    def from_counts(
        cls, counts: NDArray[np.float64] | Sequence[int], *, demand: int = 0
    ) -> WeeklyOutput:
        values: NDArray[np.float64] = np.asarray(counts, dtype=float).ravel()
        if (
            not len(values)
            or not np.isfinite(values).all()
            or ((values < 0) | (values != np.floor(values))).any()
        ):
            raise ValueError("Provide nonnegative integer counts for one or more weeks")
        bins: NDArray[np.intp] = np.bincount(
            values.astype(np.intp), minlength=demand + 1
        )
        return cls(len(values), tuple(int(v) for v in bins[:0:-1].cumsum()[::-1]))

    def probability(self, target: int) -> float:
        if target <= 0:
            return 1.0
        return self.reaches[target - 1] / self.n if target <= len(self.reaches) else 0.0

    def shortfall(self, target: int) -> float:
        return max(target, 0) - sum(self.reaches[: max(0, target)]) / self.n

    def metrics(self) -> dict[str, float | int | None]:
        # A strip on [k-1, k) has width 1 and height Pr(Y >= k). These
        # are exact integrals; the step function needs no smoothing.
        total: int = sum(self.reaches)
        squares: int = sum(t * t for t in self.reaches)
        moment: float = fsum((j + 0.5) * t for j, t in enumerate(self.reaches))
        return {
            "mean": total / self.n,
            "centroid_jobs": moment / total if total else None,
            "centroid_probability": squares / (2 * total * self.n) if total else None,
            "lower_of_two_weeks": squares / self.n**2,
            "weekly_gini": 1 - squares / (total * self.n) if total else None,
            "jobs_at_90pct": sum(10 * t >= 9 * self.n for t in self.reaches),
        }

    def targets(self) -> Iterator[dict[str, int | float]]:
        running: int = 0
        for k, count in enumerate(self.reaches, 1):
            running += count
            yield {
                "target": k,
                "weeks": self.n,
                "weeks_reached": count,
                "pr_reached": count / self.n,
                "mean_capped": running / self.n,
                "mean_shortfall": k - running / self.n,
            }


def measured(source: Path, target: int) -> Iterator[dict[str, Any]]:
    """One already-deduplicated account-week per group/date, including idle weeks."""
    if target < 0:
        raise ValueError("Choose a nonnegative weekly delivery target")
    groups: defaultdict[tuple[str, str, str], dict[date, Row]] = defaultdict(dict)
    for r in rows(source):
        key: tuple[str, str, str] = (r["workload"], r["plan"], r["policy"])
        start: date = date.fromisoformat(r["week_start"])
        if start in groups[key]:
            raise ValueError(f"{key}: repeated week starting {start}")
        if not 0 <= int(r["accepted"]) <= int(r["arrivals"]):
            raise ValueError(f"{key} / {start}: check counts of distinct jobs")
        groups[key][start] = r
    if not groups:
        raise ValueError(f"{source}: provide at least one full week")
    week: timedelta = timedelta(days=7)
    for (workload, plan, policy), records in groups.items():
        counts: dict[date, int] = {d: int(r["accepted"]) for d, r in records.items()}
        dates: list[date] = sorted(counts)
        if any(b - a < week for a, b in itertools.pairwise(dates)):
            raise ValueError(f"{plan} / {policy}: overlapping seven-day periods")
        pairs: list[int] = [
            min(counts[a], counts[b])
            for a, b in itertools.pairwise(dates)
            if b - a == week
        ]
        prices: set[tuple[str, float | None]] = {
            (r.get("currency", ""), number(r, "monthly_fee")) for r in records.values()
        }
        if len(prices) != 1:
            raise ValueError(
                f"{plan} / {policy}: separate pricing periods and currencies"
            )
        currency, price = next(iter(prices))
        incoming: int = sum(int(r["arrivals"]) for r in records.values())
        accepted: int = sum(counts.values())
        curve: WeeklyOutput = WeeklyOutput.from_counts(list(counts.values()))
        yield {
            "workload": workload,
            "plan": plan,
            "policy": policy,
            "weeks": curve.n,
            "arrivals": incoming,
            "accepted": accepted,
            "coverage": accepted / incoming if incoming else None,
            **curve.metrics(),
            "target": target,
            "pr_reached": curve.probability(target),
            "mean_shortfall": curve.shortfall(target),
            "adjacent_pairs": len(pairs),
            "lower_of_adjacent_weeks": fmean(pairs) if pairs else None,
            "currency": currency,
            "monthly_fee": price,
            "fee_per_delivery": price * curve.n / (WEEKS_PER_MONTH * accepted)
            if accepted and price is not None
            else None,
        }
