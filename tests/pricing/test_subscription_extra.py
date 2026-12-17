"""Replay subscription unit conversions against public receipts and published cards."""

from dataclasses import replace
from pathlib import Path

import pytest
from scipy.optimize import OptimizeResult, linprog

from reprod_lab.capacity import Allocation, Curve, project
from reprod_lab.catalog import WEEKS_PER_MONTH, Catalog, Observation, Tokens
from reprod_lab.metering import Quote, Scenario, price_actions
from reprod_lab.pricing.api_rates import RateBook
from reprod_lab.pricing.subscriptions import archived_quotes, quotes, sensitivity_quotes

DATA: Path = Path(__file__).resolve().parents[2] / "data"


@pytest.fixture(scope="module")
def catalog() -> Catalog:
    return Catalog.load(DATA)


def _one(items: list[Quote], name: str) -> Quote:
    found: list[Quote] = [q for q in items if q.obs.name == name]
    assert len(found) == 1
    return found[0]


def test_legacy_snapshot_only_contributes_original_rows(
    catalog: Catalog, tmp_path: Path
) -> None:
    settings: Scenario = Scenario()
    assert not quotes(catalog, "native", settings, data=tmp_path)
    assert not archived_quotes(catalog, "native", settings, data=tmp_path)


def test_bailian_usage_receipt(catalog: Catalog) -> None:
    # real-api-pricing #247, Nov 19, 18:00–22:00 UTC+8. The meter moved
    # from 572.83 to 740.76 credits on a 20,000-credit domestic plan.
    rows: list[Observation] = catalog.observations["native"]
    deepseek: Observation = next(
        x for x in rows if x.model == "DeepSeek V4.1 Flash 1017"
    )
    receipt: Observation = replace(
        deepseek, tokens=Tokens(0.479220, 0, 7.354112, 0.053333)
    )
    sample: Catalog = replace(catalog, observations={"native": [receipt]})
    menu: dict[str, list[Quote]] = quotes(
        sample, "native", Scenario(peak_share=1, burst=True)
    )
    single: Quote = menu["Alibaba Token Lite CN"][0]
    assert single.meter.price == ("CNY", 39)
    assert 20_000 * max(single.action.use.values()) == pytest.approx(
        740.76 - 572.83, abs=0.01
    )
    assert "Alibaba Token Lite" not in menu
    assert "Alibaba Token Lite" in sensitivity_quotes(sample, "native", Scenario())


def test_independent_fee_price_and_window(catalog: Catalog) -> None:
    base: dict[str, list[Quote]] = quotes(catalog, "native", Scenario())
    peak: dict[str, list[Quote]] = quotes(catalog, "native", Scenario(peak_share=1))
    short: dict[str, list[Quote]] = quotes(catalog, "native", Scenario(windows=2))
    case: str = "DeepSeek V4.1 Flash 1214 / max"
    row: Quote = _one(base["Ollama Pro"], case)
    t: Tokens | None = row.obs.tokens
    assert t is not None
    d: float = (
        (0.15 * (t.fresh + t.write) + 0.003 * t.read + 0.6 * t.out)
        * WEEKS_PER_MONTH
        / 60
    )
    assert max(row.action.use.values()) == pytest.approx(d)
    assert max(_one(peak["Ollama Pro"], case).action.use.values()) == pytest.approx(
        2 * d
    )
    assert max(_one(base["Ollama Max"], case).action.use.values()) == pytest.approx(
        d / 5
    )
    assert max(_one(base["Ollama Team"], case).action.use.values()) == pytest.approx(
        0.06 * d
    )
    for plan, name, premium in [
        ("GLM Coding Lite", "GLM-5.3-Flash / max", 2),
        ("MiMo Token Standard", "MiMo V2.6 Pro / none", 1.25),
    ]:
        first: float = max(_one(base[plan], name).action.use.values())
        assert max(_one(peak[plan], name).action.use.values()) == pytest.approx(
            first * premium
        )
        ratio: float = 2.5 if plan.startswith("GLM") else 1
        assert max(_one(short[plan], name).action.use.values()) == pytest.approx(
            first * ratio
        )


def test_same_cost_and_supplemental_menu(catalog: Catalog) -> None:
    model: str = "GPT-6.2 Sol / high"
    settings: Scenario = Scenario()
    paid: dict[str, list[Quote]] = quotes(catalog, "terminal", settings, data=DATA)
    warp: Quote = _one(paid["Warp Build"], model)
    api: float | None = RateBook.load(DATA).quote(warp.obs).usd
    assert api is not None
    assert max(warp.action.use.values()) == pytest.approx(api * WEEKS_PER_MONTH / 20)
    zed: Quote = _one(paid["Zed Pro"], model)
    assert max(zed.action.use.values()) == pytest.approx(
        warp.obs.usd * 1.1 * WEEKS_PER_MONTH / 5
    )
    starter: dict[str, list[Quote]] = price_actions(catalog, "native", settings)
    expanded: dict[str, list[Quote]] = quotes(catalog, "native", settings)
    for name in set(starter) & set(expanded):
        a, b = starter[name], expanded[name]
        assert a[0].meter.price == b[0].meter.price
        assert {x.meter.pool for x in a} == {x.meter.pool for x in b}
        assert {x.obs.name for x in a}.isdisjoint(x.obs.name for x in b)
    assert not quotes(catalog, "agents", settings)
    assert "ChatGPT Plus" not in quotes(catalog, "native", Scenario(openai_source="md"))
    assert not any(
        x.obs.effort == "persistent" for block in paid.values() for x in block
    )


