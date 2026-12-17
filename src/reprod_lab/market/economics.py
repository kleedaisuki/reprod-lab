"""Price changes, matched access, and the difference between average and uniform dominance."""

from __future__ import annotations

from collections import Counter, defaultdict
from collections.abc import Iterator, Mapping, Sequence
from itertools import combinations
from math import isclose
from pathlib import Path

from reprod_lab.catalog import WEEKS_PER_MONTH, Catalog, Observation
from reprod_lab.market.ledger import (
    BUDGET,
    PARTIAL,
    Listing,
    Record,
    Shelf,
    by_model,
    encode,
    spectrum,
    write,
)
from reprod_lab.planning.sparse_spi import Retention, uniform_retention
from reprod_lab.saturation import Spectrum

type Ledger = Mapping[Shelf, Sequence[Listing]]


def ratio(a: float, b: float) -> float | None:
    return a / b if b > 0 else None


def threshold(left: Spectrum, right: Spectrum) -> Record:
    """Minimum factors on the left's purchasing power at a common price.

    A uniform spending multiplier scales every support price by the same
    amount. A strictly lower terminal p on the left precludes full coverage.
    """
    if left.index <= 0 or right.index <= 0:
        raise ValueError("Both spectra need positive value for a price threshold.")
    weak: Retention = uniform_retention(left, right)
    strong: Retention = uniform_retention(right, left)
    parity: float = right.index / left.index
    if weak.retained > 1 / parity + 1e-8 * max(
        1.0, 1 / parity
    ) or strong.retained > parity + 1e-8 * max(1.0, parity):
        raise ArithmeticError(
            "The ratio of integrals must lie between support-price extremes"
        )
    switches: tuple[float, ...] = left.crossings(right)
    return {
        "left_scale_for_spi_tie": parity,
        "left_scale_for_pass_tie": right.raw / left.raw,
        "right_covers_up_to_scale": strong.retained,
        "left_covers_from_scale": ratio(1.0, weak.retained),
        "left_can_cover": int(weak.retained > 0),
        "worst_fraction": weak.retained,
        "witness_q": weak.quality_floor,
        "witness_lambda": weak.failure_penalty,
        "switches": len(switches),
        "switch_lambdas": encode(switches),
    }


def ranked_pairs(book: Ledger) -> Iterator[Record]:
    """Every unordered pair of current direct models, with winner switches."""
    for (panel, lane, _), menu in book.items():
        if lane != "api" or panel in PARTIAL:
            continue
        all_values: dict[str, Spectrum] = {
            m: spectrum(g) for m, g in by_model(menu).items()
        }
        good: list[str] = sorted(m for m, f in all_values.items() if f.index > 0)
        for left, right in combinations(good, 2):
            yield {
                "panel": panel,
                "left": left,
                "right": right,
                **threshold(all_values[left], all_values[right]),
            }


def _scopes(
    seat: Sequence[Listing], api: Sequence[Listing]
) -> Iterator[tuple[str, Sequence[Listing], Sequence[Listing]]]:
    yield "", seat, api
    api_groups: dict[str, list[Listing]] = by_model(api)
    for name, g in by_model(seat).items():
        if name in api_groups:
            yield name, g, api_groups[name]


def _intersect(
    a: Sequence[Listing], b: Sequence[Listing]
) -> tuple[list[Listing], list[Listing]]:
    lookup: dict[str, Listing] = {x.obs.name: x for x in b}
    left: list[Listing] = [x for x in a if x.obs.name in lookup]
    right: list[Listing] = [lookup[x.obs.name] for x in left]
    for x, y in zip(left, right, strict=True):
        if x.obs != y.obs:
            raise ValueError(f"{x.shelf}: incompatible measurements for {x.obs.name}")
    return left, right


