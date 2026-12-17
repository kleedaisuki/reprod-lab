"""Commit subscriptions before the realized tier-calibration regime is known.

Each local regime is an already-repriced *complete* family menu. This solver
selects a deterministic purchase; pressure-dependent SPI dispatch is evaluated
inside each scenario. See docs/planning/robust-purchase.md for the separation oracle.
"""

from __future__ import annotations

from bisect import bisect_right
from collections import defaultdict
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from decimal import Decimal
from math import fsum, isclose, isfinite, prod
from pathlib import Path

from reprod_lab.catalog import rows
from reprod_lab.market.ledger import Listing, Record, Shelf, encode, summary, write

type Chain = dict[int, tuple[float, Cart]]
type Cart = tuple[int, ...]
type World = tuple[int, ...]

CALIBRATED: frozenset[str] = frozenset(
    {
        "openai_cache",
        "openai_low_probe",
        "claude_wokey_1123",
        "claude_wokey_1130",
        "claude_wokey_1207",
        "claude_pro_aba",
        "google_hydrogen",
        "google_modeldial",
        "google_p25",
        "google_p75",
        "kilo-live-v4",
    }
)
STRESS: frozenset[str] = CALIBRATED | frozenset(
    {
        "openai_staff_ratio",
        "openai_probe_transfer",
        "claude_max_fable",
        "google_nominal",
        "agg-peak",
        "github-base",
        "command-m3-list",
        "glm-flash-list",
    }
)


@dataclass(frozen=True, slots=True)
class _Family:
    name: str
    plans: tuple[str, ...]  # 0 = keep the dollars for API
    cents: tuple[int, ...]
    labels: tuple[str, ...]  # 0 = base
    gains: tuple[tuple[float, ...], ...]  # [local regime][plan]


@dataclass(frozen=True, slots=True)
class _Book:
    rates: dict[str, float]
    levels: dict[str, list[Record]]
    cases: dict[str, list[Record]]

    @classmethod
    def load(cls, market: Path, tiers: Path) -> _Book:
        return cls._from_records(
            rows(market / "plans.csv"),
            rows(tiers / "levels.csv"),
            rows(tiers / "scenarios.csv"),
        )

    @classmethod
    def project(cls, data: Path, panel: str) -> _Book:
        """Use the installed snapshot and only the requested panel's menus."""
        from reprod_lab.market.sources import market
        from reprod_lab.market.tiers import plan_levels, scenarios

        book: dict[Shelf, list[Listing]] = market(data, panels=[panel])
        direct: list[Listing] = book.get((panel, "api", "API"), [])
        return cls._from_records(
            [summary(direct, whole=True)] if direct else [],
            plan_levels(data, book),
            scenarios(data, book),
        )

    @classmethod
    def _from_records(
        cls, plans: Iterable[Record], seats: Iterable[Record], cases: Iterable[Record]
    ) -> _Book:
        rates: dict[str, float] = {
            r["panel"]: float(r["spi"]) / float(r["monthly_fee"])
            for r in plans
            if r["channel"] == "api" and r["metric"] == "binary" and float(r["spi"]) > 0
        }
        levels: defaultdict[str, list[Record]] = defaultdict(list)
        for r in seats:
            if r["scope"] == "plan" and r["currency"] == "USD":
                levels[r["panel"]].append(r)
        scenarios: defaultdict[str, list[Record]] = defaultdict(list)
        for r in cases:
            scenarios[r["panel"]].append(r)
        return cls(rates, dict(levels), dict(scenarios))

    def problem(
        self,
        panel: str,
        budget: float,
        *,
        families: Sequence[str] | None = None,
        plans: Sequence[str] | None = None,
        scenarios: Sequence[str] | None = None,
        policy: str = "calibrated",
        include_teams: bool = False,
    ) -> _Problem:
        if panel not in self.rates:
            raise ValueError(
                f"{panel}: need a binary board with a positive current direct API menu"
            )
        if not isfinite(budget) or budget <= 0:
            raise ValueError("budget must be a positive finite monthly USD amount")
        if policy not in ("calibrated", "stress"):
            raise ValueError("policy must be calibrated or stress")
        allowed: frozenset[str] = CALIBRATED if policy == "calibrated" else STRESS
        if scenarios is not None:
            allowed = frozenset(scenarios)
            if extra := allowed - STRESS:
                raise ValueError(
                    f"Unknown, promotional or incompatible regime(s): {sorted(extra)}"
                )
        eta: float = self.rates[panel]
        capacity: int = int(Decimal(str(budget)) * 100)
        offered: defaultdict[str, dict[str, tuple[int, float]]] = defaultdict(dict)
        for row in self.levels.get(panel, []):
            family: str = row["family"].removesuffix(" Business")
            plan: str = row["plan"]
            if (
                (not include_teams and row["fee_basis"] != "personal")
                or (families is not None and row["family"] not in families)
                or (plans is not None and plan not in plans)
            ):
                continue
            # Native floats and exported decimal strings must buy the same seats.
            cost: Decimal = Decimal(str(row["fee"])) * 100
            if cost != int(cost):
                raise ValueError(f"{plan}: fee is not in whole cents")
            if cost <= capacity:
                if plan in offered[family]:
                    raise ValueError(f"Duplicate series: {panel} {plan}")
                offered[family][plan] = (int(cost), float(row["spi"]))
        overrides: defaultdict[str, dict[str, dict[str, float]]] = defaultdict(dict)
        for row in self.cases.get(panel, []):
            family, plan, label = row["family"], row["plan"], row["scenario"]
            family = family.removesuffix(" Business")
            if label not in allowed or plan not in offered.get(family, {}):
                continue
            if not isclose(
                float(row["base_spi"]),
                offered[family][plan][1],
                rel_tol=1e-8,
                abs_tol=1e-10,
            ):
                raise ValueError(
                    f"{panel} {plan}/{label}: regenerate the tiers and market together"
                )
            overrides[family].setdefault(label, {})[plan] = float(row["spi"])
        groups: list[_Family] = []
        for family, menu in sorted(offered.items()):
            ordered: list[str] = sorted(menu, key=lambda k: menu[k])
            fees: tuple[int, ...] = (0, *(menu[k][0] for k in ordered))
            labels: list[str] = []
            gains: list[tuple[float, ...]] = []
            for label, changes in [("base", {}), *sorted(overrides[family].items())]:
                local: tuple[float, ...] = (
                    0.0,
                    *(
                        changes.get(k, menu[k][1]) - menu[k][0] / 100 * eta
                        for k in ordered
                    ),
                )
                if local not in gains:
                    labels.append(label)
                    gains.append(local)
            groups.append(
                _Family(family, ("", *ordered), fees, tuple(labels), tuple(gains))
            )
        return _Problem(panel, budget, capacity, eta, tuple(groups))


