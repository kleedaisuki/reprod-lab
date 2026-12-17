"""Sustainable production from a permanently nonempty task queue.

The derivative of the concave (starts, successes) frontier is a decreasing
spectrum of marginal successes per additional admission. Its moments, the
net-benefit envelope and all pencil-and-paper shortcuts share one geometry.
See docs/theory/saturation.md for assumptions, operational semantics and proofs.
"""

from __future__ import annotations

from collections.abc import Iterable, Iterator
from dataclasses import dataclass
from itertools import combinations, pairwise
from math import fsum, isclose, isfinite

from reprod_lab.capacity import Action, Allocation, Curve, allocation, project
from reprod_lab.frontier import Point


def board_row(
    label: str, p: float, cost: float, budget: float, *, pool: str = "shared"
) -> Action:
    """Budget is the full sustainable allowance if only this row is used."""
    if not isfinite(budget) or budget <= 0 or not isfinite(cost) or cost <= 0:
        raise ValueError(
            f"{label}: use positive comparable charges per start and per week"
        )
    return Action(label, p, {pool: cost / budget})


def _penalty(loss: float) -> None:
    if not (isfinite(loss) and loss >= 0):
        raise ValueError("Loss per failure must be finite and nonnegative")


@dataclass(frozen=True, slots=True)
class Band:
    """One linear edge. Its endpoint identifies a feasible policy, not a new model."""

    width: float
    marginal: float
    endpoint: Point

    @property
    def switch(self) -> float | None:
        """At this failure penalty the endpoints tie. None means infinite."""
        return self.marginal / (1 - self.marginal) if self.marginal < 1 else None

    @property
    def credit(self) -> float:
        return self.width * self.marginal**2


@dataclass(frozen=True, slots=True)
class MarginalReturn:
    """Cost view: from the previous efficient row to this price/payment point."""

    endpoint: Point
    increment: float
    benefit: float
    slope: float
    task_share: float

    @property
    def credit(self) -> float:
        return self.benefit * self.slope


@dataclass(frozen=True, slots=True)
class Selection:
    """A subsequence of efficient modes with the area it can preserve."""

    score: float
    points: tuple[Point, ...]


def _gain(a: Point, b: Point) -> float:
    return (b.p - a.p) ** 2 / (b.cost - a.cost)


def sparse_paths(
    vertices: tuple[Point, ...], limit: int | None = None
) -> Iterator[Selection]:
    """Best k-point paths through an already efficient chain, in debit order.

    The gain matrix is anti-Monge. Each interval's middle endpoint bounds
    the optimal predecessor indices on both sides (docs/planning/sparse-spi.md).
    """
    size: int = len(vertices)
    if limit is not None and limit < 1:
        raise ValueError("A shortlist needs a positive limit")
    previous: list[float] = [p.p * p.rate for p in vertices]
    parents: list[list[int]] = []
    for level in range(min(limit or size, size)):
        if level:
            scores: list[float] = [0.0] * size
            parent: list[int] = [0] * size
            stack: list[tuple[int, int, int, int]] = [
                (level, size, level - 1, size - 1)
            ]
            while stack:
                lo, hi, begin, end = stack.pop()
                j: int = (lo + hi) // 2
                right: Point = vertices[j]
                best: float = -1.0
                for i in range(begin, min(j, end)):
                    candidate: float = previous[i] + _gain(vertices[i], right)
                    if candidate >= best:
                        best, parent[j] = candidate, i
                scores[j] = best
                if lo < j:
                    stack.append((lo, j, begin, parent[j] + 1))
                if j + 1 < hi:
                    stack.append((j + 1, hi, parent[j], end))
            parents.append(parent)
            previous = scores
        last: int = max(range(level, size), key=previous.__getitem__)
        path: list[Point] = [vertices[last]]
        at: int = last
        for layer in reversed(parents):
            at = layer[at]
            path.append(vertices[at])
        yield Selection(previous[last], tuple(reversed(path)))


@dataclass(frozen=True, slots=True)
class QuoteAtLoss:
    """An operating point in successful-job units; net already charges for failures."""

    started: float
    succeeded: float
    net: float
    shares: dict[str, float]

    @property
    def failed(self) -> float:
        return self.started - self.succeeded


@dataclass(frozen=True, slots=True)
class FixedMix:
    """Maximin fraction of informed net output for any loss from 0 to a ceiling."""

    achieved: Allocation
    preserved: float
    best_pure: float


@dataclass(frozen=True, slots=True)
class Shortcuts:
    """Compress to one or two policies; each is an attainable frontier vertex."""

    one: float
    best: Point
    two: float
    pair: tuple[Point, ...]
    upper: float


