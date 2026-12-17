"""What a model SPI transports across tasks, billing rules and effort menus.

All joins are exact on model and workload. Price comparisons also intersect
efforts, so that a new menu option is never mistaken for a cheaper meter.
"""

from __future__ import annotations

import json
from collections import defaultdict
from collections.abc import Iterator, Sequence
from dataclasses import dataclass, replace
from functools import cached_property
from itertools import combinations
from math import comb, exp, isclose, sqrt
from pathlib import Path
from typing import Any

import numpy as np
from numpy.typing import NDArray
from scipy.stats import rankdata

from reprod_lab.capacity import Action, single_pool
from reprod_lab.catalog import EFFORTS, WEEKS_PER_MONTH, rows
from reprod_lab.market.ledger import BUDGET, CHANCE, write
from reprod_lab.saturation import Spectrum

type Matrix = NDArray[np.float64]
type Record = dict[str, Any]
type Lane = tuple[str, str, str]  # channel, plan, currency
type Board = dict[str, Cell]
type Panels = dict[str, Board]


def _ratio(top: float, bottom: float) -> float | None:
    return float(top / bottom) if bottom else None


def _centered(values: Matrix) -> Matrix:
    # Left/right insertion positions are the endpoints of each tie block.
    # Their sum minus n is twice the centered midrank. Avoid routing every
    # small leave-one-provider-out comparison through a full stats wrapper.
    order: Matrix = np.sort(values)
    return (
        order.searchsorted(values) + order.searchsorted(values, "right") - len(order)
    ).astype(float)


def _rho(a: Matrix, b: Matrix) -> float | None:
    x: Matrix = _centered(a)
    y: Matrix = _centered(b)
    return _ratio(float(x @ y), sqrt(float(x @ x) * float(y @ y)))


def _relative_logs(a: Matrix, b: Matrix) -> tuple[float | None, float | None]:
    # Remove the unknown common scale of a new source in log loss.
    ok: NDArray[np.bool_] = (a > 0) & (b > 0)
    if not ok.any():
        return None, None
    shift: Matrix = np.log(b[ok]) - np.log(a[ok])
    center: float = float(np.median(shift))
    return exp(center), exp(float(np.abs(shift - center).mean()))


def _contribution(y: Matrix, component: Matrix) -> float | None:
    """Signed share of spread, symmetric about the mean, additive over components."""
    if len(y) < 2 or np.ptp(y) <= 1e-12:
        return None
    centered: Matrix = y - y.mean()
    return float((component - component.mean()) @ centered / (centered @ centered))


@dataclass(frozen=True)
class Cell:
    provider: str
    f: Spectrum

    @cached_property
    def i(self) -> float:
        return self.f.index

    @property
    def peak(self) -> float:
        return self.f.curve.knots[-1].p

    @cached_property
    def best_h(self) -> str:
        return max(self.actions, key=lambda a: a.p * a.p / max(a.use.values())).label

    @cached_property
    def row_scores(self) -> dict[str, float]:
        return {a.label: a.p**2 / max(a.use.values()) for a in self.actions}

    @cached_property
    def actions(self) -> tuple[Action, ...]:
        return tuple(self.f.curve.actions.values())

    @cached_property
    def cheap(self) -> float:
        if not single_pool(self.actions):
            # Two complementary bottlenecks can buy more starts together
            # than either mode alone. Count all starts, even failures.
            return 1 / Spectrum.of(replace(a, p=1.0) for a in self.actions).raw
        return min(max(a.use.values()) for a in self.actions)

    def only(self, levels: set[str]) -> Cell:
        if len(levels) == len(self.f.curve.actions):
            return self
        return Cell(
            self.provider, Spectrum.of(a for a in self.actions if a.label in levels)
        )


def _read(market: Path) -> dict[Lane, Panels]:
    # Per-plan units: a 20-currency monthly spend rate. For subscriptions
    # scale all limits together as a price index, not a fractional seat.
    groups: dict[tuple[Lane, str, str], list[Action]] = defaultdict(list)
    for r in rows(market / "rows.csv"):
        if r["metric"] != "binary":
            continue
        lane: Lane = (r["channel"], r["plan"], r["currency"])
        scale: float = float(r["monthly_fee"]) / BUDGET
        use: dict[str, float] = json.loads(r["use"])
        groups[lane, r["panel"], r["model"]].append(
            Action(
                r["effort"],
                float(r["p"]),
                {k: float(v) * scale for k, v in use.items()},
            )
        )
    result: dict[Lane, Panels] = {}
    for r in rows(market / "models.csv"):
        if r["metric"] != "binary":
            continue
        lane = (r["channel"], r["plan"], r["currency"])
        menu: list[Action] = groups.pop((lane, r["panel"], r["model"]))
        cell: Cell = Cell(r["provider"], Spectrum.of(menu))
        expected: float = float(r["spi_per_currency"]) * BUDGET / WEEKS_PER_MONTH
        if not isclose(cell.i, expected, rel_tol=1e-7, abs_tol=1e-11):
            raise ValueError(
                f"{lane}, {r['panel']}, {r['model']}: inconsistent SPI {cell.i} vs {expected}"
            )
        result.setdefault(lane, {}).setdefault(r["panel"], {})[r["model"]] = cell
    if groups:
        raise ValueError(f"Unmatched rows: {next(iter(groups))}")
    return result


