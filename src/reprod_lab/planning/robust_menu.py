"""Choose a single model menu before learning the mix of benchmark panels.

Each panel must have a common limiting pool. Once its identity and the price
of failure are known, switch between the selected groups and effort settings.
See docs/planning/robust-menu.md for the decision criterion and the optimality argument.
"""

from __future__ import annotations

import json
from collections import defaultdict
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import asdict, dataclass
from itertools import pairwise
from math import fsum, isclose
from pathlib import Path
from typing import Any

import numpy as np
from numpy.typing import NDArray

from reprod_lab.capacity import Action, single_pool
from reprod_lab.catalog import rows
from reprod_lab.frontier import Point, hull
from reprod_lab.market.ledger import encode, write
from reprod_lab.saturation import Spectrum

type Vector = NDArray[np.float64]
type Flags = NDArray[np.bool_]
type Indices = NDArray[np.intp]
type Record = dict[str, Any]
type Row = Mapping[str, Any]
DEFAULT_PANELS: tuple[str, ...] = ("terminal", "science", "documents", "automation")
_TOL: float = 1e-12


class _Unsupported(ValueError):
    """A requested panel set lacks a comparable positive common-pool reference."""


def _group(r: Row, group_by: str) -> str:
    value: str = r[group_by]
    if group_by != "model" and value.casefold() in ("", "unknown"):
        # Unclassified suppliers are not a single provider.
        return "Unclassified: " + r["model"]
    return value


@dataclass(frozen=True, slots=True)
class Result:
    channel: str
    plan: str
    metric: str
    group_by: str
    k: int
    missing: str
    aggregation: str
    baseline: float
    chance: bool
    anchors: dict[str, float]
    panels: tuple[str, ...]
    selected: tuple[str, ...]
    score: float
    mean: float
    lower: dict[str, float]
    upper: dict[str, float]
    adversary: dict[str, float]
    retained: dict[str, float]
    selected_spi: dict[str, float]
    full_spi: dict[str, float]
    unmeasured: dict[str, tuple[str, ...]]
    routes: dict[str, tuple[str, ...]]
    eligible: int
    candidates: int
    states: int
    greedy_score: float
    greedy_selected: tuple[str, ...]

    def record(self) -> Record:
        return asdict(self)


@dataclass(frozen=True, slots=True)
class _Mix:
    """Linear minimization over a box intersected with the probability simplex."""

    lower: Vector
    upper: Vector
    aggregation: str

    @classmethod
    def make(
        cls,
        panels: Sequence[str],
        lower: Mapping[str, float] | None,
        upper: Mapping[str, float] | None,
        aggregation: str,
    ) -> _Mix:
        if aggregation not in ("mean", "balanced"):
            raise ValueError(
                "Use mean (time mix) or balanced (reference-production mix)"
            )
        lo: Mapping[str, float] = lower or {}
        hi: Mapping[str, float] = upper or {}
        unknown: set[str] = (set(lo) | set(hi)) - set(panels)
        if unknown:
            raise ValueError(f"Unknown weight panels: {sorted(unknown)}")
        a: Vector = np.array([lo.get(k, 0) for k in panels], dtype=float)
        b: Vector = np.array([hi.get(k, 1) for k in panels], dtype=float)
        if (
            not np.all((0 <= a) & (a <= b) & (b <= 1))
            or fsum(a) > 1 + _TOL
            or fsum(b) < 1 - _TOL
        ):
            raise ValueError(
                "Panel weights must allow a sum of one and satisfy 0 <= lower <= upper <= 1"
            )
        return cls(a, b, aggregation)

    def witness(self, values: Vector) -> Vector:
        return self._weights(values[None, :])[0]

    def _weights(self, values: Vector) -> Vector:
        if np.array_equal(self.lower, self.upper):
            return np.broadcast_to(self.lower, values.shape)
        # The lowest-retention panel gets first claim on unassigned mass.
        order: Indices = np.argsort(values, axis=1, kind="stable")
        slack: Vector = (self.upper - self.lower)[order]
        spent: Vector = slack.cumsum(axis=1) - slack
        extra: Vector = np.clip(1.0 - fsum(self.lower) - spent, 0.0, slack)
        weights: Vector = np.empty_like(values)
        np.put_along_axis(weights, order, extra, axis=1)
        return weights + self.lower

    def scores(self, values: Vector) -> Vector:
        if np.all(self.upper == 1) and not self.lower.any():
            return values.min(axis=1)
        weights: Vector = self._weights(values)
        if self.aggregation == "mean":
            return (values * weights).sum(axis=1)
        # A required but unserved panel costs infinite reference time.
        # Ignore a zero weight even if the corresponding retention is zero.
        time: Vector = np.divide(
            weights, values, where=values > 0, out=np.where(weights > 0, np.inf, 0.0)
        )
        return 1 / time.sum(axis=1)


