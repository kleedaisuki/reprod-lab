"""The same work must keep its identity from evidence to a priced purchase."""

from __future__ import annotations

from collections.abc import Sequence
from math import isclose, sqrt
from pathlib import Path
from typing import Any

import pytest

from reprod_lab.capacity import Action, Allocation
from reprod_lab.catalog import WEEKS_PER_MONTH, rows
from reprod_lab.cli.market import solve_spec
from reprod_lab.market.economics import threshold
from reprod_lab.market.ledger import BUDGET, Listing, Shelf, by_model, spectrum
from reprod_lab.market.shocks import CachePrice, winners
from reprod_lab.market.sources import market
from reprod_lab.market.tier_effects import combined_at_floor, floor_regions, inverse
from reprod_lab.market.tiers import main_tables
from reprod_lab.pricing.calibration import apply
from reprod_lab.saturation import Spectrum

DATA: Path = Path(__file__).resolve().parents[2] / "data"
SOL: str = "GPT-6.2 Sol"
ASTRA: str = "GPT-6.3 Astra"
type Book = dict[Shelf, list[Listing]]


@pytest.fixture(scope="module")
def terms() -> Book:
    return market(DATA, panels=["terminal", "automation_legacy", "native", "gpqa"])


def test_price_change_alone_flips_the_menu(terms: Book) -> None:
    api: dict[str, list[Listing]] = by_model(terms["terminal", "api", "API"])
    seat: dict[str, list[Listing]] = by_model(
        terms["terminal", "subscription", "ChatGPT Plus"]
    )
    for model, amount in [(SOL, 46.80), (ASTRA, 106.80)]:
        assert [x.obs for x in api[model]] == [x.obs for x in seat[model]]
        assert spectrum(seat[model]).index / spectrum(
            api[model]
        ).index == pytest.approx(amount * WEEKS_PER_MONTH / BUDGET)
    evidence: dict[str, Any] = threshold(spectrum(api[ASTRA]), spectrum(api[SOL]))
    assert (
        1
        < evidence["left_scale_for_spi_tie"]
        < evidence["left_covers_from_scale"]
        < 106.8 / 46.8
    )
    assert evidence["switches"] == 3
    assert spectrum(api[SOL]).shortcuts().best.label.endswith(" / high")
    assert (
        spectrum(by_model(terms["automation_legacy", "api", "API"])[SOL])
        .shortcuts()
        .best.label.endswith(" / medium")
    )


def test_unit_subsidy_and_route_availability(terms: Book, tmp_path: Path) -> None:
    by_plan: Book = {
        k: v
        for k, v in terms.items()
        if k[0] == "terminal"
        and k[2]
        in {
            "API",
            "OpenCode Go",
            "OpenCode Go Plus",
            "OpenCode Go Teams",
            "ChatGPT Plus",
            "ChatGPT Pro 100",
            "Kilo Pass Starter",
        }
    }
    main_tables(DATA, by_plan, tmp_path)
    kimi: dict[str, float] = {
        r["plan"]: float(r["api_same_gain"])
        for r in rows(tmp_path / "levels.csv")
        if r["scope"] == "effort"
        and r["model"] == "Kimi K3.1 Pro"
        and r["effort"] == "max"
    }
    assert kimi["OpenCode Go"] == pytest.approx(6)
    assert kimi["OpenCode Go Plus"] == pytest.approx(3)
    assert kimi["Kilo Pass Starter"] < 1
    change = next(
        r
        for r in rows(tmp_path / "upgrades.csv")
        if r["plan"] == "OpenCode Go Plus" and r["scope"] == "plan"
    )
    assert change["prev_plan"] == "OpenCode Go"
    assert float(change["unit_ratio"]) == pytest.approx(
        float(change["common_unit_ratio"]) * float(change["access_factor"])
    )
    assert float(change["delta_spi"]) == pytest.approx(
        float(change["same_meter_delta_spi"])
        + float(change["extra_access_spi"])
        - float(change["lost_access_spi"])
    )
    grant: float = next(
        float(r["spi_with_grant"])
        for r in rows(tmp_path / "levels.csv")
        if r["scope"] == "plan" and r["plan"] == "ChatGPT Pro 100"
    )
    actual = solve_spec(
        DATA,
        {
            "workload": {"terminal": 1},
            "budget": 100,
            "plans": ["ChatGPT Pro 100"],
            "grants": True,
            "objective": "spi",
        },
    )
    assert actual["spend"] == pytest.approx(100)
    assert actual["value"] == pytest.approx(grant)
    assert {row["lane"] for row in actual["choices"]} == {"main", "claimed-api"}
    assert all(row["method"] for row in actual["choices"])


