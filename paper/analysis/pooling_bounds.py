# /// script
# requires-python = ">=3.14"
# dependencies = ["matplotlib==3.10.8", "numpy==2.5.5", "scipy==1.18.1"]
# ///
"""Plot pooling premia against sharp two-edge, edge-count and range bounds."""

from __future__ import annotations

import csv
from collections.abc import Iterable
from dataclasses import dataclass
from math import exp, isclose, log
from pathlib import Path
from statistics import median

import matplotlib as mpl
import numpy as np
from matplotlib.axes import Axes
from matplotlib.figure import Figure
from matplotlib.lines import Line2D
from matplotlib.ticker import NullLocator, StrMethodFormatter
from numpy.typing import NDArray
from pooling_limits import premium, range_limit

PAPER: Path = Path(__file__).resolve().parents[1]
OUT: Path = PAPER / "figures" / "pooling-bounds.pdf"
INK: str = "#162F38"
GRAY: str = "#60737C"
GRID: str = "#D8E0E2"
TEAL: str = "#00796F"
BLUE: str = "#344F89"
ORANGE: str = "#C45D22"
type Point = tuple[float, float]
type Vector = NDArray[np.float64]


@dataclass(frozen=True, slots=True)
class Shape:
    key: str
    h: int
    span_root: float
    kappa: float
    beta: float

    @property
    def column(self) -> float:
        # Keep every observed premium exact. Use the digest only to spread
        # dots horizontally within a fixed integer edge count.
        if self.h == 1:
            return 1.0
        return self.h + 0.56 * (int(self.key[:8], 16) / 2**32 - 0.5)


def evidence() -> tuple[list[Shape], Shape, Shape]:
    unique: dict[str, Shape] = {}
    examples: dict[str, Shape] = {}
    with (PAPER / "data" / "pooling.csv").open(
        encoding="utf-8-sig", newline=""
    ) as stream:
        for row in csv.DictReader(stream):
            if float(row["I"]) <= 0.0:
                continue
            shape: Shape = Shape(
                row["shape_id"],
                int(row["h"]),
                exp(float(row["log_span"]) / 2),
                float(row["kappa"]),
                float(row["premium"]),
            )
            unique.setdefault(shape.key, shape)
            if row["panel"] == "hle_text" and row["channel"] == "api":
                examples[row["model"]] = shape
    return list(unique.values()), examples["GLM-5"], examples[""]


def points(ax: Axes, data: Iterable[Point]) -> None:
    x, y = zip(*data, strict=True)
    ax.scatter(x, [100 * v for v in y], s=3.0, c=TEAL, lw=0, alpha=0.36, zorder=2)


def exemplar(ax: Axes, x: float, y: float) -> None:
    ax.plot(x, 100 * y, marker="D", mfc=ORANGE, mec="white", mew=0.55, ms=5.1, zorder=6)


def flag(ax: Axes, text: str, loc: Point, target: Point, color: str) -> None:
    ax.annotate(
        text,
        target,
        xytext=loc,
        color=color,
        fontsize=7.6,
        ha="center",
        va="center",
        weight="bold",
        linespacing=1.12,
        bbox={"facecolor": "white", "edgecolor": "none", "pad": 0.65},
        arrowprops={
            "arrowstyle": "-",
            "color": color,
            "linewidth": 0.75,
            "shrinkA": 1,
            "shrinkB": 2.0,
        },
        zorder=7,
    )


def logarithmic(ax: Axes, right: float) -> None:
    ax.set_xscale("log")
    ax.set_xticks([1, 2, 4, 8, 16])
    ax.set_xlim(0.965, right)
    ax.xaxis.set_minor_locator(NullLocator())
    ax.xaxis.set_major_formatter(StrMethodFormatter("{x:g}"))


def two_edges(ax: Axes, data: list[Shape], glm: Shape, optimum: float) -> None:
    sample: list[Shape] = [s for s in data if s.h == 2]
    assert len(sample) == 789 and glm.h == 2
    assert isclose(glm.beta, max(s.beta for s in sample))
    assert all(s.beta <= log(s.span_root) / (1 + s.span_root) + 1.0e-11 for s in sample)
    ax.set_title("(a)   Two edges", loc="left")
    ax.set_ylabel(r"Pooling premium $\beta$ (%)", labelpad=2)
    ax.set_xlabel(r"Start span, $\sqrt{r}=\sqrt{N_f/N_1}$", labelpad=2)
    logarithmic(ax, 25.0)
    ax.set_yticks([0, 10, 20, 30])
    ax.set_ylim(-0.5, 37)
    points(ax, ((s.span_root, s.beta) for s in sample))
    span: Vector = np.geomspace(1.0, 25.0, 500)
    ax.plot(span, 100 * np.log(span) / (1 + span), color=BLUE, lw=1.45, zorder=4)
    exemplar(ax, glm.span_root, glm.beta)
    flag(
        ax,
        f"Sharp limit\n{optimum:.4%}",
        (1.87, 33.2),
        (1 / optimum, 100 * optimum),
        BLUE,
    )
    flag(
        ax,
        f"GLM-5\n{glm.beta:.4%}",
        (9.55, 33.2),
        (glm.span_root, 100 * glm.beta),
        ORANGE,
    )