@dataclass(frozen=True, slots=True)
class _Grid:
    full: float
    anchor: float
    offers: dict[str, tuple[Point, ...]]
    dominates: Flags

    def support(self, names: tuple[str, ...]) -> Vector:
        """Integrate only surviving groups, preserving the original denominator."""
        baseline: float = self.anchor
        active: list[Point] = [
            p for name in names for p in self.offers.get(name, ()) if p.p > baseline
        ]
        if not active:
            return np.zeros((len(names), 1))
        hit: Vector = np.array([p.p for p in active])
        volume: Vector = np.array([1 / p.cost for p in active])
        left: Indices
        right: Indices
        left, right = np.nonzero(volume[:, None] > volume)
        rate: Vector = volume * hit
        switch: Vector = (rate[left] - rate[right]) / (volume[left] - volume[right])
        switch = switch[
            (switch > baseline) & (switch < np.minimum(hit[left], hit[right]))
        ]
        t: Vector = np.unique(np.concatenate(([baseline, 1.0], hit, switch)))
        # Twice the trapezoidal area; on the anchored index divide by (1-b)^2.
        width: Vector = (np.r_[t[1:], 1.0] - np.r_[baseline, t[:-1]]) / (
            1 - baseline
        ) ** 2
        return _values(self.offers, names, t) * (width / self.full)


def _values(
    offers: dict[str, tuple[Point, ...]], groups: tuple[str, ...], t: Vector
) -> Vector:
    table: Vector = np.zeros((len(groups), len(t)))
    for i, group in enumerate(groups):
        for point in offers.get(group, ()):
            np.maximum(table[i], (point.p - t) / point.cost, out=table[i])
    return table


def _grid(
    panel: str, data: list[Row], group_by: str, groups: tuple[str, ...], baseline: float
) -> _Grid:
    """Integrate all possible menus exactly on a common event partition."""
    grouped: defaultdict[str, list[Point]] = defaultdict(list)
    actions: list[Action] = []
    for r in data:
        name: str = _group(r, group_by)
        label: str = f"{r['model']} / {r['effort']} ({r['harness']})"
        use: Mapping[str, float] = (
            json.loads(r["use"]) if isinstance(r["use"], str) else r["use"]
        )
        if not isinstance(use, Mapping) or not all(
            isinstance(v, (int, float)) for v in use.values()
        ):
            raise ValueError(f"{panel} / {label}: expected numeric resource fractions")
        action: Action = Action(label, float(r["p"]), use)
        actions.append(action)
        price: float = max(use.values())
        if not isclose(
            price, float(r.get("weekly_share_per_start", price)), rel_tol=1e-9
        ):
            raise ValueError(f"{panel} / {label}: inconsistent charge and weekly share")
        grouped[name].append(Point(label, action.p, price))
    if not single_pool(actions):
        raise _Unsupported(
            f"{panel}: this menu uses multiple binding pools; use the joint-resource optimizer"
        )
    # Removing a mode dominated by a mix WITHIN its own group is safe.
    # A mode hidden by another group's envelope may matter in a smaller menu.
    offers: dict[str, tuple[Point, ...]] = {g: hull(v) for g, v in grouped.items()}

    full: float = Spectrum.of(actions).moment(baseline=baseline)
    if not full:
        raise _Unsupported(
            f"{panel}: full menu SPI is zero at baseline {baseline}; retention is undefined"
        )
    # To certify A >= B check the knots of A alone: A-B is concave
    # between two of them. A union of within-group knots works for all
    # comparisons. Reserve cross-group intersections for exact integration.
    knots: set[float] = {baseline, 1.0}
    for chain in offers.values():
        knots.add(chain[-1].p)
        for a, b in pairwise(chain):
            knots.add((a.rate - b.rate) / (1 / a.cost - 1 / b.cost))
    t: Vector = np.array(sorted(v for v in knots if v >= baseline))
    table: Vector = _values(offers, groups, t)
    dominates: Flags = np.stack([np.all(row >= table, axis=1) for row in table])
    return _Grid(full, baseline, offers, dominates)