def bridges(book: Ledger) -> Iterator[Record]:
    """Decompose each plan advantage into price on common rows and menu access.

    For CNY, report the exact break-even exchange rate without presuming an FX
    quote. Utilization is a proportional thinning of all account resources.
    """
    for (panel, channel, plan), offers in book.items():
        if channel != "subscription":
            continue
        direct: Sequence[Listing] = book.get((panel, "api", "API"), ())
        if not direct:
            continue
        fee: float = offers[0].fee
        usd: bool = offers[0].currency == "USD"
        for model, seat, api in _scopes(offers, direct):
            match_s, match_a = _intersect(seat, api)
            s: Spectrum = spectrum(seat)
            a: Spectrum = spectrum(api)
            ms: Spectrum | None = spectrum(match_s) if match_s else None
            ma: Spectrum | None = spectrum(match_a) if match_a else None
            shared_s: float = ms.index if ms else 0.0
            shared_a: float = ma.index if ma else 0.0
            eq: float | None = ratio(s.index * BUDGET, a.index)
            row: Record = {
                "panel": panel,
                "metric": "partial" if panel in PARTIAL else "binary",
                "plan": plan,
                "scope": "model" if model else "plan",
                "model": model,
                "currency": offers[0].currency,
                "monthly_fee": fee,
                "seat_choices": len(seat),
                "api_choices": len(api),
                "common_choices": len(match_a),
                "seat_spi": s.index,
                "api_spi20": a.index,
                "seat_common_spi": ms.index if ms else None,
                "api_common_spi20": ma.index if ma else None,
                "equivalent_api_spend": eq,
                "equal_spend_gain": eq / fee if eq is not None and usd else None,
                "utilization_for_parity": ratio(fee, eq)
                if usd and eq is not None
                else None,
                "fx_usd_per_cny_for_parity": eq / fee
                if eq is not None and not usd
                else None,
                "pass_equivalent_api_spend": ratio(s.raw * BUDGET, a.raw),
                "access_seat": ratio(s.index, shared_s),
                "price_on_common": ratio(shared_s * BUDGET, shared_a * fee)
                if usd
                else None,
                "access_api": ratio(shared_a, a.index) if ma else None,
                "common_all_price_floor": None,
                "common_all_price_ceiling": None,
                "common_threshold_lambda": None,
                "common_threshold_p": None,
                "switch_lambdas_full": encode(s.crossings(a, right_scale=fee / BUDGET))
                if usd and panel not in PARTIAL
                else "",
                "api_proxy_count": sum(i.method == "benchmark_proxy" for i in match_a),
            }
            if ms and ma and shared_s > 0 and shared_a > 0 and usd:
                matched_gain: float = shared_s * BUDGET / (shared_a * fee)
                combined: float = (
                    (s.index / shared_s) * matched_gain * (shared_a / a.index)
                )
                if eq is None or not isclose(combined, eq / fee, rel_tol=1e-9):
                    raise ArithmeticError(
                        f"{plan}: price decomposition disagrees with total"
                    )
                if panel not in PARTIAL:
                    low: Retention = uniform_retention(ms, ma)
                    high: Retention = uniform_retention(ma, ms)
                    row["common_all_price_floor"] = low.retained * BUDGET / fee
                    row["common_all_price_ceiling"] = ratio(BUDGET, fee * high.retained)
                    row["common_threshold_lambda"] = low.failure_penalty
                    row["common_threshold_p"] = low.quality_floor
            yield row


def utilization_curves(book: Ledger) -> Iterator[Record]:
    """Turn a specified service level into the cash cost of the same volume."""
    for (panel, channel, plan), offers in book.items():
        if channel != "subscription" or panel in PARTIAL or offers[0].currency != "USD":
            continue
        direct: Sequence[Listing] = book.get((panel, "api", "API"), ())
        if not direct:
            continue
        s: Spectrum = spectrum(offers)
        a: Spectrum = spectrum(direct)
        fee: float = offers[0].fee
        for floor in (
            0.0,
            0.25,
            0.4,
            0.5,
            0.55,
            0.6,
            0.625,
            0.65,
            0.7,
            0.75,
            0.8,
            0.9,
            0.95,
            1.0,
        ):
            left = s.curve.choose(floor)
            right = a.curve.choose(floor)
            if not (left or right):
                continue
            equiv: float | None = (
                ratio(left.solved * BUDGET, right.solved) if left and right else None
            )
            yield {
                "panel": panel,
                "plan": plan,
                "floor": floor,
                "monthly_fee": fee,
                "seat_passes": left.solved if left else None,
                "seat_mean": left.p if left else None,
                "seat_choices": encode(left.shares) if left else "",
                "api_equal_passes": right.solved * fee / BUDGET if right else None,
                "api_mean": right.p if right else None,
                "api_choices": encode(right.shares) if right else "",
                "equivalent_api_spend": equiv,
                "utilization_for_parity": ratio(fee, equiv)
                if equiv is not None
                else None,
                "monthly_passes_for_parity": right.solved
                * fee
                * WEEKS_PER_MONTH
                / BUDGET
                if right
                else None,
            }


def coverage(catalog: Catalog, book: Ledger) -> Iterator[Record]:
    """Every scored candidate remains auditable, including unpriceable jobs."""
    count: defaultdict[tuple[str, str], Counter[str]] = defaultdict(Counter)
    methods: dict[tuple[str, str], str] = {}
    for (panel, lane, _), menu in book.items():
        for i in menu:
            key: tuple[str, str] = (panel, i.obs.name)
            count[key][lane] += 1
            if lane in ("api", "archive", "hosted"):
                methods[key] = i.method
    for panel, entries in catalog.observations.items():
        o: Observation
        for o in entries:
            key = (panel, o.name)
            c: Counter[str] = count[key]
            yield {
                "panel": panel,
                "metric": "partial" if panel in PARTIAL else "binary",
                "model": o.model,
                "effort": o.effort,
                "harness": o.harness,
                "p": o.p,
                "published_cost": int(
                    not o.token_only and not o.source_id.startswith("repriced:")
                ),
                "tokens": int(o.tokens is not None),
                "seconds": o.seconds,
                "board": c["board"],
                "api": c["api"],
                "hosted": c["hosted"],
                "archive": c["archive"],
                "api_method": methods.get(key, ""),
                "subscription_count": c["subscription"],
                "historical_plans": c["retired"],
                "priced": int(bool(c)),
                "benchmark_id": o.source_id,
                "url": o.source,
            }


def run(catalog: Catalog, book: Ledger, dest: Path) -> None:
    write(dest / "coverage.csv", coverage(catalog, book))
    write(dest / "economics.csv", bridges(book))
    write(dest / "break_even.csv", utilization_curves(book))
    write(dest / "api_pairs.csv", ranked_pairs(book))
