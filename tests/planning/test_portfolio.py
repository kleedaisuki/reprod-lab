"""Portfolio outcomes against observable budgets and independent enumeration."""

import json
from itertools import combinations
from pathlib import Path
from random import Random

import pytest

from reprod_lab.capacity import Action
from reprod_lab.catalog import WEEKS_PER_MONTH, Catalog
from reprod_lab.metering import Scenario, price_actions
from reprod_lab.planning.budget import BudgetBand, budget_curve
from reprod_lab.planning.portfolio import Request, Route, Solution, solve
from reprod_lab.saturation import Spectrum


def _api(
    panel: str,
    model: str,
    effort: str,
    p: float,
    monthly_unit: float,
    seconds: float | None = None,
) -> Route:
    return Route(
        panel,
        "API",
        model,
        effort,
        p,
        api_usd=monthly_unit / WEEKS_PER_MONTH,
        seconds=seconds,
    )


def test_commitment_before_failure_price() -> None:
    offers: list[Route] = [
        Route("work", "a", "bulk", "low", 0.2, 1, {"week": 0.02}),
        Route("work", "b", "exact", "high", 0.8, 1, {"week": 0.1}),
    ]
    req: dict[str, object] = {
        "workload": {"work": 1},
        "budget": 1,
        "floor": "10%",
        "max_plans": 1,
    }
    raw: Solution = solve(offers, Request.from_dict(req))
    assert raw.passes == pytest.approx(10)
    spec: Solution = solve(offers, Request.from_dict({**req, "objective": "spi"}))
    assert spec.iterations >= 2
    assert spec.value == pytest.approx(6.4)
    assert spec.upper_bound == pytest.approx(spec.value)
    assert spec.choices[0]["plan"] == "b"
    # If we knew the price in advance, the two lines cross at (10-8)/(50-10).
    # Adaptive procurement gains twice the area of that triangle.
    assert spec.value + 2 * 0.05 == pytest.approx(6.5)
    assert spec.frontier[0]["price_to"] == pytest.approx(0.8)
    relaxed: Solution = solve(
        offers, Request.from_dict({**req, "objective": "spi", "spi_tolerance": 0.5})
    )
    assert relaxed.value <= 6.4 + 1e-8 <= relaxed.upper_bound + 1e-8
    assert relaxed.gap <= 0.5


def test_charged_once_for_models_shared_across_plan_and_api() -> None:
    menu: list[Route] = [
        Route("work", "Seat", "X", "low", 0.8, 10, {"week": 0.01}),
        _api("work", "X", "low", 0.8, 1),
        _api("work", "Y", "high", 0.9, 1),
    ]
    req: Request = Request.from_dict(
        {
            "workload": {"work": 1},
            "budget": 20,
            "model_fees": {"X": 2, "Y": 4},
            "max_models": 1,
            "max_modes": 1,
        }
    )
    answer: Solution = solve(menu, req)
    assert answer.value == pytest.approx(0.8 * 108)
    assert answer.costs == pytest.approx(
        {"api": 8, "subscriptions": 10, "model_fees": 2}
    )
    assert {row["model"] for row in answer.choices} == {"X"}
    capped: Solution = solve(
        menu, Request({"work": 1}, 20, api_cap=5, objective="spi", owned=("Seat",))
    )
    assert capped.method == "fixed-menu"
    assert capped.value == pytest.approx(100 * 0.8**2 + 5 * 0.9**2)
    assert capped.spend <= 5 + 1e-7
    assert all(x["used"] <= x["capacity"] + 1e-7 for x in capped.resources)
    paid: Solution = solve(menu, Request({"work": 1}, 15, objective="spi"))
    assert paid.method == "independent-knapsack"
    assert paid.value == pytest.approx(capped.value)
    assert paid.spend == pytest.approx(15)


def test_shared_meter_subcap_and_tenant_exclusion() -> None:
    offers: list[Route] = [
        Route("t", "base", "fast", "low", 0.4, 10, {"pool": 0.01}),
        Route("t", "base", "hi", "high", 0.8, 10, {"pool": 0.02, "premium": 0.04}),
        Route("t", "next", "third", "peak", 0.5, 20, {"pool": 0.01}),
    ]
    result: Solution = solve(offers, Request({"t": 1}, 30, floor=0.5))
    assert result.passes == pytest.approx(90)
    # Fast and premium yield the same passes per pool fraction; multiple
    # purchase-equivalent dispatches tie above the floor.
    assert (
        result.quality is not None and 0.5 - 1e-9 <= result.quality <= 90 / 175 + 1e-9
    )
    restricted: Solution = solve(
        offers, Request({"t": 1}, 30, floor=0.5, exclusive=(("base", "next"),))
    )
    assert restricted.passes == pytest.approx(50)
    forced: Solution = solve(offers, Request({"t": 1}, 10, floor=0.53))
    assert forced.passes == pytest.approx(40)
    assert (
        0 < next(v["starts"] for v in forced.choices if v["model"] == "hi") <= 25 + 1e-7
    )
    assert (
        forced.quality is not None and 0.53 - 1e-8 <= forced.quality <= 40 / 75 + 1e-8
    )


