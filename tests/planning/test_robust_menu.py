"""Whole-menu decisions before the workload mix is known."""

from __future__ import annotations

import csv
import json
from itertools import combinations
from pathlib import Path
from typing import Any

import numpy as np
import pytest
from scipy.optimize import OptimizeResult, linprog

from reprod_lab.capacity import Action
from reprod_lab.catalog import Catalog, Observation
from reprod_lab.planning.robust_menu import Result, choose
from reprod_lab.saturation import Spectrum

type Row = dict[str, Any]


def _quote(
    panel: str,
    model: str,
    p: float,
    price: float,
    *,
    family: str = "",
    effort: str = "test",
    use: dict[str, float] | None = None,
) -> Row:
    return {
        "panel": panel,
        "channel": "api",
        "plan": "API",
        "metric": "binary",
        "model": model,
        "effort": effort,
        "family": family or model,
        "provider": "Unknown",
        "harness": "test",
        "p": p,
        "weekly_share_per_start": price,
        "use": json.dumps(use or {"bill": price}),
    }


def _publish(folder: Path, data: list[Row]) -> Path:
    source: Path = folder / "rows.csv"
    with source.open("w", encoding="utf-8", newline="") as f:
        writer: csv.DictWriter[str] = csv.DictWriter(f, fieldnames=list(data[0]))
        writer.writeheader()
        writer.writerows(data)
    return source


def test_a_nonleader_can_be_the_only_robust_singleton(tmp_path: Path) -> None:
    # On each panel a specialist dominates the generalist everywhere. The
    # latter still uniquely wins k=1; fixing it greedily spoils the k=2 choice.
    panels: tuple[str, ...] = ("docs", "code")
    quotes: list[Row] = [_quote(panel, "A", 1.0, 1 / 0.6) for panel in panels] + [
        _quote("docs", "B", 1.0, 1.0, family="both"),
        _quote("code", "C", 1.0, 1.0, family="both"),
    ]
    source: Path = _publish(tmp_path, quotes)
    one: Result = choose(source, panels=panels, k=1)
    two: Result = choose(source, panels=panels, k=2)
    assert one.selected == ("A",) and one.score == pytest.approx(0.6)
    assert two.selected == ("B", "C") and two.score == pytest.approx(1)
    assert two.greedy_score == pytest.approx(0.6)
    assert two.unmeasured == {"docs": ("C",), "code": ("B",)}
    assert choose(source, panels=panels, k=1, group_by="family").score == 1
    assert choose(
        source, panels=panels, k=1, group_by="provider"
    ).score == pytest.approx(0.6)
    complete: Result = choose(source, panels=panels, k=2, missing="complete")
    assert complete.selected == ("A",) and complete.full_spi == two.full_spi
    assert complete.score == pytest.approx(0.6)
    assert choose(source, panels=panels, k=0).selected == ()
    assert choose(source, panels=panels, k=1, required=["B"]).score == 0
    skipped: Result = choose(
        source,
        panels=panels,
        k=1,
        required=["B"],
        aggregation="balanced",
        lower={"docs": 1},
        upper={"code": 0},
    )
    assert skipped.score == 1
    needed: Result = choose(
        source,
        panels=panels,
        k=1,
        required=["B"],
        aggregation="balanced",
        lower={"docs": 0.5, "code": 0.5},
    )
    assert needed.score == 0
    assert choose(source, panels=panels, k=2, excluded=["B"]).score == pytest.approx(
        0.6
    )
    with pytest.raises(ValueError, match="ineligible"):
        choose(source, panels=panels, k=2, required=["B"], missing="complete")


