"""Measure how much of a repriced menu's value comes from changing dispatch.

Run with uv run python paper/analysis/exposure.py. Reads the frozen route ledger
only. A route is a matched execution, not a model name without its setting.
"""

from __future__ import annotations

import json
from collections import defaultdict
from collections.abc import Iterator, Mapping
from dataclasses import dataclass
from math import fsum, isclose
from pathlib import Path

from reprod_lab.capacity import Action, Allocation, single_pool
from reprod_lab.catalog import Row, rows
from reprod_lab.market.ledger import Record, write
from reprod_lab.saturation import Center, Spectrum

ROOT: Path = Path(__file__).resolve().parents[2]
RESULTS: Path = ROOT / "results"
OUT: Path = ROOT / "paper/data"
type Key = tuple[str, str]
type Menu = dict[str, Row]


@dataclass(frozen=True, slots=True)
class Exposure:
    """Equal-spend value and the route weights of the two frozen decisions."""

    volume: dict[str, float]
    index: float
    pressure: dict[str, float]
    delivered: float | None
    share: dict[str, float]
    centroid_gain: float
    hull: int


def _exposure(menu: Menu, common: list[str], rate: float) -> Exposure | None:
    actions: list[Action] = []
    volume: dict[str, float] = {}
    for label in common:
        r: Row = menu[label]
        factor: float = float(r["monthly_fee"]) / 20
        use: dict[str, float] = {k: v * factor for k, v in json.loads(r["use"]).items()}
        actions.append(Action(label, float(r["p"]), use))
        volume[label] = 1 / max(use.values())
    if not single_pool(actions):
        return None
    frontier: Spectrum = Spectrum.of(actions)
    if frontier.index == 0:
        return None
    exposure: dict[str, float] = {}
    for k, band in enumerate(frontier.bands):
        lo, hi = frontier.price_span(k)
        label = band.endpoint.label
        # Integrate the winning line twice on its price interval. The
        # product form avoids cancellation at very short knot intervals.
        area: float = volume[label] * (hi - lo) * (2 * band.endpoint.p - lo - hi)
        exposure[label] = area / frontier.index
    assert isclose(fsum(exposure.values()), 1, abs_tol=1e-10)
    flow: Allocation | None = frontier.curve.choose(rate)
    shares: dict[str, float] = (
        {} if flow is None else {k: v / volume[k] for k, v in flow.counts.items()}
    )
    if flow is not None:
        assert isclose(fsum(shares.values()), 1, abs_tol=1e-10)
    center: Center | None = frontier.center()
    assert center is not None
    return Exposure(
        volume,
        frontier.index,
        exposure,
        None if flow is None else flow.solved,
        shares,
        center.frontier.solved / center.mixture.solved,
        len(frontier.bands),
    )


def _weighted(
    weights: Mapping[str, float], gain: Mapping[str, float], *, harmonic: bool = False
) -> float:
    return (
        1 / fsum(w / gain[k] for k, w in weights.items())
        if harmonic
        else fsum(w * gain[k] for k, w in weights.items())
    )


def _comparison(
    panel: str, old: str, new: str, a: Menu, b: Menu, rate: float
) -> tuple[Record, list[Record]] | None:
    common: list[str] = sorted(a.keys() & b.keys())
    if len(common) < 2:
        return None
    for label in common:
        assert a[label]["benchmark_id"] == b[label]["benchmark_id"]
        assert a[label]["p"] == b[label]["p"]
    x: Exposure | None = _exposure(a, common, rate)
    y: Exposure | None = _exposure(b, common, rate)
    if x is None or y is None:
        return None
    g: dict[str, float] = {i: y.volume[i] / x.volume[i] for i in common}
    gain: float = y.index / x.index
    lower: float = _weighted(x.pressure, g)
    upper: float = _weighted(y.pressure, g, harmonic=True)
    assert lower <= gain * (1 + 1e-9) and gain <= upper * (1 + 1e-9)
    assert (x.delivered is None) == (y.delivered is None)
    base: Record = {
        "panel": panel,
        "old": old,
        "new": new,
        "currency": a[common[0]]["currency"],
    }
    out: Record = {
        **base,
        "routes": len(common),
        "models": len({a[k]["model"] for k in common}),
        "exact_api": int(
            old == "API" and all(a[k]["method"] == "list_price" for k in common)
        ),
        "old_index": x.index,
        "new_index": y.index,
        "g_min": min(g.values()),
        "g_max": max(g.values()),
        "frozen_gain": lower,
        "gain": gain,
        "reverse_ceiling": upper,
        "redispatch_share": max(0, 1 - lower / gain),
        "old_hull": x.hull,
        "new_hull": y.hull,
        "old_centroid_gain": x.centroid_gain,
        "new_centroid_gain": y.centroid_gain,
        "q": rate,
        "old_passes": x.delivered,
        "new_passes": y.delivered,
        "q_frozen_gain": None,
        "q_gain": None,
        "q_reverse_ceiling": None,
        "q_redispatch_share": None,
    }
    if x.delivered and y.delivered:
        q_gain: float = y.delivered / x.delivered
        q_floor: float = _weighted(x.share, g, harmonic=True)
        q_upper: float = _weighted(y.share, g)
        assert q_floor <= q_gain * (1 + 1e-9) and q_gain <= q_upper * (1 + 1e-9)
        out.update(
            q_frozen_gain=q_floor,
            q_gain=q_gain,
            q_reverse_ceiling=q_upper,
            q_redispatch_share=max(0.0, 1 - q_floor / q_gain),
        )
    parts: list[Record] = [
        {
            **base,
            "route": i,
            "p": a[i]["p"],
            "g": g[i],
            "e_old": x.pressure.get(i, 0),
            "e_new": y.pressure.get(i, 0),
            "q": rate,
            "l_old": x.share.get(i, 0) if x.delivered else None,
            "l_new": y.share.get(i, 0) if y.delivered else None,
        }
        for i in common
        if i in x.pressure or i in y.pressure or i in x.share or i in y.share
    ]
    return out, parts


def _pairs(book: dict[Key, Menu]) -> Iterator[tuple[str, str, str]]:
    for panel, plan in sorted(book):
        if (
            plan != "API"
            and (panel, "API") in book
            and next(iter(book[panel, plan].values()))["currency"] == "USD"
        ):
            yield panel, "API", plan
    for row in rows(RESULTS / "tiers/upgrades.csv"):
        panel: str = row["panel"]
        low: str = row["prev_plan"]
        high: str = row["plan"]
        if (
            row["scope"] == "plan"
            and row["same_billing_unit"] == "1"
            and (panel, low) in book
            and (panel, high) in book
        ):
            yield panel, low, high


def main() -> None:
    book: defaultdict[Key, Menu] = defaultdict(dict)
    for row in rows(RESULTS / "market/rows.csv"):
        if row["metric"] != "binary" or row["channel"] not in ("subscription", "api"):
            continue
        key: Key = row["panel"], row["plan"]
        label: str = f"{row['model']} / {row['effort']}"
        assert label not in book[key]
        book[key][label] = row
    records: list[Record] = []
    parts: list[Record] = []
    for panel, old, new in _pairs(book):
        result: tuple[Record, list[Record]] | None = _comparison(
            panel, old, new, book[panel, old], book[panel, new], 0.60
        )
        if result is not None:
            records.append(result[0])
            parts.extend(result[1])
    write(OUT / "exposure.csv", records)
    write(OUT / "exposure-weights.csv", parts)
    print(f"{len(records)} price transfers, {len(parts)} exposed route records")


if __name__ == "__main__":
    main()
