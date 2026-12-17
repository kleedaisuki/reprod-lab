"""Attainable delivery frontiers and explicitly defined centroid baselines.

Mixing is linear in (spend per new job, expected reward per new job), NOT
in (pass rate, delivered jobs). Cost can also be the fraction of a week
needed for one job under a feasible multi-resource policy.
"""

from __future__ import annotations

from bisect import bisect_left
from collections.abc import Sequence
from dataclasses import dataclass
from itertools import pairwise
from math import fsum, isclose, isfinite

import numpy as np
from numpy.typing import NDArray
from scipy.integrate import quad_vec


@dataclass(frozen=True, slots=True)
class Point:
    label: str
    p: float
    cost: float

    def __post_init__(self) -> None:
        if not 0 <= self.p <= 1 or not (isfinite(self.cost) and self.cost > 0):
            raise ValueError(
                f"{self.label}: expected 0 ≤ reward ≤ 1 and positive cost, got {self}"
            )

    @property
    def rate(self) -> float:
        return self.p / self.cost


@dataclass(frozen=True, slots=True)
class Mix:
    p: float
    cost: float
    shares: dict[str, float]  # Choice probabilities per NEW job.

    @property
    def rate(self) -> float:
        return self.p / self.cost


@dataclass(frozen=True, slots=True)
class Moments:
    """Area and centroid of the filled region under a delivery curve."""

    area: float
    centroid_q: float | None
    centroid_y: float | None


def _validate(points: Sequence[Point]) -> None:
    if not points or len({p.label for p in points}) != len(points):
        raise ValueError(
            "Provide at least one choice and give every choice a unique label"
        )


def blend(points: Sequence[Point], weights: Sequence[float]) -> Mix:
    """Normalize nonnegative task weights, not shares of spend."""
    _validate(points)
    total: float = fsum(weights)
    if not (isfinite(total) and total > 0) or any(x < 0 for x in weights):
        raise ValueError(f"Invalid allocation: {weights}")
    shares: dict[str, float] = {
        r.label: w / total for r, w in zip(points, weights, strict=True) if w > 0
    }
    return Mix(
        fsum(r.p * shares.get(r.label, 0) for r in points),
        fsum(r.cost * shares.get(r.label, 0) for r in points),
        shares,
    )


def hull(points: Sequence[Point]) -> tuple[Point, ...]:
    """Lower convex envelope, starting at the rightmost best-rate point.

    Include an implicit origin while computing slopes. It prunes tiers
    whose best use, even under a relaxed floor, is to switch to a better
    rate at a higher pass probability. Never offer the origin as a choice.
    """
    _validate(points)
    chain: list[Point] = []
    for r in sorted(points, key=lambda a: (a.p, a.cost, a.label)):
        if r.p == 0 or (chain and r.p == chain[-1].p):
            continue
        while chain:
            p0: float = chain[-2].p if len(chain) > 1 else 0
            c0: float = chain[-2].cost if len(chain) > 1 else 0
            middle: Point = chain[-1]
            if (middle.cost - c0) * (r.p - middle.p) < (r.cost - middle.cost) * (
                middle.p - p0
            ):
                break
            chain.pop()
        chain.append(r)
    return tuple(chain) or (min(points, key=lambda a: a.cost),)


def at_floor(chain: Sequence[Point], floor: float) -> Mix | None:
    """Query a precomputed hull. None distinguishes unattainable from zero."""
    if not 0 <= floor <= 1:
        raise ValueError(f"Invalid floor {floor!r}; use a fraction between 0 and 1")
    j: int = bisect_left(chain, floor, key=lambda r: r.p)
    # A vertex reconstructed as total reward / starts may be a few ulps
    # below its exact boundary (e.g. 0.7499999999999999 at a 75% floor).
    if j and isclose(chain[j - 1].p, floor, rel_tol=0.0, abs_tol=1e-12):
        j -= 1
    if j == len(chain):
        return None
    right: Point = chain[j]
    if j == 0 or isclose(right.p, floor, rel_tol=0.0, abs_tol=1e-12):
        return Mix(right.p, right.cost, {right.label: 1.0})
    left: Point = chain[j - 1]
    upper: float = (floor - left.p) / (right.p - left.p)
    return Mix(
        floor,
        (1 - upper) * left.cost + upper * right.cost,
        {left.label: 1 - upper, right.label: upper},
    )


def best_mix(points: Sequence[Point], floor: float) -> Mix | None:
    """Maximize reward per unit of budget, subject to mean reward ≥ floor."""
    return at_floor(hull(points), floor)


def moments(chain: Sequence[Point], low: float = 0, high: float = 1) -> Moments:
    """Integrate only smooth segments; missing quality is assigned zero area.

    Divide area by (high-low) for the mean when Q is uniform on [low, high].
    The region height is **not** the vertical coordinate of its centroid.
    """
    if not 0 <= low < high <= 1:
        raise ValueError("Expected a nonempty subinterval of [0, 1]")
    first: Point = chain[0]
    u: float = min(high, first.p)
    width: float = max(0.0, u - low)
    y: float = first.rate
    sums: NDArray[np.float64] = np.array([y, y * (u + low) / 2, y * y / 2]) * width

    for a, b in pairwise(chain):
        lbound: float = max(low, a.p)
        ubound: float = min(high, b.p)
        if lbound >= ubound:
            continue

        def integrand(
            q: float, left: Point = a, right: Point = b
        ) -> NDArray[np.float64]:
            t: float = (q - left.p) / (right.p - left.p)
            rate: float = q / ((1 - t) * left.cost + t * right.cost)
            return np.array([rate, q * rate, rate * rate / 2])

        integral: NDArray[np.float64] = quad_vec(
            integrand, lbound, ubound, epsrel=1e-11, epsabs=1e-13
        )[0]
        sums += integral
    area: float = float(sums[0])
    if area == 0:
        return Moments(0, None, None)
    return Moments(area, float(sums[1] / area), float(sums[2] / area))


def interpolation_mix(
    ordered: Sequence[Point], *, by_cost: bool = False, weight_by_success: bool = False
) -> Mix:
    """Task distribution induced by a linear interpolation of measured tiers.

    Uniform in effort rank by default. With by_cost, integrate in cost order.
    With success density, the integrated mass is p(t) dt. Its mean (c,p)
    on the curve is implementable; the filled region centroid halves that p.
    """
    _validate(ordered)
    nodes: Sequence[Point] = ordered
    if by_cost:
        cheapest: dict[float, Point] = {
            r.cost: r for r in sorted(ordered, key=lambda r: r.p)
        }
        nodes = sorted(cheapest.values(), key=lambda r: r.cost)
    if len(nodes) == 1:
        return blend(nodes, [1.0])
    weights: list[float] = [0.0] * len(nodes)
    for i, (a, b) in enumerate(pairwise(nodes)):
        width: float = b.cost - a.cost if by_cost else 1.0
        # Exact integrals of the two linear basis functions times p(t).
        weights[i] += width * ((2 * a.p + b.p) / 6 if weight_by_success else 0.5)
        weights[i + 1] += width * ((a.p + 2 * b.p) / 6 if weight_by_success else 0.5)
    if not any(weights):
        raise ValueError("Success-weighted centroid has zero mass")
    return blend(nodes, weights)
