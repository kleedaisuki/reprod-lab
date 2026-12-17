"""Deploy a board-derived contract on a different population of infinite work.

Evaluate the selected actions at the held-out rates without choosing them again.
Each curve is integrated exactly between the *training* switches. Negative
outcomes are kept when a training decision proves uneconomic on new jobs.
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Iterator, Sequence
from dataclasses import dataclass
from itertools import combinations
from math import fsum
from pathlib import Path
from typing import Any

import numpy as np
from numpy.random import Generator, default_rng
from numpy.typing import NDArray

from reprod_lab.capacity import Action
from reprod_lab.catalog import Catalog
from reprod_lab.frontier import Mix, Point, interpolation_mix
from reprod_lab.metering import Scenario, price_actions
from reprod_lab.saturation import Shortcuts, Spectrum
from reprod_lab.simulation.replay import (
    FIXED_PLANS,
    TIME,
    WINDOW,
    K,
    N,
    Samples,
    _trace,
)
from reprod_lab.study import work as saturated_work
from reprod_lab.study.centroid import Ladder, _ladders
from reprod_lab.study.records import Product

type A = NDArray[np.float64]
type Mask = NDArray[np.bool_]
type Result = dict[str, Any]


@dataclass(frozen=True)
class Market:
    label: str
    source: str
    levels: tuple[str, ...]
    units: tuple[str, ...]
    outcomes: A  # task x action x (p, fractions of each budget)
    ladder: bool

    def offers(self, sample: Mask) -> dict[str, Action]:
        means: A = self.outcomes[sample].mean(axis=0)
        return {
            name: Action(
                name,
                float(means[i, 0]),
                {str(j): float(x) for j, x in enumerate(means[i, 1:]) if x > 0},
            )
            for i, name in enumerate(self.levels)
        }


def _markets(catalog: Catalog, data: Path) -> Iterator[Market]:
    ladder: Ladder
    for ladder in _ladders(catalog, data):
        yield Market(
            ladder.model,
            ladder.panel,
            ladder.levels,
            ladder.labels,
            ladder.outcomes,
            True,
        )
    unit: Scenario = Scenario(windows=1, agent_hours=1, review_hours=1)
    logs: Samples = Samples.load(data / "observations")
    for plan, quotes in sorted(price_actions(catalog, "native", unit).items()):
        examples: list[A] = []
        labels: list[str] = []
        for q in quotes:
            key: str = q.obs.source_id
            audit: dict[str, str] = logs.status[key]
            if audit["missing_usage"] != "0" or audit["linked_durations"] != str(N * K):
                continue
            t: A | None = _trace(catalog, q, logs.records[key], unit, fill=False)
            if t is not None:
                t[..., WINDOW] /= 168 / 5
                labels.append(q.action.label)
                examples.append(t[:, :, :TIME].mean(axis=1))
        if examples:
            yield Market(
                plan,
                "native",
                tuple(labels),
                logs.ids,
                np.stack(examples, axis=1),
                False,
            )


@dataclass(frozen=True)
class Interval:
    low: float
    high: float
    shares: dict[str, float]


def _policies(f: Spectrum, ladder: bool) -> Iterator[tuple[str, list[Interval]]]:
    options: dict[str, Action] = f.curve.actions
    points: list[Point] = [
        Point(a.label, a.p, max(a.use.values())) for a in options.values()
    ]
    shortcuts: Shortcuts = f.shortcuts()
    policies: dict[str, list[Interval]] = {}
    for name, p in (
        ("cheapest", min(points, key=lambda x: (x.cost, -x.p))),
        ("highest_pass", max(points, key=lambda x: (x.p, -x.cost))),
        ("highest_rate", max(points, key=lambda x: (x.rate, x.p))),
    ):
        policies[name] = [Interval(0, p.p, {p.label: 1.0})]
    if ladder:
        center: Mix = interpolation_mix(points, weight_by_success=True)
        policies["effort_centroid"] = [Interval(0, center.p, center.shares)]
    for name, subset in (
        ("one", (shortcuts.best,)),
        ("two", shortcuts.pair),
        ("all", f.curve.knots),
    ):
        intervals: list[Interval] = []
        previous: Point | None = None
        lower: float = 0.0
        for point in subset:
            higher: float = (
                (previous.rate - point.rate) / (1 / previous.cost - 1 / point.cost)
                if previous
                else point.p
            )
            if previous is not None:
                intervals.append(
                    Interval(lower, higher, f.curve.recipes[previous.label])
                )
                lower = higher
            previous = point
        if previous is not None:
            intervals.append(
                Interval(lower, previous.p, f.curve.recipes[previous.label])
            )
        policies[name] = intervals
    yield from policies.items()


def _evaluate(
    segments: Sequence[Interval], quotes: dict[str, Action]
) -> tuple[float, float, float]:
    """Twice the uniform integral of S-tN; plus realized net at loss 0 and 1."""
    value: float = 0
    free: float = 0
    costly: float = 0
    for s in segments:
        uses: defaultdict[str, float] = defaultdict(float)
        for label, w in s.shares.items():
            for r, cost in quotes[label].use.items():
                uses[r] += w * cost
        p: float = fsum(quotes[k].p * v for k, v in s.shares.items())
        n: float = 1 / max(uses.values())
        value += n * (s.high - s.low) * (2 * p - s.low - s.high)
        if s.low == 0 and s.high > 0:
            free = n * p
        if s.low <= 0.5 < s.high:
            costly = n * (2 * p - 1)
    return value, free, costly


def run(catalog: Catalog, data: Path, seed: int) -> Iterator[Result]:
    """Each test market repeats its own unseen tasks, not the training blend."""
    rounds: int = 24
    for market in _markets(catalog, data):
        rng: Generator = default_rng([seed, 12])
        groups: NDArray[np.str_] = np.unique(market.units)
        history: defaultdict[str, list[tuple[float, ...]]] = defaultdict(list)
        for _ in range(rounds):
            for example in np.array_split(rng.permutation(groups), 2):
                mask: Mask = np.isin(market.units, example)
                train: dict[str, Action] = market.offers(~mask)
                test: dict[str, Action] = market.offers(mask)
                estimated: Spectrum = Spectrum.of(train.values())
                upper: Spectrum = Spectrum.of(test.values())
                for method, segments in _policies(estimated, market.ladder):
                    forecast: float = _evaluate(segments, train)[0]
                    target, free, costly = _evaluate(segments, test)
                    history[method].append(
                        (forecast, target, free, costly, upper.index)
                    )
        for method, record in history.items():
            stats: A = np.array(record)
            mean: A = stats.mean(axis=0)
            benchmark: A = np.array(history["all"])
            yield {
                "panel": market.source,
                "object": market.label,
                "unit": "per_recorded_usd"
                if market.ladder
                else "per_subscription_week",
                "actions": len(market.levels),
                "groups": len(groups),
                "splits": len(record),
                "rule": method,
                "fitted_index": mean[0],
                "deployed_index": mean[1],
                "net_at_zero": mean[2],
                "net_at_one": mean[3],
                "test_oracle_index": mean[4],
                "retained_vs_oracle": mean[1] / mean[4] if mean[4] else None,
                "full_minus_rule": float(benchmark[:, 1].mean() - mean[1]),
                "full_better_splits": int(np.sum(benchmark[:, 1] > stats[:, 1] + 1e-8)),
                "rule_better_splits": int(np.sum(stats[:, 1] > benchmark[:, 1] + 1e-8)),
            }


def transfer(book: Sequence[Product]) -> Iterator[Result]:
    """Same task IDs and exact model/effort overlap. Separate menu, grade, and billing."""
    tables: dict[tuple[str, str], Spectrum] = {
        (p.panel, p.plan): p.spectrum for p in book
    }
    for (panel, name), source in tables.items():
        if panel != "terminal":
            continue
        for target in ("native", "vals"):
            end: Spectrum | None = tables.get((target, name))
            if end is None:
                continue
            a: dict[str, Action] = source.curve.actions
            b: dict[str, Action] = end.curve.actions
            labels: list[str] = sorted(a.keys() & b.keys())
            if not labels:
                continue
            left: Spectrum = Spectrum.of(a[k] for k in labels)
            right: Spectrum = Spectrum.of(b[k] for k in labels)
            grade: Spectrum = Spectrum.of(Action(k, b[k].p, a[k].use) for k in labels)
            charge: Spectrum = Spectrum.of(Action(k, a[k].p, b[k].use) for k in labels)
            for rule, intervals in _policies(left, False):
                deployed, _, _ = _evaluate(intervals, b)
                yield {
                    "plan": name,
                    "from": panel,
                    "to": target,
                    "rule": rule,
                    "source_n": len(a),
                    "target_n": len(b),
                    "common_n": len(labels),
                    "source_full": source.index,
                    "source_shared": left.index,
                    "target_shared": right.index,
                    "target_full": end.index,
                    "grade_effect": (
                        (grade.index - left.index) + (right.index - charge.index)
                    )
                    / 2,
                    "charge_effect": (
                        (charge.index - left.index) + (right.index - grade.index)
                    )
                    / 2,
                    "source_forecast": _evaluate(intervals, a)[0],
                    "deployed_in_target": deployed,
                    "retained_vs_target": deployed / right.index
                    if right.index
                    else None,
                }


def _resampled(m: Market, mass: A) -> A:
    """Re-estimate an entire menu in each task bootstrap; only scalar meters here."""
    data: A = mass @ m.outcomes.reshape(N, -1)
    sample: A = data.reshape(len(mass), len(m.levels), -1)
    costs: A = sample[:, :, 1:].max(axis=2)
    if not ((sample[:, :, 1:] == costs[:, :, None]).all(axis=1)).any(axis=1).all():
        raise ValueError(f"{m.label}: resampling needs a common binding meter")
    outputs: A = np.empty((len(mass), 4))
    for i in range(len(mass)):
        menu: Spectrum = Spectrum.of(
            Action(name, float(sample[i, j, 0]), {"shared": float(costs[i, j])})
            for j, name in enumerate(m.levels)
        )
        outputs[i] = [menu.raw, menu.shortcuts().one, menu.index, menu.at(1).net]
    return outputs


def empirical(
    catalog: Catalog, data: Path, seed: int
) -> tuple[list[Result], list[Result]]:
    """Account for task value, then resample the four primary plan comparisons.

    All compared plans face one unchanged difficulty ruler. Construct it from
    audited configurations disjoint from the complete billable menus.
    """
    markets: list[Market] = [m for m in _markets(catalog, data) if not m.ladder]
    identifiers: dict[str, str] = {
        o.name: o.source_id for o in catalog.observations["native"]
    }
    occupied: set[str] = {identifiers[l] for m in markets for l in m.levels}
    external: saturated_work.Panel = saturated_work._read(data, native=True)
    assert external.hours is not None
    others: Mask = np.array([k not in occupied for k in external.keys])
    difficulty: A = (
        1
        - saturated_work._equal_family_mass(external.family[others])
        @ external.rates[others]
    )
    uniform: A = np.full((1, N), 1 / N)
    rank: A = saturated_work._rank_weight(difficulty, uniform)[0]
    rng: Generator = default_rng([seed, 13])
    mass: A = np.vstack([uniform, rng.multinomial(N, uniform[0], size=4096) / N])
    samples: dict[str, A] = {}
    rows: list[Result] = []
    for market in markets:
        if not np.array_equal(external.clusters, market.units):
            raise ValueError(f"Inconsistent task order in {market.label}")
        rates: A = market.outcomes[:, :, 0]
        p: A = rates.mean(axis=0)
        n: A = 1 / market.outcomes[:, :, 1:].mean(axis=0).max(axis=1)
        work: A = external.hours @ rates / N
        h: A = rank @ rates / N
        for rule, guess in (
            ("count", p),
            ("quadratic", p**2),
            ("rank_0.6", p * (0.4 + 0.6 * p)),
            ("measured_rank", h),
            ("measured_hours", work / float(external.hours.mean())),
        ):
            j: int = int(np.argmax(n * guess))
            rows.append(
                {
                    "plan": market.label,
                    "actions": len(p),
                    "reference_configs": int(others.sum()),
                    "reference_families": len(np.unique(external.family[others])),
                    "rule": rule,
                    "chosen": market.levels[j],
                    "score": n[j] * guess[j],
                    "raw_passes": n[j] * p[j],
                    "rank_credit": n[j] * h[j],
                    "reference_hours": n[j] * work[j],
                    "rank_retained": n[j] * h[j] / np.max(n * h),
                    "hours_retained": n[j] * work[j] / np.max(n * work),
                }
            )
        if market.label in FIXED_PLANS:
            samples[market.label] = _resampled(market, mass)
    comparisons: list[Result] = []
    for j, key in enumerate(("raw", "one_mode", "index", "net_at_one")):
        for left, right in [
            *((l, "") for l in FIXED_PLANS),
            *combinations(FIXED_PLANS, 2),
        ]:
            values: A = samples[left][:, j].copy()
            if right:
                values -= samples[right][:, j]
            low, mid, high = np.quantile(values[1:], [0.025, 0.5, 0.975])
            comparisons.append(
                {
                    "measure": key,
                    "plan": left,
                    "subtract": right,
                    "runs": len(values) - 1,
                    "full_data": values[0],
                    "q025": low,
                    "q50": mid,
                    "q975": high,
                    "positive_fraction": float(np.mean(values[1:] > 0))
                    if right
                    else None,
                }
            )
    return rows, comparisons
