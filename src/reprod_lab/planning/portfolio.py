"""Choose recurring access once, then dispatch a saturated workload.

Amounts of money are monthly USD except the API price of one attempt.
Starts, capacity fractions and labor budgets are weekly. A workload is a
distribution of *new jobs*, never an upper bound on attempts. See
docs/planning/portfolio.md for the two-stage SPI optimization and source assumptions.
"""

from __future__ import annotations

from collections import Counter, defaultdict
from collections.abc import Callable, Mapping, Sequence
from dataclasses import asdict, dataclass, field
from math import fsum, isclose, isfinite
from typing import Any, Literal

import numpy as np
from numpy.typing import NDArray
from scipy.optimize import Bounds, LinearConstraint, OptimizeResult, linprog, milp
from scipy.sparse import block_diag, csr_array, hstack, vstack

from reprod_lab.capacity import Action, single_pool
from reprod_lab.catalog import WEEKS_PER_MONTH
from reprod_lab.saturation import Spectrum

type Vector = NDArray[np.float64]
type Record = dict[str, Any]
type Identity = tuple[str, str, str, str, str]
type Objective = Literal["passes", "net", "spi"]


def _number(value: object, key: str, *, rate: bool = False) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float, str)):
        raise TypeError(f"{key}: expected a number, got {value!r}")
    pct: bool = rate and isinstance(value, str) and value.strip().endswith(("%", "％"))
    amount: float = float(str(value).strip()[:-1]) / 100 if pct else float(value)
    if not isfinite(amount) or amount < 0 or (rate and amount > 1):
        unit: str = (
            "rate in [0,1] or a percentage" if rate else "nonnegative finite amount"
        )
        raise ValueError(f"{key}: expected a {unit}, got {value!r}")
    return amount


