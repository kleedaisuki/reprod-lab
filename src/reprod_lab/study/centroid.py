"""Does replacing an interpolated centroid preserve quality on unseen work?"""

from __future__ import annotations

import json
from collections import defaultdict
from collections.abc import Iterator
from dataclasses import dataclass
from math import sqrt
from pathlib import Path
from typing import Any

import numpy as np
from numpy.random import Generator, default_rng
from numpy.typing import NDArray
from scipy.optimize import OptimizeResult, linprog

from reprod_lab.catalog import EFFORTS, Catalog, Row, rows
from reprod_lab.frontier import Mix, Point, best_mix, interpolation_mix
from reprod_lab.simulation.paired import Panel

type M = NDArray[np.float64]
type Result = dict[str, Any]


@dataclass(frozen=True)
class Ladder:
    panel: str
    model: str
    levels: tuple[str, ...]
    labels: tuple[str, ...]  # independent holdout units: repositories or tasks
    outcomes: M  # task × effort × (pass, recorded USD)


def _ladders(catalog: Catalog, data: Path) -> Iterator[Ladder]:
    for model, scaffold, efforts in (
        ("gpt-5.5", "swelike-py", ("medium", "xhigh")),
        ("claude-opus-4.8", "claude-code", ("low", "medium", "high", "xhigh")),
    ):
        panel: Panel = Panel.read(
            data / "benchmarks/trials.csv", model, scaffold, efforts
        )
        yield Ladder(
            "SWE-rebench",
            model,
            efforts,
            panel.repositories,
            panel.trials[:, :, :, :2].mean(axis=2).transpose(1, 0, 2),
        )
    t: defaultdict[str, list[Row]] = defaultdict(list)
    for r in rows(data / "observations/native_trials.csv"):
        t[r["observation_id"]].append(r)
    for name in ("GPT-6 Astra", "Claude Fable 5.1", "Claude Opus 5"):
        sets: dict[str, dict[str, M]] = {}
        for o in catalog.observations["native"]:
            if o.model != name:
                continue
            issues: defaultdict[str, list[tuple[int, float]]] = defaultdict(list)
            for r in t[o.source_id]:
                if r["cost_usd"] and float(r["cost_usd"]) > 0:
                    issues[r["id"]].append((int(r["reward"]), float(r["cost_usd"])))
            sets[o.effort] = {
                k: np.mean(v, axis=0) for k, v in issues.items() if len(v) == 5
            }
        labels: tuple[str, ...] = tuple(
            sorted(set.intersection(*(set(tab) for tab in sets.values())))
        )
        levels: tuple[str, ...] = tuple(sorted(sets, key=EFFORTS.index))
        yield Ladder(
            "Terminal-Bench 4.1",
            name,
            levels,
            labels,
            np.array([[sets[level][issue] for level in levels] for issue in labels]),
        )


def _weights(mix: Mix, levels: tuple[str, ...]) -> M:
    return np.array([mix.shares.get(k, 0) for k in levels])


def paired_margin(p: M, cost: M, center: M, residuals: M, z: float) -> M:
    """Optimize throughput at a paired empirical margin relative to center.

    x = probability / mean cost. With cost·x = 1, the baseline-relative
    empirical requirement is delta·x ≥ z ||R x||, a second-order cone.
    Each violation gives a separating half-space by Cauchy-Schwarz. The
    current LP upper bounds the desired objective; the centroid itself
    always provides a feasible lower bound. z is a policy knob, not a CI.
    """
    if z < 0:
        raise ValueError("The variability penalty must be nonnegative")
    delta: M = p - center @ p
    cuts: list[M] = [-delta]
    current: M = center
    for _ in range(100):
        fit: OptimizeResult = linprog(
            -p,
            A_ub=np.stack(cuts),
            b_ub=np.zeros(len(cuts)),
            A_eq=cost[None, :],
            b_eq=[1.0],
            method="highs",
            options={
                "primal_feasibility_tolerance": 1e-9,
                "dual_feasibility_tolerance": 1e-9,
            },
        )
        if not fit.success:
            raise RuntimeError(f"Paired optimization: {fit.message}")
        current = fit.x / fit.x.sum()
        direction: M = residuals @ current
        norm: float = float(np.linalg.norm(direction))
        if z * norm - float(delta @ current) <= 1e-7:
            return current
        cuts.append(z * (direction @ residuals) / norm - delta)
    raise ArithmeticError(f"Paired allocation failed to converge: {current}")


