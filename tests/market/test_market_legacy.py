"""Historical costs, paired verifiers and protocol-level job boundaries."""

from collections import Counter
from math import isclose
from pathlib import Path

import pytest

from reprod_lab.capacity import Allocation
from reprod_lab.catalog import Catalog, Observation, Row, benchmark, rows
from reprod_lab.saturation import Spectrum, board_row

BASE: Path = Path(__file__).resolve().parents[2] / "data"
FOLDER: Path = BASE / "market/legacy"
PRICED: list[Row] = list(rows(FOLDER / "legacy.csv"))
UNPRICED: list[Row] = list(rows(FOLDER / "legacy_unpriced.csv"))


def test_cost_evidence_partitions_the_same_historical_rows() -> None:
    grid: list[Row] = PRICED + UNPRICED
    panels: dict[str, Row] = {r["panel"]: r for r in rows(FOLDER / "legacy_panels.csv")}
    evidence: list[Row] = list(rows(FOLDER / "legacy_coverage.csv"))
    assert set(panels) == {x["panel"] for x in grid}
    assert Counter((r["panel"], r["observation_id"]) for r in grid) == Counter(
        (r["panel"], r["source_id"])
        for r in evidence
        if r["state"] in {"observed", "tokens_only", "reconstructed"}
    )
    keys: set[tuple[str, str, str]] = {
        (obs.panel, obs.model, obs.effort)
        for group in Catalog.load(BASE).observations.values()
        for obs in group
    }
    source: set[str] = {r["url"] for r in rows(FOLDER / "legacy_sources.csv")}
    for row in grid:
        item: Observation = benchmark(row)
        key: tuple[str, str, str] = (item.panel, item.model, item.effort)
        assert key not in keys
        keys.add(key)
        assert (
            row["source_url"] in source
            or row["detail_url"] in source
            or "huggingface.co" in row["source_url"]
        )
        assert item.token_only == (row["api_usd"] == "")
        if item.token_only:
            assert item.tokens is not None
            assert item.usd == 0
        else:
            assert item.usd > 0
        if not item.source_id.startswith("repriced:"):
            continue
        assert item.tokens is not None and row["detail_url"] in source
        spent: float = (
            float(row["price_in"]) * item.tokens.fresh
            + float(row["price_read"]) * item.tokens.read
            + float(row["price_out"]) * item.tokens.out
        )
        assert spent == pytest.approx(item.usd)


def test_same_grid_high_vs_low_and_tariff_shift() -> None:
    # Each Aider job pays for the complete exercise. The second try is
    # already in both total spend and the resolved count.
    tiers: dict[str, Observation] = {
        r["effort"]: benchmark(r)
        for r in PRICED
        if (r["panel"], r["model"]) == ("aider", "GPT-5")
    }
    assert {x: (round(r.p * 225), round(r.usd * 225, 4)) for x, r in tiers.items()} == {
        "low": (183, 10.3713),
        "medium": (195, 17.693),
        "high": (198, 29.0829),
    }
    menu: Spectrum = Spectrum.of(board_row(x, r.p, r.usd, 1) for x, r in tiers.items())
    assert menu.index == pytest.approx(14.44206537)
    assert menu.shortcuts().best.label == "low"
    choice: Allocation | None = menu.curve.choose(0.88)
    assert choice is not None and choice.shares == pytest.approx({"high": 1.0})
    # Hold the same public trials fixed and change all three prices.
    luna: Observation = next(
        benchmark(r)
        for r in PRICED
        if (r["panel"], r["model"]) == ("rebench_july", "GPT-5.6 Luna")
    )
    assert luna.tokens is not None and luna.source_id.startswith("repriced:")
    new_cost: float = (
        0.20 * luna.tokens.fresh + 0.02 * luna.tokens.read + 1.20 * luna.tokens.out
    )
    assert luna.usd / new_cost == pytest.approx(5)
    assert luna.p == pytest.approx(242 / 555)


def test_verifier_comparison_preserves_harness_and_controls_for_changing_debits() -> (
    None
):
    before: dict[str, Observation] = {
        r["observation_id"]: benchmark(r) for r in PRICED if r["panel"] == "native40"
    }
    after: dict[str, Observation] = {
        x.source_id: x for x in Catalog.load(BASE).observations["native"]
    }
    paired: list[tuple[Observation, Observation]] = [
        (before[r["original_row_id"]], after[r["observation_id"]])
        for r in rows(BASE / "observations/native_audit.csv")
        if r["original_row_id"] in before
    ]
    assert len(paired) == len(before) == 56
    assert all((x.name, x.harness) == (y.name, y.harness) for x, y in paired)
    changed: set[str] = {x.model for x, y in paired if not isclose(x.usd, y.usd)}
    assert changed == {"Beam 1.0", "Gemini 3.1 Pro"}
    for x, y in paired:
        if x.model in changed:
            continue
        assert x.tokens == y.tokens
        if x.p > 0:
            assert (y.p**2 / y.usd) / (x.p**2 / x.usd) == pytest.approx(
                (y.p / x.p) ** 2
            )
