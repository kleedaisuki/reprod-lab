"""Whole-cart finite renewal optima, direct dispatch witnesses, and scaling counts.

Run with the project's Python environment: uv run python paper/analysis/finite_cycles.py
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Iterator
from decimal import Decimal
from math import ceil, comb, fsum, isclose
from pathlib import Path

import numpy as np
from numpy.typing import NDArray
from scipy.optimize import OptimizeResult, linprog

from reprod_lab.catalog import WEEKS_PER_MONTH
from reprod_lab.market.ledger import Listing, Record, Shelf, encode, write
from reprod_lab.market.sources import market
from reprod_lab.planning.budget import BudgetBook
from reprod_lab.planning.portfolio import Route
from reprod_lab.planning.quality import (
    QualityBand,
    _Cart,
    _carts,
    _shape,
    quality_curve,
)
from reprod_lab.planning.rotation import Rotation, rotation_at
from reprod_lab.planning.routes import eligible_seats, from_book

PAPER: Path = Path(__file__).resolve().parents[1]
DATA: Path = PAPER.parent / "data"
OUT: Path = PAPER / "data"
Q: float = 0.67
B: Decimal = Decimal(20)
type Counts = tuple[int, ...]
type Families = tuple[tuple[str, ...], ...]
type Vector = NDArray[np.float64]


def count_carts(book: BudgetBook, families: Families, budget: Decimal) -> int:
    ways: Counter[Decimal] = Counter({Decimal(0): 1})
    for family in families:
        more: Counter[Decimal] = ways.copy()
        for plan in family:
            for spent, n in ways.items():
                total: Decimal = spent + book.fees[plan]
                if total <= budget:
                    more[total] += n
        ways = more
    return sum(ways.values())


def compositions(n: int, m: int) -> Iterator[Counts]:
    if m == 1:
        yield (n,)
    else:
        for i in range(n + 1):
            for tail in compositions(n - i, m - 1):
                yield (i, *tail)


def support(book: BudgetBook, cart: _Cart, t: float) -> float:
    return fsum(book.spectra[p].support(t) for p in cart.plans) + float(
        B - cart.fee
    ) * book.spectra["API"].support(t)


def alignment(
    book: BudgetBook, carts: list[_Cart], rotation: Rotation, dual: float
) -> tuple[float, float]:
    """Certify the one-sided slopes for every n >= 2 from the two exposed carts."""
    assert len(rotation.phases) == 2
    low, high = rotation.phases
    low_surplus: float = low.passes - Q * low.starts
    high_surplus: float = high.passes - Q * high.starts
    gap: float = high_surplus - low_surplus
    medium: Route = next(
        r
        for r in book.routes
        if r.plan == "ChatGPT Plus"
        and r.model == "GPT-6.3 Astra"
        and r.effort == "medium"
    )
    starts: float = 1 / max(medium.use.values())
    span: float = low_surplus - (medium.p - Q) * starts
    left: float = (medium.p * starts - low.passes) / span
    right: float = -low.passes / low_surplus
    assert 0 < left < dual < right and span > gap
    costs: dict[tuple[str, ...], _Cart] = {tuple(sorted(c.plans)): c for c in carts}
    for phase in rotation.phases:
        target: _Cart = costs.pop(tuple(sorted(phase.band.plans)))
        for eta in (left, dual, right):
            envelope: float = (1 + eta) * support(book, target, eta * Q / (1 + eta))
            own: float = phase.passes + eta * (phase.passes - Q * phase.starts)
            assert isclose(envelope, own, abs_tol=1e-10)
    slack: float = min(
        rotation.passes - (1 + dual) * support(book, c, dual * Q / (1 + dual))
        for c in costs.values()
    )
    down: float = gap * (dual - left)
    up: float = gap * (right - dual)
    peak: float = down * up / (down + up)
    assert slack > peak
    # From n=3 on both candidates are feasible. At n=2 check the direction
    # that wins without requiring a positive number of rounded-down L phases.
    assert 1 / 3 <= low.time_share < 0.5 and 2 * low.time_share > up / (up + down)
    write(
        OUT / "finite-alignment.csv",
        [
            {
                "quality": Q,
                "low_surplus": low_surplus,
                "high_surplus": high_surplus,
                "low_time_share": low.time_share,
                "low_task_share": low.task_share,
                "eta_min": left,
                "eta_exposing": dual,
                "eta_max": right,
                "down_slope": down,
                "up_slope": up,
                "max_count_gap": peak,
                "other_cart_loss": slack,
                "down_surplus_available": span,
                "switch_fraction": up / (up + down),
            }
        ],
    )
    return down, up


def dispatch(
    book: BudgetBook, carts: list[_Cart], counts: Counts, dual: float, ideal: float
) -> tuple[list[Record], float, float]:
    """Recover a primal allocation from raw route charges, with one block per active cart."""
    columns: list[tuple[int, int, Route, dict[str, float]]] = []
    for j, (cart, k) in enumerate(zip(carts, counts, strict=True)):
        if not k:
            continue
        for r in book.routes:
            if r.plan in cart.plans:
                columns.append((j, k, r, dict(r.use)))
            if r.plan == "API" and cart.fee < B:
                columns.append(
                    (
                        j,
                        k,
                        r,
                        {"cash": WEEKS_PER_MONTH * r.api_usd / float(B - cart.fee)},
                    )
                )
    resources: dict[tuple[int, str, str], int] = {}
    for j, _, r, debits in columns:
        for meter in debits:
            resources.setdefault((j, r.plan, meter), len(resources))
    a: Vector = np.zeros((len(resources) + 1, len(columns)))
    gains: Vector = np.zeros(len(columns))
    for idx, (j, k, r, debits) in enumerate(columns):
        for label, charge in debits.items():
            a[resources[j, r.plan, label], idx] = charge
        a[-1, idx] = k * (Q - r.p)
        gains[idx] = k * r.p
    result: OptimizeResult = linprog(
        -gains, A_ub=a, b_ub=np.r_[np.ones(len(resources)), 0.0], method="highs"
    )
    assert result.success, result.message
    rows: list[Record] = []
    for j, k in enumerate(counts):
        if not k:
            continue
        modes: list[Record] = [
            {
                "plan": r.plan,
                "model": r.model,
                "effort": r.effort,
                "starts": float(x),
                "p": r.p,
            }
            for (cart_id, _, r, _), x in zip(columns, result.x, strict=True)
            if cart_id == j and x > 1e-10
        ]
        n: float = fsum(item["starts"] for item in modes)
        s: float = fsum(item["starts"] * item["p"] for item in modes)
        surplus: float = s - Q * n
        loss: float = ideal - (s + dual * surplus)
        assert loss >= -1e-9
        # Report exact ties rather than a signed floating-point residue.
        if abs(loss) < 1e-10:
            loss = 0.0
        rows.append(
            {
                "cycles": sum(counts),
                "occurrences": k,
                "plans": encode(sorted(carts[j].plans)),
                "api_available": float(B - carts[j].fee),
                "starts": n,
                "passes": s,
                "surplus": surplus,
                "support_loss": loss,
                "modes": encode(modes),
            }
        )
    rows.sort(key=lambda r: r["surplus"], reverse=True)
    total: float = 0.0
    for row in rows:
        total += row["surplus"] * row["occurrences"]
        assert total >= -1e-8
    return rows, -float(result.fun) / sum(counts), total / sum(counts)


def horizons(
    book: BudgetBook, carts: list[_Cart], grid: list[float], rotation: Rotation
) -> None:
    assert len(rotation.phases) == 2
    low, high = rotation.phases
    price: float = (low.passes - high.passes) / (low.starts - high.starts)
    dual: float = price / (Q - price)
    target: float = rotation.passes
    down_slope, up_slope = alignment(book, carts, rotation, dual)
    assert isclose(
        target,
        max(support(book, c, price) for c in carts) * Q / (Q - price),
        rel_tol=1e-10,
    )
    quotes: Vector = np.array(
        [[Q * support(book, c, t) / (Q - t) for t in grid if t < Q] for c in carts]
    )
    terms: list[Record] = []
    witnesses: list[Record] = []
    for n in range(1, 25):
        alternatives: list[Counts] = list(compositions(n, len(carts)))
        assert len(alternatives) == comb(n + len(carts) - 1, len(carts) - 1)
        scores: Vector = (np.array(alternatives) @ quotes).min(axis=1) / n
        selected: int = int(scores.argmax())
        counts: Counts = alternatives[selected]
        allocation, rate, slack = dispatch(book, carts, counts, dual, target)
        assert isclose(rate, float(scores[selected]), rel_tol=1e-10)
        penalty: float = (
            fsum(r["support_loss"] * r["occurrences"] for r in allocation) / n
        )
        assert isclose(target - rate, penalty + dual * slack, abs_tol=1e-9)
        k: int = rotation.schedule(n).count(0)
        fraction: float = n * low.time_share - k
        certificate: float = min(down_slope * fraction, up_slope * (1 - fraction))
        assert target - rate >= certificate / n - 1e-10
        if n >= 2:
            assert isclose(target - rate, certificate / n, abs_tol=1e-10)
        prefix: float = (k * low.passes + (n - k) * high.passes) / n
        starts: float = (k * low.starts + (n - k) * high.starts) / n
        # For a known horizon we can also round the low-phase count up
        # and thin its dispatch using the surplus from complete high cycles.
        up: int = ceil(n * low.time_share)
        thin: float = (n - up) * low.time_share / (up * high.time_share)
        assert 0 <= thin <= 1 + 1e-10
        upper: float = ((n - up) * high.passes + up * thin * low.passes) / n
        rays: float = max(upper, prefix)
        assert rays <= rate + 1e-10
        if n > 1:
            thinned_starts: float = (
                (n - up) * high.starts + up * thin * low.starts
            ) / n
            assert isclose(upper, Q * thinned_starts, abs_tol=1e-10)
        assert isclose(
            target - rays,
            min(
                (n * low.time_share - k) * (low.passes - high.passes),
                (up - n * low.time_share) * target / high.time_share,
            )
            / n,
            abs_tol=1e-10,
        )
        assert (
            prefix >= Q * starts - 1e-10
            and prefix <= rate + 1e-10
            and rate <= target + 1e-10
        )
        assert target - prefix < (low.passes - high.passes) / n
        terms.append(
            {
                "cycles": n,
                "counts_tested": len(alternatives),
                "floor": Q,
                "monthly_budget": int(B),
                "optimum": rate,
                "prefix_policy": prefix,
                "prefix_quality": prefix / starts,
                "prefix_low_count": k,
                "ceil_low_count": up,
                "ceil_low_utilization": thin,
                "ceil_policy": upper,
                "two_ray_policy": rays,
                "dispatch_gain_over_rays": 0
                if abs(rate - rays) < 1e-10
                else rate - rays,
                "rotation_limit": target,
                "optimality_gap": target - rate,
                "mean_support_loss": penalty,
                "priced_surplus": 0.0 if abs(dual * slack) < 1e-10 else dual * slack,
                "dual_multiplier": dual,
                "exposing_price": price,
            }
        )
        witnesses.extend(allocation)
    write(OUT / "finite-cycles.csv", terms)
    write(OUT / "finite-dispatch.csv", witnesses)


def main() -> None:
    panel: dict[Shelf, list[Listing]] = market(DATA, panels=["terminal"])
    families: Families = tuple(eligible_seats(DATA, panel).values())
    names: set[str] = {"API"}.union(*families)
    book: BudgetBook = BudgetBook.of([r for r in from_book(panel) if r.plan in names])
    grid: list[float] = sorted(
        {0.0, *(b.marginal for s in book.spectra.values() for b in s.bands)}
    )
    scale: list[Record] = []
    for budget in (B, Decimal(100), Decimal(500)):
        carts: list[_Cart] = _carts(book, budget, families, None)
        bands: tuple[QualityBand, ...] = quality_curve(
            book, float(budget), exclusive=families
        )
        scale.append(
            {
                "budget": int(budget),
                "seats": len(names) - 1,
                "families": len(families),
                "prices": len(grid),
                "affordable_carts": count_carts(book, families, budget),
                "surviving_carts": len(carts),
                "inverse_pieces": sum(len(_shape(book, c, budget)) for c in carts),
                "fixed_intervals": len(bands),
            }
        )
        if budget == B:
            rotation: Rotation | None = rotation_at(bands, Q)
            assert rotation is not None
            horizons(book, carts, grid, rotation)
    write(OUT / "finite-scale.csv", scale)


if __name__ == "__main__":
    main()