@dataclass(frozen=True, slots=True)
class _Problem:
    panel: str
    budget: float
    cents: int
    rate: float
    groups: tuple[_Family, ...]

    @property
    def direct(self) -> float:
        return self.rate * self.budget

    @property
    def base(self) -> World:
        return (0,) * len(self.groups)

    def cost(self, y: Cart) -> float:
        return sum(f.cents[i] for f, i in zip(self.groups, y, strict=True)) / 100

    def names(self, y: Cart) -> list[str]:
        return [f.plans[i] for f, i in zip(self.groups, y, strict=True) if i]

    def value(self, y: Cart, s: World) -> float:
        return self.direct + fsum(
            f.gains[j][i] for f, i, j in zip(self.groups, y, s, strict=True)
        )

    def best(self, s: World) -> Cart:
        return self._knapsack([f.gains[j] for f, j in zip(self.groups, s, strict=True)])

    def maximin(self) -> Cart:
        """Maximize guaranteed units, distinct from preserving the oracle ratio."""
        return self._knapsack(
            [tuple(min(col) for col in zip(*f.gains, strict=True)) for f in self.groups]
        )

    def _knapsack(self, rewards: Sequence[tuple[float, ...]]) -> Cart:
        """One choice per family. Preserve only undominated cost/reward pairs."""
        candidates: dict[int, tuple[float, Cart]] = {0: (0.0, ())}
        for family, local in zip(self.groups, rewards, strict=True):
            candidates = _add_family(candidates, family, local, self.cents)
        return next(reversed(candidates.values()))[1]

    def adversary(self, y: Cart, rho: float) -> World:
        """Maximize rho V_s(z)−V_s(y) jointly over affordable rivals and worlds."""
        rewards: list[tuple[float, ...]] = []
        labels: list[tuple[int, ...]] = []
        for f, i in zip(self.groups, y, strict=True):
            worst: list[tuple[float, int]] = [
                max((rho * state[k] - state[i], -j) for j, state in enumerate(f.gains))
                for k in range(len(f.plans))
            ]
            rewards.append(tuple(v for v, _ in worst))
            labels.append(tuple(-j for _, j in worst))
        rival: Cart = self._knapsack(rewards)
        return tuple(path[k] for path, k in zip(labels, rival, strict=True))

    def assess(self, y: Cart) -> _Assessment:
        # Dinkelbach updates strictly descend through a finite set of ratios.
        s: World = self.base
        oracle: Cart = self.best(s)
        ratio: float = self.value(y, s) / self.value(oracle, s)
        while True:
            witness: World = self.adversary(y, ratio)
            rival: Cart = self.best(witness)
            next_ratio: float = self.value(y, witness) / self.value(rival, witness)
            if next_ratio >= ratio - 1e-12:
                return _Assessment(y, ratio, s, oracle)
            ratio, s, oracle = next_ratio, witness, rival

    def report(self, check: _Assessment) -> Record:
        y: Cart = check.cart
        s: World = check.world
        low: World = tuple(
            min(range(len(f.gains)), key=lambda j: f.gains[j][i])
            for f, i in zip(self.groups, y, strict=True)
        )
        return {
            "plans": self.names(y),
            "fees": self.cost(y),
            "api_balance": self.budget - self.cost(y),
            "nominal_spi": self.value(y, self.base),
            "minimum_spi": self.value(y, low),
            "minimum_world": {
                f.name: f.labels[j] for f, j in zip(self.groups, low, strict=True) if j
            },
            "worst_retained": check.ratio,
            "witness": {
                f.name: f.labels[j] for f, j in zip(self.groups, s, strict=True) if j
            },
            "witness_spi": self.value(y, s),
            "oracle_spi": self.value(check.oracle, s),
            "oracle_plans": self.names(check.oracle),
        }


