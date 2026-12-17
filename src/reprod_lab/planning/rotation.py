"""Alternate whole purchases at renewals under a long-run quality requirement.

The price cap holds in every billing cycle. Only the quality constraint pools
across cycles. The fixed-purchase frontier can jump, so this relaxation is
operationally distinct even with an unlimited supply of new tasks.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from math import fsum, isclose
from typing import Any

from reprod_lab.planning.quality import QualityBand, at_floor


@dataclass(frozen=True, slots=True)
class Phase:
    """One sustainable operating point, before weighting by renewal frequency."""

    band: QualityBand
    q: float
    time_share: float
    task_share: float

    @property
    def starts(self) -> float:
        return 1.0 / self.band.cost(self.q)

    @property
    def passes(self) -> float:
        return self.starts * self.q

    def record(self) -> dict[str, Any]:
        return {
            "q": self.q,
            "plans": list(self.band.plans),
            "subscriptions": self.band.fee,
            "api": self.band.api_budget,
            "starts": self.starts,
            "passes": self.passes,
            "time_share": self.time_share,
            "task_share": self.task_share,
        }


@dataclass(frozen=True, slots=True)
class Rotation:
    """At most two fully funded purchases; horizons are weighted by time."""

    phases: tuple[Phase] | tuple[Phase, Phase]

    @property
    def starts(self) -> float:
        return fsum(phase.time_share * phase.starts for phase in self.phases)

    @property
    def passes(self) -> float:
        return fsum(phase.time_share * phase.passes for phase in self.phases)

    @property
    def quality(self) -> float:
        return self.passes / self.starts

    def schedule(self, cycles: int) -> tuple[int, ...]:
        """Return zero-based phase indices for equal-duration renewals.

        Round the cumulative count of low-quality cycles down. Every prefix
        then has at least the requested quality in expected task totals, and
        loses less than one cycle's difference from the limiting allocation.
        """
        if cycles < 0:
            raise ValueError("Renewal count must be nonnegative")
        if len(self.phases) == 1:
            return (0,) * cycles
        numerator, denominator = self.phases[0].time_share.as_integer_ratio()
        return tuple(
            1 - ((i + 1) * numerator // denominator - i * numerator // denominator)
            for i in range(cycles)
        )

    def record(self) -> dict[str, Any]:
        return {
            "starts": self.starts,
            "passes": self.passes,
            "quality": self.quality,
            "phases": [p.record() for p in self.phases],
            "first_twelve_phase_indices": self.schedule(12),
        }


def rotation_hull(bands: Sequence[QualityBand]) -> tuple[QualityBand, ...]:
    """Return attainable vertices, identified by each fixed band's closed end.

    At a discontinuity the point actually attained is cheaper than the right
    limit. Replacing the latter by the former only lowers the interpolant.
    Thus all vertices come from closed endpoints. The implicit origin in
    inverse space represents an inactive quality constraint, never free work.
    """
    hull: list[QualityBand] = []
    for c in bands:
        if c.stop == 0:
            # A measured zero pass rate has no productive point to rotate.
            continue
        while hull:
            b: QualityBand = hull[-1]
            qa: float = hull[-2].stop if len(hull) > 1 else 0.0
            da: float = hull[-2].cost_stop if len(hull) > 1 else 0.0
            left: float = (b.cost_stop - da) * (c.stop - b.stop)
            right: float = (c.cost_stop - b.cost_stop) * (b.stop - qa)
            if left < right:
                break
            hull.pop()
        hull.append(c)
    return tuple(hull)


def _fixed(band: QualityBand, q: float) -> Rotation:
    return Rotation((Phase(band, q, 1.0, 1.0),))


def rotation_at(bands: Sequence[QualityBand], q: float) -> Rotation | None:
    """Optimize long-run passes with the same spending cap at every renewal.

    In (mean pass rate, weeks per start), mixtures are linear in task shares.
    Multiplication by weeks per start converts those shares to actual time
    spent on each purchase. See docs/planning/quality.md.
    """
    fixed: QualityBand | None = at_floor(bands, q)
    if fixed is None or fixed.stop == 0:
        return None
    hull: tuple[QualityBand, ...] = rotation_hull(bands)
    if q <= hull[0].stop:
        return _fixed(hull[0], hull[0].stop)
    for i, b in enumerate(hull[1:], 1):
        if q > b.stop:
            continue
        if q == b.stop:
            return _fixed(b, q)
        a: QualityBand = hull[i - 1]
        span: float = b.stop - a.stop
        earlier: float = (b.stop - q) / span
        later: float = (q - a.stop) / span
        low: float = earlier * a.cost_stop
        high: float = later * b.cost_stop
        cost: float = low + high
        # A tie admits the same purchase at every renewal. Prefer it over
        # an unnecessary rotation even when the exposed face spans many carts.
        if isclose(fixed.cost(q), cost, rel_tol=2e-13):
            return _fixed(fixed, q)
        return Rotation(
            (
                Phase(a, a.stop, low / cost, earlier),
                Phase(b, b.stop, high / cost, later),
            )
        )
    raise ArithmeticError("The fixed endpoint is missing from its rotation hull")
