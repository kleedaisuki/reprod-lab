"""Compare geometric integrals to weekly work directly, including zero and gap weeks."""

from itertools import product
from pathlib import Path
from statistics import mean

import pytest

from reprod_lab.simulation.service import WeeklyOutput, measured


@pytest.mark.parametrize("weeks", [[0, 0], [12] * 20, [0, 3, 7, 10, 9], [10] * 9 + [0]])
def test_area_and_geometric_centroid(weeks: list[int]) -> None:
    curve: WeeklyOutput = WeeklyOutput.from_counts(weeks, demand=20)
    summary: dict[str, float | int | None] = curve.metrics()
    poorer: float = mean(min(a, b) for a, b in product(weeks, repeat=2))
    assert summary["mean"] == mean(weeks)
    assert summary["lower_of_two_weeks"] == pytest.approx(poorer)
    if sum(weeks):
        assert summary["centroid_probability"] == pytest.approx(
            poorer / (2 * mean(weeks))
        )
        assert summary["centroid_jobs"] == pytest.approx(
            sum(w * w for w in weeks) / (2 * sum(weeks))
        )
    else:
        assert summary["centroid_probability"] is None
    assert summary["jobs_at_90pct"] == sorted(weeks)[len(weeks) // 10]
    for k in range(25):
        assert curve.shortfall(k) == pytest.approx(mean(max(k - w, 0) for w in weeks))
        assert curve.probability(k) == mean(w >= k for w in weeks)


def test_adjacent_is_not_independent_or_a_gap(tmp_path: Path) -> None:
    ledger: Path = tmp_path / "delivery.csv"
    ledger.write_text(
        "workload,plan,policy,week_start,arrivals,accepted\n"
        "A,P,F,2026-11-16,20,10\n"
        "A,P,F,2026-11-02,20,8\n"
        "A,P,F,2026-11-09,20,0\n"
        "A,P,F,2026-11-30,20,10\n",
        encoding="utf-8",
    )
    result: dict = next(measured(ledger, 10))
    assert result["adjacent_pairs"] == 2
    assert result["lower_of_adjacent_weeks"] == 0
    assert result["lower_of_two_weeks"] == 5
    assert result["coverage"] == 28 / 80
    assert result["mean_shortfall"] == 3
    assert result["pr_reached"] == 0.5