@dataclass(frozen=True, slots=True)
class Center:
    """Uniform active break-even prices induce a feasible mixture of real policies."""

    mixture: Allocation
    frontier: Allocation


@dataclass(frozen=True, slots=True)
class Spectrum:
    curve: Curve
    bands: tuple[Band, ...]

    @classmethod
    def from_curve(cls, curve: Curve) -> Spectrum:
        bands: list[Band] = []
        x: float = 0.0
        y: float = 0.0
        previous: float = 1.0
        for knot in reversed(curve.knots):
            if knot.p == 0:
                continue
            n: float = 1 / knot.cost
            width: float = n - x
            if width <= 0:
                raise ArithmeticError(f"Frontier has unordered volumes at {knot}")
            slope: float = (knot.rate - y) / width
            if slope > previous + 1e-8 or slope < -1e-8:
                raise ArithmeticError(f"Frontier loses concavity at {knot}")
            slope = max(0.0, min(previous, slope))
            bands.append(Band(width, slope, knot))
            x, y, previous = n, knot.rate, slope
        return cls(curve, tuple(bands))

    @classmethod
    def of(cls, actions: Iterable[Action]) -> Spectrum:
        return cls.from_curve(project(list(actions)))

    @property
    def raw(self) -> float:
        return self.curve.knots[0].rate

    @property
    def index(self) -> float:
        return fsum(b.credit for b in self.bands)

    @property
    def quality(self) -> float | None:
        """Twice the centroid height. This is the pooled rate of center().mixture."""
        return self.index / self.raw if self.raw else None

    def price_span(self, position: int) -> tuple[float, float]:
        """Break-even prices for which this endpoint is optimal."""
        low: float = (
            self.bands[position + 1].marginal if position + 1 < len(self.bands) else 0.0
        )
        return low, self.bands[position].marginal

    def cost_view(self) -> Iterator[MarginalReturn]:
        """In input coordinates, I is the integral of P'(d)^2 from d=0."""
        vertices: tuple[Point, ...] = self.curve.knots
        if not self.raw:
            return
        d: float = 0.0
        p: float = 0.0
        for i, k in enumerate(vertices):
            ratio: float = (k.p - p) / (k.cost - d)
            nxt: Point | None = vertices[i + 1] if i + 1 < len(vertices) else None
            lower: float = (nxt.p - k.p) / (nxt.cost - k.cost) if nxt else 0.0
            yield MarginalReturn(
                k, k.cost - d, k.p - p, ratio, max(0.0, ratio - lower) / self.raw
            )
            p, d = k.p, k.cost

    def shortlist(self, limit: int | None = None) -> Iterator[Selection]:
        """Best index using exactly k modes, for k=1,...,frontier size.

        A path starts at zero and pays the squared pass gain divided by
        the added meter share on each edge. Every subpath stays concave.
        """
        yield from sparse_paths(self.curve.knots, limit)

    def center(self) -> Center | None:
        """Turn the marginal centroid into jobs and improve it at the same hit rate.

        Time-share the optimal recipes over the active part of the price
        axis. A recipe with N admissions contributes N times its fraction
        of active time to the pooled job count.
        """
        quality: float | None = self.quality
        if quality is None:
            return None
        peak: float = self.curve.knots[-1].p
        counts: dict[str, float] = {}
        for i, b in enumerate(self.bands):
            low, high = self.price_span(i)
            n: float = (high - low) / (peak * b.endpoint.cost)
            for label, w in self.curve.recipes[b.endpoint.label].items():
                counts[label] = counts.get(label, 0.0) + n * w
        frontier: Allocation | None = self.curve.choose(min(peak, quality))
        if frontier is None:
            raise ArithmeticError(f"Unattainable center at {quality}")
        return Center(allocation(self.curve.actions, counts), frontier)

    def moment(self, power: float = 2.0, *, baseline: float = 0.0) -> float:
        """Anchor zero at a stated reservation rate, and one at perfect service."""
        if not isfinite(power) or power < 1 or not 0 <= baseline < 1:
            raise ValueError("Use finite power ≥ 1 and baseline in [0,1)")
        return fsum(
            b.width * (max(0.0, b.marginal - baseline) / (1 - baseline)) ** power
            for b in self.bands
        )

    def support(self, price: float) -> float:
        """max(S - price*N). The cost is per admission, including successes."""
        if not 0 <= price <= 1:
            raise ValueError("Use an admission charge between zero and one")
        return fsum(b.width * max(0.0, b.marginal - price) for b in self.bands)

    def at(self, penalty: float) -> QuoteAtLoss:
        """max(S - penalty*F); prefer fewer failures at a switch."""
        _penalty(penalty)
        best: Point | None = None
        top: float = 0.0
        for b in self.bands:
            v: Point = b.endpoint
            loss: float = penalty * (1 - v.p)
            value: float = (
                0.0 if isclose(v.p, loss, rel_tol=1e-14) else (v.p - loss) / v.cost
            )
            if value > top and not isclose(value, top, rel_tol=1e-13):
                top, best = value, v
        if best is None:
            return QuoteAtLoss(0, 0, 0, {})
        return QuoteAtLoss(
            1 / best.cost, best.rate, top, self.curve.recipes[best.label]
        )

    def shortcuts(self) -> Shortcuts:
        # Maximizing the integral of a maximum of k lines is separately
        # convex in each (N,S). Some maximizing k-tuple uses exposed vertices.
        vertices: tuple[Point, ...] = self.curve.knots
        best: Point = max(vertices, key=lambda a: a.p * a.rate)
        one: float = best.p * best.rate
        two: float = one
        pair: tuple[Point, ...] = (best,)
        for fast, accurate in combinations(vertices, 2):
            # The two-tier identity avoids subtracting nearly equal rates.
            candidate: float = fast.p * fast.rate + _gain(fast, accurate)
            if candidate > two:
                two, pair = candidate, (fast, accurate)
        # Sharp given just the efficient p values and the best one-line score.
        upper: float = one * (
            1 + fsum((b.p - a.p) / (b.p + a.p) for a, b in pairwise(vertices))
        )
        return Shortcuts(one, best, two, pair, upper)

    def fixed(self, high: float) -> FixedMix | None:
        """Commit before the per-failure price is revealed, with optional abstention."""
        _penalty(high)
        v0: float = self.raw
        if v0 == 0:
            return None
        end: QuoteAtLoss = self.at(high)
        vh: float = end.net
        # If the pricing interval includes the entire positive part of the
        # envelope, only the highest-p ray retains a positive worst fraction.
        p_top: float = self.curve.knots[-1].p
        if high == 0:
            floor: float = 0.0
        elif vh == 0:
            floor = p_top
        else:
            # The upper endpoint can use the same policy as zero. Keep
            # failures explicit to avoid subtracting two nearly equal values.
            ratio: float = (max(0.0, v0 - end.succeeded) / high + end.failed) / v0
            floor = min(p_top, 1 / (1 + max(0.0, ratio)))
        answer: Allocation | None = self.curve.choose(floor)
        if answer is None:
            raise ArithmeticError(f"Cannot realize the derived floor {floor!r}")
        pure: float = 0.0
        for a in self.curve.actions.values():
            volume: float = 1 / max(a.use.values())
            lo: float = a.p * volume / v0
            hi: float = (
                (a.p - high * (1 - a.p)) * volume / vh
                if vh
                else (lo if a.p >= p_top else 0.0)
            )
            pure = max(pure, min(lo, hi))
        return FixedMix(answer, min(1.0, answer.solved / v0), min(1.0, pure))

    def ratio_floor(self, other: Spectrum, high: float) -> tuple[float, float] | None:
        """Worst relative net rate and its witnessing price when the denominator stays positive."""
        _penalty(high)
        if other.at(high).net <= 0:
            return None
        prices: list[float] = [0.0, high]
        prices.extend(v for b in self.bands if (v := b.switch) is not None and v < high)
        return min((self.at(v).net / other.at(v).net, v) for v in prices)

    def crossings(
        self, other: Spectrum, *, left_scale: float = 1.0, right_scale: float = 1.0
    ) -> tuple[float, ...]:
        """Finite sign changes of scaled net values at strictly positive output."""
        if not (0 < left_scale < float("inf") and 0 < right_scale < float("inf")):
            raise ValueError("Use positive finite scale factors")
        # Work in t=lambda/(1+lambda), so all pieces are affine on [0,1].
        prices: list[float] = sorted(
            {0.0, 1.0, *(b.marginal for b in self.bands + other.bands)}
        )
        values: list[float] = []
        for t in prices:
            left: float = left_scale * self.support(t)
            right: float = right_scale * other.support(t)
            values.append(0.0 if isclose(left, right, rel_tol=1e-11) else left - right)
        roots: list[float] = []
        for k, (a, b) in enumerate(pairwise(values)):
            if a * b < 0:
                t = prices[k] + a / (a - b) * (prices[k + 1] - prices[k])
                if t < 1:
                    roots.append(t / (1 - t))
            elif a == 0 and k and values[k - 1] * b < 0:
                t = prices[k]
                roots.append(t / (1 - t))
        return tuple(roots)
