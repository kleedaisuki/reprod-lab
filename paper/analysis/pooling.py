"""Reprice every model and product menu for a uniform quality floor.

Run from the reproduction kit: uv run --locked python paper/analysis/pooling.py.
Only the frozen market ledgers are read. The panel, metric, channel, plan and
model retain their source meanings. scope=model uses that label's settings;
scope=plan uses its whole price menu (including the direct API comparison).
All rows carry a recurring monthly_fee in currency, with fee_usd using the
dated cross-rate of the market study. choices counts offered settings; h
counts positive efficient edges; single_pool records the resource structure.

knots is a JSON array of [d,p], in increasing effective weekly debit d=1/N.
The implicit origin and the idle policy are omitted. raw_p is the greatest
mean acceptance attaining maximum passes R; peak_p is the highest acceptance.
I is SPI and A is the pooled floor area. I20 and A20 normalize each to USD
20/month. I_over_R, A_over_R and A_over_I are literal ratios. premium=A/I-1,
excess=A-I; kappa=peak_p*sqrt(Nf/I) with Nf=R/raw_p. best_over_I is the
greatest vertex p^2/d as a fraction of I. log_span=log(Nf/Nmin) is the
natural log of the efficient start range. In the zero-output case h=0,
knots=[], and ratios and log_span are undefined (blank). Partial-score panels
use score-equivalents throughout. All output and index levels are weekly.

frontier_id fingerprints the ordered [d,p] pairs; shape_id replaces d by R*d
to remove a common price/volume scale. For grouping only, coordinates use 12
significant digits before taking the first 20 hex characters of SHA-256.
The numerical computations use all ledger precision, not the group keys.

The console compares positive-SPI choices within a binary panel at one
actual monthly USD price. Each direct API candidate is a model-specific
effort menu; each subscription candidate is a full product menu. Products
are counted once per offering, and each eligible contest gets one vote.
The sensitivity cuts use the quote method in the route ledger and fee_basis
in the tier ledger. All winner sets retain relative ties within 1e-10.
"""

from __future__ import annotations

import hashlib
import json
from collections import Counter, defaultdict
from collections.abc import Iterator, Sequence
from dataclasses import dataclass
from itertools import combinations, pairwise
from math import exp, fsum, isclose, log1p, sqrt
from pathlib import Path
from statistics import median

from pooling_limits import premium, range_limit
from scipy.integrate import quad

from reprod_lab.capacity import Action
from reprod_lab.catalog import Row, rows
from reprod_lab.market.ledger import REFERENCE_USD_PER_CNY, Record, encode, write
from reprod_lab.market.tier_effects import Inverse, floor_regions
from reprod_lab.saturation import Spectrum

ROOT: Path = Path(__file__).resolve().parents[2]
MARKET: Path = ROOT / "results/market"
DEST: Path = ROOT / "paper/data/pooling.csv"
type Menu = tuple[str, str, str, str]
type Knots = tuple[tuple[float, float], ...]


def key(row: Row, model: str) -> Menu:
    return row["panel"], row["channel"], row["plan"], model


def menus() -> dict[Menu, list[Action]]:
    book: defaultdict[Menu, list[Action]] = defaultdict(list)
    for x in rows(MARKET / "rows.csv"):
        offer: Action = Action(
            x["model"] + " / " + x["effort"], float(x["p"]), json.loads(x["use"])
        )
        book[key(x, x["model"])].append(offer)
        book[key(x, "")].append(offer)
    return dict(book)


def fingerprint(knots: Knots, scale: float) -> str:
    canonical: list[tuple[str, str]] = [
        (f"{d * scale:.12g}", f"{p:.12g}") for d, p in knots
    ]
    return hashlib.sha256(encode(canonical).encode()).hexdigest()[:20]


def floor_integral(knots: Knots, low: float = 0.0, high: float = 1.0) -> float:
    """Independent adaptive integration in q; each interval has affine debit."""
    if not knots:
        return 0.0
    d, p = knots[0]
    areas: list[float] = [max(0.0, min(p, high) - low) * p / d]
    for (d0, q0), (d1, q1) in pairwise(knots):
        begin: float = (max(low, q0) - q0) / (q1 - q0)
        end: float = (min(high, q1) - q0) / (q1 - q0)
        if end <= begin:
            continue

        def rate(
            u: float,
            first: float = q0,
            last: float = q1,
            debit: float = d0,
            delta: float = d1 - d0,
        ) -> float:
            return (first + u * (last - first)) / (debit + u * delta)

        integral: float = quad(rate, begin, end, epsabs=0.0, epsrel=5e-13)[0]
        areas.append((q1 - q0) * integral)
    return fsum(areas)