def _recipes(block: Ladder, train: NDArray[np.bool_]) -> dict[str, M]:
    sample: M = block.outcomes[train]
    mean: M = sample.mean(axis=0)
    p: M = mean[:, 0]
    cost: M = mean[:, 1]
    points: list[Point] = [
        Point(k, float(mean[i, 0]), float(mean[i, 1]))
        for i, k in enumerate(block.levels)
    ]
    center: Mix = interpolation_mix(points, weight_by_success=True)
    reference: M = _weights(center, block.levels)
    target: Mix | None = best_mix(points, center.p)
    assert target is not None
    # Clustered standard error of *each contrast*, keeping its covariance
    # with the centroid under the same test tasks. Estimate center on train.
    clusters, labels = np.unique(np.array(block.labels)[train], return_inverse=True)
    differences: M = sample[:, :, 0] - sample[:, :, 0] @ reference[:, None]
    residuals: M = np.zeros((len(clusters), len(block.levels)))
    np.add.at(residuals, labels, differences - differences.mean(axis=0))
    residuals *= sqrt(len(clusters) / (len(clusters) - 1)) / len(labels)
    one: M = np.eye(len(points))
    return {
        "rank_centroid": reference,
        "uniform_rank": _weights(interpolation_mix(points), block.levels),
        "cost_centroid": _weights(
            interpolation_mix(points, by_cost=True, weight_by_success=True),
            block.levels,
        ),
        "max_rate": one[np.argmax(p / cost)],
        "max_p2_per_cost": one[np.argmax(p**2 / cost)],
        "max_p": one[np.argmax(p)],
        "matched_floor": _weights(target, block.levels),
        "paired_1": paired_margin(p, cost, reference, residuals, 1.0),
        "paired_1.645": paired_margin(p, cost, reference, residuals, 1.645),
    }


def evaluate(catalog: Catalog, data: Path, seed: int) -> Iterator[Result]:
    rng: Generator = default_rng(seed)
    rounds: int = 20
    for block in _ladders(catalog, data):
        n: int = len(block.outcomes)
        width: int = len(block.levels)
        units, cluster = np.unique(block.labels, return_inverse=True)
        predictions: defaultdict[str, M] = defaultdict(
            lambda count=n: np.zeros((count, 2))
        )
        frequencies: defaultdict[str, M] = defaultdict(
            lambda size=width: np.zeros(size)
        )
        for _ in range(rounds):
            for fold in np.array_split(rng.permutation(units), 5):
                test: NDArray[np.bool_] = np.isin(block.labels, fold)
                for policy, w in _recipes(block, ~test).items():
                    predictions[policy][test] += (
                        np.einsum("i,tij->tj", w, block.outcomes[test]) / rounds
                    )
                    frequencies[policy] += w * test.mean() / rounds
        # These resamples quantify variation over held-out issue scores;
        # they condition on the learned folds rather than refitting in each draw.
        weights: M = rng.multinomial(
            len(units), np.full(len(units), 1 / len(units)), 4096
        )[:, cluster].astype(float)
        weights /= weights.sum(axis=1, keepdims=True)
        base: M = predictions["rank_centroid"]
        bp, bc = base.mean(axis=0)
        base_resampled: M = weights @ base
        for policy, matrix in predictions.items():
            p, c = matrix.mean(axis=0)
            resampled: M = weights @ matrix
            lo, hi = np.quantile(resampled[:, 0] - base_resampled[:, 0], [0.025, 0.975])
            lower, upper = np.quantile(
                resampled[:, 0]
                * base_resampled[:, 1]
                / (resampled[:, 1] * base_resampled[:, 0])
                - 1,
                [0.025, 0.975],
            )
            yield {
                "panel": block.panel,
                "model": block.model,
                "issues": n,
                "clusters": len(units),
                "policy": policy,
                "heldout_p": p,
                "heldout_usd": c,
                "passes_per_usd": p / c,
                "delta_p": p - bp,
                "delta_p_lo": lo,
                "delta_p_hi": hi,
                "rate_gain": p * bc / (c * bp) - 1,
                "rate_gain_lo": lower,
                "rate_gain_hi": upper,
                "mean_shares": json.dumps(
                    {
                        label: round(float(x), 6)
                        for label, x in zip(
                            block.levels, frequencies[policy], strict=True
                        )
                        if x > 1e-6
                    },
                    sort_keys=True,
                ),
            }