def _common(boards: Sequence[Board], scope: str = "menu") -> dict[str, list[Cell]]:
    out: dict[str, list[Cell]] = {}
    for name in sorted(set.intersection(*(set(b) for b in boards))):
        cells: list[Cell] = [b[name] for b in boards]
        if scope == "menu":
            out[name] = cells
            continue
        levels: set[str] = set.intersection(*(set(c.f.curve.actions) for c in cells))
        if not levels:
            continue
        if scope == "fixed":
            # Use published labels only; never use target performance to pick a tier.
            levels = {next((k for k in reversed(EFFORTS) if k in levels), min(levels))}
        out[name] = [c.only(levels) for c in cells]
    return out


def _vectors(cells: Sequence[Cell]) -> tuple[Matrix, Matrix, Matrix, Matrix]:
    return (
        np.array([c.i for c in cells]),
        np.array([c.f.raw for c in cells]),
        np.array([c.peak for c in cells]),
        np.array([c.cheap for c in cells]),
    )


def _winner(values: Matrix, names: Sequence[str]) -> str:
    return names[int(values.argmax())]


def _retained(training: Matrix, test: Matrix, k: int = 1) -> float | None:
    # Average over ties at the shortlist boundary, including the case
    # of choosing one of several equally accurate models.
    count: int = min(k, len(training))
    cutoff: float = float(np.sort(training)[-count])
    locked: Matrix = test[training > cutoff]
    pool: Matrix = np.sort(test[training == cutoff])
    remaining: int = count - len(locked)
    if remaining == 1:
        return _ratio(
            float(np.maximum(pool, locked.max(initial=0.0)).mean()), float(test.max())
        )
    best: float = float(locked.max(initial=0.0))
    return _ratio(
        sum(
            max(best, float(pool[j])) * comb(j, remaining - 1)
            for j in range(remaining - 1, len(pool))
        )
        / comb(len(pool), remaining),
        float(test.max()),
    )


def _within(cells: Board, chance: float = 0.0) -> Record:
    names: list[str] = sorted(cells)
    ordered: list[Cell] = [cells[n] for n in names]
    i, raw, p, d = _vectors(ordered)
    good: NDArray[np.bool_] = i > 0
    positive: Matrix = i[good]
    adjusted: Matrix = (
        np.array([c.f.moment(baseline=chance) for c in ordered]) if chance else i
    )
    q: Matrix = np.quantile(positive, [0.1, 0.9]) if len(positive) else np.zeros(2)
    result: Record = {
        "n": len(names),
        "n_positive": len(positive),
        "n_scalar": sum(single_pool(c.actions) for c in ordered),
        "chance": chance,
        "n_above_chance": int((adjusted > 0).sum()),
        "chance_leader": _winner(adjusted, names) if adjusted.max() > 0 else None,
        "rho_chance": _rho(i, adjusted),
        "spi_keeps_chance": _retained(i, adjusted),
        "chance_keeps_spi": _retained(adjusted, i) if adjusted.max() > 0 else None,
        "spi_leader": _winner(i, names),
        "peak_leader": _winner(p, names),
        "p90_p10": _ratio(q[1], q[0]),
        "rho_peak": _rho(i, p),
        "rho_capacity": _rho(i, 1 / d),
        "rho_raw": _rho(i, raw),
        "peak_keeps": _retained(p, i),
        "cheapest_keeps": _retained(-d, i),
        "raw_keeps": _retained(raw, i),
        "spi_keeps_peak": _retained(i, p),
        "spi_keeps_raw": _retained(i, raw),
    }
    # log I = 2 log peak - log min debit + log co-attainment.
    # Covariance allocations sum to one even with correlated predictors.
    y: Matrix = np.log(positive)
    quality: Matrix = 2 * np.log(p[good])
    capacity: Matrix = -np.log(d[good])
    gap: Matrix = y - quality - capacity
    result["median_joint_fraction"] = (
        float(np.median(np.exp(gap))) if len(gap) else None
    )
    for label, v in (("peak", quality), ("capacity", capacity), ("joint", gap)):
        result["cov_" + label] = _contribution(y, v)
    return result


