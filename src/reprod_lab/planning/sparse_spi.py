"""Select a fixed menu before adapting dispatch to the price of failure.

One limiting pool is essential. Model bundles can have hidden rows, so hull
pruning occurs within a bundle and afresh at every branch. See
docs/planning/sparse-spi.md for optimality, hardness and the scope of greedy bounds.
"""

from __future__ import annotations

from bisect import bisect_right
from collections import defaultdict
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from itertools import chain, pairwise
from math import asinh, fsum, isclose, sqrt, tanh

from reprod_lab.capacity import Action, single_pool
from reprod_lab.frontier import Point, hull
from reprod_lab.saturation import Selection, Spectrum, _gain, sparse_paths

type Bundle = tuple[Point, ...]


@dataclass(frozen=True, slots=True)
class Retention:
    """Infimum of relative production over prices, equivalently mean floors."""

    retained: float
    quality_floor: float
    failure_penalty: float


def uniform_retention(candidate: Spectrum, target: Spectrum) -> Retention:
    """Tight multiplicative comparison on every positive target decision.

    Menus need not be nested. A ratio above one represents strict advantage.
    A target with zero output has no meaningful ratio; report parity by
    convention. At an optimal price a target maximizer supplies a witnessing
    hard quality floor as well.
    """
    if not target.bands:
        return Retention(1.0, 0.0, 0.0)
    peak: float = candidate.curve.knots[-1].p
    required: float = target.curve.knots[-1].p
    if peak < required:
        return Retention(0.0, required, peak / (1 - peak))
    # On a segment where the numerator is affine and the denominator
    # convex, a lower ratio at both endpoints holds throughout the segment.
    best: float = candidate.raw / target.raw
    witness: float = 0.0
    for band in candidate.bands[1:]:
        t: float = band.marginal
        if t < required:
            baseline: float = max((v.p - t) / v.cost for v in target.curve.knots)
            ratio: float = (
                max((v.p - t) / v.cost for v in candidate.curve.knots) / baseline
            )
            if ratio < best:
                witness, best = t, ratio
    pivot: Point = max(target.curve.knots, key=lambda v: (v.p - witness) / v.cost)
    return Retention(best, pivot.p, witness / (1 - witness))


@dataclass(frozen=True, slots=True)
class UniformChoice(Retention):
    """A fixed tier menu with a worst-case witness and integrated retention."""

    spectrum: Spectrum
    index_retained: float

    @property
    def labels(self) -> tuple[str, ...]:
        return tuple(v.label for v in self.spectrum.curve.knots)


@dataclass(frozen=True, slots=True)
class SparseChoice:
    """Selected efficient tiers, with a dispatchable frontier and diagnostics."""

    spectrum: Spectrum
    models: tuple[str, ...]
    full_index: float
    greedy_index: float
    states: int

    @property
    def index(self) -> float:
        return self.spectrum.index

    @property
    def retained(self) -> float:
        return min(1.0, self.index / self.full_index) if self.full_index else 1.0

    @property
    def labels(self) -> tuple[str, ...]:
        return tuple(v.label for v in self.spectrum.curve.knots)


def retention_bound(spectrum: Spectrum, k: int) -> float:
    """Guaranteed retained SPI from k efficient vertices (including bundled recipes).

    Quantize the marginal-yield staircase in an asinh coordinate. Probability
    zero is a free tail reconstruction. See the finite-k proof in the note.
    """
    if k < 1:
        raise ValueError("Use a positive tier count")
    if len(spectrum.bands) <= k:
        return 1.0
    ratio: float = spectrum.bands[0].marginal / sqrt(
        spectrum.index * spectrum.curve.knots[0].cost
    )
    error: float = 2 * tanh(asinh(ratio) / (2 * k + 1)) ** 2
    return max(1 - error, k / len(spectrum.bands))


def _energy(points: Bundle) -> float:
    first: Point = points[0]
    return fsum(
        chain((first.p * first.rate,), (_gain(a, b) for a, b in pairwise(points)))
    )


def _best(points: Bundle, rows: int) -> Selection:
    if rows >= len(points):
        return Selection(_energy(points), points)
    candidate: Selection
    for candidate in sparse_paths(points, rows):
        if len(candidate.points) == rows:
            return candidate
    raise AssertionError("Missing feasible path")