def test_composition_is_by_jobs_and_floor_can_be_local() -> None:
    menu: list[Route] = [
        _api("t", "A", "low", 0.3, 1),
        _api("t", "B", "high", 0.9, 5),
        _api("s", "A", "low", 0.8, 2),
    ]
    req: Request = Request.from_dict(
        {"workload": {"t": 50, "s": 50}, "budget": 50, "floors": {"t": "60%"}}
    )
    ans: Solution = solve(menu, req)
    assert ans.starts == pytest.approx(20)
    assert ans.passes == pytest.approx(14)
    assert ans.quality == pytest.approx(0.7)
    assert [r["starts"] for r in ans.choices] == pytest.approx([5, 5, 10])
    assert [r["task_share"] for r in ans.choices] == pytest.approx([0.25, 0.25, 0.5])
    assert [r["panel_task_share"] for r in ans.choices] == pytest.approx(
        [0.5, 0.5, 1.0]
    )
    assert [r["quality"] for r in ans.panels] == pytest.approx([0.6, 0.8])
    impossible: Solution = solve(
        menu, Request({"t": 1, "s": 1}, 50, floors={"t": 0.6}, max_models=1)
    )
    assert impossible.status == "infeasible"
    assert impossible.starts == 0


def test_time_budget_and_no_service_are_distinct() -> None:
    menu: list[Route] = [
        _api("n", "fast", "low", 0.5, 1, 60),
        _api("n", "slow", "high", 0.9, 2, 180),
        _api("n", "unknown", "default", 1.0, 0.1),
    ]
    req: Request = Request(
        {"n": 1},
        1000,
        agent_hours=1,
        review_hours=1,
        review_minutes=1,
        failure_minutes=0,
        max_latency=120,
    )
    ans: Solution = solve(menu, req)
    assert ans.passes == pytest.approx(30)
    assert ans.starts == pytest.approx(60)
    assert "missing duration" in ans.diagnostics[0]
    limited: Solution = solve(
        menu,
        Request(
            {"n": 1},
            1000,
            max_latency=120,
            review_hours=1,
            review_minutes=1,
            failure_minutes=0,
        ),
    )
    assert limited.passes == pytest.approx(42)
    assert limited.starts == pytest.approx(60)
    idle: Solution = solve(
        menu,
        Request(
            {"n": 1}, 20, plans=("API",), max_latency=110, objective="net", penalty=11
        ),
    )
    assert idle.status == "idle" and idle.passes == 0
    assert solve(menu, Request({"n": 1}, 0)).status == "infeasible"
    with pytest.raises(ValueError, match="expected"):
        Request.from_dict({"workload": {"n": 1}, "budget": 20, "floor": 92})
    with pytest.raises(ValueError, match="effort"):
        Request.from_dict({"workload": {"n": 1}, "budget": 20, "modes": [["bad"]]})


def test_adaptive_spi_against_independent_portfolio_enumeration() -> None:
    rng: Random = Random(76)
    names: tuple[str, ...] = ("A", "B", "C")
    plans: tuple[str, ...] = ("API", "Seat")
    for _ in range(5):
        routes: list[Route] = []
        for name in names:
            for tier in ("low", "high"):
                p: float = rng.uniform(0.25, 0.95)
                routes.append(_api("w", name, tier, p, rng.uniform(0.4, 2)))
                routes.append(
                    Route("w", "Seat", name, tier, p, 7, {"w": rng.uniform(0.02, 0.2)})
                )
        fees: dict[str, float] = {name: rng.uniform(0, 3) for name in names}
        req: Request = Request(
            {"w": 1}, 15, objective="spi", model_fees=fees, max_models=2, max_modes=2
        )
        optimum: float = 0.0
        modes: list[tuple[str, str]] = sorted({r.mode for r in routes})
        for pair in combinations(modes, 2):
            for has_seat in (False, True):
                cash: float = (
                    15 - 7 * has_seat - sum(fees[m] for m in {item[0] for item in pair})
                )
                # Conditional support values from disjoint pools add; no
                # shared count or quality constraint is present here.
                value: float = 0.0
                for plan in plans:
                    if plan == "Seat" and not has_seat:
                        continue
                    a: list[Action] = [
                        Action(
                            str(r.mode),
                            r.p,
                            {"budget": r.api_usd * WEEKS_PER_MONTH / cash}
                            if r.api_usd
                            else r.use,
                        )
                        for r in routes
                        if r.mode in pair and r.plan == plan
                    ]
                    value += Spectrum.of(a).index
                optimum = max(optimum, value)
        ans: Solution = solve(routes, req)
        assert ans.method == "support-refinement"
        assert ans.value == pytest.approx(optimum)
        assert ans.upper_bound == pytest.approx(optimum)
        assert sum(r["index_contribution"] for r in ans.frontier) == pytest.approx(
            optimum
        )
        assert ans.spend <= 15 + 1e-7
        assert len({(r["model"], r["effort"]) for r in ans.choices}) <= 2
        json.dumps(ans.as_dict(), allow_nan=False)