def _pair_counts(x: Matrix, y: Matrix) -> Record:
    a, b = np.triu_indices(len(x), 1)
    first: Matrix = x[a] - x[b]
    second: Matrix = y[a] - y[b]
    strict: NDArray[np.bool_] = (~np.isclose(x[a], x[b], rtol=1e-10, atol=0)) & (
        ~np.isclose(y[a], y[b], rtol=1e-10, atol=0)
    )
    flip: NDArray[np.bool_] = ((first * second) < 0) & strict
    # Each member may move independently by +/-10% in total charge.
    # A strict reversal above this threshold survives either extreme.
    strong: NDArray[np.bool_] = (
        9 * np.maximum(x[a], x[b]) > 11 * np.minimum(x[a], x[b])
    ) & (9 * np.maximum(y[a], y[b]) > 11 * np.minimum(y[a], y[b]))
    return {
        "pairs": len(a),
        "strict": int(strict.sum()),
        "flips": int(flip.sum()),
        "robust_pairs": int(strong.sum()),
        "robust_flips": int((strong & flip).sum()),
    }


def _across(left: Board, right: Board, scope: str) -> Record | None:
    cells: dict[str, list[Cell]] = _common([left, right], scope)
    if len(cells) < 2:
        return None
    names: list[str] = list(cells)
    x, xr, xp, xd = _vectors([v[0] for v in cells.values()])
    y, yr, yp, yd = _vectors([v[1] for v in cells.values()])
    providers: NDArray[np.str_] = np.array([v[0].provider for v in cells.values()])
    leave: list[float] = []
    if len(x) >= 5:
        for provider in np.unique(providers):
            subset: NDArray[np.bool_] = providers != provider
            if subset.sum() >= 4 and (r := _rho(x[subset], y[subset])) is not None:
                leave.append(r)
    shift, error = _relative_logs(x, y)
    return {
        "scope": scope,
        "n": len(x),
        "n_positive": int(((x > 0) & (y > 0)).sum()),
        "same_efforts": sum(
            a.f.curve.actions.keys() == b.f.curve.actions.keys()
            for a, b in cells.values()
        ),
        "rho": _rho(x, y),
        "rho_peak": _rho(xp, yp),
        "rho_raw": _rho(xr, yr),
        "rho_cheap": _rho(xd, yd),
        "rho_drop_provider_min": min(leave, default=None),
        "rho_drop_provider_max": max(leave, default=None),
        "median_scale": shift,
        "residual_factor": error,
        **_pair_counts(x, y),
        "leader_a": _winner(x, names),
        "leader_b": _winner(y, names),
        "a_on_b": _retained(x, y),
        "b_on_a": _retained(y, x),
        "a3_on_b": _retained(x, y, 3),
        "b3_on_a": _retained(y, x, 3),
    }


def _reprice(skill: Cell, rates: Cell) -> float:
    """Hold pass rates at one board; transfer the entire resource vector."""
    if len(skill.actions) == 1:
        return skill.peak**2 / rates.cheap
    return Spectrum.of(
        replace(a, use=rates.f.curve.actions[a.label].use) for a in skill.actions
    ).index