def _name(value: object, key: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{key}: expected a nonempty name, got {value!r}")
    return value


def _mapping(raw: object, key: str, *, rate: bool = False) -> dict[str, float]:
    if not isinstance(raw, Mapping):
        raise TypeError(f"{key}: expected a mapping of names to numbers")
    return {_name(k, key): _number(v, f"{key}[{k}]", rate=rate) for k, v in raw.items()}


def _names(raw: object, key: str) -> tuple[str, ...]:
    if not isinstance(raw, (tuple, list, set, frozenset)):
        raise TypeError(f"{key}: expected a list of names")
    return tuple(dict.fromkeys(_name(value, key) for value in raw))


def _modes(raw: object, key: str) -> tuple[tuple[str, str], ...]:
    if not isinstance(raw, (tuple, list)):
        raise TypeError(f"{key}: expected a list of [model, effort] pairs")
    values: list[tuple[str, str]] = []
    for pair in raw:
        if not isinstance(pair, (tuple, list)) or len(pair) != 2:
            raise ValueError(f"{key}: expected [model, effort], got {pair!r}")
        values.append((_name(pair[0], key), _name(pair[1], key)))
    return tuple(dict.fromkeys(values))


@dataclass(frozen=True, slots=True)
class Route:
    """One eligible model setting on one panel through one paid channel.

    'API' is the pay-per-start channel. A subscription quotes a monthly fee
    and a vector of pool fractions per start. Identical pool names on
    different subscriptions denote separate assets. A lane distinguishes
    grants from primary access, while the named resource keys specify
    which limits those lanes share.
    """

    panel: str
    plan: str
    model: str
    effort: str
    p: float
    monthly_fee: float = 0.0
    use: Mapping[str, float] = field(default_factory=dict)
    api_usd: float = 0.0
    seconds: float | None = None
    lane: str = "main"

    @property
    def key(self) -> Identity:
        return self.panel, self.plan, self.model, self.effort, self.lane

    @property
    def mode(self) -> tuple[str, str]:
        return self.model, self.effort

    @classmethod
    def from_dict(cls, raw: Mapping[str, Any]) -> Route:
        try:
            return cls(**raw)
        except TypeError as exc:
            raise ValueError(f"Invalid route: {exc}") from exc

    def __post_init__(self) -> None:
        for key in ("panel", "plan", "model", "effort", "lane"):
            _name(getattr(self, key), key)
        for key in ("monthly_fee", "api_usd", "seconds", "p"):
            v: Any = getattr(self, key)
            if v is not None or key != "seconds":
                object.__setattr__(self, key, _number(v, key, rate=key == "p"))
        object.__setattr__(self, "use", _mapping(self.use, "use"))
        if self.plan == "API":
            if self.api_usd <= 0 or self.monthly_fee or any(self.use.values()):
                raise ValueError(
                    f"{self.key}: API needs a positive per-start api_usd only"
                )
        elif self.api_usd or not any(self.use.values()):
            raise ValueError(
                f"{self.key}: a subscription needs a positive pool debit and no api_usd"
            )


@dataclass(frozen=True, slots=True)
class Request:
    workload: Mapping[str, float]
    budget: float
    objective: Objective = "passes"
    floor: float = 0.0
    floors: Mapping[str, float] = field(default_factory=dict)
    penalty: float = 1.0
    plans: tuple[str, ...] | None = None
    models: tuple[str, ...] | None = None
    efforts: tuple[str, ...] | None = None
    modes: tuple[tuple[str, str], ...] | None = None
    exclude_plans: tuple[str, ...] = ()
    exclude_models: tuple[str, ...] = ()
    exclude_efforts: tuple[str, ...] = ()
    exclude_modes: tuple[tuple[str, str], ...] = ()
    owned: tuple[str, ...] = ()
    exclusive: tuple[tuple[str, ...], ...] = ()
    max_plans: int | None = None
    max_models: int | None = None
    max_modes: int | None = None
    model_fees: Mapping[str, float] = field(default_factory=dict)
    api_cap: float | None = None
    agent_hours: float | None = None
    max_latency: float | None = None
    review_hours: float | None = None
    review_minutes: float = 3.0
    failure_minutes: float = 8.0
    spi_tolerance: float = 0.0

    @classmethod
    def from_dict(cls, raw: Mapping[str, Any]) -> Request:
        try:
            return cls(**raw)
        except TypeError as exc:
            raise ValueError(f"Invalid request: {exc}") from exc

    def __post_init__(self) -> None:
        if self.objective not in ("passes", "net", "spi"):
            raise ValueError("objective must be passes, net or spi")
        for key in (
            "plans",
            "models",
            "efforts",
            "exclude_plans",
            "exclude_models",
            "exclude_efforts",
            "owned",
        ):
            val: Any = getattr(self, key)
            if val is not None or key not in ("plans", "models", "efforts"):
                object.__setattr__(self, key, _names(val, key))
        if self.modes is not None:
            object.__setattr__(self, "modes", _modes(self.modes, "modes"))
        object.__setattr__(
            self, "exclude_modes", _modes(self.exclude_modes, "exclude_modes")
        )
        if not isinstance(self.exclusive, (tuple, list)):
            raise TypeError("exclusive: expected a list of subscription groups")
        groups: tuple[tuple[str, ...], ...] = tuple(
            _names(group, "exclusive") for group in self.exclusive
        )
        if "API" in self.owned or any("API" in group for group in groups):
            raise ValueError(
                "owned and exclusive refer to subscription plans; use api_cap for API"
            )
        object.__setattr__(self, "exclusive", groups)
        for key in (
            "floor",
            "budget",
            "penalty",
            "api_cap",
            "agent_hours",
            "max_latency",
            "review_hours",
            "review_minutes",
            "failure_minutes",
            "spi_tolerance",
        ):
            value: Any = getattr(self, key)
            if value is not None or key not in (
                "api_cap",
                "agent_hours",
                "review_hours",
                "max_latency",
            ):
                object.__setattr__(
                    self,
                    key,
                    _number(value, key, rate=key in ("floor", "spi_tolerance")),
                )
        for key in ("max_plans", "max_models", "max_modes"):
            raw: Any = getattr(self, key)
            if raw is not None:
                limit: float = _number(raw, key)
                if not limit.is_integer():
                    raise ValueError(f"{key}: expected an integer")
                object.__setattr__(self, key, int(limit))
        weights: dict[str, float] = _mapping(self.workload, "workload")
        total: float = fsum(weights.values())
        if not total:
            raise ValueError("workload: give positive weights to at least one panel")
        object.__setattr__(
            self, "workload", {k: v / total for k, v in weights.items() if v}
        )
        object.__setattr__(self, "floors", _mapping(self.floors, "floors", rate=True))
        object.__setattr__(self, "model_fees", _mapping(self.model_fees, "model_fees"))
        if self.floors.keys() - weights.keys():
            raise ValueError("Per-panel floors must refer to the workload")

    def fee(self, r: Route) -> float:
        return 0.0 if r.plan in self.owned else r.monthly_fee

    def review(self, r: Route) -> float:
        return (self.review_minutes + self.failure_minutes * (1 - r.p)) / 60

    @property
    def variable_budget(self) -> float:
        return self.budget if self.api_cap is None else min(self.api_cap, self.budget)


@dataclass(frozen=True, slots=True)
class Solution:
    status: Literal["optimal", "bounded", "idle", "infeasible"]
    objective: Objective
    method: str
    value: float
    upper_bound: float
    gap: float
    starts: float
    passes: float
    failures: float
    quality: float | None
    spend: float
    costs: dict[str, float]
    panels: list[Record]
    choices: list[Record]
    resources: list[Record]
    frontier: list[Record]
    diagnostics: list[str]
    iterations: int = 1

    def as_dict(self) -> Record:
        return asdict(self)


def _screen(routes: Sequence[Route], req: Request) -> tuple[list[Route], list[str]]:
    candidates: list[Route] = []
    excluded: Counter[str] = Counter()
    seen: set[Identity] = set()
    fees: dict[str, float] = {}
    for r in routes:
        if r.panel not in req.workload:
            continue
        if r.mode in req.exclude_modes or (
            req.modes is not None and r.mode not in req.modes
        ):
            continue
        if any(
            (allow is not None and name not in allow) or name in deny
            for name, allow, deny in (
                (r.plan, req.plans, req.exclude_plans),
                (r.model, req.models, req.exclude_models),
                (r.effort, req.efforts, req.exclude_efforts),
            )
        ):
            continue
        if r.key in seen:
            raise ValueError(
                f"Ambiguous duplicate (panel, plan, model, effort, lane): {r.key}"
            )
        seen.add(r.key)
        if fees.setdefault(r.plan, r.monthly_fee) != r.monthly_fee:
            raise ValueError(f"Inconsistent monthly fee for {r.plan}")
        fixed: float = req.fee(r) + req.model_fees.get(r.model, 0)
        if fixed > req.budget or (
            r.api_usd and (fixed >= req.budget or not req.variable_budget)
        ):
            excluded["budget"] += 1
        elif (
            (req.max_plans == 0 and not r.api_usd)
            or req.max_models == 0
            or req.max_modes == 0
        ):
            excluded["cardinality"] += 1
        elif (
            req.agent_hours is not None or req.max_latency is not None
        ) and r.seconds is None:
            excluded["missing duration"] += 1
        elif (req.agent_hours == 0 and r.seconds) or (
            req.review_hours == 0 and req.review(r)
        ):
            excluded["labor"] += 1
        else:
            candidates.append(r)
    notes: list[str] = [f"Excluded {n} routes: {why}" for why, n in excluded.items()]
    best: float = 0.0
    for panel, weight in req.workload.items():
        peak: float | None = max(
            (x.p for x in candidates if x.panel == panel), default=None
        )
        if peak is None:
            notes.append(
                f"{panel}: no priced route survives eligibility and time requirements"
            )
            return [], notes
        if peak < req.floors.get(panel, 0) - 1e-12:
            notes.append(
                f"{panel}: best available quality {peak:.6g} is below its floor"
            )
            return [], notes
        best += weight * peak
    if best < req.floor - 1e-12:
        notes.append(
            f"Weighted maximum quality {best:.6g} is below the aggregate floor"
        )
        return [], notes
    return candidates, notes


@dataclass(frozen=True, slots=True)
class _Point:
    counts: Vector
    n: float
    s: float


@dataclass(frozen=True, slots=True)
class _Boundary:
    """Active ranges (t_low, t_high, dispatch), sorted by admission price."""

    intervals: list[tuple[float, float, _Point]]

    @property
    def index(self) -> float:
        return fsum((b - a) * (2 * x.s - (a + b) * x.n) for a, b, x in self.intervals)

    @property
    def prices(self) -> list[float]:
        return [b for _, b, _ in self.intervals]

    def center(self) -> Vector:
        counts: Vector = np.zeros_like(self.intervals[0][2].counts)
        for low, high, point in self.intervals:
            counts += (high - low) * point.counts
        return counts / self.intervals[-1][1]


@dataclass(frozen=True, slots=True)
class _Rows:
    dispatch: csr_array
    activation: csr_array
    lb: Vector
    ub: Vector

    def stack(self, size: int) -> LinearConstraint:
        repeated: csr_array = vstack([self.activation] * size, format="csr")
        matrix: csr_array = hstack(
            [block_diag([self.dispatch] * size), repeated], format="csr"
        )
        return LinearConstraint(matrix, np.tile(self.lb, size), np.tile(self.ub, size))


@dataclass(frozen=True, slots=True)
class _Program:
    routes: list[Route]
    scale: Vector
    p: Vector
    rows: _Rows
    switches: dict[tuple[str, ...], int]
    purchase: LinearConstraint | None

    @classmethod
    def build(cls, routes: list[Route], req: Request) -> _Program:
        n: int = len(routes)
        plans: dict[str, float] = {r.plan: req.fee(r) for r in routes if not r.api_usd}
        models: set[str] = {r.model for r in routes}
        modes: set[tuple[str, str]] = {r.mode for r in routes}
        groups: list[tuple[str, ...]] = [
            tuple(k for k in g if k in plans) for g in req.exclusive
        ]
        exclusive: set[str] = {
            key for group in groups if len(group) > 1 for key in group
        }
        count_plans: bool = req.max_plans is not None and req.max_plans < len(plans)
        count_models: bool = req.max_models is not None and req.max_models < len(models)
        count_modes: bool = req.max_modes is not None and req.max_modes < len(modes)
        # With no fees or cardinality limits a switch only increases the
        # feasible set. Set it to one implicitly, retaining a pure LP.
        keys: list[tuple[str, ...]] = (
            [
                ("plan", name)
                for name, fee in plans.items()
                if fee or count_plans or name in exclusive
            ]
            + [
                ("model", name)
                for name in sorted(models)
                if count_models or req.model_fees.get(name)
            ]
            + ([("mode", *key) for key in sorted(modes)] if count_modes else [])
        )
        switches: dict[tuple[str, ...], int] = {k: i for i, k in enumerate(keys)}
        k: int = len(keys)
        fixed: Vector = np.array(
            [
                plans[key[1]]
                if key[0] == "plan"
                else req.model_fees.get(key[1], 0)
                if key[0] == "model"
                else 0
                for key in keys
            ],
            dtype=float,
        )
        static: list[Vector] = []
        bounds: list[float] = []
        for kind, active, bound in (
            ("plan", count_plans, req.max_plans),
            ("model", count_models, req.max_models),
            ("mode", count_modes, req.max_modes),
        ):
            if active and bound is not None:
                static.append(np.array([key[0] == kind for key in keys], dtype=float))
                bounds.append(bound)
        for group in groups:
            if len(group) > 1:
                static.append(
                    np.array(
                        [key[0] == "plan" and key[1] in group for key in keys],
                        dtype=float,
                    )
                )
                bounds.append(1)
        purchase: LinearConstraint | None = (
            LinearConstraint(csr_array(np.stack(static)), ub=np.array(bounds))
            if static
            else None
        )

        # Bounds from standalone resource rates are valid even if the
        # quality floor requires pairing with more accurate actions.
        p: Vector = np.array([r.p for r in routes])
        debit: Vector = np.array([r.api_usd * WEEKS_PER_MONTH for r in routes])
        review: Vector = np.array([req.review(r) for r in routes])
        duration: Vector = np.array([r.seconds or 0 for r in routes])
        scale: Vector = np.array(
            [
                req.variable_budget / (r.api_usd * WEEKS_PER_MONTH)
                if r.api_usd
                else 1 / max(r.use.values())
                for r in routes
            ]
        )
        limiting: list[tuple[str, ...]] = [
            ("API",)
            if r.api_usd
            else (r.plan, max(r.use, key=lambda pool: r.use[pool]))
            for r in routes
        ]
        for label, burn, capacity in (
            ("review", review, req.review_hours),
            ("agent", duration / 3600, req.agent_hours),
        ):
            if capacity is not None:
                for i in np.flatnonzero(burn * scale > capacity):
                    limiting[i] = (label,)
                scale[burn > 0] = np.minimum(scale[burn > 0], capacity / burn[burn > 0])
        constraints: list[dict[int, float]] = []
        lower: list[float] = []
        upper: list[float] = []

        def add_row(
            row: dict[int, float], cap: float = 0, *, equal: bool = False
        ) -> None:
            magnitude: float = max(abs(cap), max(map(abs, row.values()), default=0))
            if magnitude == 0:
                return
            constraints.append({i: x / magnitude for i, x in row.items() if x})
            lower.append(cap / magnitude if equal else -np.inf)
            upper.append(cap / magnitude)

        def vector(a: Vector) -> dict[int, float]:
            return {i: float(v) for i, v in enumerate(a * scale) if v}

        money: dict[int, float] = vector(debit)
        money.update({n + i: float(x) for i, x in enumerate(fixed) if x})
        if money:
            add_row(money, req.budget)
        if req.api_cap is not None and req.api_cap < req.budget:
            add_row(vector(debit), req.api_cap)
        if req.review_hours is not None:
            add_row(vector(review), req.review_hours)
        if req.agent_hours is not None:
            add_row(vector(duration / 3600), req.agent_hours)
        if req.max_latency is not None:
            add_row(vector(duration - req.max_latency))
        if req.floor:
            add_row(vector(req.floor - p))
        pivot: str = max(req.workload, key=lambda name: req.workload[name])
        for panel, weight in req.workload.items():
            mask: Vector = np.array([r.panel == panel for r in routes], dtype=float)
            if panel != pivot:
                add_row(vector(mask - weight), equal=True)
            if panel in req.floors:
                add_row(vector(mask * (req.floors[panel] - p)))

        meters: defaultdict[tuple[str, str], dict[int, float]] = defaultdict(dict)
        gated: defaultdict[tuple[int, tuple[str, ...]], dict[int, float]] = defaultdict(
            dict
        )
        for i, r in enumerate(routes):
            for pool, cost in r.use.items():
                if cost:
                    meters[(r.plan, pool)][i] = cost * scale[i]
            for switch in (("model", r.model), ("mode", *r.mode)):
                if switch in switches:
                    gated[switches[switch], limiting[i]][i] = 1
        # A scaled route consumes one unit of its own limiting resource.
        # Grouping equal bottlenecks gives the perspective constraint for
        # their shared activation and strengthens the branch relaxation.
        for (gate, _), linked in gated.items():
            linked[n + gate] = -1
            add_row(linked)
        for (plan, _), row in meters.items():
            if ("plan", plan) in switches:
                row[n + switches[("plan", plan)]] = -1
                add_row(row)
            else:
                add_row(row, 1)
        cols: list[int] = []
        coeff: list[float] = []
        offsets: list[int] = [0]
        for row in constraints:
            cols.extend(row)
            coeff.extend(row.values())
            offsets.append(len(cols))
        a: csr_array = csr_array(
            (coeff, cols, offsets), shape=(len(constraints), n + k), dtype=float
        )
        rows: _Rows = _Rows(a[:, :n], a[:, n:], np.array(lower), np.array(upper))
        return cls(routes, scale, p, rows, switches, purchase)

    def point(self, scaled: Vector) -> _Point:
        counts: Vector = np.maximum(0, scaled) * self.scale
        return _Point(counts, float(counts.sum()), float(self.p @ counts))

    def optimize(
        self,
        targets: Sequence[tuple[float, float]],
        *,
        mandatory: frozenset[int] = frozenset(),
        relax_without: int | None = None,
    ) -> tuple[Vector, float, _Point]:
        """Maximize weighted support values with one shared activation vector."""
        k: int = len(self.switches)
        size: int = len(targets)
        n: int = len(self.routes)
        cols: int = n * size + k
        rewards: Vector = np.concatenate(
            [w * (self.p - t) * self.scale for t, w in targets] + [np.zeros(k)]
        )
        # HiGHS also applies an absolute MIP gap. A universal unit-norm
        # objective can lose meaningful digits near S ≈ λ F.
        magnitude: float = max(float(np.max(np.abs(rewards))), 1e-14) / 1e5
        rows: list[LinearConstraint] = [self.rows.stack(size)]
        if self.purchase is not None:
            padded: csr_array = hstack(
                [csr_array((len(self.purchase.ub), size * n)), self.purchase.A],
                format="csr",
            )
            rows.append(LinearConstraint(padded, ub=self.purchase.ub))
        lb: Vector = np.zeros(cols)
        ub: Vector = np.ones(cols)
        for key in mandatory:
            lb[n * size + key] = 1
        if relax_without is not None:
            ub[n * size + relax_without] = 0
        opt: OptimizeResult = milp(
            -rewards / magnitude,
            integrality=np.r_[np.zeros(n * size), np.ones(k)]
            if relax_without is None
            else None,
            bounds=Bounds(lb, ub),
            constraints=rows,
            options={"mip_rel_gap": 0.0},
        )
        if not opt.success:
            raise RuntimeError(
                f"Portfolio optimization failed on {n} routes and {size} prices: {opt.message}"
            )
        dual: float | None = getattr(opt, "mip_dual_bound", None)
        upper: float = (
            -min(float(opt.fun), float(dual) if dual is not None else float(opt.fun))
            * magnitude
        )
        return np.rint(opt.x[n * size :]), upper, self.point(opt.x[:n])

    def support_function(self, switch: Vector) -> Callable[[float], _Point]:
        """Return the dispatch oracle for one fixed set of paid assets."""
        rows: _Rows = self.rows
        eq: NDArray[np.bool_] = np.isfinite(rows.lb)
        rhs: Vector = np.maximum(0, rows.ub - rows.activation @ switch)
        # A nonnegative row with no residual capacity disables every
        # positive column it touches. Removing them keeps expensive scenario
        # solves proportional to the purchased menu rather than the catalog.
        disabled: NDArray[np.bool_] = (rhs == 0) & (
            np.asarray(rows.dispatch.min(axis=1).toarray()).reshape(-1) >= 0
        )
        active: NDArray[np.bool_] = (
            np.asarray(rows.dispatch[disabled].sum(axis=0)).reshape(-1) == 0
        )
        if not active.any():
            idle: _Point = self.point(np.zeros_like(self.p))
            return lambda _price: idle
        aeq: csr_array = rows.dispatch[eq][:, active]
        aub: csr_array = rows.dispatch[~eq][:, active]

        def support(t: float) -> _Point:
            score: Vector = (self.p[active] - t) * self.scale[active]
            magnitude: float = max(float(np.max(np.abs(score))), 1e-14)
            opt: OptimizeResult = linprog(
                -score / magnitude,
                A_ub=aub,
                b_ub=rhs[~eq],
                A_eq=aeq,
                b_eq=rhs[eq],
                bounds=(0, 1),
                options={
                    "primal_feasibility_tolerance": 1e-9,
                    "dual_feasibility_tolerance": 1e-9,
                },
            )
            if not opt.success:
                raise RuntimeError(f"Fixed-menu support at {t:g} failed: {opt.message}")
            scaled: Vector = np.zeros_like(self.p)
            scaled[active] = opt.x
            return self.point(scaled)

        return support

    def frontier(self, switch: Vector) -> _Boundary:
        """For fixed purchases, recover every exposed price interval by LP."""
        support: Callable[[float], _Point] = self.support_function(switch)
        best: _Point = support(0)
        if best.s <= 0:
            return _Boundary([])
        idle: _Point = self.point(np.zeros_like(self.p))
        stack: list[tuple[_Point, _Point]] = [(best, idle)]
        intervals: list[tuple[float, float, _Point]] = []
        price: float = 0.0
        while stack:
            a, b = stack.pop()
            t: float = min(1.0, max(0.0, (a.s - b.s) / (a.n - b.n)))
            z: _Point = support(t)
            diff: float = (z.s - b.s) - t * (z.n - b.n)
            if diff > 1e-9 * best.s:
                if not a.n > z.n > b.n:
                    raise ArithmeticError(
                        f"Out-of-order portfolio frontier near price {t:g}"
                    )
                stack.extend(((z, b), (a, z)))
            elif t > price:
                intervals.append((price, t, a))
                price = t
        return _Boundary(intervals)


def _activate(program: _Program, selected: Sequence[Route]) -> Vector:
    enabled: Vector = np.zeros(len(program.switches))
    for r in selected:
        for key in (("plan", r.plan), ("model", r.model), ("mode", *r.mode)):
            if key in program.switches:
                enabled[program.switches[key]] = 1
    return enabled


def standalone_actions(routes: Sequence[Route]) -> dict[str, list[Action]]:
    """Whole seats and a one-monthly-dollar API lane on a single workload."""
    if len({r.panel for r in routes}) != 1:
        raise ValueError(
            "Supply routes for one panel; use solve() for mixed workloads."
        )
    groups: defaultdict[str, list[Action]] = defaultdict(list)
    for i, r in enumerate(routes):
        groups[r.plan].append(
            Action(
                str(i),
                r.p,
                {"budget": r.api_usd * WEEKS_PER_MONTH} if r.api_usd else r.use,
            )
        )
    return dict(groups)


def _decompose(program: _Program, req: Request) -> tuple[Vector, str] | None:
    """Add independent access lanes only when dispatch is uncoupled.

    Given purchases, API capacity scales with leftover dollars. Subscription
    support functions add pointwise over independent resources, so their
    integrated SPI values are the profits of a fixed-charge knapsack.
    """
    if (
        len(req.workload) > 1
        or req.floor
        or any(req.floors.values())
        or req.agent_hours is not None
        or req.review_hours is not None
        or req.max_latency is not None
        or any(req.model_fees.values())
    ):
        return None
    groups: dict[str, list[Action]] = standalone_actions(program.routes)
    if len(groups) == 1:
        actions: list[Action] = next(iter(groups.values()))
        # A grant and the primary route can expose the same mode. Only
        # equate a row cap to a mode cap for one-to-one mode labels.
        unique_modes: bool = len({r.mode for r in program.routes}) == len(actions)
        if single_pool(actions) and (req.max_modes is None or unique_modes):
            from reprod_lab.planning.sparse_spi import SparseChoice, select_spi

            menu: SparseChoice = select_spi(
                actions,
                max_rows=req.max_modes,
                max_models=req.max_models,
                model_by_label={str(i): r.model for i, r in enumerate(program.routes)},
            )
            return _activate(
                program, [program.routes[int(i)] for i in menu.labels]
            ), "common-meter"
    if any(key[0] != "plan" for key in program.switches):
        return None
    k: int = len(program.switches)
    profit: Vector = np.zeros(k + 1)
    fee: Vector = np.zeros(k + 1)
    for plan, options in groups.items():
        if plan == "API":
            profit[k] = Spectrum.of(options).index
            fee[k] = 1
        elif ("plan", plan) in program.switches:
            col: int = program.switches[("plan", plan)]
            profit[col] = Spectrum.of(options).index
            fee[col] = req.fee(program.routes[int(options[0].label)])
    constraints: list[LinearConstraint] = [LinearConstraint(fee, ub=req.budget)]
    if program.purchase is not None:
        matrix: csr_array = hstack(
            [program.purchase.A, csr_array((len(program.purchase.ub), 1))], format="csr"
        )
        constraints.append(LinearConstraint(matrix, ub=program.purchase.ub))
    answer: OptimizeResult = milp(
        -profit,
        integrality=np.r_[np.ones(k), 0],
        bounds=Bounds(
            0, np.r_[np.ones(k), req.variable_budget if "API" in groups else 0]
        ),
        constraints=constraints,
        options={"mip_rel_gap": 0.0},
    )
    if not answer.success:
        raise RuntimeError(f"Subscription knapsack failed: {answer.message}")
    return np.rint(answer.x[:k]), "independent-knapsack"


def _integrate(program: _Program, req: Request) -> tuple[_Boundary, float, int, str]:
    if not program.switches:
        fixed: _Boundary = program.frontier(np.zeros(0))
        return fixed, fixed.index, 1, "fixed-menu"
    independent: tuple[Vector, str] | None = _decompose(program, req)
    if independent is not None:
        selected, method = independent
        fixed = program.frontier(selected)
        return fixed, fixed.index, 1, method
    # max_y integral U_y(t) differs from integral max_y U_y(t). Sharing
    # switches across every price sample enforces the former. Chords majorize
    # each convex U_y; revealing the winner's kinks eliminates its entire gap.
    high: float = min(
        1.0,
        fsum(
            w * max(r.p for r in program.routes if r.panel == panel)
            for panel, w in req.workload.items()
        ),
    )
    if high == 0:
        return _Boundary([]), 0, 1, "support-refinement"
    grid: set[float] = {0.0, high}
    best: _Boundary = _Boundary([])
    ceiling: float = float("inf")
    iteration: int = 0
    mandatory: frozenset[int] = frozenset()
    while True:
        iteration += 1
        prices: list[float] = sorted(grid)
        # 2 × trapezoidal rule; the last ordinate is zero for every menu.
        targets: list[tuple[float, float]] = [
            (t, prices[i + 1] - (prices[i - 1] if i else 0.0))
            for i, t in enumerate(prices[:-1])
        ]
        if iteration == 2 and len(program.routes) > 100 and best.intervals:
            # A relaxed, price-coupled master excluding each purchased
            # subscription gives a valid upper bound on every portfolio
            # omitting it. Force the purchase only when that bound loses.
            chosen: set[str] = {
                r.plan
                for r, x in zip(program.routes, best.center(), strict=True)
                if x > 0
            }
            candidates: list[int] = [
                j
                for (kind, key, *_), j in program.switches.items()
                if kind == "plan" and key in chosen
            ]
            mandatory = frozenset(
                j
                for j in candidates
                if program.optimize(targets, relax_without=j)[1]
                < best.index * (1 - 1e-8)
            )
        switch, upper, _ = program.optimize(targets, mandatory=mandatory)
        ceiling = min(ceiling, upper)
        candidate: _Boundary = program.frontier(switch)
        if candidate.index > best.index:
            best = candidate
        if ceiling <= best.index * (1 + max(1e-8, req.spi_tolerance)) or not ceiling:
            break
        knots: set[float] = {t for t in candidate.prices if 0 < t < high}
        if not knots - grid:
            # The MILP may terminate a few ulps above the primal value.
            # Keep its bound visible, even at the numerical resolution limit.
            break
        grid.update(knots)
    return best, max(best.index, ceiling), iteration, "support-refinement"


def dispatch(routes: Sequence[Route], counts: Vector) -> list[Record]:
    """Translate a supported allocation into comparable per-route task shares."""
    totals: defaultdict[str, float] = defaultdict(float)
    for r, n in zip(routes, counts, strict=True):
        if n > 0:
            totals[r.panel] += float(n)
    total: float = fsum(totals.values())
    return [
        {
            "panel": r.panel,
            "plan": r.plan,
            "lane": r.lane,
            "model": r.model,
            "effort": r.effort,
            "p": r.p,
            "starts": float(n),
            "task_share": float(n) / total,
            "panel_task_share": float(n) / totals[r.panel],
            "passes": r.p * float(n),
            "failures": (1 - r.p) * float(n),
            "api_monthly": r.api_usd * float(n) * WEEKS_PER_MONTH,
        }
        for r, n in zip(routes, counts, strict=True)
        if n > 0
    ]


def _summarize(
    routes: list[Route],
    req: Request,
    counts: Vector,
    notes: list[str],
    method: str,
    value: float,
    upper: float,
    curve: _Boundary,
    iterations: int,
) -> Solution:
    active: list[tuple[Route, float]] = [
        (r, float(n)) for r, n in zip(routes, counts, strict=True) if n > 0
    ]
    starts: float = fsum(n for _, n in active)
    passes: float = fsum(r.p * n for r, n in active)
    quality: float | None = passes / starts if starts else None
    panels: list[Record] = []
    for panel, weight in req.workload.items():
        panel_starts: float = fsum(n for r, n in active if r.panel == panel)
        panel_passes: float = fsum(r.p * n for r, n in active if r.panel == panel)
        panels.append(
            {
                "panel": panel,
                "weight": weight,
                "floor": req.floors.get(panel, 0.0),
                "starts": panel_starts,
                "passes": panel_passes,
                "quality": panel_passes / panel_starts if panel_starts else None,
            }
        )
    plans: dict[str, float] = {r.plan: req.fee(r) for r, _ in active if not r.api_usd}
    models: set[str] = {r.model for r, _ in active}
    costs: dict[str, float] = {
        "subscriptions": fsum(plans.values()),
        "model_fees": fsum(req.model_fees.get(m, 0.0) for m in models),
        "api": fsum(r.api_usd * n * WEEKS_PER_MONTH for r, n in active),
    }
    spend: float = fsum(costs.values())
    resources: list[Record] = []

    def record(name: str, used: float, cap: float, plan: str | None = None) -> None:
        resources.append(
            {
                "name": name,
                "plan": plan,
                "used": used,
                "capacity": cap,
                "binding": isclose(used, cap, rel_tol=1e-7, abs_tol=1e-9),
            }
        )

    record("monthly_budget", spend, req.budget)
    if req.api_cap is not None:
        record("api_monthly", costs["api"], req.api_cap)
    if req.max_models is not None:
        record("models", len(models), req.max_models)
    if req.max_modes is not None:
        record("modes", len({r.mode for r, _ in active}), req.max_modes)
    if req.max_plans is not None:
        record("plans", len(plans), req.max_plans)
    if req.agent_hours is not None:
        record(
            "agent_hours",
            fsum((r.seconds or 0) * n / 3600 for r, n in active),
            req.agent_hours,
        )
    if req.review_hours is not None:
        record(
            "review_hours", fsum(req.review(r) * n for r, n in active), req.review_hours
        )
    if req.max_latency is not None and starts:
        record(
            "mean_seconds",
            fsum((r.seconds or 0) * n for r, n in active) / starts,
            req.max_latency,
        )
    usage: defaultdict[tuple[str, str], float] = defaultdict(float)
    for r, n in active:
        for key, v in r.use.items():
            usage[r.plan, key] += v * n
    for (plan, pool), burn in sorted(usage.items()):
        record(pool, burn, 1.0, plan)
    frontier: list[Record] = [
        {
            "price_from": a,
            "price_to": b,
            "penalty_from": a / (1 - a),
            "penalty_to": b / (1 - b) if b < 1 else None,
            "starts": point.n,
            "passes": point.s,
            "index_contribution": (b - a) * (2 * point.s - (a + b) * point.n),
            "choices": dispatch(routes, point.counts),
        }
        for a, b, point in curve.intervals
    ]
    bound: float = max(value, upper)
    gap: float = (bound - value) / value if value > 0 else (1.0 if bound else 0.0)
    status: Literal["optimal", "bounded", "idle", "infeasible"] = (
        "bounded" if gap > 1e-8 else "optimal"
    )
    if not routes:
        status = "infeasible"
    elif not starts:
        # A vanishingly small positive workload can fit even when a full
        # job cannot. Maximize N+S rather than guessing a minimum batch size.
        check: _Program = _Program.build(routes, req)
        access, _, _ = check.optimize([(-1.0, 1.0)])
        possible: _Point = check.support_function(access)(-1.0)
        if possible.n > 0:
            status = "idle"
            notes.append(
                "Positive service is feasible; the best net or verified value ties idling."
            )
        else:
            status = "infeasible"
            notes.append(
                "No positive service satisfies the joint access, workload and quality limits. Check the activation budget, model caps, exclusive groups and mean-latency limit."
            )
    if curve.intervals:
        notes.append(
            "Starts, costs and choices describe the centroid over active prices. Each frontier interval uses the same fixed eligibility decisions."
        )
    return Solution(
        status,
        req.objective,
        method,
        value,
        bound,
        gap,
        starts,
        passes,
        starts - passes,
        quality,
        spend,
        costs,
        panels,
        dispatch(routes, counts),
        resources,
        frontier,
        notes,
        iterations,
    )


def solve(routes: Sequence[Route], request: Request) -> Solution:
    """Select access under one monthly budget and route unlimited fresh work."""
    eligible, notes = _screen(routes, request)
    empty: _Boundary = _Boundary([])
    if not eligible:
        return _summarize(
            [], request, np.zeros(0), notes, "eligibility", 0.0, 0.0, empty, 0
        )
    program: _Program = _Program.build(eligible, request)
    if request.objective == "spi":
        curve, bound, iterations, method = _integrate(program, request)
        counts: Vector = curve.center() if curve.intervals else np.zeros(len(eligible))
        return _summarize(
            eligible,
            request,
            counts,
            notes,
            method,
            curve.index,
            bound,
            curve,
            iterations,
        )
    penalty: float = request.penalty if request.objective == "net" else 0.0
    pressure: float = penalty / (1 + penalty)
    switches, upper, _ = program.optimize([(pressure, 1 + penalty)])
    # Polish the integer decision in the fixed LP. Even a tiny MILP
    # feasibility residual on a disabled route can charge a whole extra fee.
    point: _Point = program.support_function(switches)(pressure)
    value: float = point.s - penalty * (point.n - point.s)
    if value <= 0:
        point = program.point(np.zeros(len(eligible)))
        value = 0.0
    return _summarize(
        eligible,
        request,
        point.counts,
        notes,
        "milp" if len(switches) else "lp",
        value,
        upper,
        empty,
        1,
    )
