"""Compare fixed SPI procurement, quality-aware procurement and renewal rotation."""

from __future__ import annotations

import json
from collections.abc import Iterator, Sequence
from itertools import groupby, pairwise
from math import isclose, sqrt
from pathlib import Path
from typing import NamedTuple

from reprod_lab.catalog import Row, rows
from reprod_lab.market.ledger import Record, write
from reprod_lab.planning.quality import QualityBand, at_floor
from reprod_lab.planning.rotation import Rotation, rotation_at


class _Witness(NamedTuple):
    value: float
    q: float
    side: str


def _read(path: Path) -> dict[tuple[str, str], list[Row]]:
    return {
        key: list(group)
        for key, group in groupby(rows(path), key=lambda r: (r["panel"], r["budget"]))
    }


def curve_from_rows(group: Sequence[Row]) -> tuple[QualityBand, ...]:
    """Reconstruct the ordered intervals for one published workload and budget."""
    return tuple(
        QualityBand(
            float(r["q_lo"]),
            float(r["q_hi"]),
            tuple(json.loads(r["plans"])),
            float(r["subscriptions"]),
            float(r["api"]),
            float(r["d_lo"]),
            float(r["d_hi"]),
        )
        for r in group
    )


def _passes(curve: Sequence[QualityBand], q: float) -> float | None:
    band: QualityBand | None = at_floor(curve, q)
    return band.value(q) if band is not None else None


def _retention(fixed: Sequence[QualityBand], spi: Sequence[QualityBand]) -> _Witness:
    """Infimum on common support; the ratio of affine costs is monotone per piece."""
    peak: float = min(spi[-1].stop, fixed[-1].stop)
    knots: set[float] = {0.0, *(b.stop for b in (*fixed, *spi) if b.stop <= peak)}

    # The SPI purchase is a single cart, hence continuous up to its peak.
    # At a downward jump of the optimum the ratio can only jump *up*.
    def ratio(q: float) -> _Witness:
        chosen: QualityBand | None = at_floor(spi, q)
        best: QualityBand | None = at_floor(fixed, q)
        assert chosen is not None and best is not None
        x: float = chosen.value(q) / best.value(q)
        return _Witness(1.0 if isclose(x, 1, rel_tol=1e-12) else x, q, "at")

    return min(map(ratio, knots))


def _rotation_gains(
    fixed: Sequence[QualityBand],
) -> Iterator[tuple[_Witness, _Witness]]:
    """Relative and absolute gains over the best fixed purchase at this q."""
    previous: float | None = None
    for band in fixed:
        lo: float = band.start
        hi: float = band.stop
        # Hull vertices are a subset of fixed endpoints. Rotation inverse
        # cost is affine throughout this interval, including across jumps.
        left: Rotation | None = rotation_at(fixed, lo)
        right: Rotation | None = rotation_at(fixed, hi)
        assert left is not None and right is not None
        d0: float = lo / left.passes
        d1: float = hi / right.passes
        samples: list[tuple[float, float]] = [(lo, left.passes), (hi, right.passes)]
        # For d(q) = a + b q, (q/d)' = a/d². Equal derivatives give one
        # affine root when intercepts have the same sign. The common interval
        # width cancels, so scaled intercepts suffice even on short segments.
        ar: float = hi * d0 - lo * d1
        af: float = hi * band.cost_start - lo * band.cost_stop
        if ar * af > 0:
            x: float = sqrt(abs(ar)) * band.cost_start - sqrt(abs(af)) * d0
            y: float = sqrt(abs(ar)) * band.cost_stop - sqrt(abs(af)) * d1
            if x * y < 0:
                w: float = x / (x - y)
                q: float = lo + (hi - lo) * w
                samples.append((q, q / (d0 + (d1 - d0) * w)))
        for q, passes in samples:
            base: float = band.value(q)
            jump: bool = (
                q == lo
                and previous is not None
                and not isclose(previous, base, rel_tol=1e-10)
            )
            side: str = "right" if jump else "at"
            if isclose(passes, base, rel_tol=1e-12):
                passes = base
            yield _Witness(passes / base, q, side), _Witness(passes - base, q, side)
        previous = band.value(hi)


def _compare(
    panel: str, budget: str, optimum: list[Row], reference: list[Row]
) -> Record:
    fixed: tuple[QualityBand, ...] = curve_from_rows(optimum)
    spi: tuple[QualityBand, ...] = curve_from_rows(reference)
    shared: _Witness = _retention(fixed, spi)
    worst: _Witness = (
        _Witness(0.0, spi[-1].stop, "right")
        if spi[-1].stop < fixed[-1].stop
        else shared
    )
    passes: float | None = _passes(fixed, 0.6)
    retained: float | None = _passes(spi, 0.6)
    rotation: Rotation | None = rotation_at(fixed, 0.6)
    gains: list[tuple[_Witness, _Witness]] = list(_rotation_gains(fixed))
    factor: _Witness = max((x for x, _ in gains), key=lambda x: x.value)
    extra: _Witness = max((x for _, x in gains), key=lambda x: x.value)
    return {
        "panel": panel,
        "budget": budget,
        "scope": "personal_usd_one_tier_per_family",
        "purchase_switches": sum(a.plans != b.plans for a, b in pairwise(fixed)),
        "peak_q": fixed[-1].stop,
        "spi_peak_q": spi[-1].stop,
        "spi_plans": reference[0]["plans"],
        "spi_subscriptions": spi[0].fee,
        "spi_api": spi[0].api_budget,
        "spi": reference[0]["spi"],
        "passes_600": passes,
        "spi_passes_600": retained,
        "retained_600": (retained or 0.0) / passes if passes else None,
        "rotation_passes_600": rotation.passes if rotation else None,
        "shared_min_retained": shared.value,
        "shared_min_q": shared.q,
        "shared_min_side": shared.side,
        "min_retained": worst.value,
        "min_q": worst.q,
        "min_side": worst.side,
        "rotation_max_factor": factor.value,
        "rotation_factor_q": factor.q,
        "rotation_factor_side": factor.side,
        "rotation_max_pass_gain": extra.value,
        "rotation_gain_q": extra.q,
        "rotation_gain_side": extra.side,
    }


def run(out: Path) -> None:
    """Refresh comparisons from the two portable curves without resolving purchases."""
    optimum: dict[tuple[str, str], list[Row]] = _read(out / "quality.csv")
    reference: dict[tuple[str, str], list[Row]] = _read(out / "quality_spi.csv")
    write(
        out / "quality_summary.csv",
        (_compare(*key, group, reference[key]) for key, group in optimum.items()),
    )
