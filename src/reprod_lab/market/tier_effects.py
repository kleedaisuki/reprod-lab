"""How far a universal tier multiplier misses, and what the price delta buys."""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Iterable, Iterator, Sequence
from itertools import pairwise
from math import fsum, isclose, sqrt
from pathlib import Path
from statistics import median

from reprod_lab.catalog import Row, rows
from reprod_lab.market.economics import Ledger, ratio
from reprod_lab.market.ledger import BUDGET, PARTIAL, Record, encode, spectrum, write
from reprod_lab.saturation import Spectrum

type Window = tuple[str, str, str]  # panel, from, to
type Stack = tuple[tuple[float, Spectrum], ...]


def _span(group: Sequence[Row], keys: tuple[str, ...]) -> float | None:
    buckets: defaultdict[tuple[str, ...], list[float]] = defaultdict(list)
    for r in group:
        buckets[tuple(r[k] for k in keys)].append(float(r["min_effort_unit_ratio"]))
    return max((max(g) / min(g) for g in buckets.values() if len(g) >= 2), default=None)


def _witness(r: Row) -> str:
    return "/".join(r[k] for k in ("panel", "model", "effort"))


def interactions(changes: Iterable[Row]) -> Iterator[Record]:
    """The minimax error in predicting repricing with a single scalar.

    Workload duration and an API card cancel from a comparison of the very
    same start. Include zero-score rows here because the debit is observable.
    """
    pairs: defaultdict[tuple[str, str], list[Row]] = defaultdict(list)
    for r in changes:
        if r["scope"] == "effort":
            pairs[(r["prev_plan"], r["plan"])].append(r)
    for (low, high), g in sorted(pairs.items()):
        ordered: list[Row] = sorted(g, key=lambda r: float(r["min_effort_unit_ratio"]))
        vals: list[float] = [float(r["min_effort_unit_ratio"]) for r in ordered]
        a, b = vals[0], vals[-1]
        yield {
            "family": g[0]["family"],
            "low": low,
            "high": high,
            "fee_ratio": float(g[0]["fee_ratio"]),
            "same_billing_unit": g[0]["same_billing_unit"],
            "models": len({r["model"] for r in g}),
            "matches": len(g),
            "low_unit_ratio": a,
            "median_unit_ratio": median(vals),
            "high_unit_ratio": b,
            "minimax_multiplier": sqrt(a * b),
            "worst_error_factor": sqrt(b / a),
            "declines": sum(x < 1 - 1e-6 for x in vals),
            "gains": sum(x > 1 + 1e-6 for x in vals),
            "within_panel_span": _span(g, ("panel",)),
            "within_panel_model_span": _span(g, ("panel", "model")),
            "within_setting_span": _span(g, ("model", "effort")),
            "min_at": _witness(ordered[0]),
            "max_at": _witness(ordered[-1]),
        }


type Inverse = list[tuple[float, float]]


def inverse(stack: Stack) -> Inverse:
    """Minkowski sum of independent pools, exposed as (mean p, cost).

    Merge the slopes in the output plane. The inverse curve between
    two knots is linear in input units even though throughput is not.
    """
    parts: list[tuple[float, float]] = sorted(
        (
            (b.marginal, b.width * factor)
            for factor, s in stack
            for b in s.bands
            if factor > 0
        ),
        reverse=True,
    )
    total: float = 0.0
    solved: float = 0.0
    points: Inverse = []
    for p, width in parts:
        if p <= 0:
            break
        total += width
        solved += p * width
        mean: float = solved / total
        if points and isclose(mean, points[-1][0], rel_tol=1e-13):
            points.pop()
        points.append((mean, 1.0 / total))
    return [(0.0, 0.0), *reversed(points)]


def _cost(line: Inverse, q: float) -> float | None:
    for (p0, d0), (p, d) in pairwise(line):
        if q <= p + 1e-12:
            return d0 + (d - d0) * min(1.0, (q - p0) / (p - p0))
    return None


def _passes(line: Inverse, q: float) -> float | None:
    if q == 0:
        return line[1][0] / line[1][1] if len(line) > 1 else 0.0
    d: float | None = _cost(line, q)
    return q / d if d else None


def combined_at_floor(stack: Stack, floor: float) -> float | None:
    if not 0 <= floor <= 1:
        raise ValueError(f"Expected a mean quality between 0 and 1, got {floor}")
    return _passes(inverse(stack), floor)


