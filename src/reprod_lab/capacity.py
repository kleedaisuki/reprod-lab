"""Project a weekly resource polytope to starts and deliveries.

Vertices remember the allocation that realizes them. Sweeping a quality
floor or workload therefore never interpolates a score into an imaginary
reasoning setting. See docs/theory/model.md for the two equivalent questions.
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from itertools import pairwise
from math import fsum, isclose, isfinite

import numpy as np
from numpy.typing import NDArray
from scipy.optimize import Bounds, LinearConstraint, OptimizeResult, linprog, milp
from scipy.sparse import block_diag, csr_array, hstack

from reprod_lab.frontier import Mix, Point, at_floor, hull

type Vector = NDArray[np.float64]


@dataclass(frozen=True, slots=True)
class Action:
    label: str
    p: float
    # Each entry is a fraction of that resource's available capacity / new job.
    use: Mapping[str, float]
    group: str = "all"

    def __post_init__(self) -> None:
        if not (0 <= self.p <= 1 and self.label and self.group):
            raise ValueError(f"Invalid action: {self}")
        if not any(self.use.values()) or any(
            x < 0 or not isfinite(x) for x in self.use.values()
        ):
            raise ValueError(
                f"{self.label}: expected finite, nonnegative usage and some consumption"
            )


@dataclass(frozen=True, slots=True)
class Allocation:
    jobs: float
    solved: float
    counts: dict[str, float]
    usage: dict[str, float]

    @property
    def p(self) -> float:
        return self.solved / self.jobs if self.jobs else 0.0

    @property
    def shares(self) -> dict[str, float]:
        return {k: v / self.jobs for k, v in self.counts.items()} if self.jobs else {}

    @property
    def binding(self) -> list[str]:
        return [r for r, u in self.usage.items() if isclose(u, 1, abs_tol=1e-7)]


def allocation(
    by_label: Mapping[str, Action], counts: Mapping[str, float]
) -> Allocation:
    nz: dict[str, float] = {k: v for k, v in counts.items() if v > 0}
    usage: defaultdict[str, float] = defaultdict(float)
    for k, n in nz.items():
        for key, fraction in by_label[k].use.items():
            usage[key] += n * fraction
    return Allocation(
        fsum(nz.values()),
        fsum(n * by_label[k].p for k, n in nz.items()),
        nz,
        dict(usage),
    )


@dataclass(frozen=True, slots=True)
class Curve:
    actions: dict[str, Action]
    knots: tuple[Point, ...]  # ordered by increasing p and capacity cost 1/N
    recipes: dict[str, dict[str, float]]  # task shares in each attainable knot

    def choose(
        self, floor: float = 0, demand: float | None = None
    ) -> Allocation | None:
        """Best weekly allocation. A missing solution means an unmet floor."""
        if demand is not None and (demand < 0 or not isfinite(demand)):
            raise ValueError(f"Demand must be nonnegative and finite: {demand}")
        choice: Mix | None = at_floor(self.knots, floor)
        if choice is None:
            return None
        if demand == 0:
            return allocation(self.actions, {})
        if demand is not None and demand < 1 / choice.cost:
            # Demand binds. Spend any excess capacity upgrading these same jobs.
            # Along the efficient chain cost rises strictly with reliability.
            target: float = min(1 / demand, self.knots[-1].cost)
            last: Point = self.knots[-1]
            choice = Mix(last.p, last.cost, {last.label: 1.0})
            for a, b in pairwise(self.knots):
                if target <= b.cost:
                    t: float = (target - a.cost) / (b.cost - a.cost)
                    choice = Mix(
                        (1 - t) * a.p + t * b.p, target, {a.label: 1 - t, b.label: t}
                    )
                    break
        jobs: float = 1 / choice.cost
        if demand is not None:
            jobs = min(jobs, demand)
        counts: defaultdict[str, float] = defaultdict(float)
        for label, weight in choice.shares.items():
            for k, share in self.recipes[label].items():
                counts[k] += jobs * weight * share
        return allocation(self.actions, counts)

    def mean_over_demand(self, limit: float) -> float:
        """Exact E[delivered] when demand is uniform from zero to limit."""
        if not (0 < limit < float("inf")):
            raise ValueError("Expected a finite, positive demand limit")
        starts: list[float] = (
            [0.0]
            + [1 / p.cost for p in reversed(self.knots) if 1 / p.cost < limit]
            + [limit]
        )
        delivered: list[float] = []
        for n in starts:
            offer: Allocation | None = self.choose(demand=n)
            assert offer is not None
            delivered.append(offer.solved)
        return (
            fsum(
                (v - u) * (a + b) / 2
                for (u, v), (a, b) in zip(
                    pairwise(starts), pairwise(delivered), strict=True
                )
            )
            / limit
        )


def _index(actions: Sequence[Action]) -> dict[str, Action]:
    by_label: dict[str, Action] = {a.label: a for a in actions}
    if not actions or len(by_label) != len(actions):
        raise ValueError("Provide at least one action, with unique labels")
    return by_label


def _resources(actions: Sequence[Action]) -> Vector:
    keys: list[str] = sorted({key for a in actions for key in a.use})
    return np.array([[a.use.get(key, 0) for a in actions] for key in keys], dtype=float)


def single_pool(actions: Sequence[Action]) -> bool:
    """True if all standalone debits can be charged to the same limiting pool.

    Every subset then has the same property. Other resource limits hold on
    the entire convex hull, even if several tie for an individual action.
    """
    if not actions:
        return False
    common: set[str] = set(actions[0].use)
    for action in actions:
        largest: float = max(action.use.values())
        common.intersection_update(k for k, v in action.use.items() if v == largest)
        if not common:
            return False
    return True


def _group_equations(
    actions: Sequence[Action], proportions: Mapping[str, float] | None
) -> Vector | None:
    groups: set[str] = {a.group for a in actions}
    if proportions is None and len(groups) == 1:
        return None
    if (
        not proportions
        or groups != set(proportions)
        or not isclose(fsum(proportions.values()), 1)
        or any(v <= 0 for v in proportions.values())
    ):
        raise ValueError(
            f"Give positive shares summing to one for exactly {sorted(groups)}"
        )
    if len(groups) == 1:
        return None
    # Drop one redundant row. Proportions refer to admitted jobs, not successes.
    return np.array(
        [
            [float(a.group == g) - proportions[g] for a in actions]
            for g in sorted(groups)[:-1]
        ]
    )


def project(
    actions: Sequence[Action], proportions: Mapping[str, float] | None = None
) -> Curve:
    """Return all efficient (N, S) vertices via supporting linear programs.

    A chord from (N1,S1) to (N2,S2) with slope λ is a frontier edge iff
    max(S−λN) lies on it. Otherwise that LP yields a new exposed point.
    This works with shared pools, subcaps, short windows and reviewer time.
    """
    lookup: dict[str, Action] = _index(actions)
    equality: Vector | None = _group_equations(actions, proportions)
    if equality is None and single_pool(actions):
        pure: tuple[Point, ...] = hull(
            [Point(a.label, a.p, max(a.use.values())) for a in actions]
        )
        return Curve(lookup, pure, {k.label: {k.label: 1.0} for k in pure})

    # Scale each variable by its standalone capacity before solving the LP.
    matrix: Vector = _resources(actions)
    unit: Vector = matrix.max(axis=0)
    matrix = matrix / unit
    if equality is not None:
        equality = equality / unit
        equality /= np.abs(equality).max(axis=1, keepdims=True)
    rhs: Vector | None = np.zeros(len(equality)) if equality is not None else None
    probs: Vector = np.array([a.p for a in actions])
    limits: Vector = np.ones(len(matrix))

    def support(slope: float) -> Allocation:
        weights: Vector = (probs - slope) / unit
        scale: float = max(float(np.max(np.abs(weights))), 1e-20)
        result: OptimizeResult = linprog(
            -weights / scale,
            A_ub=matrix,
            b_ub=limits,
            A_eq=equality,
            b_eq=rhs,
            method="highs",
            options={
                "primal_feasibility_tolerance": 1e-9,
                "dual_feasibility_tolerance": 1e-9,
            },
        )
        if not result.success:
            raise RuntimeError(
                f"Could not maximize deliveries − {slope} × starts: {result.message}"
            )
        return allocation(
            lookup,
            {
                a.label: float(n)
                for a, n in zip(actions, result.x / unit, strict=True)
                if n > 0
            },
        )

    best: Allocation = support(0.0)
    if best.solved == 0:
        # Even with no successes, a zero floor permits positive service.
        best = support(-1.0)
    if best.jobs == 0:
        raise ValueError("There is no feasible positive workload")
    found: list[Allocation] = [best]
    stack: list[tuple[Allocation, Allocation]] = [(allocation(lookup, {}), best)]
    while stack:
        left, right = stack.pop()
        slope: float = (right.solved - left.solved) / (right.jobs - left.jobs)
        mid: Allocation = support(slope)
        gap: float = mid.solved - left.solved - slope * (mid.jobs - left.jobs)
        if gap <= 1e-9 * max(1e-12, right.solved):
            continue
        if not left.jobs < mid.jobs < right.jobs:
            raise ArithmeticError(f"Inconsistent support point at slope {slope}: {mid}")
        found.append(mid)
        stack.extend(((left, mid), (mid, right)))
    knots: tuple[Point, ...] = hull(
        [Point(str(j), min(1.0, s.p), 1 / s.jobs) for j, s in enumerate(found)]
    )
    return Curve(lookup, knots, {str(j): x.shares for j, x in enumerate(found)})


def integer_week(
    actions: Sequence[Action],
    floor: float = 0,
    demand: int | None = None,
    *,
    atomic_windows: int | None = None,
) -> Allocation | None:
    """Whole starts at mean spend, optionally packed into disjoint windows.

    With atomic_windows, each complete policy (including any retries) fits
    one window. Per-window keys arrive normalized to the whole week.
    """
    if not 0 <= floor <= 1 or (demand is not None and demand < 0):
        raise ValueError("Invalid quality floor or demand")
    if len({a.group for a in actions}) > 1:
        raise ValueError("Integer-week mode expects a single workload")
    lookup: dict[str, Action] = _index(actions)
    p: Vector = np.array([a.p for a in actions])
    matrix: Vector = _resources(actions)
    n_windows: int = atomic_windows if atomic_windows is not None else 1
    if n_windows < 1:
        raise ValueError(f"Invalid window count: {n_windows}")
    keys: list[str] = sorted({key for a in actions for key in a.use})
    local: NDArray[np.bool_] = np.array(
        [x.endswith(":window") or x == "agent-hours" for x in keys]
    )
    if not local.any():
        n_windows = 1
    rows: list[LinearConstraint] = []
    if local.any():
        blocks: csr_array = block_diag(
            [csr_array(matrix[local] * n_windows)] * n_windows, format="csr"
        )
        rows.append(LinearConstraint(blocks, ub=1.0))
    if (~local).any():
        spans: csr_array = hstack([csr_array(matrix[~local])] * n_windows, format="csr")
        rows.append(LinearConstraint(spans, ub=1.0))
    p = np.tile(p, n_windows)
    rows.append(LinearConstraint(p - floor, lb=0.0))
    if demand is not None:
        rows.append(LinearConstraint(np.ones_like(p), ub=demand))
    matrix[local] *= n_windows
    caps: Vector = np.tile(np.floor(1.0 / matrix.max(axis=0) + 1e-10), n_windows)
    # If only zero-reward actions can fit, distinguish service at zero
    # expected reward from infeasibility (consistent with the fluid LP).
    objective: Vector = p if np.any((caps >= 1) & (p > 0)) else np.ones_like(p)
    result: OptimizeResult = milp(
        -objective,
        integrality=np.ones_like(p),
        constraints=rows,
        bounds=Bounds(0, caps),
        options={"mip_rel_gap": 0.0},
    )
    if not result.success:
        raise RuntimeError(result.message)
    counts: Vector = result.x.reshape(n_windows, len(actions)).sum(axis=0)
    solution: Allocation = allocation(
        lookup, {a.label: float(round(float(counts[i]))) for i, a in enumerate(actions)}
    )
    return solution if solution.jobs or demand == 0 else None