@dataclass(frozen=True, slots=True)
class _Assessment:
    cart: Cart
    ratio: float
    world: World
    oracle: Cart


def _add_family(
    candidates: Chain, family: _Family, local: tuple[float, ...], capacity: int
) -> Chain:
    # The rival's skip action can have nonzero separation reward.
    opts: list[tuple[int, float, int]] = []
    peak: float = -float("inf")
    for i, (fee, reward) in enumerate(zip(family.cents, local, strict=True)):
        if reward > peak:
            opts.append((fee, reward, i))
            peak = reward
    expanded: dict[int, tuple[float, Cart]] = {}
    for prev, (profit, cart) in candidates.items():
        for fee, reward, i in opts:
            cost: int = prev + fee
            if cost > capacity:
                break
            if cost not in expanded or profit + reward > expanded[cost][0]:
                expanded[cost] = (profit + reward, (*cart, i))
    candidates = {}
    peak = -float("inf")
    for amount, item in sorted(expanded.items()):
        if item[0] > peak:
            candidates[amount] = item
            peak = item[0]
    return candidates


def _master(p: _Problem, cuts: dict[World, float], seed: Cart) -> tuple[Cart, float]:
    """Maximize the worst revealed ratio, then base SPI, with exact suffix bounds."""
    # Suffix knapsacks can choose a different completion in each world.
    # This relaxation upper-bounds every common completion of a prefix.
    order: list[int] = sorted(
        range(len(p.groups)), key=lambda i: -max(max(v) for v in p.groups[i].gains)
    )
    suffixes: list[list[tuple[tuple[int, ...], tuple[float, ...]]]] = []
    for s in cuts:
        tail: Chain = {0: (0.0, ())}
        bounds: list[tuple[tuple[int, ...], tuple[float, ...]]] = [((0,), (0.0,))]
        for j in reversed(order):
            group: _Family = p.groups[j]
            tail = _add_family(tail, group, group.gains[s[j]], p.cents)
            bounds.append((tuple(tail), tuple(v[0] for v in tail.values())))
        suffixes.append(list(reversed(bounds)))

    best: Cart = seed
    score: tuple[float, float] = (
        min(p.value(seed, s) / den for s, den in cuts.items()),
        p.value(seed, p.base),
    )
    selection: list[int] = [0] * len(order)

    def visit(depth: int, cash: int, gains: tuple[float, ...]) -> None:
        nonlocal best, score
        high: float = 1.0
        nominal: float = 0.0
        for a, (gain, den) in enumerate(zip(gains, cuts.values(), strict=True)):
            prices, profits = suffixes[a][depth]
            peak: float = gain + profits[bisect_right(prices, cash) - 1]
            if a == 0:
                nominal = peak
            high = min(high, peak / den)
        if high < score[0] - 1e-12 or (
            high <= score[0] + 1e-12 and nominal <= score[1] * (1 + 1e-12)
        ):
            return
        if depth == len(order):
            best = tuple(selection)
            score = (high, nominal)
            return
        j: int = order[depth]
        f: _Family = p.groups[j]
        for k, fee in enumerate(f.cents):
            if fee > cash:
                break
            selection[j] = k
            visit(
                depth + 1,
                cash - fee,
                tuple(g + f.gains[s[j]][k] for g, s in zip(gains, cuts, strict=True)),
            )

    visit(0, p.cents, (p.direct,) * len(cuts))
    return best, score[0]