def excess_area(frontier: Spectrum) -> float:
    """On [l,r], s(n) = m*n + b. The first edge has intercept zero."""
    parts: list[float] = []
    left: float = 0.0
    height: float = 0.0
    for band in frontier.bands:
        m: float = band.marginal
        if left > 0:
            intercept: float = height - m * left
            parts.append(intercept * m * log1p(band.width / left))
        left = 1 / band.endpoint.cost
        height = band.endpoint.rate
    return fsum(parts)


@dataclass
class Audit:
    spi: float = 0.0
    floor: float = 0.0
    disk: float = 0.0
    two: float = 0.0

    def check(
        self,
        source: Row,
        knots: Knots,
        raw: float,
        spi: float,
        area: float,
        best: float,
    ) -> None:
        """Check both coordinates and the sharp two-vertex envelope."""
        assert len(knots) == int(source["bands"])
        assert isclose(raw, float(source["raw_passes"]), rel_tol=1e-10)
        assert isclose(spi, float(source["spi"]), rel_tol=1e-10)
        if not knots:
            assert raw == spi == area == 0.0
            return
        assert isclose(knots[-1][1], float(source["peak_p"]), rel_tol=1e-10)
        cost_view: float = fsum(
            (v - p) ** 2 / (e - d) for (d, p), (e, v) in pairwise(((0.0, 0.0), *knots))
        )
        independent: float = floor_integral(knots)
        self.spi = max(self.spi, abs(cost_view / spi - 1))
        self.floor = max(self.floor, abs(independent / area - 1))
        self.disk = max(self.disk, (area / spi - 1) ** 2 + (best / spi) ** 2 - 1)
        assert spi <= area + 1e-12 * spi and area < 2 * spi
        assert area <= raw * knots[-1][1] * (1 + 1e-12)
        if len(knots) == 2:
            (d0, _), (d1, _) = knots
            root: float = sqrt(d1 / d0)
            ceiling: float = log1p(root - 1) / (root + 1)
            self.two = max(self.two, area / spi - 1 - ceiling)
        assert max(self.spi, self.floor, self.disk, self.two) < 1e-9


def measure(book: dict[Menu, list[Action]], audit: Audit) -> Iterator[Record]:
    for scope in ("model", "plan"):
        for x in rows(MARKET / f"{scope}s.csv"):
            menu: Menu = key(x, x["model"])
            actions: list[Action] = book[menu]
            assert len(actions) == int(x["choices"]), menu
            frontier: Spectrum = Spectrum.of(actions)
            coordinates: Knots = tuple(
                (v.cost, v.p) for v in frontier.curve.knots if v.p > 0
            )
            raw: float = frontier.raw
            spi: float = frontier.index
            excess: float = excess_area(frontier)
            area: float = spi + excess
            best: float = max((p * p / d for d, p in coordinates), default=0.0)
            try:
                audit.check(x, coordinates, raw, spi, area, best)
            except AssertionError as err:
                err.add_note(f"Menu {menu}: {coordinates}; {audit}")
                raise
            fee: float = float(x["monthly_fee"])
            usd: float = fee * (REFERENCE_USD_PER_CNY if x["currency"] == "CNY" else 1)
            peak: float = coordinates[-1][1] if coordinates else 0.0
            low: float = coordinates[0][1] if coordinates else 0.0
            yield {
                "scope": scope,
                **{
                    k: x[k]
                    for k in ("panel", "metric", "channel", "plan", "model", "currency")
                },
                "monthly_fee": fee,
                "fee_usd": usd,
                "choices": len(actions),
                "h": len(coordinates),
                "single_pool": int(x["single_pool"]),
                "raw_p": low,
                "peak_p": peak,
                "R": raw,
                "I": spi,
                "A": area,
                "I20": 20 * spi / usd,
                "A20": 20 * area / usd,
                "I_over_R": spi / raw if raw else None,
                "A_over_R": area / raw if raw else None,
                "A_over_I": area / spi if spi else None,
                "premium": excess / spi if spi else None,
                "excess": excess,
                "kappa": peak / sqrt(coordinates[0][0] * spi) if spi else None,
                "best_over_I": best / spi if spi else None,
                "log_span": log1p(
                    (coordinates[-1][0] - coordinates[0][0]) / coordinates[0][0]
                )
                if spi
                else None,
                "frontier_id": fingerprint(coordinates, 1),
                "shape_id": fingerprint(coordinates, raw),
                "knots": encode(coordinates),
            }