def _chance(panel: str, data: list[Row]) -> float:
    values: set[float] = {float(r["chance"] or 0.0) for r in data}
    if len(values) != 1 or not 0 <= min(values) < 1:
        raise ValueError(f"{panel}: use a single recorded chance level in [0,1)")
    return values.pop()


@dataclass(frozen=True, slots=True)
class _Events:
    values: Vector
    offsets: Indices

    def retention(self, values: Vector) -> Vector:
        return np.minimum(1.0, np.add.reduceat(values, self.offsets, axis=-1))


@dataclass(frozen=True, slots=True)
class _Problem:
    channel: str
    plan: str
    metric: str
    panels: tuple[str, ...]
    group_by: str
    baseline: float
    chance: bool
    groups: tuple[str, ...]
    grids: tuple[_Grid, ...]
    dominates: Flags

    @classmethod
    def compile(
        cls,
        data: Iterable[Row],
        channel: str,
        plan: str,
        panels: Sequence[str],
        group_by: str,
        metric: str,
        baseline: float,
        chance: bool = False,
    ) -> _Problem:
        if group_by not in ("model", "family", "provider"):
            raise ValueError("Group by model, family or provider")
        if not 0 <= baseline < 1:
            raise ValueError("Use a baseline in [0,1)")
        if chance and baseline:
            raise ValueError(
                "Select either a uniform baseline or panel-specific chance"
            )
        names: tuple[str, ...] = tuple(dict.fromkeys(panels or DEFAULT_PANELS))
        parts: dict[str, list[Row]] = {k: [] for k in names}
        for row in data:
            if (
                row["channel"] == channel
                and row["plan"] == plan
                and row["metric"] == metric
                and row["panel"] in parts
            ):
                parts[row["panel"]].append(row)
        absent: list[str] = [k for k, v in parts.items() if not v]
        if absent:
            raise _Unsupported(
                f"{channel}/{plan}: missing {metric} reference panel(s): {', '.join(absent)}"
            )
        groups: tuple[str, ...] = tuple(
            sorted({_group(r, group_by) for part in parts.values() for r in part})
        )
        if not all(groups):
            raise ValueError(f"{channel}/{plan}: blank {group_by} in selected rows")
        grids: tuple[_Grid, ...] = tuple(
            _grid(t, part, group_by, groups, _chance(t, part) if chance else baseline)
            for t, part in parts.items()
        )
        return cls(
            channel,
            plan,
            metric,
            names,
            group_by,
            baseline,
            chance,
            groups,
            grids,
            np.logical_and.reduce([g.dominates for g in grids]),
        )

    def solve(
        self,
        k: int,
        *,
        missing: str = "available",
        aggregation: str = "mean",
        lower: Mapping[str, float] | None = None,
        upper: Mapping[str, float] | None = None,
        required: Sequence[str] = (),
        excluded: Sequence[str] = (),
    ) -> Result:
        mix: _Mix = _Mix.make(self.panels, lower, upper, aggregation)
        req: set[str] = set(required)
        omit: set[str] = set(excluded)
        unknown: set[str] = (req | omit) - set(self.groups)
        if k < 0 or len(req) > k:
            raise ValueError("Use a nonnegative k large enough for the required groups")
        if unknown:
            raise ValueError(f"Unknown {self.group_by} groups: {sorted(unknown)}")
        if missing not in ("available", "complete"):
            raise ValueError("Missing-data rule must be available or complete")
        eligible: set[str] = set(self.groups) - omit
        if missing == "complete":
            eligible.intersection_update(
                set.intersection(*(set(g.offers) for g in self.grids))
            )
        if not req <= eligible:
            raise ValueError(
                f"Required groups ineligible under current filters: {sorted(req - eligible)}"
            )
        if not eligible and k:
            raise _Unsupported(
                f"No {self.group_by} groups eligible under current filters"
            )
        fixed: tuple[int, ...] = tuple(i for i, g in enumerate(self.groups) if g in req)
        optional: list[int] = [
            i for i, g in enumerate(self.groups) if g in eligible - req
        ]
        # Discard only if one available group alone can replace this group,
        # even after the whole menu has been restricted. Preserve required IDs.
        remaining: list[int] = []
        for i in optional:
            if any(self.dominates[j, i] for j in fixed):
                continue
            if any(
                self.dominates[j, i] and (j < i or not self.dominates[i, j])
                for j in optional
            ):
                continue
            remaining.append(i)
        names: tuple[str, ...] = tuple(self.groups[i] for i in (*fixed, *remaining))
        matrices: list[Vector] = [g.support(names) for g in self.grids]
        offsets: Indices = np.cumsum(
            [0] + [v.shape[1] for v in matrices[:-1]], dtype=np.intp
        )
        events: _Events = _Events(np.concatenate(matrices, axis=1), offsets)
        base: Vector = events.values[: len(req)].max(axis=0, initial=0.0)
        search: _Search = _Search(events, mix, min(k - len(req), len(remaining)), base)
        search.visit((), base, list(range(len(req), len(names))))
        selected: tuple[str, ...] = tuple(
            sorted(req.union(names[i] for i in search.best))
        )
        greedy: tuple[str, ...] = tuple(
            sorted(req.union(names[i] for i in search.greedy))
        )
        y: Vector = events.retention(
            events.values[[names.index(g) for g in selected]].max(axis=0, initial=0.0)
        )

        def mapping(v: Iterable[float]) -> dict[str, float]:
            return {key: float(x) for key, x in zip(self.panels, v, strict=True)}

        gaps: dict[str, tuple[str, ...]] = {}
        routes: dict[str, tuple[str, ...]] = {}
        for p, g in zip(self.panels, self.grids, strict=True):
            gaps[p] = tuple(t for t in selected if t not in g.offers)
            # Subtracting the baseline before taking the hull clips policies
            # whose active price bands lie entirely below the reservation point.
            options: list[Point] = [
                Point(r.label, r.p - g.anchor, r.cost)
                for t in selected
                for r in g.offers.get(t, ())
                if r.p > g.anchor
            ]
            routes[p] = tuple(r.label for r in hull(options)) if options else ()
        return Result(
            channel=self.channel,
            plan=self.plan,
            metric=self.metric,
            group_by=self.group_by,
            k=k,
            missing=missing,
            aggregation=aggregation,
            baseline=self.baseline,
            chance=self.chance,
            anchors=mapping(g.anchor for g in self.grids),
            panels=self.panels,
            selected=selected,
            score=search.score,
            mean=search.mean,
            lower=mapping(mix.lower),
            upper=mapping(mix.upper),
            adversary=mapping(mix.witness(y)),
            retained=mapping(y),
            selected_spi=mapping(
                float(v) * g.full for v, g in zip(y, self.grids, strict=True)
            ),
            full_spi=mapping(g.full for g in self.grids),
            unmeasured=gaps,
            routes=routes,
            eligible=len(eligible),
            candidates=len(names),
            states=search.states,
            greedy_score=search.greedy_score,
            greedy_selected=greedy,
        )


