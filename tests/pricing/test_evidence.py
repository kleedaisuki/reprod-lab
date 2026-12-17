"""Check user-facing measurement contracts at the joins that change decisions."""

import csv
from collections import Counter
from pathlib import Path

import numpy as np
import pytest

from reprod_lab.capacity import Action, Allocation, Curve, project
from reprod_lab.catalog import WEEKS_PER_MONTH, Catalog, rows
from reprod_lab.frontier import Point, best_mix
from reprod_lab.metering import Quote, Scenario, price_actions
from reprod_lab.simulation.observed import estimate
from reprod_lab.simulation.reliability import success_histogram
from reprod_lab.simulation.replay import Week
from reprod_lab.study.baseline import WORKWEEK, Offer, compare
from reprod_lab.study.centroid import paired_margin
from reprod_lab.study.transfer import robust

DATA: Path = Path(__file__).resolve().parents[2] / "data"


@pytest.fixture(scope="module")
def catalog() -> Catalog:
    return Catalog.load(DATA)


def test_same_runs_repriced_on_go_and_over_three_clocks(catalog: Catalog) -> None:
    q: Quote = price_actions(catalog, "rebench", Scenario(windows=1))["OpenCode Go"][0]
    assert q.obs.model == "MiniMax M3"
    # The current short-context rates are one half of the source rates.
    spent: float = q.obs.usd / 2
    assert q.action.use == pytest.approx(
        {
            "opencode-go:window": spent / 12,
            "opencode-go:week": spent / 30,
            "opencode-go:month": spent * WEEKS_PER_MONTH / 60,
        }
    )
    curve: Curve = project([q.action])
    assert curve.knots[0].rate == pytest.approx(q.obs.p * 12 / spent)


def test_hn_pricing_matches_identification_experiment(catalog: Catalog) -> None:
    for r in rows(DATA / "quotas/bundle_bounds.csv"):
        quotes: list[Quote] = price_actions(
            catalog, r["panel"], Scenario(openai_source="hn")
        )["ChatGPT Pro 200"]
        for label in ("sol", "astra"):
            q: Quote = next(
                q for q in quotes if q.obs.source_id == r[label + "_observation"]
            )
            assert q.action.p / max(q.action.use.values()) == pytest.approx(
                float(r[label + "_api_shape_pass"]), rel=2e-6
            )


def test_busy_week_cannot_be_amortized_as_a_sustained_week(catalog: Catalog) -> None:
    offer: Offer = next(
        compare(catalog, "rebench", Scenario(burst=True), ["OpenCode Go"])
    )
    assert offer.result(0)["fee_per_delivery"] is None
    small: dict = offer.result(0, 1)
    assert small["fee_per_delivery"] == pytest.approx(
        10 / (WEEKS_PER_MONTH * small["delivered"])
    )


def test_router_promotion_and_claimed_credits_are_separate(catalog: Catalog) -> None:
    prices: dict[str, list[Quote]] = price_actions(
        catalog, "native", Scenario(extras=True, fusion_discount=True)
    )
    assert not any(
        q.obs.model == "Copilot Fusion" for q in prices["GitHub Copilot Pro"]
    )
    fusion: Quote = next(
        q for q in prices["GitHub Copilot Pro+"] if q.obs.model == "Copilot Fusion"
    )
    assert max(fusion.action.use.values()) == pytest.approx(
        0.7 * fusion.obs.usd * WEEKS_PER_MONTH / 70
    )
    carbon: dict[str, Quote] = {
        q.meter.pool: q
        for q in prices["Google AI Pro"]
        if q.obs.model == "Gemini 4 Carbon"
    }
    # Reprice both lanes at the December price instead of reusing the offer at launch.
    grant: float = (
        carbon["api-grant"].action.use["api-grant:month"] * 10 / WEEKS_PER_MONTH
    )
    week: float = carbon["agy-gemini"].action.use["agy-gemini:week"] * 40
    assert grant == pytest.approx(week)
    assert week == pytest.approx(8.232, abs=0.005)


