"""The version-1 task grid and the detailed release reports must agree."""

from pathlib import Path

import pytest

from reprod_lab.catalog import Observation, benchmark, rows

DATA: Path = Path(__file__).resolve().parents[2] / "data/market/automation"


def test_full_automation_archive_and_fallback_ledger() -> None:
    grid: list[Observation] = [
        benchmark(r) for r in rows(DATA / "automation_legacy.csv")
    ]
    audit: dict[str, dict[str, str]] = {
        r["observation_id"]: r for r in rows(DATA / "automation_legacy_audit.csv")
    }
    assert len(audit) == 151 and len(grid) == 150
    assert len({q.name for q in grid}) == 150
    assert len({q.model for q in grid}) == 45
    assert sum("[default fallbacks]" in q.model for q in grid) == 21
    omitted: set[str] = audit.keys() - {q.source_id for q in grid}
    assert [audit[k]["status"] for k in omitted] == ["missing fallback charges"]
    assert all(
        q.p * 657 == pytest.approx(int(audit[q.source_id]["passed"])) for q in grid
    )


def test_zapier_launch_reports_count_cache_writes_once() -> None:
    settings: tuple[str, ...] = ("low", "medium", "high", "xhigh", "max")
    original: dict[str, tuple[int, ...]] = {
        "GPT-6.2 Sol": (205, 264, 271, 267, 270),
        "GPT-6.2 Astra": (244, 288, 315, 310, 344),
    }
    traces: dict[str, dict[str, int]] = {k: {} for k in original}
    for r in rows(DATA / "automation_legacy.csv"):
        n: Observation = benchmark(r)
        if n.tokens is None:
            continue
        base: float = 2 if n.model == "GPT-6.2 Sol" else 8
        price: float = (
            n.tokens.fresh
            + 1.25 * n.tokens.write
            + 0.05 * n.tokens.read
            + 5 * n.tokens.out
        ) * base
        assert price == pytest.approx(n.usd, abs=0.00005)
        traces[n.model][n.effort] = round(n.p * 657)
    assert traces == {
        model: dict(zip(settings, wins, strict=True))
        for model, wins in original.items()
    }
