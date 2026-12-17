"""How much can unknown subscription token pricing change the model ranking?"""

import csv
import math
from dataclasses import asdict, dataclass
from itertools import combinations, product
from pathlib import Path
from typing import Final

type Bundle = tuple[float, float, float]
HERE: Final[Path] = Path(__file__).resolve().parents[2] / "data/quotas"
ASTRA: Final[str] = "GPT-6.3 Astra"
SOL: Final[str] = "GPT-6.2 Sol"
# Pro 200, millions of fresh/cached/output per 1 percentage point, 2026-12-13.
# https://news.ycombinator.com/item?id=50876014
OBSERVED: Final[dict[str, Bundle]] = {
    ASTRA: (0.692908, 20.81, 0.027744),
    SOL: (1.210935, 40.62, 0.048536),
}
PRICE_SHAPE: Final[Bundle] = (1, 0.05, 5)


@dataclass(frozen=True)
class Run:
    observation_id: str
    success: float
    tokens: Bundle

    def rates(self, model: str) -> tuple[float, float, float]:
        x: Bundle = OBSERVED[model]
        points: list[float] = [a / b for a, b in zip(self.tokens, x, strict=True)]
        api: float = math.sumprod(PRICE_SHAPE, self.tokens) / math.sumprod(
            PRICE_SHAPE, x
        )
        return (
            100 * self.success / max(points),
            100 * self.success / api,
            100 * self.success / min(points),
        )


@dataclass(frozen=True)
class Result:
    panel: str
    effort: str
    astra_observation: str
    sol_observation: str
    astra_min_pass: float
    astra_api_shape_pass: float
    astra_max_pass: float
    sol_min_pass: float
    sol_api_shape_pass: float
    sol_max_pass: float
    common_ratio_min: float
    common_ratio_max: float
    reversal_distortion: float


def roots(a: float, b: float, c: float) -> list[float]:
    if a == 0:
        return [-c / b] if b else []
    disc: float = b * b - 4 * a * c
    if disc < 0:
        return []
    # Compute the larger-magnitude root first to avoid cancellation.
    q: float = -0.5 * (b + math.copysign(math.sqrt(disc), b))
    return [q / a, c / q] if q else [0.0]


def edge_product(a: Bundle, b: Bundle, i: int, j: int) -> Bundle:
    """Coefficients of (a_i + t a_j)(b_i + t b_j), low degree first."""
    return a[i] * b[i], a[i] * b[j] + a[j] * b[i], a[j] * b[j]


def extrema(astra: Run, sol: Run, distortion: float) -> tuple[float, float]:
    """Sharp throughput ratio extrema under bounded relative price distortion.

    Both vectors of meter weights are defined up to positive scale. Take
    the Sol weights as w, and the Astra weights as w * m, 1 <= m_j <= D.
    For fixed w, a linear fractional function of m reaches its bounds at
    box vertices. For fixed m, two categories suffice; see the linked note.
    """
    values: list[float] = []
    for m in product((1.0, distortion), repeat=3):
        x: Bundle = tuple(u * v for u, v in zip(OBSERVED[ASTRA], m, strict=True))
        y: Bundle = tuple(u * v for u, v in zip(astra.tokens, m, strict=True))
        for i, j in combinations(range(3), 2):
            n0, n1, n2 = edge_product(x, sol.tokens, i, j)
            d0, d1, d2 = edge_product(OBSERVED[SOL], y, i, j)
            values.extend((n0 / d0, n2 / d2))
            for t in roots(
                n2 * d1 - n1 * d2,
                2 * (n2 * d0 - n0 * d2),
                n1 * d0 - n0 * d1,
            ):
                if t > 0:
                    values.append((n0 + t * (n1 + t * n2)) / (d0 + t * (d1 + t * d2)))
    ratio: float = astra.success / sol.success
    return ratio * min(values), ratio * max(values)


def compare(panel: str, astra: Run, sol: Run) -> Result:
    common: tuple[float, float] = extrema(astra, sol, 1.0)
    left: float = 1.0
    right: float = 2.0
    # This sensitivity question is specific to these panels: Sol leads under
    # common weights and independent weights permit either ordering.
    assert common[1] < 1 and astra.rates(ASTRA)[2] > sol.rates(SOL)[0]
    while extrema(astra, sol, right)[1] < 1:
        right *= 2
    for _ in range(50):
        mid: float = (left + right) / 2
        if extrema(astra, sol, mid)[1] < 1:
            left = mid
        else:
            right = mid
    return Result(
        panel,
        "max",
        astra.observation_id,
        sol.observation_id,
        *astra.rates(ASTRA),
        *sol.rates(SOL),
        *common,
        right,
    )


def main() -> None:
    panels: tuple[str, ...] = ("native", "terminal", "science")
    runs: dict[tuple[str, str], Run] = {}
    source: Path = HERE.parent / "observations" / "leaderboards.csv"
    with source.open(encoding="utf-8", newline="") as stream:
        for row in csv.DictReader(stream):
            model: str = row["model"]
            panel: str = row["panel"]
            if panel not in panels or model not in OBSERVED or row["effort"] != "max":
                continue
            assert row["metric"] == "pass_at_1" and (panel, model) not in runs
            # Native includes writes in fresh. AA reports them separately.
            tokens: Bundle = (
                float(row["fresh_m"]) + float(row["write_m"] or 0),
                float(row["read_m"]),
                float(row["output_m"]),
            )
            assert min(tokens) > 0
            runs[panel, model] = Run(
                row["observation_id"], float(row["reward"]), tokens
            )
    rows: list[Result] = [
        compare(panel, runs[panel, ASTRA], runs[panel, SOL]) for panel in panels
    ]
    with (HERE / "bundle_bounds.csv").open("w", newline="", encoding="utf-8") as out:
        writer: csv.DictWriter[str] = csv.DictWriter(
            out, fieldnames=list(asdict(rows[0])), lineterminator="\n"
        )
        writer.writeheader()
        writer.writerows(asdict(row) for row in rows)


if __name__ == "__main__":
    main()