def shapes(records: Sequence[Record]) -> None:
    """Keep repricings in the price study, but count a common geometry once here."""
    for scope in ("model", "plan", "combined"):
        cohort: list[Record] = [
            x for x in records if scope == "combined" or x["scope"] == scope
        ]
        positive: list[Record] = [x for x in cohort if x["I"] > 0]
        unique: dict[str, Record] = {x["shape_id"]: x for x in positive}
        print(
            scope,
            "total",
            len(cohort),
            "positive",
            len(positive),
            "frontiers",
            len({x["frontier_id"] for x in positive}),
            "shapes",
            len(unique),
        )
        if scope != "combined":
            continue
        print("h, shapes, median and maximum premium")
        for h in range(1, 7):
            premiums: list[float] = [
                x["premium"] for x in unique.values() if min(6, x["h"]) == h
            ]
            if premiums:
                print(
                    "6+" if h == 6 else h,
                    len(premiums),
                    median(premiums),
                    max(premiums),
                )
        # Witnesses are shown for the direct channel so that the quoted
        # workloads and costs can be inspected on the same billing basis.
        direct: list[Record] = [x for x in positive if x["channel"] == "api"]
        for label, rows_here in (
            (
                "Two-edge model",
                [x for x in direct if x["scope"] == "model" and x["h"] == 2],
            ),
            ("Whole API", [x for x in direct if x["scope"] == "plan"]),
        ):
            champion: Record = max(rows_here, key=lambda x: x["premium"])
            print(label, "largest premium", encode(champion))
        ratios: list[tuple[tuple[float, float], ...]] = [
            tuple((d * x["R"], p) for d, p in json.loads(x["knots"])) for x in positive
        ]
        for digits in range(9, 13):
            rounded: set[tuple[tuple[str, str], ...]] = {
                tuple(
                    (format(d, f".{digits}g"), format(p, f".{digits}g"))
                    for d, p in line
                )
                for line in ratios
            }
            print("shape resolution", digits, len(rounded))


def compare(a: float, b: float) -> int:
    if isclose(a, b, rel_tol=1e-10):
        return 0
    return 1 if a > b else -1


def area_changes(old: Record, new: Record) -> list[tuple[float, float, float]]:
    """Partition A(new)-A(old) at exact crossings of the inverse debit lines."""
    first: Knots = tuple(json.loads(old["knots"]))
    last: Knots = tuple(json.loads(new["knots"]))

    def line(points: Knots) -> Inverse:
        return [(0.0, 0.0), *((p, d) for d, p in points)]

    parts: list[tuple[float, float, float]] = []
    for start, end, _ in floor_regions(line(last), line(first)):
        lo: float = float(start)
        hi: float = float(end)
        parts.append(
            (lo, hi, floor_integral(last, lo, hi) - floor_integral(first, lo, hi))
        )
    assert isclose(fsum(v for _, _, v in parts), new["A"] - old["A"], rel_tol=1e-9)
    return parts


def upper_bounds(menu: Record) -> dict[str, float]:
    """Bounds from published summaries alone, before reading any floor area."""
    h: int = menu["h"]
    edge: float = premium(h)
    if h == 2:
        # The two-edge optimum conditional on the debit span is attained
        # when both endpoint settings have the same standalone score.
        l: float = 0.5 * menu["log_span"]
        edge = l / (1 + exp(l))
    point: float = sqrt(max(0.0, 1 - menu["best_over_I"] ** 2))
    combined: float = min(edge, point, range_limit(menu["kappa"]))
    value: float = menu["I20"]
    return {
        "index only": 2 * value,
        "best point": (1 + point) * value,
        "edge count": (1 + premium(h)) * value,
        "combined": (1 + combined) * value,
    }


