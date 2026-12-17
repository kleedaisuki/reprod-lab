"""What can a leaderboard pass rate tell us about the work a pass represents?

The target is normalized reference workload per start, before dealing with
the meter. Sweep the same score/cost ratios at any saturated budget. See
docs/theory/saturated-work.md for the rank identity and the assumptions on retries.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Iterator
from dataclasses import dataclass
from itertools import combinations
from math import expm1, sqrt
from pathlib import Path
from typing import Any

import numpy as np
from numpy.random import Generator, default_rng
from numpy.typing import NDArray
from scipy.optimize import OptimizeResult, minimize_scalar

from reprod_lab.catalog import rows

type A = NDArray[np.float64]
type Mask = NDArray[np.bool_]


def difficulty_credit(p: float, d: float) -> float:
    """Credit under twice the task difficulty percentile; d is rank separation."""
    return p - d * p * (1 - p)


def repeat_concentration(p: float, pass_at_two: float) -> float | None:
    """Estimate latent heterogeneity with an independent-attempt model.

    Clip moment estimates to the model's parameter space. Exact 0 or 1
    has no information about normalized heterogeneity.
    """
    if not 0 < p < 1:
        return None
    return min(1.0, max(0.0, 1 - (pass_at_two - p) / (p * (1 - p))))


def _family(label: str) -> str:
    name: str = label.lower().split()[0].split("-")[0]
    if name.startswith("qwen"):
        return "qwen"
    if name == "ember":
        return "muse"
    return name


@dataclass(frozen=True)
class Panel:
    name: str
    keys: tuple[str, ...]
    family: NDArray[np.str_]
    clusters: NDArray[np.str_]
    rates: A
    attempts: A
    hours: A | None

    @property
    def weights(self) -> A:
        return _equal_family_mass(self.family)

    @property
    def p(self) -> A:
        return self.rates.mean(axis=1)

    @property
    def pass_at_two(self) -> A:
        # Sampling two distinct recorded runs, averaged over the same tasks.
        extra: A = (self.rates * (1 - self.rates)).mean(axis=1)
        return self.p + extra * self.attempts / (self.attempts - 1)


def _equal_family_mass(family: NDArray[np.str_]) -> A:
    counts: Counter[str] = Counter(family.tolist())
    return np.array([1 / (len(counts) * counts[f]) for f in family])


def _read(data: Path, *, native: bool) -> Panel:
    ledger: dict[str, str] = {}
    hours: dict[str, float] = {}
    keys: dict[str, str] = {}
    if native:
        for record in rows(data / "observations/expert_hours.csv"):
            hours[record["id"]] = float(record["hours"])
            ledger[record["id"]] = record["id"]
        keys = {
            record["observation_id"]: record["model"]
            for record in rows(data / "observations/native_audit.csv")
            if record["matched"] == "1"
        }
    config: str = "observation_id" if native else "agent_config_id"
    task: str = "id" if native else "task_id"
    trial: str = "trial_id" if native else "trial"
    reward: str = "reward" if native else "success"
    path: Path = data / (
        "observations/native_trials.csv" if native else "benchmarks/trials.csv"
    )
    outcomes: dict[tuple[str, str, str], int] = {}
    for r in rows(path):
        if native and r[config] not in keys:
            continue
        if not native:
            keys[r[config]] = r["model"]
            ledger[r[task]] = r["repo"]
        key: tuple[str, str, str] = r[config], r[task], r[trial]
        if key in outcomes or r[reward] not in ("0", "1"):
            raise ValueError(f"{path}: expected a unique binary grade for {key}")
        outcomes[key] = int(r[reward])
    models: dict[str, int] = {m: i for i, m in enumerate(sorted(keys))}
    tasks: dict[str, int] = {t: j for j, t in enumerate(sorted(ledger))}
    hits: A = np.zeros((len(models), len(tasks)))
    counts: A = np.zeros_like(hits)
    for (model, item, _), y in outcomes.items():
        i, j = models[model], tasks[item]
        hits[i, j] += y
        counts[i, j] += 1
    if np.any(counts < 2) or np.any(counts != counts[:, :1]):
        raise ValueError(f"{path}: need a complete repeated panel per configuration")
    return Panel(
        "native" if native else "rebench",
        tuple(models),
        np.array([_family(keys[m]) for m in models]),
        np.array([ledger[t] for t in tasks]),
        hits / counts,
        counts[:, 0],
        np.array([hours[t] for t in tasks]) if native else None,
    )


def _rank_weight(difficulty: A, probabilities: A) -> A:
    """Twice the mid-distribution rank under a batch of task populations.

    With no ties, normalized ranks are (1, 3, ..., 2n-1)/n. Tasks in a
    bootstrap sample can repeat or be absent; all copies have the same rank.
    """
    # The input is an average of finite-grid fractions. Remove roundoff
    # between algebraically identical sums before evaluating tie groups.
    levels: A = np.round(difficulty, 12)
    order: A = np.sign(levels[None, :] - levels[:, None])
    return 1 + probabilities @ order


def _target(board: Panel, kind: str, include: Mask, probabilities: A) -> A:
    if kind in ("hours", "cap_12h"):
        assert board.hours is not None
        values: A = board.hours if kind == "hours" else np.minimum(board.hours, 12)
        weighted: A = probabilities * values
    else:
        source: A = board.weights * include
        difficulty: A = 1 - (source / source.sum()) @ board.rates
        if kind == "rank":
            weighted = probabilities * _rank_weight(difficulty, probabilities)
        elif kind == "peer_misses":
            weighted = probabilities * difficulty
        else:
            raise ValueError(kind)
    return (weighted / weighted.sum(axis=1, keepdims=True)) @ board.rates.T


def _outside(board: Panel, kind: str, populations: A, keep: Mask) -> A:
    """Test targets use only the retained reference families other than their own."""
    result: A = np.zeros((len(populations), len(board.keys)))
    for f in np.unique(board.family[keep]):
        held: Mask = board.family == f
        result[:, held] = _target(board, kind, keep & ~held, populations)[:, held]
    return result


def _fit(p: A, y: A, weights: A) -> A:
    """Fit the single curvature parameter by family-balanced least squares."""
    x: A = p * (1 - p)
    return ((x * (p - y)) @ weights) / ((x * x) @ weights)


def _cluster_draws(board: Panel, seed: int, n: int = 1024) -> A:
    labels, index = np.unique(board.clusters, return_inverse=True)
    rng: Generator = default_rng(seed)
    bins: A = rng.multinomial(
        len(labels), np.full(len(labels), 1 / len(labels)), size=n
    )[:, index].astype(float)
    return bins / bins.sum(axis=1, keepdims=True)


def _repeat(board: Panel) -> A:
    values: list[float | None] = [
        repeat_concentration(float(p), float(second))
        for p, second in zip(board.p, board.pass_at_two, strict=True)
    ]
    return np.asarray(values, dtype=float)


def _pool(v: A, family: NDArray[np.str_], include: Mask) -> float:
    usable: Mask = np.isfinite(v) & include
    return sqrt(
        float(
            np.mean(
                [v[usable & (family == f)].mean() for f in np.unique(family[usable])]
            )
        )
    )


def _holdout(board: Panel, kind: str, keep: Mask) -> tuple[dict[str, A], dict[str, A]]:
    """Train without the held family or pair, with a second exclusion for peer ranks."""
    p: A = board.p
    x: A = p * (1 - p)
    v: A = _repeat(board)
    weights: A = board.weights * keep
    uniform: A = np.full((1, board.rates.shape[1]), 1 / board.rates.shape[1])
    y: A = _outside(board, kind, uniform, keep)[0]
    curves: dict[str, A] = {
        "p": np.zeros_like(p),
        "p_squared": np.ones_like(p),
        "half": np.full_like(p, 0.5),
        "two_thirds": np.full_like(p, 2 / 3),
        "three_fifths": np.full_like(p, 0.6),
        "four_fifths": np.full_like(p, 0.8),
        "three_quarters": np.full_like(p, 0.75),
        "own_repeat": np.sqrt(v),
        "pooled_repeat": np.full_like(p, _pool(v, board.family, keep)),
        "fitted": np.full_like(p, float(_fit(p, y, weights))),
    }

    def loss(power: float) -> float:
        return float(weights @ (p**power - y) ** 2)

    fit: OptimizeResult = minimize_scalar(loss, bounds=(0.05, 5.0), method="bounded")
    predictions: dict[str, A] = {
        key: p - np.nan_to_num(d) * x for key, d in curves.items()
    }
    for key, z in (("scaled_p", p), ("scaled_p_squared", p * p)):
        predictions[key] = z * (weights @ (z * y)) / (weights @ (z * z))
    predictions["fitted_power"] = p**fit.x
    predictions["power_1.5"] = p**1.5
    return predictions, curves


def _predict(board: Panel, kind: str) -> tuple[dict[str, A], dict[str, A]]:
    predictions: dict[str, A] = {}
    curves: dict[str, A] = {}
    for f in np.unique(board.family):
        test: Mask = board.family == f
        fitted, params = _holdout(board, kind, ~test)
        for key, values in fitted.items():
            predictions.setdefault(key, np.zeros_like(values))[test] = values[test]
        for key, values in params.items():
            curves.setdefault(key, np.zeros_like(values))[test] = values[test]
    return predictions, curves


def _switch_error(board: Panel, kind: str) -> dict[str, dict[str, float | int]]:
    """Every pair shares exactly the same task weights, set by other families."""
    dist: A = np.full((1, board.rates.shape[1]), 1 / board.rates.shape[1])
    losses: dict[tuple[str, str], list[float]] = {}
    counts: Counter[str] = Counter()
    for first, second in combinations(np.unique(board.family), 2):
        a: Mask = board.family == first
        b: Mask = board.family == second
        keep: Mask = ~(a | b)
        y: A = _target(board, kind, keep, dist)[0]
        fitted, _ = _holdout(board, kind, keep)
        for label, valid in (("positive", y > 0), ("p25", (y > 0) & (board.p >= 0.25))):
            i, j = np.nonzero((a & valid)[:, None] & (b & valid)[None, :])
            if not len(i):
                continue
            counts[label] += len(i)
            for key, values in fitted.items():
                # A pair's break-even debit ratio is y_i / y_j; the numerator
                # and denominator have the same baseline even across families.
                ratio: A = (values[i] * y[j]) / (values[j] * y[i])
                losses.setdefault((key, label), []).append(
                    float(np.abs(np.log(ratio)).mean())
                )
    result: dict[str, dict[str, float | int]] = {}
    for (name, subset), values in losses.items():
        metrics: dict[str, float | int] = result.setdefault(name, {})
        metrics[subset + "_pairs"] = counts[subset]
        metrics[subset + "_break_even_factor_minus_one"] = expm1(float(np.mean(values)))
    return result


def run(data: Path, seed: int) -> Iterator[dict[str, Any]]:
    """Emit family-held-out errors in normalized credit and break-even ratios."""
    for native in (True, False):
        board: Panel = _read(data, native=native)
        p: A = board.p
        dist: A = np.full((1, board.rates.shape[1]), 1 / board.rates.shape[1])
        samples: A = _cluster_draws(board, seed)
        keep: Mask = np.ones(len(p), dtype=bool)
        weights: A = board.weights
        top: Mask = p >= 0.5
        top_weights: A = _equal_family_mass(board.family[top])
        pooled_d: float = _pool(_repeat(board), board.family, keep)
        boot_p: A = samples @ board.rates.T
        for kind in (
            ("rank", "peer_misses", "hours", "cap_12h")
            if native
            else ("rank", "peer_misses")
        ):
            truth: A = _outside(board, kind, dist, keep)[0]
            slope: float = float(_fit(p, truth, weights))
            bootstrap: A = _fit(boot_p, _outside(board, kind, samples, keep), weights)
            lo, hi = np.quantile(bootstrap, [0.025, 0.975])
            predictions, curves = _predict(board, kind)
            errors: dict[str, dict[str, float | int]] = _switch_error(board, kind)
            for name, pred in predictions.items():
                diff: A = pred - truth
                d: A | None = curves.get(name)
                yield {
                    "panel": board.name,
                    "target": kind,
                    "rule": name,
                    "families": len(np.unique(board.family)),
                    "configs": len(board.keys),
                    "tasks": board.rates.shape[1],
                    "clusters": len(np.unique(board.clusters)),
                    "fit_d": slope,
                    "fit_d_boot_low": lo,
                    "fit_d_boot_high": hi,
                    "pooled_d": pooled_d,
                    "rule_d_min": np.nanmin(d) if d is not None else None,
                    "rule_d_max": np.nanmax(d) if d is not None else None,
                    "mae_pp": 100 * (weights @ abs(diff)),
                    "rmse_pp": 100 * sqrt(float(weights @ (diff * diff))),
                    "p50_configs": int(top.sum()),
                    "p50_mae_pp": 100 * (top_weights @ abs(diff[top])),
                    "p50_bias_pp": 100 * (top_weights @ diff[top]),
                    **errors[name],
                }