def _swaps(
    left: Board, right: Board, pair: Record, details: list[Record]
) -> Iterator[Record]:
    # Each menu must have the same tier set on both sides. Average the two
    # orders of substituting prices and pass rates, retaining the interaction.
    cells: dict[str, list[Cell]] = _common([left, right], "shared")
    if not cells:
        return
    grid: Matrix = np.array(
        [[a.i, _reprice(a, b), _reprice(b, a), b.i] for a, b in cells.values()]
    )
    ok: NDArray[np.bool_] = (grid > 0).all(axis=1)
    skills: Matrix = np.zeros(len(grid))
    costs: Matrix = np.zeros(len(grid))
    src, priced, scored, dst = np.log(grid[ok]).T
    skills[ok] = (scored - src + dst - priced) / 2
    costs[ok] = (priced - src + dst - scored) / 2
    transfer: list[tuple[float, float]] = []
    for j, (name, ab) in enumerate(cells.items()):
        x0, y0 = ab
        rel_ab: float | None = None
        rel_ba: float | None = None
        if ok[j] and len(x0.actions) >= 2:
            rel_ab = y0.row_scores[x0.best_h] / y0.row_scores[y0.best_h]
            rel_ba = x0.row_scores[y0.best_h] / x0.row_scores[x0.best_h]
            transfer.append((rel_ab, rel_ba))
        details.append(
            {
                **pair,
                "model": name,
                "efforts": "|".join(sorted(ab[0].f.curve.actions)),
                "a": grid[j, 0],
                "p_a_cost_b": grid[j, 1],
                "p_b_cost_a": grid[j, 2],
                "b": grid[j, 3],
                "pass_factor": exp(skills[j]) if ok[j] else None,
                "cost_factor": exp(costs[j]) if ok[j] else None,
                "mode_a": x0.best_h,
                "mode_b": y0.best_h,
                "h_a_on_b": rel_ab,
                "h_b_on_a": rel_ba,
            }
        )
    if len(grid) < 2:
        return
    for reverse in (False, True):
        x, d, p, y = (grid[:, ::-1] if reverse else grid).T
        retention: Matrix = np.array([v[int(reverse)] for v in transfer])
        yield {
            "channel": pair["channel"],
            "plan": pair["plan"],
            "currency": pair["currency"],
            "source": pair["panel_b" if reverse else "panel_a"],
            "target": pair["panel_a" if reverse else "panel_b"],
            "n": len(cells),
            "positive": int(ok.sum()),
            "multi": len(retention),
            "effort_ties_best": int((retention >= 1 - 1e-10).sum()),
            "effort_kept_mean": float(retention.mean()) if len(retention) else None,
            "effort_kept_p10": float(np.quantile(retention, 0.1))
            if len(retention)
            else None,
            "cov_pass": _contribution(dst - src, skills[ok]),
            "cov_cost": _contribution(dst - src, costs[ok]),
            "rho": _rho(x, y),
            "rho_target_p": _rho(p, y),
            "rho_target_cost": _rho(d, y),
            "kept": _retained(x, y),
            "kept_target_p": _retained(p, y),
            "kept_target_cost": _retained(d, y),
            "residual_factor": _relative_logs(x, y)[1],
            "residual_target_p": _relative_logs(p, y)[1],
            "residual_target_cost": _relative_logs(d, y)[1],
        }


def _exchange(a: Cell, b: Cell) -> Record:
    """Relative weekly volume under two meters at equal spend; modes matched."""
    x: dict[str, Action] = a.f.curve.actions
    y: dict[str, Action] = b.f.curve.actions
    if x.keys() != y.keys() or any(x[k].p != y[k].p for k in x):
        raise ValueError("Compare the same observations under both meters")
    price: dict[str, float] = {
        k: max(x[k].use.values()) / max(y[k].use.values()) for k in x
    }
    ratio: float | None = _ratio(b.i, a.i)
    scalar: bool = single_pool(a.actions) and single_pool(b.actions)
    lo: float | None = None
    hi: float | None = None
    if scalar:
        lo = min(price[v.label] for v in a.f.curve.knots)
        hi = max(price[v.label] for v in b.f.curve.knots)
        if ratio is not None and not lo * (1 - 1e-8) <= ratio <= hi * (1 + 1e-8):
            raise ArithmeticError(f"Frontier price bound failed: {lo}, {ratio}, {hi}")
    return {
        "efforts": "|".join(sorted(x)),
        "api": a.i,
        "subscription": b.i,
        "ratio": ratio,
        "price_ratio_min": min(price.values()),
        "price_ratio_max": max(price.values()),
        "lower": lo,
        "upper": hi,
        "scalar": scalar,
        "parallel": scalar
        and isclose(min(price.values()), max(price.values()), rel_tol=1e-7),
        "api_best": a.best_h,
        "sub_best": b.best_h,
    }


def _billing(
    api: Board, sub: Board, ident: Record, exchange: list[Record]
) -> Record | None:
    pairs: dict[str, list[Cell]] = _common([api, sub], "shared")
    if not pairs:
        return None
    comparisons: list[Record] = [
        {"model": m, **_exchange(a, b)} for m, (a, b) in pairs.items()
    ]
    ratios: list[float] = [v["ratio"] for v in comparisons if v["ratio"] is not None]
    a: Matrix = np.array([v["api"] for v in comparisons])
    b: Matrix = np.array([v["subscription"] for v in comparisons])
    ranks_a: Matrix = rankdata(-a)
    ranks_b: Matrix = rankdata(-b)
    exchange.extend(
        {**ident, **v, "api_rank": r, "sub_rank": s}
        for v, r, s in zip(comparisons, ranks_a, ranks_b, strict=True)
    )
    names: list[str] = list(pairs)
    return {
        **ident,
        "n": len(pairs),
        "parallel": sum(v["parallel"] for v in comparisons),
        "changed_mode": sum(v["api_best"] != v["sub_best"] for v in comparisons),
        "median_ratio": float(np.median(ratios)) if ratios else None,
        "rho": _rho(a, b),
        **_pair_counts(a, b),
        "api_leader": _winner(a, names),
        "sub_leader": _winner(b, names),
        "api_pick_on_sub": _retained(a, b),
        "sub_pick_on_api": _retained(b, a),
    }