class _Search:
    """Exact cardinality search. Bounds apply to each panel BEFORE minimization."""

    def __init__(self, problem: _Events, mix: _Mix, k: int, base: Vector) -> None:
        self.problem: _Events = problem
        self.mix: _Mix = mix
        self.k: int = k
        self.best: tuple[int, ...] = ()
        self.greedy: tuple[int, ...] = ()
        initial: Vector = problem.retention(base)
        self.score: float = float(mix.scores(initial[None, :])[0])
        self.mean: float = float(initial.mean())
        self.greedy_score: float = self.score
        self.states: int = 1

    def _better(self, score: float, mean: float) -> bool:
        return score > self.score + _TOL or (
            abs(score - self.score) <= _TOL and mean > self.mean + _TOL
        )

    def visit(
        self,
        selected: tuple[int, ...],
        support: Vector,
        candidates: list[int],
        greedy: bool = True,
    ) -> None:
        room: int = self.k - len(selected)
        if room <= 0 or not candidates:
            return
        current: Vector = self.problem.retention(support)
        children: Vector = np.maximum(support, self.problem.values[candidates])
        gains: Vector = self.problem.retention(children)
        scores: Vector = self.mix.scores(gains)
        means: Vector = gains.mean(axis=1)
        self.states += len(candidates)
        order: Indices = np.lexsort((-means, -scores))
        j: int = int(order[0])
        first: tuple[int, ...] = selected + (candidates[j],)
        if self._better(float(scores[j]), float(means[j])):
            self.best = first
            self.score = float(scores[j])
            self.mean = float(means[j])
        if greedy:
            self.greedy = first
            self.greedy_score = float(scores[j])
        if room == 1:
            return
        # Branches own disjoint suffixes. A competing branch can use the
        # best remaining group *at each price* only as an optimistic bound.
        all_remaining: Vector = np.maximum.accumulate(children[order[::-1]], axis=0)[
            ::-1
        ]
        optimistic: Vector = self.problem.retention(all_remaining)
        # Marginal returns to each new group only decrease after more
        # groups enter. Allow a different set of top additions per panel.
        delta: Vector = np.maximum(gains[order] - current, 0.0)
        ranked: list[int] = [candidates[i] for i in order]
        for q, jj in enumerate(order):
            if len(ranked) - q > room:
                tail: Vector = delta[q + 1 :]
                best: Vector = np.partition(tail, 1 - room, axis=0)[1 - room :].sum(
                    axis=0
                )
                optimistic[q] = np.minimum(optimistic[q], gains[jj] + best)
        bounds: Vector = self.mix.scores(optimistic)
        averages: Vector = optimistic.mean(axis=1)
        for q, jj in enumerate(order[:-1]):
            if not np.any(delta[q] > 0):
                continue
            follow: bool = greedy and q == 0
            if follow or self._better(float(bounds[q]), float(averages[q])):
                self.visit(
                    selected + (ranked[q],), children[jj], ranked[q + 1 :], follow
                )