def _solve(p: _Problem) -> Record:
    initial: _Assessment = p.assess(p.best(p.base))
    best: _Assessment = initial
    upper: float = 1.0
    cuts: dict[World, float] = {p.base: p.value(initial.cart, p.base)}
    candidate: _Assessment = initial
    while candidate.ratio < upper - 1e-10:
        if candidate.world in cuts:
            raise ArithmeticError(
                f"Separation stalled on {p.panel}, budget {p.budget}, retained {candidate.ratio:.12g}, upper {upper:.12g}"
            )
        cuts[candidate.world] = p.value(candidate.oracle, candidate.world)
        cart, bound = _master(p, cuts, best.cart)
        upper = min(upper, bound)
        candidate = p.assess(cart)
        if candidate.ratio > best.ratio or (
            isclose(candidate.ratio, best.ratio, rel_tol=1e-12)
            and p.value(candidate.cart, p.base) > p.value(best.cart, p.base)
        ):
            best = candidate
        if best.ratio >= upper - 1e-10:
            break
    conservative: Cart = p.maximin()
    absolute: _Assessment = (
        initial
        if conservative == initial.cart
        else best
        if conservative == best.cart
        else p.assess(conservative)
    )
    return {
        "panel": p.panel,
        "budget": p.budget,
        "api_spi": p.direct,
        "api_rate": p.rate,
        "affordable_plans": sum(len(f.plans) - 1 for f in p.groups),
        "worlds": prod(len(f.labels) for f in p.groups),
        "cuts": len(cuts),
        "upper_bound": max(best.ratio, upper),
        "gap": max(0.0, upper - best.ratio),
        "nominal": p.report(initial),
        "robust": p.report(best),
        "maximin": p.report(absolute),
        "retention_gain": best.ratio - initial.ratio,
        "base_tradeoff": 1 - p.value(best.cart, p.base) / cuts[p.base],
        "regimes": {f.name: list(f.labels) for f in p.groups if len(f.labels) > 1},
    }


def _switches(p: _Problem) -> list[Record]:
    """Reoptimize every other family for each forced purchase or exclusion.

    A single tier's SPI may move without changing its fee. Every cart
    containing it then moves by the same amount, hence one exact threshold.
    """
    rows_out: list[Record] = []
    baseline: Cart = p.best(p.base)
    for j, f in enumerate(p.groups):
        chain: Chain = {0: (0.0, ())}
        for i, other in enumerate(p.groups):
            if j != i:
                chain = _add_family(chain, other, other.gains[0], p.cents)
        fees: tuple[int, ...] = tuple(chain)
        outside: list[tuple[float, Cart]] = [
            chain[fees[bisect_right(fees, p.cents - c) - 1]] for c in f.cents
        ]
        forced: list[float] = [
            p.direct + rest[0] + f.gains[0][i] for i, rest in enumerate(outside)
        ]
        for k, plan in enumerate(f.plans[1:], 1):
            rival: int = max(
                (i for i in range(len(forced)) if i != k), key=forced.__getitem__
            )
            fee: float = f.cents[k] / 100
            basis: float = f.gains[0][k] + p.rate * fee
            gap: float = forced[rival] - forced[k]
            alt: Cart = outside[rival][1]
            replacement: Cart = (*alt[:j], rival, *alt[j:])
            margins: list[float] = [
                state[k]
                + outside[k][0]
                - max(state[i] + outside[i][0] for i in range(len(forced)) if i != k)
                for state in f.gains
            ]
            minimum: int = min(range(len(margins)), key=margins.__getitem__)
            maximum: int = max(range(len(margins)), key=margins.__getitem__)
            rows_out.append(
                {
                    "family": f.name,
                    "plan": plan,
                    "fee": fee,
                    "in_nominal": int(baseline[j] == k),
                    "plan_spi": basis,
                    "critical_spi": basis + gap,
                    "critical_multiplier": (basis + gap) / basis if basis > 0 else None,
                    "forced_portfolio": forced[k],
                    "excluded_portfolio": forced[rival],
                    "replacement_plans": encode(p.names(replacement)),
                    "joint_min_margin": margins[minimum],
                    "joint_min_label": f.labels[minimum],
                    "joint_max_margin": margins[maximum],
                    "joint_max_label": f.labels[maximum],
                }
            )
    return rows_out