def test_three_clocks_and_distinct_historical_lanes(catalog: Catalog) -> None:
    historical: dict[str, list[Quote]] = archived_quotes(
        catalog, "native", Scenario(windows=1)
    )
    pro: Quote = historical["Factory Droid Pro · 2026-10-22"][0]
    ratios: dict[str, float] = {k.split(":")[-1]: w for k, w in pro.action.use.items()}
    assert ratios["window"] / ratios["week"] == pytest.approx(0.42 / 0.14)
    assert ratios["rolling30"] / ratios["week"] == pytest.approx(0.07 / 0.14 * 30 / 7)
    gemini: list[Quote] = historical["Google AI Pro · 2026-11-19"]
    argon: Quote = next(r for r in gemini if r.obs.model == "Gemini 4 Argon")
    flash: Quote = next(r for r in gemini if r.obs.model == "Gemini 3.8 Flash")
    assert set(argon.action.use).isdisjoint(flash.action.use)
    assert not any(k.endswith(":window") for k in argon.action.use)
    assert set(historical).isdisjoint(quotes(catalog, "native", Scenario()))
    assert set(historical).isdisjoint(sensitivity_quotes(catalog, "native", Scenario()))


@pytest.mark.parametrize(
    ("tier", "coding", "top"), [("Plus", 80, 20), ("Pro", 180, 120), ("Max", 300, 300)]
)
def test_shared_overflow_dispatch(
    catalog: Catalog, tier: str, coding: float, top: float
) -> None:
    # Solve again from the two physical ledgers. DeepSeek costs 0.42x in the
    # coding sleeve, MiMo 4x, and GPT-6.2 Sol is accessible only via Top.
    # The loaded plan constraints were projected without funding-route IDs.
    menu: list[Quote] = sensitivity_quotes(catalog, "native", Scenario())[
        f"OpenDesign Go {tier} · two pools"
    ]
    deep, mi, sol = (
        _one(menu, name)
        for name in (
            "DeepSeek V4.1 Flash 1214 / max",
            "MiMo V2.6 Pro / none",
            "GPT-6.2 Sol / max",
        )
    )
    selected: list[Quote] = [deep, mi, sol]
    curve: Curve = project([q.action for q in selected])
    cost: list[float] = []
    # Standalone oracle uses the published November tariff directly. The
    # native ledger combines cache writes with fresh tokens: replay all
    # non-read input as short writes for Sol, which itemizes that category.
    for q, (input_price, read, out) in zip(
        selected,
        [(0.30, 0.006, 1.20), (0.435, 0.0036, 0.87), (2.5, 0.1, 10)],
        strict=True,
    ):
        t: Tokens | None = q.obs.tokens
        assert t is not None
        cost.append((t.fresh + t.write) * input_price + t.read * read + t.out * out)
    a, b, c = cost
    # Test the entire dispatch, including switches in funding preference.
    # Physical columns: DeepSeek and MiMo on Coding; same two plus Sol on Top.
    p: list[float] = [q.obs.p for q in (deep, mi, deep, mi, sol)]
    for floor in (0, 0.4, 0.55, 0.58, 0.60, 0.63):
        solved: OptimizeResult = linprog(
            [-v for v in p],
            A_ub=[[0.42 * a, 4 * b, 0, 0, 0], [0, 0, a, b, c], [floor - v for v in p]],
            b_ub=[coding / WEEKS_PER_MONTH, top / WEEKS_PER_MONTH, 0],
        )
        assert solved.success
        result: Allocation | None = curve.choose(floor)
        assert (result.solved if result else 0) == pytest.approx(-solved.fun)
    for d1, d2 in ((1.0, 1.0), (1.0, 4.0), (5.0, 1.0)):
        # A fixed composition also forces use of the expensive CP option.
        joint: OptimizeResult = linprog(
            [-1, -1, -1, -1],
            A_ub=[[0.42 * a, 4 * b, 0, 0], [0, 0, a, b]],
            b_ub=[coding / WEEKS_PER_MONTH, top / WEEKS_PER_MONTH],
            A_eq=[[d2, -d1, d2, -d1]],
            b_eq=[0],
        )
        assert joint.success
        debit: float = max(
            (d1 * v + d2 * mi.action.use[k]) / (d1 + d2)
            for k, v in deep.action.use.items()
        )
        assert 1 / debit == pytest.approx(-joint.fun)