def choose(
    rows_path: Path | Iterable[Row],
    *,
    channel: str = "api",
    plan: str = "API",
    panels: Sequence[str] = DEFAULT_PANELS,
    k: int = 2,
    group_by: str = "model",
    lower: Mapping[str, float] | None = None,
    upper: Mapping[str, float] | None = None,
    missing: str = "available",
    aggregation: str = "mean",
    metric: str = "binary",
    baseline: float = 0.0,
    chance: bool = False,
    required: Sequence[str] = (),
    excluded: Sequence[str] = (),
) -> Result:
    """Maximize worst weighted retention of each panel's own unconstrained SPI.

    The default weight set is the probability simplex. Equal lower and upper
    bounds specify a known mixture. Missing group-panel quotes supply no
    observed option; complete requires each candidate on every requested panel.
    Mean weights index time shares. Balanced weights specify a target bundle
    in reference-production-time units and induce a weighted harmonic mean.
    """
    problem: _Problem = _Problem.compile(
        rows(rows_path) if isinstance(rows_path, Path) else rows_path,
        channel,
        plan,
        panels,
        group_by,
        metric,
        baseline,
        chance,
    )
    return problem.solve(
        k,
        missing=missing,
        aggregation=aggregation,
        lower=lower,
        upper=upper,
        required=required,
        excluded=excluded,
    )


def _emit(
    dst: list[Record],
    detail: list[Record],
    result: Result,
    suite: str,
    uncertainty: str,
) -> None:
    key: Record = {
        "suite": suite,
        "channel": result.channel,
        "plan": result.plan,
        "group_by": result.group_by,
        "metric": result.metric,
        "baseline": result.baseline,
        "chance": int(result.chance),
        "missing": result.missing,
        "aggregation": result.aggregation,
        "weights": uncertainty,
        "k": result.k,
    }
    dst.append(
        {
            **key,
            "selected": encode(result.selected),
            "used": len(result.selected),
            "score": result.score,
            "mean": result.mean,
            "minimum": min(result.retained.values()),
            "greedy_score": result.greedy_score,
            "greedy_selected": encode(result.greedy_selected),
            "eligible": result.eligible,
            "candidates": result.candidates,
            "evaluated": result.states,
            "panels": encode(result.panels),
            "retained": encode(result.retained),
            "adversary": encode(result.adversary),
        }
    )
    for panel in result.panels:
        detail.append(
            {
                **key,
                "panel": panel,
                "anchor": result.anchors[panel],
                "selected": encode(result.selected),
                "full_spi": result.full_spi[panel],
                "selected_spi": result.selected_spi[panel],
                "retention": result.retained[panel],
                "weight_lower": result.lower[panel],
                "weight_upper": result.upper[panel],
                "worst_weight": result.adversary[panel],
                "unmeasured": encode(result.unmeasured[panel]),
                "active_modes": encode(result.routes[panel]),
            }
        )