def contests(name: str, entries: list[Record], label: str) -> None:
    """Compare winner sets and unordered pairs; discard singleton contests."""
    by_price: defaultdict[tuple[str, float], list[Record]] = defaultdict(list)
    for row in entries:
        by_price[row["panel"], row["monthly_fee"]].append(row)
    included: defaultdict[str, dict[float, int]] = defaultdict(dict)
    counts: Counter[str] = Counter()
    pairs: Counter[str] = Counter()
    ruled_out: Counter[str] = Counter()
    decided: Counter[str] = Counter()
    protected: Counter[str] = Counter()
    print(
        "\n", name, "positive entries", len(entries), "panel/price cells", len(by_price)
    )
    for (panel, fee), offers in sorted(by_price.items()):
        if len(offers) < 2:
            continue
        included[panel][fee] = len(offers)
        floor: float = max(x["I20"] for x in offers)
        bounds: dict[str, dict[str, float]] = {
            x[label]: upper_bounds(x) for x in offers
        }
        for rule in next(iter(bounds.values())):
            viable: int = sum(compare(b[rule], floor) >= 0 for b in bounds.values())
            decided[rule] += int(viable == 1)
            ruled_out[rule] += len(offers) - viable
        for row in offers:
            assert compare(bounds[row[label]]["combined"], row["A20"]) >= 0
        leaders: list[set[str]] = []
        for metric in ("I20", "A20"):
            maximum: float = max(x[metric] for x in offers)
            leaders.append(
                {x[label] for x in offers if compare(x[metric], maximum) == 0}
            )
        before, after = leaders
        if before == after:
            counts["same unique" if len(before) == 1 else "same tied"] += 1
            if len(before) > 1:
                print(panel, fee, "top tie", sorted(before))
        elif before & after:
            counts["overlapping top sets"] += 1
            print(panel, fee, "top overlap", sorted(before), sorted(after))
        else:
            counts["disjoint top sets"] += 1
            print(
                panel,
                fee,
                len(offers),
                "candidates; winners I -> A",
                sorted(before),
                sorted(after),
            )
            if len(before) == len(after) == 1:
                old: Record = next(x for x in offers if x[label] in before)
                new: Record = next(x for x in offers if x[label] in after)
                for winner in (old, new):
                    print(
                        winner[label],
                        "h,R,I,A,I20,A20",
                        *(winner[k] for k in ("h", "R", "I", "A", "I20", "A20")),
                    )
                print(
                    "SPI loss",
                    1 - new["I"] / old["I"],
                    "area gain",
                    new["A"] / old["A"] - 1,
                )
                print(
                    "floor interval (left, right, signed area gain)",
                    area_changes(old, new),
                )
        for left, right in combinations(offers, 2):
            i: int = compare(left["I20"], right["I20"])
            a: int = compare(left["A20"], right["A20"])
            if i:
                higher, lower = (left, right) if i > 0 else (right, left)
                for rule, ceiling in bounds[lower[label]].items():
                    if compare(higher["I20"], ceiling) > 0:
                        protected[rule] += 1
                        assert i == a
            if i * a:
                pairs["agree" if i == a else "reverse"] += 1
            else:
                pairs["tie both" if i == a else "tie A" if i else "tie I"] += 1
    print("included panels: monthly USD fee -> candidate count", encode(included))
    print(
        "panels",
        len(included),
        "cells",
        counts.total(),
        "candidates",
        sum(sum(r.values()) for r in included.values()),
        "winners",
        dict(counts),
    )
    print("pairs", pairs.total(), dict(pairs))
    print("Pairs certified from SPI summaries", dict(protected))
    print(
        "Candidates eliminated / unique winners certified",
        dict(ruled_out),
        dict(decided),
    )


def decisions(records: Sequence[Record]) -> None:
    binary: list[Record] = [
        x for x in records if x["metric"] == "binary" and x["I"] > 0
    ]
    direct: list[Record] = [
        x for x in binary if x["scope"] == "model" and x["channel"] == "api"
    ]
    active: list[Record] = [
        x
        for x in binary
        if x["scope"] == "plan"
        and x["channel"] == "subscription"
        and x["currency"] == "USD"
    ]
    contests("Direct model, all priced settings", direct, "model")
    contests("Subscription product, same USD fee", active, "plan")
    # Keep whole model menus intact in the sensitivity cut. Dropping only
    # individual proxy efforts would also reconfigure a retained model.
    proxy: set[tuple[str, str]] = {
        (x["panel"], x["model"])
        for x in rows(MARKET / "rows.csv")
        if x["channel"] == "api" and x["api_method"] != "list_price"
    }
    personal: set[tuple[str, str]] = {
        (x["panel"], x["plan"])
        for x in rows(MARKET.parent / "tiers/levels.csv")
        if x["scope"] == "plan" and x["fee_basis"] == "personal"
    }
    contests(
        "Direct model, every effort token-priced",
        [x for x in direct if (x["panel"], x["model"]) not in proxy],
        "model",
    )
    contests(
        "Personal subscription only, same USD fee",
        [x for x in active if (x["panel"], x["plan"]) in personal],
        "plan",
    )


def main() -> None:
    audit: Audit = Audit()
    records: list[Record] = list(measure(menus(), audit))
    shapes(records)
    decisions(records)
    print(
        "Maximum relative error (spi, floor) and positive inequality residuals (disk, two)",
        audit,
    )
    write(DEST, records)


if __name__ == "__main__":
    main()