def choose(
    market: Path,
    tiers: Path | None = None,
    *,
    panel: str = "terminal",
    budget: float = 20.0,
    families: Sequence[str] | None = None,
    plans: Sequence[str] | None = None,
    scenarios: Sequence[str] | None = None,
    policy: str = "calibrated",
    include_teams: bool = False,
) -> Record:
    """Compare optimizing the base schedule with protecting a fixed purchase.

    Pass one data directory to project this panel directly, or the two
    published market and tier directories to reuse an audited snapshot.
    The return ratio compares the same purchased menu under each realized
    regime to an oracle that could purchase after observing that regime.
    Alternative calibrations are scenarios, not confidence quantiles.
    """
    for key, selection in (
        ("plans", plans),
        ("families", families),
        ("scenarios", scenarios),
    ):
        if selection is not None and (
            isinstance(selection, str) or not all(isinstance(s, str) for s in selection)
        ):
            raise ValueError(f"{key}: supply a list of names")
    book: _Book = (
        _Book.project(market, panel) if tiers is None else _Book.load(market, tiers)
    )
    p: _Problem = book.problem(
        panel,
        budget,
        families=families,
        plans=plans,
        scenarios=scenarios,
        policy=policy,
        include_teams=include_teams,
    )
    return {
        **_solve(p),
        "nominal_switches": [r for r in _switches(p) if r["in_nominal"]],
        "policy": policy if scenarios is None else "explicit",
        "access": "all USD billing units" if include_teams else "personal USD seats",
        "assumptions": [
            "One tier per family; current direct API menu handles remaining dollars.",
            "Independent local regimes; one entire repriced schedule per family with base values for unchanged rows.",
            "Purchase before learning the regime. Dispatch after calibration. Ordinary recurring fees and core allowances only.",
        ],
    }


def _line(out: Record, policy: str, scope: str) -> Record:
    record: Record = {"panel": out["panel"], "policy": policy, "scope": scope}
    for key in (
        "budget",
        "api_spi",
        "api_rate",
        "affordable_plans",
        "worlds",
        "cuts",
        "upper_bound",
        "gap",
        "retention_gain",
        "base_tradeoff",
    ):
        record[key] = out[key]
    for key in ("nominal", "robust", "maximin"):
        for field, value in out[key].items():
            record[f"{key}_{field}"] = (
                encode(value) if isinstance(value, (list, dict)) else value
            )
    record["regimes"] = encode(out["regimes"])
    return record


def run(market: Path, tiers: Path) -> None:
    """Produce the comparison and its audit trail from published price tables."""
    book: _Book = _Book.load(market, tiers)
    outcomes: list[Record] = []
    thresholds: list[Record] = []
    scopes: dict[str, tuple[str, ...] | None] = {
        "personal": None,
        "three": ("ChatGPT", "Claude", "Google AI"),
    }
    for panel in sorted(book.rates.keys() & book.levels.keys()):
        for scope, families in scopes.items():
            for policy in ("calibrated", "stress"):
                for budget in (20.0, 40.0, 50.0, 100.0, 120.0, 200.0, 300.0, 500.0):
                    p: _Problem = book.problem(
                        panel, budget, policy=policy, families=families
                    )
                    if p.groups:
                        outcomes.append(_line(_solve(p), policy, scope))
                        if scope == "personal" and policy == "calibrated":
                            thresholds.extend(
                                {"panel": panel, "budget": budget, **row}
                                for row in _switches(p)
                            )
    write(tiers / "purchases.csv", outcomes)
    write(tiers / "purchases_switches.csv", thresholds)
