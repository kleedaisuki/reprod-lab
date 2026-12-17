# /// script
# requires-python = ">=3.14"
# dependencies = ["numpy==2.5.5", "scipy==1.18.1"]
# ///
"""Exact shortlist certificates for two probes, with an independent decision audit."""

from __future__ import annotations

import csv
from collections.abc import Iterator, Sequence
from dataclasses import dataclass
from itertools import combinations
from math import exp, isclose, log
from pathlib import Path
from typing import Any

import numpy as np
from numpy.typing import NDArray
from scipy.optimize import OptimizeResult, linprog

PAPER: Path = Path(__file__).resolve().parents[1]
RESULTS: Path = PAPER.parent / "results"
DOMAIN: tuple[str, ...] = ("terminal", "science", "documents", "automation")
BLOCKS: dict[str, tuple[str, ...]] = {
    "domains": DOMAIN,
    "six": (*DOMAIN, "hle", "critpt"),
}
type Row = dict[str, Any]
type A = NDArray[np.float64]
type Indices = tuple[int, ...]


def read(path: Path) -> Iterator[dict[str, str]]:
    with path.open(encoding="utf-8-sig", newline="") as f:
        yield from csv.DictReader(f)


@dataclass(frozen=True)
class Forecast:
    """Relative predicted log scores, and slopes in the two-probe contrast."""

    names: tuple[str, ...]
    y: A
    z: A

    def minimum(self, eps: float, gamma: float, eta: float = 0.0) -> Indices:
        """Smallest menu guaranteeing log loss <= gamma for this uncertainty box."""
        extent: float = 2 * (eps + eta)
        tolerance: float = abs(gamma - 2 * eps)
        intervals: list[tuple[float, float, int]] = []
        for i in range(len(self.y)):
            lo: float = -extent
            hi: float = extent
            for j in range(len(self.y)):
                slope: float = float(self.z[j] - self.z[i])
                bound: float = tolerance + float(self.y[i] - self.y[j])
                if slope > 0:
                    hi = min(hi, bound / slope)
                elif slope < 0:
                    lo = max(lo, bound / slope)
                elif bound < 0 or (gamma < 2 * eps and bound == 0):
                    hi = lo - 1
                if lo > hi:
                    break
            if lo < hi if gamma < 2 * eps else lo <= hi:
                intervals.append((lo, hi, i))
        if gamma < 2 * eps:
            # Positive extent and continuity make an isolated endpoint
            # insufficient for the strict inequality in the forced case.
            return tuple(i for _, _, i in intervals)
        # Greedy interval cover; after sorting, visit each interval once.
        current: float = -extent
        selected: list[int] = []
        intervals.sort(reverse=True)
        while not selected or current < extent:
            reach: float = -float("inf")
            winner: int = -1
            while intervals and intervals[-1][0] <= current + 1e-12:
                _, end, candidate = intervals.pop()
                if end > reach:
                    winner = candidate
                    reach = end
            if winner < 0 or (reach <= current < extent):
                raise ArithmeticError(
                    "The nominal leaders must cover the slope interval"
                )
            selected.append(winner)
            current = reach
        return tuple(selected)

    def loss(self, subset: Sequence[int], eps: float, eta: float = 0.0) -> float:
        """Independent oracle: maximize missed log SPI over all breakpoints."""
        rest: list[int] = [j for j in range(len(self.y)) if j not in subset]
        if not rest:
            return 0.0
        limit: float = 2 * (eps + eta)
        knots: list[float] = [-limit, limit]
        for j, k in combinations(subset, 2):
            if self.z[j] != self.z[k]:
                v: float = float((self.y[j] - self.y[k]) / (self.z[k] - self.z[j]))
                if abs(v) < limit:
                    knots.append(v)
        # Between changes in the best selected model, the worst outside
        # model minus that selected model is convex. An endpoint attains its max.
        lines: A = self.y[:, None] + self.z[:, None] * np.asarray(knots)
        gaps: A = lines[rest].max(axis=0) - lines[list(subset)].max(axis=0)
        return max(0.0, 2 * eps + float(gaps.max()))

    def entry(self, index: int) -> float:
        """Infimum residual radius where this model can be a strict winner."""
        n: int = len(self.y)
        # Minimize eps subject to |slope|<=2 eps and a price gap <=2 eps.
        lp: OptimizeResult = linprog(
            [1, 0],
            A_ub=np.vstack(
                [
                    np.column_stack([-np.full(n, 2.0), self.z - self.z[index]]),
                    [-2.0, -1.0],
                    [-2.0, 1.0],
                ]
            ),
            b_ub=np.r_[self.y[index] - self.y, 0.0, 0.0],
            bounds=[(0, None), (None, None)],
        )
        if not lp.success:
            raise ArithmeticError(f"{self.names[index]}: {lp.message}")
        return float(lp.fun)