def _residual(y: Matrix) -> Matrix:
    return y - y.mean(0) - y.mean(1, keepdims=True) + y.mean()


@dataclass(frozen=True)
class Anchors:
    """Two or three probes for a new workload, fit only on source panels."""

    low: int
    high: int
    mean: Matrix
    axis: Matrix
    train: Matrix
    third: int | None = None
    bend: Matrix | None = None

    @classmethod
    def fit(cls, source: Matrix) -> Anchors:
        """Rows: candidate models. Columns: fully observed positive source SPI."""
        if (
            source.ndim != 2
            or len(source) < 2
            or source.shape[1] < 2
            or not (np.isfinite(source) & (source > 0)).all()
        ):
            raise ValueError(
                "Source SPI requires two or more models and boards with positive finite scores"
            )
        train: Matrix = np.log(source)
        u, s, _ = np.linalg.svd(_residual(train), full_matrices=False)
        axis: Matrix = u[:, 0]
        if s[0] <= 1e-12:
            # A pure scale model has no observed interaction direction.
            return cls(
                0, len(source) - 1, train.mean(1), np.full(len(source), 0.5), train
            )
        if axis[0] < 0:
            axis = -axis
        axis = (axis - axis.min()) / np.ptp(axis)
        low: int = int(axis.argmin())
        high: int = int(axis.argmax())
        if s[1] <= 1e-12:
            return cls(low, high, train.mean(1), axis, train)
        # Conditional on the original endpoints, maximize the triangle area
        # in the first two interaction coordinates. Interpolation on the first
        # axis is unaffected at those endpoints when this correction is added.
        bend: Matrix = u[:, 1] - (1 - axis) * u[low, 1] - axis * u[high, 1]
        third: int = int(np.abs(bend).argmax())
        return cls(low, high, train.mean(1), axis, train, third, bend / bend[third])

    def estimate(
        self, low_spi: float, high_spi: float, third_spi: float | None = None
    ) -> dict[str, Matrix]:
        if not (0 < low_spi < float("inf") and 0 < high_spi < float("inf")):
            raise ValueError("The two pilot SPI values must be finite and positive")
        anchors: list[int] = [self.low, self.high]
        values: Matrix = np.log([low_spi, high_spi])
        residuals: Matrix = values - self.mean[anchors]
        mismatch: Matrix = values[:, None] - self.train[anchors, :]
        near: int = int(np.argmin(np.abs(mismatch[1] - mismatch[0])))
        prediction: Matrix = (
            self.mean + (1 - self.axis) * residuals[0] + self.axis * residuals[1]
        )
        result: dict[str, Matrix] = {
            "scale": np.exp(self.mean + residuals.mean()),
            "nearest": np.exp(self.train[:, near] + mismatch[:, near].mean()),
            "contrast": np.exp(prediction),
        }
        if third_spi is not None:
            if (
                self.third is None
                or self.bend is None
                or not 0 < third_spi < float("inf")
            ):
                raise ValueError(
                    "A third probe requires a second source axis and a positive finite SPI"
                )
            delta: float = float(np.log(third_spi) - prediction[self.third])
            result["triangle"] = np.exp(prediction + self.bend * delta)
        return result