def test_unknown_bounded_and_fixed_mixes_have_different_decisions(
    tmp_path: Path,
) -> None:
    panels: tuple[str, ...] = ("a", "b", "c")
    quotes: list[Row] = []
    for name, rates in {
        "A": [0.5, 0.5, 0.5],
        "B": [1.0, 1.0, 0.1],
        "C": [0.05, 0.05, 1.0],
    }.items():
        quotes.extend(
            _quote(p, name, 1.0, 1 / r) for p, r in zip(panels, rates, strict=True)
        )
    source: Path = _publish(tmp_path, quotes)
    free: Result = choose(source, panels=panels, k=1)
    known: dict[str, float] = dict.fromkeys(panels, 1 / 3)
    fixed: Result = choose(source, panels=panels, k=1, lower=known, upper=known)
    bounded: Result = choose(source, panels=panels, k=1, lower={"c": 0.8})
    assert free.selected == ("A",)
    assert fixed.selected == ("B",) and fixed.score == pytest.approx(0.7)
    balanced: Result = choose(
        source, panels=panels, k=1, lower=known, upper=known, aggregation="balanced"
    )
    assert balanced.selected == ("A",) and balanced.score == pytest.approx(0.5)
    assert bounded.selected == ("C",) and bounded.score == pytest.approx(0.81)
    assert bounded.adversary["c"] == pytest.approx(0.8)
    with pytest.raises(ValueError, match="sum of one"):
        choose(source, panels=panels, upper=dict.fromkeys(panels, 0.2))


def _reference(data: list[Row], panel: str, groups: set[str], baseline: float) -> float:
    """Independent slope-squared implementation; no solver event partition."""
    options: list[Action] = [
        Action(f"{i}", r["p"], json.loads(r["use"]))
        for i, r in enumerate(data)
        if r["panel"] == panel and r["model"] in groups
    ]
    return Spectrum.of(options).moment(baseline=baseline) if options else 0.0


def _exhaust(
    data: list[Row], actual: Result, required: set[str], excluded: set[str]
) -> None:
    all_groups: set[str] = {r["model"] for r in data}
    universe: list[str] = sorted(all_groups - required - excluded)
    reference: dict[str, float] = {
        p: _reference(data, p, all_groups, actual.baseline) for p in actual.panels
    }
    assert reference == pytest.approx(actual.full_spi)
    feasible: list[float] = []
    for pick in combinations(universe, actual.k - len(required)):
        groups: set[str] = set(pick) | required
        vector: list[float] = [
            _reference(data, p, groups, actual.baseline) / reference[p]
            for p in actual.panels
        ]
        if actual.aggregation == "balanced" and min(vector) == 0:
            feasible.append(0.0)
            continue
        worst: OptimizeResult = linprog(
            vector if actual.aggregation == "mean" else [-1 / x for x in vector],
            A_eq=[np.ones(len(vector))],
            b_eq=[1.0],
            bounds=[(actual.lower[p], actual.upper[p]) for p in actual.panels],
        )
        assert worst.success
        feasible.append(
            float(worst.fun) if actual.aggregation == "mean" else -1 / float(worst.fun)
        )
    assert actual.score == pytest.approx(max(feasible), abs=2e-10)
    if actual.aggregation == "mean":
        assert actual.score == pytest.approx(
            sum(actual.adversary[p] * actual.retained[p] for p in actual.panels)
        )
    else:
        assert actual.score == pytest.approx(
            1 / sum(actual.adversary[p] / actual.retained[p] for p in actual.panels)
        )
    assert actual.score + 1e-10 >= actual.greedy_score
    for p in actual.panels:
        assert actual.selected_spi[p] == pytest.approx(
            _reference(data, p, set(actual.selected), actual.baseline)
        )