def test_calibration_is_scoped_to_the_measured_tier_and_effort(terms: Book) -> None:
    measured: Book = apply(terms, DATA, "openai_low_probe")
    key: Shelf = ("terminal", "subscription", "ChatGPT Pro 200")
    for a, b in zip(terms[key], measured[key], strict=True):
        if a.model == ASTRA and a.obs.effort == "low":
            assert b.debit / a.debit == pytest.approx(2001.5631 / 1096)
        else:
            assert b == a
    assert spectrum(measured[key]).shortcuts().best.label.endswith(" / medium")
    assert set(terms) == set(measured)
    assert measured["terminal", "api", "API"] == terms["terminal", "api", "API"]


def test_global_quality_across_a_seat_and_api_remainder(terms: Book) -> None:
    api: Spectrum = spectrum(terms["terminal", "api", "API"])
    for low, high in [
        ("OpenCode Go", "OpenCode Go Plus"),
        ("Claude Pro", "Claude Max"),
        ("GitHub Copilot Pro", "GitHub Copilot Pro+"),
    ]:
        under: Sequence[Listing] = terms["terminal", "subscription", low]
        over: Sequence[Listing] = terms["terminal", "subscription", high]
        s: Spectrum = spectrum(under)
        b: Spectrum = spectrum(over)
        scale: float = (over[0].fee - under[0].fee) / BUDGET
        rival: Spectrum = Spectrum.of(
            [
                *s.curve.actions.values(),
                *(
                    Action(
                        "cash:" + x.label, x.p, {"budget": max(x.use.values()) / scale}
                    )
                    for x in api.curve.actions.values()
                ),
            ]
        )
        assert rival.index == pytest.approx(s.index + scale * api.index)
        stack = ((1.0, s), (scale, api))
        zones = floor_regions(inverse(((1.0, b),)), inverse(stack))
        for start, end, decision in zones:
            q: float = (float(start) + float(end)) / 2
            point: Allocation | None = rival.curve.choose(q)
            up: Allocation | None = b.curve.choose(q)
            price: float | None = combined_at_floor(stack, q)
            if point:
                assert price == pytest.approx(point.solved)
            else:
                assert price is None
            left: float = up.solved if up else 0
            right: float = point.solved if point else 0
            assert decision == (
                "tie"
                if isclose(left, right, rel_tol=1e-8)
                else "upgrade"
                if left > right
                else "cash"
            )
        if low == "OpenCode Go":
            assert [v[2] for v in zones] == ["upgrade", "cash", "upgrade"]
            assert float(zones[1][0]) < 0.6 < float(zones[1][1]) < 0.625


def test_missing_bills_never_buy_free_capacity(terms: Book) -> None:
    assert all(
        not x.obs.token_only
        for (_, lane, _), g in terms.items()
        if lane == "board"
        for x in g
    )
    with_cost: list[Listing] = [
        x for g in terms.values() for x in g if x.obs.token_only
    ]
    assert with_cost and all(
        x.debit > 0 and x.record()["benchmark_usd_per_attempt"] is None
        for x in with_cost
    )
    assert all(
        v.method in {"list_price", "benchmark_proxy"}
        for (p, lane, n), g in terms.items()
        if lane == "api"
        for v in g
    )
    assert not any(v.model == "Copilot Fusion" for v in terms["native", "api", "API"])
    assert any(v.model == "Copilot Fusion" for v in terms["native", "board", "Board"])
    gpqa = terms["gpqa", "api", "API"]
    assert all(x.record()["anchored_spi"] == 0 for x in gpqa if x.obs.p <= 0.25)


def test_price_knots_are_not_grid_dependent() -> None:
    # Benchmark-class units: the fast setting loses its advantage when a
    # small share of the repeatedly cached prompt is retransmitted.
    fast = CachePrice("fast", "m", 0.5, 0.5, 12, 16, 0.98)
    slow = CachePrice("slow", "m", sqrt(0.5), 2, 0, 0, 0.1)
    first, second = winners([fast, slow])
    assert first[0] is fast and second[0] is slow
    assert first[2] == pytest.approx(1 / 24)
    assert first[2] == second[1]