def _pilots(
    i: Matrix,
    names: list[str],
    panels: Sequence[str],
    ident: Record,
    *,
    compare_third: bool = False,
) -> Iterator[Record]:
    for j, panel in enumerate(panels):
        source: Matrix = np.delete(i, j, axis=1)
        # Determine eligibility and anchor locations before observing the
        # held-out column. Keep zeros in target ranking and economic loss.
        eligible: NDArray[np.int64] = np.flatnonzero((source > 0).all(axis=1))
        if len(eligible) < 7 + int(compare_third):
            continue
        train: Matrix = source[eligible, :]
        anchor: Anchors = Anchors.fit(train)
        probes: list[int] = [anchor.low, anchor.high]
        target: Matrix = i[eligible, j]
        info: Record = {
            **ident,
            "target": panel,
            "anchor_low": names[eligible[anchor.low]],
            "anchor_high": names[eligible[anchor.high]],
            "spi_low": target[anchor.low],
            "spi_high": target[anchor.high],
        }
        if compare_third:
            if anchor.third is None:
                continue
            probes.append(anchor.third)
            info.update(
                {
                    "anchor_third": names[eligible[anchor.third]],
                    "spi_third": target[anchor.third],
                }
            )
        withheld: NDArray[np.int64] = np.delete(np.arange(len(train)), probes)
        expected: Matrix = target[withheld]
        tested: NDArray[np.int64] = eligible[withheld]
        if min(target[probes]) <= 0:
            yield {
                **info,
                "method": "zero_anchor",
                "tests": len(tested),
                "positive_tests": int((expected > 0).sum()),
                "rho": None,
                "error_factor": None,
                "within_2x": None,
                "predicted_first": None,
                "true_first": names[tested[int(expected.argmax())]],
                "kept": None,
                "kept_three": None,
                "random_three": None,
            }
            continue
        forecasts: dict[str, Matrix] = anchor.estimate(*target[probes])
        for method, forecast in forecasts.items():
            f: Matrix = forecast[withheld]
            positive: NDArray[np.bool_] = expected > 0
            err: Matrix = np.abs(np.log(f[positive] / expected[positive]))
            yield {
                **info,
                "method": method,
                "tests": len(f),
                "positive_tests": len(err),
                "rho": _rho(expected, f),
                "error_factor": exp(float(err.mean())) if len(err) else None,
                "within_2x": float((err <= np.log(2)).sum() / len(f)),
                "predicted_first": names[tested[int(f.argmax())]],
                "true_first": names[tested[int(expected.argmax())]],
                "kept": _retained(f, expected),
                "kept_three": _retained(f, expected, 3),
                "random_three": _retained(np.ones_like(f), expected, 3),
            }


def _block(
    cells: dict[str, list[Cell]],
    panels: Sequence[str],
    ident: Record,
    profiles: list[Record],
    pilots: list[Record],
    extra: list[Record] | None = None,
) -> Record:
    names: list[str] = list(cells)
    i: Matrix = np.array([[x.i for x in row] for row in cells.values()])
    p: Matrix = np.array([[x.peak for x in row] for row in cells.values()])
    d: Matrix = np.array([[x.cheap for x in row] for row in cells.values()])
    pos: NDArray[np.bool_] = (i > 0).all(axis=1)
    ranks: Matrix = rankdata(-i, axis=0)
    rel: Matrix = np.divide(i, i.max(0), out=np.zeros_like(i), where=i.max(0) > 0)
    y: Matrix = np.log(i[pos])
    out: Record = {**ident, "models": len(i), "log_models": len(y)}
    eligible: bool = len(y) >= 3
    if eligible:
        e: Matrix = _residual(y)
        u, s, v = np.linalg.svd(e, full_matrices=False)
        # Fix SVD sign ambiguity: first board positive on the first axis,
        # largest absolute loading positive on the second.
        directions: Matrix = np.sign([v[0, 0], v[1, np.abs(v[1]).argmax()]])
        directions[directions == 0] = 1
        total: float = float(np.var(y))
        prior: Matrix = np.zeros((len(i), len(panels)))
        prior[pos] = e
        loading: Matrix = np.zeros((len(i), 2))
        loading[pos] = u[:, :2] * s[:2] * directions
        effects: Matrix = np.zeros(len(i))
        effects[pos] = y.mean(1) - y.mean()
    # The descriptive SVD and its positivity filter stay out of the pilot.
    if ident["scope"] == "menu":
        pilots.extend(_pilots(i, names, panels, ident))
        if extra is not None and len(panels) >= 4:
            extra.extend(_pilots(i, names, panels, ident, compare_third=True))
    for k, name in enumerate(names):
        for j, panel in enumerate(panels):
            log_ok: bool = eligible and bool(pos[k])
            profiles.append(
                {
                    **ident,
                    "model": name,
                    "panel": panel,
                    "spi": i[k, j],
                    "rank": ranks[k, j],
                    "share_of_leader": rel[k, j],
                    "peak": p[k, j],
                    "min_debit": d[k, j],
                    "joint_fraction": _ratio(i[k, j] * d[k, j], p[k, j] ** 2),
                    "model_factor": exp(effects[k]) if log_ok else None,
                    "interaction_factor": exp(prior[k, j]) if log_ok else None,
                    "model_axis": loading[k, 0] if log_ok and s[0] > 1e-12 else None,
                    "panel_axis": directions[0] * v[0, j]
                    if log_ok and s[0] > 1e-12
                    else None,
                    "model_axis2": loading[k, 1] if log_ok and s[1] > 1e-12 else None,
                    "panel_axis2": directions[1] * v[1, j]
                    if log_ok and s[1] > 1e-12
                    else None,
                }
            )
    for name in (
        "model_share",
        "panel_share",
        "interaction_share",
        "axis1_share",
        "axis2_share",
        "core_axis1_share",
        "factor_error",
        "axis1_factor_error",
        "interaction_cov_peak",
        "interaction_cov_capacity",
        "interaction_cov_joint",
    ):
        out[name] = None
    if eligible and total > 1e-20:
        out.update(
            {
                "model_share": float(np.var(y.mean(1))) / total,
                "panel_share": float(np.var(y.mean(0))) / total,
                "interaction_share": float(np.var(e)) / total,
                "axis1_share": float(s[0] ** 2 / (s @ s)) if s[0] > 1e-12 else None,
                "axis2_share": float(s[1] ** 2 / (s @ s)) if s[0] > 1e-12 else None,
                "factor_error": exp(float(np.abs(e).mean())),
                "axis1_factor_error": exp(
                    float(np.abs(e - np.outer(u[:, 0] * s[0], v[0])).mean())
                ),
            }
        )
        components: dict[str, Matrix] = {
            "peak": 2 * np.log(p[pos]),
            "capacity": -np.log(d[pos]),
        }
        components["joint"] = y - components["peak"] - components["capacity"]
        if s[0] > 1e-12:
            for field, values in components.items():
                out["interaction_cov_" + field] = float(
                    (e * _residual(values)).sum() / (e**2).sum()
                )
        # Adding exam-type tasks changes the available model set. Estimate
        # the four-domain interaction again on exactly the six-way cohort.
        if ident.get("block") == "six":
            singular: Matrix = np.linalg.svd(_residual(y[:, :4]), compute_uv=False)
            if singular[0] > 1e-12:
                out["core_axis1_share"] = float(
                    singular[0] ** 2 / (singular @ singular)
                )
    return out