@pytest.mark.parametrize("baseline", [0.0, 0.20, 0.47])
@pytest.mark.parametrize("aggregation", ["mean", "balanced"])
def test_box_mix_matches_original_allocation_and_exhaustive_search(
    tmp_path: Path, baseline: float, aggregation: str
) -> None:
    rng: np.random.Generator = np.random.default_rng(413)
    data: list[Row] = []
    panels: tuple[str, ...] = ("code", "planning", "long-context", "math")
    for p in panels:
        for i in range(8):
            if i >= 4 and rng.random() < 0.25:
                continue
            for j in range(3):
                cost: float = float((j + 1) * rng.lognormal(mean=-0.5, sigma=0.8))
                data.append(
                    _quote(
                        p,
                        str(i),
                        float(rng.uniform(0.25 + 0.1 * j, 0.95)),
                        cost,
                        effort=str(j),
                        use={"share": cost, "optional": cost * rng.random()},
                    )
                )
    actual: Result = choose(
        _publish(tmp_path, data),
        panels=panels,
        k=4,
        lower={"math": 0.12},
        upper={"code": 0.36, "planning": 0.58},
        baseline=baseline,
        aggregation=aggregation,
        required=("1",),
        excluded=("5",),
    )
    _exhaust(data, actual, {"1"}, {"5"})


def test_real_three_panel_menu_respects_charge_units(tmp_path: Path) -> None:
    catalog: Catalog = Catalog.load(Path(__file__).resolve().parents[2] / "data")
    models: set[str] = {
        "GPT-6 Luna",
        "GPT-6.2 Sol",
        "GPT-6.3 Astra",
        "Gemini 4 Hydrogen",
        "Gemini 4 Neon",
        "Claude Opus 5.5",
    }
    panels: tuple[str, ...] = ("terminal", "science", "documents")
    data: list[Row] = []
    for t in panels:
        obs: Observation
        for obs in catalog.observations[t]:
            if obs.model in models:
                data.append(_quote(t, obs.model, obs.p, obs.usd, effort=obs.effort))
    actual: Result = choose(_publish(tmp_path, data), panels=panels, k=3)
    _exhaust(data, actual, set(), set())
    for r in data:
        if r["panel"] == "science":
            r["weekly_share_per_start"] *= 100
            r["use"] = json.dumps({"bill": r["weekly_share_per_start"]})
    scaled: Result = choose(_publish(tmp_path, data), panels=panels, k=3)
    assert actual.score == pytest.approx(scaled.score)
    assert actual.selected == scaled.selected
    assert actual.full_spi["science"] == pytest.approx(scaled.full_spi["science"] * 100)


def test_measured_zero_distinct_from_absent_or_crossed_pools(tmp_path: Path) -> None:
    data: list[Row] = [_quote("a", "A", 0.0, 1.0), _quote("a", "B", 0.5, 2.0)]
    source: Path = _publish(tmp_path, data)
    result: Result = choose(source, panels=["a"], k=1, required=["A"])
    assert result.retained["a"] == 0 and result.unmeasured["a"] == ()
    with pytest.raises(ValueError, match="missing binary"):
        choose(source, panels=["a", "c"])
    with pytest.raises(ValueError, match="zero at baseline"):
        choose(source, panels=["a"], baseline=0.5)
    data.append(_quote("a", "C", 0.75, 3.0, use={"cap": 3.0, "bill": 1.0}))
    with pytest.raises(ValueError, match="multiple binding pools"):
        choose(_publish(tmp_path, data), panels=["a"])


def test_direct_market_iterator_with_panel_specific_chance() -> None:
    data: list[Row] = []
    for panel, chance in (("quiz", 0.25), ("code", 0.0)):
        for model, p, c in (("cheap", 0.4, 0.1), ("strong", 0.8, 0.5)):
            data.append(
                {**_quote(panel, model, p, c), "use": {"pool": c}, "chance": chance}
            )
    result: Result = choose(iter(data), panels=("quiz", "code"), k=1, chance=True)
    assert result.anchors == {"quiz": 0.25, "code": 0.0}
    for panel, anchor in result.anchors.items():
        expected: float = _reference(
            [{**r, "use": json.dumps(r["use"])} for r in data],
            panel,
            set(result.selected),
            anchor,
        )
        assert result.selected_spi[panel] == pytest.approx(expected)
    with pytest.raises(ValueError, match="either"):
        choose(data, panels=["quiz"], chance=True, baseline=0.5)