def _greedy_rows(points: Bundle, count: int) -> float:
    """Scan all insertion gains per round, only on the global efficient hull."""
    if count >= len(points):
        return _energy(points)
    kept: list[int] = []
    for _ in range(count):
        best: float = -1.0
        start: int = 0
        winner: int = 0
        for end in (*kept, len(points)):
            for pos in range(start, end):
                v: Point = points[pos]
                raw: float = _gain(points[start - 1], v) if start else v.p * v.rate
                if end < len(points):
                    right: Point = points[end]
                    raw += _gain(v, right) - (
                        _gain(points[start - 1], right)
                        if start
                        else right.p * right.rate
                    )
                if raw > best:
                    best, winner = raw, pos
            start = end + 1
        kept.append(winner)
        kept.sort()
    return _energy(tuple(points[j] for j in kept))


def _greedy_models(bundles: dict[str, Bundle], models: int, rows: int) -> Selection:
    """Reoptimize the row cap at each forward addition; retain omitted rows."""
    current: Bundle = ()
    pool: dict[str, Bundle] = bundles.copy()
    best: Selection = Selection(-1.0, ())
    for _ in range(models):
        winner: str | None = None
        winning_hull: Bundle = ()
        for name, options in pool.items():
            joined: Bundle = hull(current + options)
            candidate: Selection = _best(joined, rows)
            if candidate.score > best.score:
                best, winner, winning_hull = candidate, name, joined
        if winner is None:
            break
        del pool[winner]
        current = winning_hull
    return best


def _search(
    bundles: dict[str, Bundle],
    brand: Mapping[str, str],
    models: int,
    rows: int,
    incumbent: Selection | None,
    *,
    target: Spectrum | None = None,
    minimum: float = 1.0,
) -> tuple[Selection, int]:
    """Branch on conflicting *active* models; allow previously hidden tiers."""
    # A paid model consumes one of the model slots even when left unused.
    states: int = 0
    kept: float = 0.0
    stack: list[tuple[tuple[str, ...], frozenset[str]]] = [
        (tuple(bundles), frozenset())
    ]
    if models == 1:
        stack = [((name,), frozenset()) for name in reversed(bundles)]
    while stack:
        allowed, paid = stack.pop()
        states += 1
        slots: int = models - len(paid)
        if slots == 0:
            allowed = tuple(m for m in allowed if m in paid)
        options: list[Point] = [v for m in allowed for v in bundles[m]]
        # Upper bound: relax the identity constraint, but preserve even the
        # implied bound on total tiers of the largest attainable bundles.
        sizes: list[int] = sorted(
            (len(bundles[m]) for m in allowed if m not in paid), reverse=True
        )
        implied: int = sum(len(bundles[m]) for m in paid) + sum(sizes[:slots])
        cap: int = min(rows, implied)
        priority: float = 0.0
        best: Selection
        if target is None:
            best = _best(hull(options), cap)
        else:
            priority, best = _protect(options, cap, target, minimum)
        if incumbent is not None:
            if isclose(priority, kept, rel_tol=1e-13):
                if best.score <= incumbent.score:
                    continue
            elif priority < kept:
                continue
        active: dict[str, None] = dict.fromkeys(brand[p.label] for p in best.points)
        need: list[str] = [name for name in active if name not in paid]
        if len(need) <= slots:
            incumbent = best
            kept = priority
            continue
        # Every descendant omits one of these slots+1 bundles. Partition by
        # the first omission, keeping all earlier bundles available and paid.
        for omitted in need[: slots + 1]:
            stack.append((tuple(m for m in allowed if m != omitted), paid))
            paid = paid.union((omitted,))
    if incumbent is None:
        raise ArithmeticError("No feasible selection in a nonempty menu")
    return incumbent, states


@dataclass(frozen=True, slots=True)
class _Edge:
    end: int
    slope: float
    retained: float
    credit: float


@dataclass(frozen=True, slots=True)
class _Path:
    end: int
    slope: float
    score: float
    previous: _Path | None


def _links(points: Bundle, target: Spectrum) -> list[list[_Edge]]:
    """A pair covers its switch if both lines clear the required fraction."""
    links: list[list[_Edge]] = [[] for _ in points]
    switches: list[float] = [band.marginal for band in reversed(target.bands[1:])]
    for i, a in enumerate(points):
        for j in range(i + 1, len(points)):
            b: Point = points[j]
            slope: float = (b.p - a.p) / (b.cost - a.cost)
            # At the switch, our net value equals slope. Measure competing
            # values relative to it without subtracting nearly equal prices.
            switch: float = a.p - a.cost * slope
            v: Point = target.curve.knots[bisect_right(switches, switch)]
            inverse: float = (a.cost + (v.p - a.p) / slope) / v.cost
            links[i].append(_Edge(j, slope, 1 / max(1.0, inverse), _gain(a, b)))
        links[i].sort(key=lambda edge: -edge.slope)
    return links