def edge_count(ax: Axes, data: list[Shape], limits: list[float]) -> None:
    ticks: list[int] = list(range(1, len(limits) + 1))
    ax.set_title("(b)   Frontier complexity", loc="left")
    ax.set_xlabel(r"Positive edges, $h$", labelpad=2)
    ax.set_xlim(0.47, max(ticks) + 0.52)
    ax.set_xticks([1, 2, 4, 6, 8, 10, 12])
    ax.set_xticks([3, 5, 7, 9, 11], minor=True)
    ax.tick_params(which="minor", length=1.5, width=0.5, color=GRAY)
    points(ax, ((s.column, s.beta) for s in data))
    for h, limit in zip(ticks, limits, strict=True):
        values: list[float] = [s.beta for s in data if s.h == h]
        assert max(values) <= limit + 1.0e-11
        if h > 1:
            ax.plot(
                h,
                100 * max(values),
                marker="o",
                mfc="white",
                mec=TEAL,
                ms=3.7,
                mew=1,
                zorder=5,
            )
        ax.plot(h, 100 * median(values), color=INK, marker="_", mew=1.5, ms=7, zorder=5)
    ax.plot(
        ticks,
        [100 * v for v in limits],
        color=BLUE,
        marker=".",
        ms=4.2,
        lw=1.15,
        zorder=4,
    )
    ax.text(4.4, 71, r"$\beta_h$", color=BLUE, fontsize=9.0, va="center")


def yield_range(ax: Axes, data: list[Shape], hle: Shape) -> None:
    assert isclose(hle.beta, max(s.beta for s in data))
    assert all(s.beta <= range_limit(s.kappa) + 1.0e-10 for s in data)
    ax.set_title("(c)   Yield range", loc="left")
    ax.set_xlabel(r"Range, $\kappa=p_*\sqrt{N_f/I}$", labelpad=2)
    logarithmic(ax, 19.0)
    points(ax, ((s.kappa, s.beta) for s in data))
    grid: Vector = np.geomspace(1.0, 19.0, 500)
    ax.plot(grid, [100 * range_limit(k) for k in grid], color=BLUE, lw=1.45, zorder=4)
    ceiling: float = range_limit(1.5)
    ax.plot(
        1.5, 100 * ceiling, marker="o", mfc=BLUE, mec="white", mew=0.55, ms=4, zorder=5
    )
    flag(ax, f"κ = 1.5\n{ceiling:.2%}", (1.56, 53.0), (1.5, 100 * ceiling), BLUE)
    exemplar(ax, hle.kappa, hle.beta)
    flag(
        ax,
        f"Full API\n{hle.beta:.2%}",
        (8.9, 77.0),
        (hle.kappa, 100 * hle.beta),
        ORANGE,
    )


def main() -> None:
    mpl.rcParams.update(
        {
            "pdf.fonttype": 42,
            "font.family": "DejaVu Sans",
            "mathtext.fontset": "dejavusans",
            "font.size": 8,
            "axes.labelsize": 8,
            "xtick.labelsize": 7.5,
            "ytick.labelsize": 7.5,
            "axes.titlesize": 8.8,
            "axes.titleweight": "bold",
            "axes.titlepad": 7.8,
            "axes.spines.right": False,
            "axes.spines.top": False,
            "text.color": INK,
            "axes.labelcolor": INK,
            "xtick.color": INK,
            "ytick.color": INK,
        }
    )
    data, glm, hle = evidence()
    assert len(data) == 3360 and max(s.h for s in data) == 12
    assert sum(s.beta > 0.50 for s in data) == 1
    limits: list[float] = [premium(i) for i in range(1, 13)]
    fig: Figure = Figure(figsize=(7, 2.38))
    axes: list[Axes] = []
    for left in [31.0, 197.0, 361.0]:
        ax: Axes = fig.add_axes((left / 504, 0.20, 138 / 504, 0.58))
        ax.tick_params(length=2.2, width=0.6, color=GRAY, pad=2.2)
        ax.set_axisbelow(True)
        ax.grid(axis="y", lw=0.55, color=GRID)
        for side in ("left", "bottom"):
            ax.spines[side].set_linewidth(0.65)
            ax.spines[side].set_color(GRAY)
        ax.set_yticks([0, 20, 40, 60, 80])
        ax.set_ylim(-1.5, 85)
        axes.append(ax)
    two_edges(axes[0], data, glm, limits[1])
    edge_count(axes[1], data, limits)
    yield_range(axes[2], data, hle)
    legend: tuple[Line2D, ...] = (
        Line2D([], [], color=BLUE, lw=1.5, label="Sharp upper bound"),
        Line2D(
            [],
            [],
            marker="o",
            ms=3.7,
            ls="none",
            mfc=TEAL,
            mec="none",
            label="Observed frontier",
        ),
        Line2D(
            [], [], marker="_", color=INK, ms=7, mew=1.6, ls="none", label="Median at h"
        ),
        Line2D(
            [],
            [],
            marker="o",
            ms=4,
            ls="none",
            mec=TEAL,
            mfc="white",
            label="Maximum at h",
        ),
        Line2D(
            [],
            [],
            marker="D",
            ms=4.5,
            ls="none",
            mec="none",
            mfc=ORANGE,
            label="HLE text, direct API",
        ),
    )
    fig.legend(
        handles=legend,
        loc="upper center",
        bbox_to_anchor=(0.50, 1.005),
        ncols=5,
        fontsize=7.7,
        columnspacing=1.55,
        handlelength=1.6,
        handletextpad=0.45,
        frameon=False,
    )
    OUT.parent.mkdir(exist_ok=True, parents=True)
    fig.savefig(OUT, backend="pdf", metadata={"CreationDate": None})


if __name__ == "__main__":
    main()