BLOCKS: dict[str, tuple[str, ...]] = {
    "aa": ("terminal", "science", "documents"),
    "domains": ("terminal", "science", "documents", "automation"),
    "exams": ("terminal", "science", "documents", "hle", "critpt"),
    "six": ("terminal", "science", "documents", "automation", "hle", "critpt"),
    "implementations": ("terminal", "native", "vals"),
    "versions": ("tb21", "tb40", "terminal"),
    "native_versions": ("native21", "native40", "native"),
    "workflows": ("terminal", "science", "documents", "tau3", "lcr", "ifbench"),
    "swe": ("swe_verified_v1", "swe_verified_v2", "swe_multilingual"),
    "aider": ("aider", "aider_edit", "aider_refactor"),
}


def native_clusters(data: Path, destination: Path) -> None:
    """Resample whole native tasks with matched costs at recorded prices."""
    source: Path = data / "observations"
    native: dict[str, dict[str, str]] = {
        r["observation_id"]: r
        for r in rows(source / "leaderboards.csv")
        if r["panel"] == "native"
    }
    trials: dict[str, list[dict[str, str]]] = defaultdict(list)
    for r in rows(source / "native_trials.csv"):
        trials[r["observation_id"]].append(r)
    ids: list[str] = sorted({r["id"] for group in trials.values() for r in group})
    accepted: dict[str, list[int]] = defaultdict(list)
    values: list[Matrix] = []
    efforts: list[str] = []
    for key, meta in native.items():
        group: list[dict[str, str]] = trials[key]
        repeats: int = int(meta["repeats"])
        if any(not r["cost_usd"] or float(r["cost_usd"]) <= 0 for r in group):
            continue
        if sum(int(r["reward"]) for r in group) != round(
            float(meta["reward"]) * len(group)
        ):
            continue
        # The public total cost is rounded to cents. Keep the unrounded
        # trial-level costs only when they reconcile with that published total.
        total: float = sum(float(r["cost_usd"]) for r in group)
        if abs(total - len(group) * float(meta["api_usd"])) > 0.005 + 1e-10:
            continue
        by_task: dict[str, list[tuple[float, float]]] = defaultdict(list)
        for t in group:
            by_task[t["id"]].append((float(t["reward"]), float(t["cost_usd"])))
        if len(ids) != int(meta["tasks"]) or any(
            len(by_task[k]) != repeats for k in ids
        ):
            raise ValueError(f"{key}: incomplete native task grid")
        accepted[meta["model"]].append(len(values))
        efforts.append(meta["effort"])
        values.append(np.array([by_task[k] for k in ids]).mean(axis=1))
    # Seed and task-level resampling convention match saturation_holdout.
    rng: np.random.Generator = np.random.default_rng([117, 13])
    n: int = len(ids)
    uniform: Matrix = np.full(n, 1 / n)
    mass: Matrix = np.vstack([uniform, rng.multinomial(n, uniform, size=4096) / n])
    points: Matrix = np.stack(values)
    p: Matrix = mass @ points[:, :, 0].T
    cost: Matrix = mass @ points[:, :, 1].T
    scores: Matrix = np.empty((len(mass), len(accepted)))
    for j, columns in enumerate(accepted.values()):
        if len(columns) == 1:
            scores[:, j] = p[:, columns[0]] ** 2 / cost[:, columns[0]]
        else:
            for k in range(len(mass)):
                scores[k, j] = Spectrum.of(
                    Action(efforts[col], float(p[k, col]), {"USD": float(cost[k, col])})
                    for col in columns
                ).index
    samples: Matrix = scores[1:]
    rank: Matrix = rankdata(-samples, axis=1)
    first: NDArray[np.bool_] = samples == samples.max(axis=1, keepdims=True)
    leader: int = int(scores[0].argmax())
    result: list[Record] = []
    for j, (model, cols) in enumerate(accepted.items()):
        gap: Matrix = samples[:, leader] - samples[:, j]
        result.append(
            {
                "model": model,
                "efforts": "|".join(efforts[c] for c in cols),
                "tasks": n,
                "resamples": len(samples),
                "spi_per_board_usd": scores[0, j],
                "q025": np.quantile(samples[:, j], 0.025),
                "q975": np.quantile(samples[:, j], 0.975),
                "winner_share": float(np.mean(first[:, j] / first.sum(axis=1))),
                "top_three_share": float((rank[:, j] <= 3).mean()),
                "best_full_sample": list(accepted)[leader],
                "gap_q025": np.quantile(gap, 0.025),
                "gap_q975": np.quantile(gap, 0.975),
            }
        )
    write(
        destination / "native_clusters.csv",
        sorted(result, key=lambda r: -r["spi_per_board_usd"]),
    )