def _regions(points: Sequence[tuple[float, float]]) -> list[list[float | str]]:
    windows: list[list[float | str]] = []

    def add(x: float, y: float, sign: float) -> None:
        if y <= x:
            return
        label: str = "upgrade" if sign > 0 else "cash" if sign < 0 else "tie"
        if windows and windows[-1][-1] == label:
            windows[-1][1] = y
        else:
            windows.append([x, y, label])

    for (x, a), (y, b) in pairwise(points):
        if a * b < 0:
            z: float = x + (y - x) * a / (a - b)
            add(x, z, a)
            add(z, y, b)
        else:
            add(x, y, a + b)
    return windows


def floor_regions(upper: Inverse, cash: Inverse) -> list[list[float | str]]:
    end: float = min(upper[-1][0], cash[-1][0])
    points: list[tuple[float, float]] = [(0.0, 0.0)]
    for q in sorted({p for p, _ in upper + cash if 0 < p <= end}):
        a: float | None = _cost(upper, q)
        b: float | None = _cost(cash, q)
        if a is None or b is None:
            raise ArithmeticError("An attainable floor must have a finite inverse cost")
        points.append((q, 0.0 if isclose(b, a, rel_tol=1e-11) else b - a))
    result: list[list[float | str]] = _regions(points)
    high: float = max(upper[-1][0], cash[-1][0])
    if high > end + 1e-12:
        win: str = "upgrade" if upper[-1][0] > end else "cash"
        if result and result[-1][-1] == win:
            result[-1][1] = high
        else:
            result.append([end, high, win])
    return result


def _compare(
    new: Spectrum, low: Spectrum, api: Spectrum, budget_ratio: float
) -> Record:
    """Split at exact economic switches instead of sampling arbitrary penalties."""
    stack: Stack = ((1.0, low), (budget_ratio, api))
    breaks: list[float] = sorted(
        {0.0, 1.0, *(b.marginal for f in (new, low, api) for b in f.bands)}
    )
    points: list[tuple[float, float]] = []
    for t in breaks:
        a: float = new.support(t)
        b: float = fsum(w * f.support(t) for w, f in stack)
        points.append(
            (t, 0.0 if isclose(a, b, abs_tol=1e-12, rel_tol=1e-11) else a - b)
        )
    windows: list[list[float | str]] = _regions(points)
    upper: Inverse = inverse(((1.0, new),))
    cash: Inverse = inverse(stack)
    all_prices: float = min(z for _, z in points)
    no_price: float = max(z for _, z in points)
    lhs: Spectrum = new
    result: Record = {
        "threshold_regions_t": encode(windows),
        "threshold_regions_q": encode(floor_regions(upper, cash)),
        "inverse_upper": encode(upper),
        "inverse_cash": encode(cash),
        "winner_everywhere": "tie"
        if all_prices == no_price == 0
        else ("upgrade" if all_prices >= 0 else "cash" if no_price <= 0 else "depends"),
        "spi_upper": lhs.index,
        "spi_cash": low.index + api.index * budget_ratio,
        "passes_upper": lhs.raw,
        "passes_cash": low.raw + budget_ratio * api.raw,
        "net_one_upper": lhs.at(1).net,
        "net_one_cash": low.at(1).net + budget_ratio * api.at(1).net,
    }
    for q in (0.5, 0.55, 0.6, 0.625, 0.65, 0.7, 0.8, 0.9):
        key: str = "floor_" + str(int(1000 * q))
        result[key + "_upper"] = _passes(upper, q)
        result[key + "_cash"] = _passes(cash, q)
    return result


def topups(book: Ledger, changes: Iterable[Row]) -> Iterator[Record]:
    for row in changes:
        panel: str = row["panel"]
        if row["scope"] != "plan" or panel in PARTIAL or not row["topup_spi"]:
            continue
        low: str = row["prev_plan"]
        high: str = row["plan"]
        a: Spectrum = spectrum(book[panel, "subscription", low])
        b: Spectrum = spectrum(book[panel, "subscription", high])
        api: Spectrum = spectrum(book[panel, "api", "API"])
        figures: Record = _compare(b, a, api, float(row["fee_increment_usd"]) / BUDGET)
        if not isclose(figures["spi_cash"], float(row["topup_spi"]), rel_tol=1e-8):
            raise ArithmeticError(f"{panel} / {high}: inconsistent cash comparison")
        yield {
            "panel": panel,
            "family": row["family"],
            "low": low,
            "high": high,
            "price_delta_usd": row["fee_increment_usd"],
            "same_billing_unit": row["same_billing_unit"],
            "incremental_vs_api": row["incremental_vs_api"],
            "needed_delta_utilization": ratio(1.0, float(row["incremental_vs_api"])),
            **figures,
        }


def run(book: Ledger, out: Path) -> None:
    path: Path = out / "upgrades.csv"
    write(out / "interactions.csv", interactions(rows(path)))
    write(out / "topups.csv", topups(book, rows(path)))