def run(rows_path: Path, out: Path) -> None:
    """Produce the frozen, cross-panel decision cases; same API as choose()."""
    data: defaultdict[tuple[str, str], list[Row]] = defaultdict(list)
    for row in rows(rows_path):
        if row["metric"] == "binary" and row["channel"] != "retired":
            data[row["channel"], row["plan"]].append(row)
    summaries: list[Record] = []
    detail: list[Record] = []
    coverage: list[Record] = []
    suites: dict[str, tuple[str, ...]] = {
        "aa3": DEFAULT_PANELS[:3],
        "work4": DEFAULT_PANELS,
        "harness6": DEFAULT_PANELS + ("native", "vals"),
        "domain6": DEFAULT_PANELS + ("hle", "critpt"),
        "choice6": DEFAULT_PANELS + ("gpqa", "mmmu"),
    }
    for (channel, plan), block in sorted(data.items()):
        for suite, panels in suites.items():
            if (
                suite != "work4"
                and channel == "subscription"
                and plan
                not in (
                    "ChatGPT Plus",
                    "Google AI Pro",
                    "Claude Pro",
                    "OpenCode Go",
                    "GitHub Copilot Pro+",
                )
            ):
                continue
            for group_by in ("model", "family"):
                settings: tuple[tuple[float, bool], ...] = ((0.0, False),)
                if suite == "work4":
                    settings += ((0.2, False),)
                if suite == "choice6":
                    settings += ((0.0, True),)
                for baseline, chance in settings:
                    key: Record = {
                        "suite": suite,
                        "panels": encode(panels),
                        "channel": channel,
                        "plan": plan,
                        "group_by": group_by,
                        "baseline": baseline,
                        "chance": int(chance),
                    }
                    try:
                        problem: _Problem = _Problem.compile(
                            block,
                            channel,
                            plan,
                            panels,
                            group_by,
                            "binary",
                            baseline,
                            chance,
                        )
                    except _Unsupported as exc:
                        coverage.append(
                            {**key, "status": "unsupported", "reason": str(exc)}
                        )
                        continue
                    shared: set[str] = set.intersection(
                        *(set(g.offers) for g in problem.grids)
                    )
                    coverage.append(
                        {
                            **key,
                            "status": "ok" if shared else "available_only",
                            "reason": ""
                            if shared
                            else "No group observed on every panel",
                        }
                    )
                    equal: dict[str, float] = dict.fromkeys(panels, 1 / len(panels))
                    variants: list[
                        tuple[str, str, dict[str, float], dict[str, float]]
                    ] = [
                        ("unknown", "available", {}, {}),
                    ]
                    if not baseline and suite != "choice6":
                        variants.extend(
                            [
                                ("equal", "available", equal, equal),
                                (
                                    "bounded",
                                    "available",
                                    dict.fromkeys(panels, 0.10),
                                    dict.fromkeys(panels, 0.50),
                                ),
                            ]
                        )
                        if shared:
                            variants.append(("unknown", "complete", {}, {}))
                    for weights, rule, lo, hi in variants:
                        # Over the full simplex both aggregation laws attain
                        # the same minimum, so store a single representative.
                        for agg in (
                            ("mean",) if weights == "unknown" else ("mean", "balanced")
                        ):
                            for k in range(1, 6):
                                result: Result = problem.solve(
                                    k, missing=rule, lower=lo, upper=hi, aggregation=agg
                                )
                                _emit(summaries, detail, result, suite, weights)
    if not summaries:
        raise ValueError(f"{rows_path}: no comparable panel suite")
    write(out / "menus.csv", summaries)
    write(out / "panels.csv", detail)
    write(out / "coverage.csv", coverage)