def test_same_seat_62_and_tier_whitelist() -> None:
    c: Catalog = Catalog.load(Path(__file__).resolve().parents[2] / "data")
    panel: str = "terminal"
    plan: str = "ChatGPT Plus"
    choices: list[Route] = [
        Route(
            panel,
            plan,
            x.obs.model,
            x.obs.effort,
            x.obs.p,
            x.meter.price[1],
            x.action.use,
        )
        for x in price_actions(c, panel, Scenario())[plan]
    ]
    req: Request = Request(
        {panel: 1}, 20, models=("GPT-6.2 Sol", "GPT-6.2 Astra"), floor=0.625
    )
    mixed: Solution = solve(choices, req)
    assert mixed.passes == pytest.approx(12.68280308)
    assert mixed.quality == pytest.approx(0.625)
    assert mixed.spend == pytest.approx(20)
    admissible: list[list[str]] = [["GPT-6.2 Sol", "high"], ["GPT-6.2 Astra", "low"]]
    easy: Solution = solve(
        choices,
        Request.from_dict(
            {
                "workload": {"terminal": 1},
                "budget": 20,
                "modes": admissible,
                "objective": "spi",
                "max_modes": 1,
            }
        ),
    )
    assert easy.method == "common-meter"
    assert easy.value == pytest.approx(20.48804745)
    assert easy.choices[0]["effort"] == "high"


def test_included_grant_has_its_own_meter_but_one_purchase_and_mode() -> None:
    main: Route = Route("t", "Seat", "X", "high", 0.7, 20, {"chat": 0.1})
    grant: Route = Route(
        "t", "Seat", "X", "high", 0.7, 20, {"credits": 0.2}, lane="grant"
    )
    q: Request = Request({"t": 1}, 20, objective="spi", max_modes=1, max_plans=1)
    mixed: Solution = solve([main, grant], q)
    assert mixed.value == pytest.approx((10 + 5) * 0.7**2)
    assert mixed.spend == 20
    assert {r["lane"] for r in mixed.choices} == {"main", "grant"}
    # Different access labels still consume a common pool when the
    # contract says so. A lane label alone never creates capacity.
    overlap: Route = Route(
        "t", "Seat", "X", "high", 0.7, 20, {"chat": 0.1, "credits": 0.2}, lane="grant"
    )
    assert solve([main, overlap], q).value == pytest.approx(10 * 0.7**2)
    with pytest.raises(ValueError, match="duplicate"):
        solve([main, main], q)


@pytest.mark.parametrize("limit", [1, 2, None])
def test_complete_budget_path_replaces_plans_at_decimal_fees(limit: int | None) -> None:
    # 0.1+0.2 is exactly a 0.30 purchase even on the first cent of a band.
    offers: list[Route] = [
        _api("t", "X", "standard", 0.55, 1.0),
        Route("t", "Small", "A", "low", 0.4, 0.1, {"week": 0.1}),
        Route("t", "Large", "A", "high", 0.7, 0.35, {"week": 0.05}),
        Route("t", "Other", "B", "low", 0.5, 0.2, {"week": 0.12}),
        Route("t", "Unused", "C", "medium", 0.1, 0.1, {"week": 1.0}),
    ]
    family: tuple[tuple[str, ...], ...] = (("Small", "Large"),)
    segments: tuple[BudgetBand, ...] = budget_curve(
        offers, max_plans=limit, exclusive=family
    )
    assert segments[0].start == 0 and segments[-1].stop is None
    for band in segments:
        assert "Unused" not in band.plans
        assert not {"Small", "Large"} <= set(band.plans)
        assert limit is None or len(band.plans) <= limit
        cases: tuple[float, float] = (
            band.start,
            (band.start + band.stop) / 2 if band.stop else 1.0,
        )
        for price in cases:
            answer: Solution = solve(
                offers,
                Request(
                    {"t": 1}, price, objective="spi", exclusive=family, max_plans=limit
                ),
            )
            assert answer.value == pytest.approx(band.value(price))
    if limit != 1:
        assert any(b.start == 0.30 for b in segments)
    with pytest.raises(ValueError, match="outside"):
        segments[0].value(0.2)