def analyze(
    panel: str, block: str, names: list[str], board: A, reference: dict[str, str]
) -> Row:
    target: int = BLOCKS[block].index(panel)
    train: A = np.delete(board, target, axis=1)
    means: A = train.mean(1)
    centered: A = train - means[:, None]
    u, _, _ = np.linalg.svd(centered - centered.mean(0), full_matrices=False)
    score: A = u[:, 0]
    z: A = (score - score.min()) / np.ptp(score)
    a: int = int(z.argmin())
    b: int = int(z.argmax())
    assert {names[a], names[b]} == {reference["anchor_low"], reference["anchor_high"]}
    observed: A = board[:, target]
    estimates: A = (
        means + (1 - z) * (observed[a] - means[a]) + z * (observed[b] - means[b])
    )
    hold: list[int] = [j for j in range(len(names)) if j not in (a, b)]
    test: Forecast = Forecast(tuple(names[j] for j in hold), estimates[hold], z[hold])
    top: Indices = tuple(map(int, np.argsort(-test.y)[:3]))
    radii: A = np.array([test.entry(j) for j in range(len(hold))])
    first: Indices = tuple(map(int, np.argsort(radii)[:3]))
    critical: float = float(np.sort(radii)[3])
    nominal: float = min(float(v) for i, v in enumerate(radii) if i not in top)
    # Both sides of the claimed three-candidate threshold.
    assert test.loss(first, critical) < 1e-9
    assert (
        len(test.minimum(critical - 1e-7, 0))
        <= 3
        < len(test.minimum(critical + 1e-7, 0))
    )
    truth: A = observed[hold]
    retained: float = exp(float(truth[list(top)].max() - truth.max()))
    assert isclose(retained, float(reference["kept_three"]), rel_tol=1e-7)
    subsets: list[Indices] = list(combinations(range(len(hold)), 3))
    # Confirm the radius against every triple, not only the best scoring
    # or the selected one. For each triple, the oracle locates actual kinks.
    best: float = min(test.loss(subset, critical + 1e-6) for subset in subsets)
    assert best > 0.0
    # Also exercise the interval-cover branch with independent anchor error.
    # Here only an uncertain slope remains (eps=0 and factor-four pilots).
    eta: float = log(4.0)
    gamma: float = log(1 / 0.95)
    cover: Indices = test.minimum(0.0, gamma, eta)
    assert test.loss(cover, 0.0, eta) <= gamma + 1e-10
    assert all(
        test.loss(s, 0.0, eta) > gamma - 1e-10
        for s in combinations(range(len(hold)), len(cover) - 1)
        if s
    )
    return {
        "cohort": block,
        "target": panel,
        "anchor_a": names[a],
        "anchor_b": names[b],
        "held_out": len(hold),
        "triples_checked": len(subsets),
        "nominal_top3": "|".join(test.names[j] for j in top),
        "radius_optimal3": "|".join(test.names[j] for j in first),
        "nominal_factor": exp(nominal),
        "optimal_factor": exp(critical),
        "observed_nominal_kept": retained,
        "observed_radius_kept": exp(float(truth[list(first)].max() - truth.max())),
        "slope_only_95_count": len(cover),
    }


def main() -> None:
    inputs: dict[tuple[str, str], float] = {
        (r["model"], r["panel"]): float(r["spi20"])
        for r in read(RESULTS / "market/models.csv")
        if r["channel"] == "api"
    }
    reference: dict[tuple[str, str], dict[str, str]] = {
        (r["block"], r["target"]): r
        for r in read(RESULTS / "properties/pilots.csv")
        if r["channel"] == "api" and r["method"] == "contrast" and r["scope"] == "menu"
    }
    output: list[Row] = []
    for block, panels in BLOCKS.items():
        names: list[str] = sorted(
            {
                m
                for m, p in inputs
                if p == panels[0] and all((m, t) in inputs for t in panels)
            }
        )
        original: A = np.array([[inputs[m, p] for p in panels] for m in names])
        if original.min() <= 0:
            raise ValueError(f"{block} needs positive observed scores")
        board: A = np.log(original)
        output.extend(
            analyze(p, block, names, board, reference[block, p]) for p in panels
        )
    dest: Path = PAPER / "data/transfer_radius.csv"
    dest.parent.mkdir(parents=True, exist_ok=True)
    with dest.open("w", encoding="utf-8", newline="") as f:
        writer: csv.DictWriter[str] = csv.DictWriter(
            f, fieldnames=list(output[0]), lineterminator="\n"
        )
        writer.writeheader()
        writer.writerows(output)


if __name__ == "__main__":
    main()