def run(market: Path, destination: Path) -> None:
    """Compare every binary menu, preserving the cohort for each estimate."""
    lanes: dict[Lane, Panels] = _read(market)
    api: Panels = next((v for k, v in lanes.items() if k[0] == "api"), {})
    within: list[Record] = []
    across: list[Record] = []
    swaps: list[Record] = []
    bridges: list[Record] = []
    balanced: list[Record] = []
    billing: list[Record] = []
    exchange: list[Record] = []
    profiles: list[Record] = []
    factors: list[Record] = []
    pilots: list[Record] = []
    extra: list[Record] = []
    for (channel, plan, currency), boards in sorted(lanes.items()):
        lane: Record = {"channel": channel, "plan": plan, "currency": currency}
        for panel, models in sorted(boards.items()):
            ident: Record = {**lane, "panel": panel}
            within.append({**ident, **_within(models, CHANCE.get(panel, 0.0))})
            if channel == "subscription" and currency == "USD" and panel in api:
                effects: Record | None = _billing(api[panel], models, ident, exchange)
                if effects:
                    billing.append(effects)
        for a, b in combinations(sorted(boards), 2):
            pair: Record = {**lane, "panel_a": a, "panel_b": b}
            swaps.extend(_swaps(boards[a], boards[b], pair, bridges))
            for scope in ("menu", "shared", "fixed"):
                row: Record | None = _across(boards[a], boards[b], scope)
                if row:
                    across.append({**pair, **row})
        for block, panels in BLOCKS.items():
            if not set(panels).issubset(boards):
                continue
            for scope in ("menu", "fixed"):
                cells: dict[str, list[Cell]] = _common(
                    [boards[s] for s in panels], scope
                )
                if len(cells) >= 2:
                    identity: Record = {**lane, "block": block, "scope": scope}
                    factors.append(
                        _block(cells, panels, identity, profiles, pilots, extra)
                    )
                    if scope == "menu":
                        fixed: list[Board] = [
                            {k: v[j] for k, v in cells.items()}
                            for j in range(len(panels))
                        ]
                        for left, right in combinations(range(len(panels)), 2):
                            metric: Record | None = _across(
                                fixed[left], fixed[right], "menu"
                            )
                            if metric:
                                balanced.append(
                                    {
                                        **identity,
                                        "panel_a": panels[left],
                                        "panel_b": panels[right],
                                        **metric,
                                    }
                                )
    tables: dict[str, list[Record]] = {
        "within": within,
        "across": across,
        "swaps": swaps,
        "bridges": bridges,
        "balanced": balanced,
        "billing": billing,
        "exchange": exchange,
        "factors": factors,
        "profiles": profiles,
        "pilots": pilots,
        "third_probe": extra,
    }
    for name, table in tables.items():
        if table:
            # Derived presentation tables have no downstream solver consumers.
            # Retain exact inputs in market and round only after all calculations.
            write(
                destination / (name + ".csv"),
                (
                    {
                        k: format(v, ".8g") if isinstance(v, float) else v
                        for k, v in row.items()
                    }
                    for row in table
                ),
            )