def _bottleneck(start: list[float], links: list[list[_Edge]], k: int) -> float:
    # Pair crossings need not be ordered here: overlapping good-price
    # intervals suffice to cover the full range. An optimal *active* chain
    # has ordered crossings and therefore appears among these paths.
    values: list[float] = start
    for _ in range(k - 1):
        next_values: list[float] = values.copy()
        for value, edges in zip(values, links, strict=True):
            for e in edges:
                next_values[e.end] = max(next_values[e.end], min(e.retained, value))
        values = next_values
    return values[-1]


def _guarded(
    points: Bundle, start: list[float], links: list[list[_Edge]], k: int, minimum: float
) -> Bundle:
    """Highest SPI among feasible paths using at most k tiers.

    Unlike bottleneck feasibility, edge credits require an actually concave
    path. Order incoming and outgoing slopes to query a prefix maximum over
    all eligible histories at each midpoint, including the last edge.
    """
    paths: list[list[_Path]] = [
        [_Path(i, p.rate, p.p * p.rate, None)] if start[i] >= minimum else []
        for i, p in enumerate(points)
    ]
    best: _Path | None = paths[-1][0] if paths[-1] else None
    for _ in range(k - 1):
        next_paths: list[list[_Path]] = [[] for _ in points]
        for incoming, edges in zip(paths, links, strict=True):
            if not incoming:
                continue
            incoming.sort(key=lambda path: path.slope)
            top: _Path | None = None
            for edge in edges:
                if edge.retained < minimum:
                    continue
                while incoming and incoming[-1].slope >= edge.slope:
                    prior: _Path = incoming.pop()
                    if top is None or prior.score > top.score:
                        top = prior
                if top is not None:
                    next_paths[edge.end].append(
                        _Path(edge.end, edge.slope, top.score + edge.credit, top)
                    )
        for choice in next_paths[-1]:
            if best is None or choice.score > best.score:
                best = choice
        paths = next_paths
    if best is None:
        raise ArithmeticError(
            "An attainable uniform guarantee lost its supporting path"
        )
    path: list[Point] = []
    while best is not None:
        path.append(points[best.end])
        best = best.previous
    return tuple(reversed(path))


def _protect(
    options: list[Point], rows: int, target: Spectrum, minimum: float
) -> tuple[float, Selection]:
    """Lexicographic (capped uniform ratio, SPI) on one branch's relaxation.

    Keep measuring against the *original* target, including excluded models.
    Lower peaks force zero uniform value, so the correct tie-break is ordinary
    SPI on this branch. Hidden rows must remain eligible in the other cases.
    """
    exposed: Bundle = hull(options)
    if not target.bands or exposed[-1].p < target.curve.knots[-1].p or minimum == 0:
        return 0.0, _best(exposed, rows)
    if rows >= len(exposed):
        full: Spectrum = Spectrum.of(target.curve.actions[v.label] for v in exposed)
        return min(minimum, uniform_retention(full, target).retained), Selection(
            full.index, exposed
        )
    if rows == 1:
        last: Point = exposed[-1]
        return min(minimum, last.rate / target.raw), Selection(
            last.rate * last.p, (last,)
        )
    # A tier below the hull may still be the best compromise. Only a
    # single alternative that dominates it everywhere can prune it.
    options.sort(key=lambda v: (-v.p, v.cost, v.label))
    kept: list[Point] = []
    for v in options:
        if v.p > 0 and (not kept or v.rate > kept[-1].rate):
            kept.append(v)
    points: Bundle = tuple(reversed(kept))
    start: list[float] = [v.rate / target.raw for v in points]
    edges: list[list[_Edge]] = _links(points, target)
    lower: float = min(_bottleneck(start, edges, rows), minimum)
    # A tie between a throughput ratio and a switch computed from two
    # slopes can differ in the last few bits; use the same tie convention
    # as Spectrum.at. The witness below reports the actual achieved value.
    path: Bundle = _guarded(points, start, edges, rows, lower * (1 - 1e-13))
    return lower, Selection(_energy(path), path)


