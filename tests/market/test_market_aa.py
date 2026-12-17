"""Trace chart quotes to their original variant, units and grader."""

from collections import Counter, defaultdict
from pathlib import Path

import pytest
from scipy.stats import spearmanr

from reprod_lab.catalog import Row, canonical, rows
from reprod_lab.saturation import Spectrum, board_row

BASE: Path = Path(__file__).resolve().parents[2] / "data"
MARKET: Path = BASE / "market/aa"
MEASURES: tuple[str, ...] = ("fresh_m", "write_m", "read_m", "output_m")
WEIGHTS: dict[str, float] = {
    "terminal": 0.1,
    "science": 0.15,
    "documents": 0.05,
    "frontier": 0.15,
    "critpt": 0.1,
    "hle": 0.1,
}
type Key = tuple[str, str]


def key(row: Row) -> Key:
    return row["panel"], row["observation_id"]


def test_chart_membership_debits_and_release_identity() -> None:
    panels: dict[str, Row] = {r["panel"]: r for r in rows(MARKET / "aa_panels.csv")}
    models: dict[str, Row] = {
        r["observation_id"]: r for r in rows(MARKET / "aa_models.csv")
    }
    coverage: dict[Key, Row] = {key(r): r for r in rows(MARKET / "aa_coverage.csv")}
    original: dict[Key, Row] = {
        key(r): r
        for r in rows(BASE / "observations/leaderboards.csv")
        if r["panel"] in panels
    }
    seen: set[tuple[str, str, str]] = set()
    assigned: set[Key] = set()
    decompositions: Counter[str] = Counter()
    for file, status in (
        ("aa", "priced"),
        ("aa_tokens", "base"),
        ("aa_unpriced", "unpriced"),
    ):
        for record in rows(MARKET / f"{file}.csv"):
            k: Key = key(record)
            assigned.add(k)
            panel, variant = k
            observation: Row = coverage[k]
            assert observation["status"] == status
            if status == "base":
                prior: Row = original.pop(k)
                assert all(record[f] == s for f, s in prior.items() if s)
            model: Row = models[variant]
            signature: tuple[str, str, str] = (
                panel,
                canonical(record["model"]),
                record["effort"],
            )
            assert signature[1:] == (model["model"], model["effort"])
            assert signature not in seen
            seen.add(signature)
            n: int = int(record["tasks"])
            assert n == int(panels[panel]["tasks"])
            assert record["metric"] == panels[panel]["metric"]
            p: float = float(record["reward"])
            assert float(observation["reward"]) == p
            if record["metric"] == "pass_at_1":
                passes: float = p * n * int(record["repeats"])
                assert passes == pytest.approx(round(passes), abs=1e-5)
            assert all(float(record[field]) >= 0 for field in MEASURES)
            assert sum(
                float(record[field]) for field in MEASURES[:3]
            ) * n * 1e6 == pytest.approx(
                float(observation["average_run_input_tokens"]), rel=1e-9
            )
            assert float(record["output_m"]) * n * 1e6 == pytest.approx(
                float(observation["average_run_output_tokens"]), rel=1e-9
            )
            if status == "unpriced":
                assert not record["api_usd"]
                assert not float(observation["published_total_usd"] or "0")
                continue
            c: float = float(record["api_usd"])
            assert c > 0
            assert c * n == pytest.approx(
                float(observation["published_total_usd"]), rel=1e-8
            )
            if panel in WEIGHTS and observation["weighted_usd"]:
                assert WEIGHTS[panel] * c == pytest.approx(
                    float(observation["weighted_usd"]), rel=1e-5
                )
                decompositions[panel] += 1
    assert not original
    assert assigned == {
        k for k, r in coverage.items() if r["status"] in ("base", "priced", "unpriced")
    }
    assert set(decompositions) == set(WEIGHTS)
    assert min(decompositions.values()) >= 164
    assert float(panels["gpqa"]["random_baseline"]) == 1 / 4
    assert float(panels["mmmu"]["random_baseline"]) == 1 / 10
    assert coverage["terminal", "gpt-6-2-astra-xhigh"]["headline"] == "1"
    assert coverage["terminal", "gpt-6-2-astra"]["headline"] == "0"


def test_regrade_isolates_a_policy_change_at_unchanged_usage() -> None:
    # Pair only unchanged resources. An unmatched model or a changed
    # transcript is not evidence about the effect of replacing a verifier.
    panels: tuple[str, str] = ("tb40", "terminal")
    sample: dict[Key, Row] = {
        key(r): r
        for f in ("aa", "aa_tokens")
        for r in rows(MARKET / f"{f}.csv")
        if r["panel"] in panels
    }
    paired: defaultdict[str, list[str]] = defaultdict(list)
    for (panel, variant), old in sample.items():
        new: Row | None = sample.get((panels[1], variant))
        if (
            panel == panels[0]
            and new is not None
            and all(
                float(new[f]) == pytest.approx(float(old[f]), rel=1e-8, abs=0)
                for f in (*MEASURES, "api_usd")
            )
        ):
            paired[canonical(old["model"])].append(variant)
    menus: dict[str, list[Spectrum]] = {
        model: [
            Spectrum.of(
                board_row(
                    ident,
                    float(sample[panel, ident]["reward"]),
                    float(sample[panel, ident]["api_usd"]),
                    1,
                )
                for ident in identifiers
            )
            for panel in panels
        ]
        for model, identifiers in paired.items()
    }
    assert len(menus) == 123 and sum(map(len, paired.values())) == 226
    assert spearmanr(
        *[[pair[j].index for pair in menus.values()] for j in range(2)]
    ).statistic == pytest.approx(0.9985272)
    assert [s.shortcuts().best.label for s in menus["GPT-6.2 Sol"]] == [
        "gpt-6-2-sol-medium",
        "gpt-6-2-sol-high",
    ]
    assert [s.index for s in menus["GPT-6.2 Sol"]] == pytest.approx(
        [0.518144, 0.507728], abs=1e-6
    )


def test_archive_keeps_assumed_denominators_outside_the_main_market() -> None:
    coverage: dict[Key, Row] = {key(r): r for r in rows(MARKET / "aa_coverage.csv")}
    cases: Counter[Key] = Counter()
    for r in rows(MARKET / "aa_archive.csv"):
        k: Key = key(r)
        assert coverage[k]["status"] == "off_grid"
        c: float = float(r["scenario_usd_per_start"])
        assert c * int(r["hypothetical_divisor"]) == pytest.approx(
            float(coverage[k]["published_total_usd"])
        )
        assert float(r["scenario_spi_per_usd"]) == pytest.approx(
            float(coverage[k]["reward"]) ** 2 / c
        )
        cases[k] += 1
    assert set(cases) == {
        k
        for k, r in coverage.items()
        if r["status"] == "off_grid" and float(r["published_total_usd"] or 0) > 0
    }
    assert set(cases.values()) == {3}
