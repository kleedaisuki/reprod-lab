# /// script
# requires-python = ">=3.14"
# dependencies = ["matplotlib==3.11.2", "numpy==2.5.5"]
# ///
"""Diagnose the value of resuming a task across a quota reset."""

from __future__ import annotations

import csv
from collections import Counter
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path
from statistics import median

import matplotlib as mpl
import matplotlib.pyplot as plt
import numpy as np
from matplotlib.axes import Axes
from matplotlib.figure import Figure
from numpy.typing import NDArray

PAPER: Path = Path(__file__).resolve().parents[1]
TABLE: Path = PAPER.parent / "results/baseline/saturation/saturated_clocks.csv"
TEAL: str = "#00796F"
PLUM: str = "#804372"
INDIGO: str = "#344F89"
GRAY: str = "#60737C"
RULE: str = "#D8E0E2"
INK: str = "#162F38"


@dataclass(frozen=True)
class Boundary:
    """Ratios are computed from both ends of each discretization bracket."""

    passes: tuple[float, float]
    reliability: tuple[float, float]
    attempts_per_cut: float
    corrected: float

    @property
    def outcome(self) -> str:
        a, b = self.passes
        c, d = self.reliability
        if b < 1:
            return "both lower"
        if a > 1 and a * c > 1:
            return "both higher"
        if a > 1 and b * d < 1:
            return "opposite"
        return "overlap"

    def error(self, prediction: float, worst: bool = True) -> float:
        distances: list[float] = [abs(x - prediction) for x in self.passes]
        return max(distances) if worst else min(distances)


def records() -> Iterator[Boundary]:
    with TABLE.open(encoding="utf-8-sig", newline="") as stream:
        for record in csv.DictReader(stream):
            rate: float = float(record["meter_only_successes"])
            p: float = float(record["p"])
            yield Boundary(
                (
                    float(record["abort_lower"]) / rate,
                    float(record["abort_upper"]) / rate,
                ),
                (
                    float(record["abort_p_lower"]) / p,
                    float(record["abort_p_upper"]) / p,
                ),
                1.0 / float(record["boundaries_per_attempt_equivalent"]),
                float(record["asymptotic_abort_raw"]) / rate,
            )


def draw(entries: list[Boundary]) -> None:
    fig: Figure = plt.figure(figsize=(241 / 72, 158 / 72))
    ax: Axes = fig.add_axes((0.163, 0.225, 0.824, 0.746))
    ax.set_xlim(0.35, 1.8)
    ax.set_ylim(0, 1.055)
    ax.set_xticks((0.4, 0.7, 1.0, 1.3, 1.6))
    ax.set_yticks((0, 0.25, 0.5, 0.75, 1))
    ax.tick_params(labelsize=7.8, length=2.2, colors=GRAY, pad=2)
    ax.set_xlabel("Passes per week: discard / resume", fontsize=8.5, color=INK)
    ax.set_ylabel("Pass fraction retained", fontsize=8.5, color=INK)
    ax.spines[["top", "right"]].set_visible(False)
    ax.spines[["bottom", "left"]].set_color(GRAY)
    ax.grid(axis="y", color=RULE, linewidth=0.5, zorder=0)
    ax.axvline(1, color=GRAY, linewidth=0.7, linestyle="--", zorder=1)
    x: NDArray[np.float64] = np.linspace(1, 1.8, 151)
    ax.plot(x, 1 / x, color=INK, linewidth=0.85, zorder=2)
    for outcome, marker, color in (
        ("overlap", "o", GRAY),
        ("both lower", "s", INDIGO),
        ("opposite", "o", PLUM),
        ("both higher", "^", TEAL),
    ):
        subset: list[Boundary] = [e for e in entries if e.outcome == outcome]
        ax.scatter(
            [sum(e.passes) / 2 for e in subset],
            [sum(e.reliability) / 2 for e in subset],
            s=10 if marker != "^" else 15,
            marker=marker,
            color=color,
            linewidths=0.25,
            edgecolors="white",
            alpha=0.82,
            zorder=3,
        )
    for u, v, label, tint in (
        (0.62, 0.86, "Fewer passes", INDIGO),
        (1.645, 0.922, "Higher SPI", TEAL),
        (1.456, 0.155, "More passes,\nlower SPI", PLUM),
    ):
        ax.text(
            u,
            v,
            label,
            ha="center",
            va="center",
            fontsize=8.0,
            color=tint,
        )
    fig.savefig(
        PAPER / "figures/clocks.pdf",
        metadata={
            "CreationDate": None,
            "ModDate": None,
            "Title": "Throughput and reliability at a hard reset",
        },
    )
    plt.close(fig)


def main() -> None:
    mpl.rcParams.update({"pdf.fonttype": 42, "font.family": "DejaVu Sans"})
    entries: list[Boundary] = list(records())
    print("All price transfers:", len(entries), Counter(e.outcome for e in entries))
    print("Higher raw rate:", sum(e.passes[0] > 1 for e in entries))
    long: list[Boundary] = [e for e in entries if e.attempts_per_cut >= 5]
    print(
        "Long tranches:",
        len(long),
        "fluid and corrected median errors:",
        median(e.error(1) for e in long),
        median(e.error(e.corrected) for e in long),
        "unambiguous improvements:",
        sum(e.error(e.corrected) < e.error(1, False) for e in long),
    )
    draw(entries)


if __name__ == "__main__":
    main()