def robust_tiers(
    actions: Iterable[Action],
    *,
    max_rows: int | None = None,
    max_models: int | None = None,
    model_by_label: Mapping[str, str] | None = None,
    min_retained: float | None = None,
) -> UniformChoice:
    """Maximize worst relative production across all prices and quality floors.

    The default tie-break is maximum SPI. Giving min_retained changes the
    objective to maximum SPI subject to that uniform production requirement.
    The reference is the whole supplied menu, even under a model cap.
    """
    if min_retained is not None and not 0 <= min_retained <= 1:
        raise ValueError("Uniform retention must be between zero and one")
    target, names, groups, rows, models = _inputs(
        actions, max_rows, max_models, model_by_label
    )
    lower: float = 1.0 if min_retained is None else min_retained
    best: Selection
    if (
        models == len(groups)
        or models >= rows
        or len(groups) == len(target.curve.actions)
    ):
        if len(groups) == len(target.curve.actions):
            rows = min(rows, models)
        _, best = _protect([v for g in groups.values() for v in g], rows, target, lower)
    else:
        best, _ = _search(
            {m: tuple(g) for m, g in groups.items()},
            names,
            models,
            rows,
            None,
            target=target,
            minimum=lower,
        )
    selected: Spectrum = Spectrum.of(target.curve.actions[v.label] for v in best.points)
    result: Retention = uniform_retention(selected, target)
    if (
        min_retained is not None
        and min_retained > result.retained
        and not isclose(min_retained, result.retained, rel_tol=1e-13)
    ):
        raise ValueError(
            f"Limits of {rows} tiers and {models} models retain at most {result.retained:.12g} uniformly"
        )
    return UniformChoice(
        result.retained,
        result.quality_floor,
        result.failure_penalty,
        selected,
        selected.index / target.index if target.index else 1.0,
    )


def _pool(choices: list[Action]) -> Spectrum:
    if not choices or not single_pool(choices):
        raise ValueError("Supply at least one action with a common limiting pool")
    if len({a.group for a in choices}) > 1:
        raise ValueError("Select one workload class for a common-pool shortlist")
    return Spectrum.of(choices)


def _inputs(
    actions: Iterable[Action],
    max_rows: int | None,
    max_models: int | None,
    model_by_label: Mapping[str, str] | None,
) -> tuple[Spectrum, Mapping[str, str], dict[str, list[Point]], int, int]:
    choices: list[Action] = list(actions)
    for cap in (max_rows, max_models):
        if cap is not None and (not isinstance(cap, int) or cap < 1):
            raise ValueError("Use positive integer row and model limits")
    full: Spectrum = _pool(choices)
    by_label: dict[str, Action] = full.curve.actions
    names: Mapping[str, str] = (
        model_by_label if model_by_label is not None else {k: k for k in by_label}
    )
    groups: defaultdict[str, list[Point]] = defaultdict(list)
    for a in choices:
        if not names.get(a.label):
            raise ValueError(
                f"{a.label}: include a nonempty model name in model_by_label"
            )
        groups[names[a.label]].append(Point(a.label, a.p, max(a.use.values())))
    rows: int = min(len(choices), max_rows or len(choices))
    models: int = min(len(groups), max_models or len(groups))
    return full, names, groups, rows, models


def select_spi(
    actions: Iterable[Action],
    *,
    max_rows: int | None = None,
    max_models: int | None = None,
    model_by_label: Mapping[str, str] | None = None,
) -> SparseChoice:
    """Maximize integrated SPI with optional tier and distinct-model caps.

    Costs in Action.use must already be fractions of the same budget period.
    Pass a mapping from action label to model, or every action counts as its
    own model. Action.group is reserved for workload classes.
    """
    full, names, groups, rows, models = _inputs(
        actions, max_rows, max_models, model_by_label
    )
    by_label: dict[str, Action] = full.curve.actions
    vertices: Bundle = full.curve.knots
    states: int = 1
    best: Selection
    greedy: float
    if models == len(groups) or models >= rows or len(by_label) == len(groups):
        if len(by_label) == len(groups):
            rows = min(rows, models)
        best = _best(vertices, rows)
        greedy = _greedy_rows(vertices, rows)
    else:
        bundles: dict[str, Bundle] = {m: hull(g) for m, g in groups.items()}
        first: Selection = _greedy_models(bundles, models, rows)
        greedy = first.score
        if models == 1:
            best, states = first, 1
        else:
            best, states = _search(bundles, names, models, rows, first)
    selected: Spectrum = Spectrum.of(by_label[p.label] for p in best.points)
    labels: tuple[str, ...] = tuple(
        dict.fromkeys(names[v.label] for v in selected.curve.knots)
    )
    return SparseChoice(selected, labels, full.index, greedy, states)
