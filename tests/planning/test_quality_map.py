"""Reproduce the two procurement decisions exposed by the offline reader."""

import json
from pathlib import Path

import pytest

from reprod_lab.catalog import Row, rows
from reprod_lab.research import quality_map

DATA: Path = Path(__file__).resolve().parents[2] / "data"


def _read(path: Path, q: float) -> tuple[Row, float]:
    # Mirror the user's numeric lookup from the portable CSV, independently
    # of the solver's band evaluator. Only the upper endpoint owns a switch.
    row: Row = next(r for r in rows(path) if float(r["q_hi"]) >= q)
    if not q:
        return row, float(row["passes_lo"])
    lo: float = float(row["q_lo"])
    t: float = (q - lo) / (float(row["q_hi"]) - lo)
    debit: float = (1 - t) * float(row["d_lo"]) + t * float(row["d_hi"])
    return row, q / debit


def test_quality_and_spi_choose_different_carts_at_equal_spend(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(quality_map, "PANELS", ("terminal",))
    monkeypatch.setattr(quality_map, "BUDGETS", (40, 100))
    quality_map.run(DATA, tmp_path)
    optimized: Path = tmp_path / "quality.csv"
    fixed: Path = tmp_path / "quality_spi.csv"

    seat, passes = _read(optimized, 0.6)
    baseline, retained = _read(fixed, 0.6)
    assert json.loads(seat["plans"]) == ["ChatGPT Plus", "Google AI Pro"]
    assert float(seat["api"]) == 0.01
    assert json.loads(baseline["plans"]) == ["OpenCode Go Plus"]
    for r in (seat, baseline):
        assert float(r["subscriptions"]) + float(r["api"]) == pytest.approx(40)
    assert float(baseline["spi"]) > float(seat["spi"])
    assert passes == pytest.approx(71.82585144)
    assert retained == pytest.approx(7.32915844)
    assert _read(optimized, 0)[1] == pytest.approx(_read(fixed, 0)[1])

    at_40, at_100 = rows(tmp_path / "quality_summary.csv")
    assert float(at_40["retained_600"]) == pytest.approx(retained / passes)
    assert float(at_40["rotation_passes_600"]) == pytest.approx(76.12718055)
    # Pro 100 reaches exactly two thirds. Its first lost floor has no
    # smallest real value: mark the right-hand limit, not the peak itself.
    assert float(at_100["min_q"]) == pytest.approx(2 / 3)
    assert at_100["min_side"] == "right"
    assert float(at_100["min_retained"]) == 0
    assert float(at_100["shared_min_retained"]) > 0
    assert float(at_100["rotation_max_factor"]) == pytest.approx(5.99758033)
    assert at_100["rotation_factor_side"] == "right"