def test_actual_window_packing_changes_whole_job_mix(catalog: Catalog) -> None:
    offer: Offer = next(compare(catalog, "native", WORKWEEK, ["ChatGPT Plus"]))
    weekly: float = offer.result(0.6, 20, integer=True)["delivered"]
    packed: float = offer.result(0.6, 20, atomic_windows=5)["delivered"]
    assert weekly == pytest.approx((17 * 225 + 3 * 203) / 330)
    assert packed == pytest.approx((15 * 225 + 5 * 203) / 330)


def test_shared_cap_closes_only_its_own_model() -> None:
    session: Week = Week(1, 5, True)
    expensive: np.ndarray = np.array([[1.0, 0.3, 0.0, 0.6, 0.02, 0.04, 0.02]])
    assert session.serve(expensive).item()
    assert not session.serve(expensive).item()
    assert session.remaining()[0, 0] == pytest.approx(0.5)
    assert session.serve(np.array([[1.0, 0.3, 0, 0, 0.02, 0.04, 0.02]])).item()


def test_recover_official_grade_histograms(catalog: Catalog) -> None:
    passing: dict[str, Counter[str]] = {}
    counts: Counter[str] = Counter()
    for r in rows(DATA / "observations/native_trials.csv"):
        if r["matched"] == "1":
            key: str = r["observation_id"]
            passing.setdefault(key, Counter())[r["id"]] += int(r["reward"])
            counts[key] += 1
    assert len(passing) == 62 and set(counts.values()) == {330}
    for obs in catalog.observations["native"]:
        hist: tuple[int, ...] = success_histogram((obs.p, *obs.repeats), 66)
        if obs.source_id in passing:
            measured: Counter[int] = Counter(passing[obs.source_id].values())
            assert hist == tuple(measured[i] for i in range(6))


def test_paired_margin_accounts_for_the_same_tasks() -> None:
    p: np.ndarray = np.array([0.3, 0.55, 0.6])
    c: np.ndarray = np.array([1.0, 1.5, 4.0])
    w: np.ndarray = np.array([0.2, 0.6, 0.2])
    residual: np.ndarray = np.eye(3) - np.outer(w, np.ones(3))
    zero: np.ndarray = paired_margin(p, c, w, residual, 0)
    adjusted: np.ndarray = paired_margin(p, c, w, residual, 0.08)
    result = best_mix(
        [Point(str(i), float(p[i]), float(c[i])) for i in range(3)], float(p @ w)
    )
    assert result
    assert p @ zero / (c @ zero) == pytest.approx(result.rate)
    assert p @ (adjusted - w) >= 0.08 * np.linalg.norm(residual @ adjusted) - 1e-7
    assert p @ adjusted / (c @ adjusted) >= p @ w / (c @ w) - 1e-7


def test_robust_strategy_covers_both_implementations() -> None:
    states: list[dict[str, Action]] = [
        {"a": Action("a", 0.6, {"week": 0.1}), "b": Action("b", 0.9, {"week": 0.2})},
        {"a": Action("a", 0.9, {"week": 0.2}), "b": Action("b", 0.6, {"week": 0.1})},
    ]
    result: list[Allocation] = robust(states, 0.7, 30)
    assert len(result) == 2
    assert all(
        r.solved == pytest.approx(5.0)
        and r.shares == pytest.approx({"a": 0.5, "b": 0.5})
        for r in result
    )
    assert not robust(states, 0.8, 30)


def test_calibrate_account_blocks_by_totals_not_mean_ratios(tmp_path: Path) -> None:
    blocks: Path = tmp_path / "blocks.csv"
    with blocks.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(
            ["workload", "plan", "policy", "admitted", "accepted", "week:joint"]
        )
        writer.writerows(
            [
                ["tasks", "plan", "A", 10, 8, 2],
                ["tasks", "plan", "A", 2, 0, 4],
                ["tasks", "plan", "B", 10, 9, 14],
            ]
        )
    case: dict = next(estimate(blocks, 0.6, None))
    assert case["delivered"] == pytest.approx(8 / 0.06)
    assert case["shares"] == {"A": 1}
    mixed: dict = next(estimate(blocks, 0.8, None))
    assert mixed["p_admitted"] == pytest.approx(0.8)
    assert mixed["shares"] == pytest.approx({"A": 3 / 7, "B": 4 / 7})
