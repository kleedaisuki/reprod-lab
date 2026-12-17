# /// script
# requires-python = ">=3.14"
# dependencies = ["matplotlib==3.11.2", "numpy==2.5.5"]
# ///
"""Connect exact two-slot compression, the range law, and empirical area retention."""

from __future__ import annotations

import csv
from collections.abc import Iterator
from dataclasses import dataclass
from itertools import combinations
from math import fsum, isclose, tanh
from pathlib import Path
from statistics import median

import matplotlib as mpl
import numpy as np
from matplotlib.axes import Axes
from matplotlib.figure import Figure
from numpy.typing import NDArray

ROOT: Path = Path(__file__).resolve().parents[2]
MARKET: Path = ROOT / "results" / "market"
OUT: Path = ROOT / "paper" / "figures" / "compression.pdf"
INK: str = "#162F38"
GRAY: str = "#60737C"
TEAL: str = "#00796F"
PLUM: str = "#804372"
INDIGO: str = "#344F89"
ORANGE: str = "#C45D22"
type Row = dict[str, str]
type Menu = tuple[str, str, str]
type Vector = NDArray[np.float64]


def read(name: str) -> Iterator[Row]:
    with (MARKET / f"{name}.csv").open(encoding="utf-8-sig", newline="") as stream:
        yield from csv.DictReader(stream)


def cohort() -> dict[int, Vector]:
    # Match the empirical shelf statistic, not the shape-deduplicated statistic.
    # Require k=1,2,3 to refer to precisely the same population of menus.
    menus: dict[Menu, dict[int, float]] = {}
    for row in read("sparse"):
        if (
            row["metric"] == "binary"
            and row["channel"] in {"api", "subscription"}
            and row["scope"] == "all"
            and int(row["bands"]) >= 3
            and not row["max_models"]
            and row["max_rows"] in {"1", "2", "3"}
        ):
            key: Menu = row["panel"], row["channel"], row["plan"]
            k: int = int(row["max_rows"])
            choices: dict[int, float] = menus.setdefault(key, {})
            assert k not in choices
            choices[k] = float(row["retention"])
    assert all(
        options.keys() == {1, 2, 3} and options[1] <= options[2] <= options[3] + 1e-12
        for options in menus.values()
    )
    ratios: dict[int, Vector] = {
        j: np.array([values[j] for values in menus.values()]) for j in (1, 2, 3)
    }
    for record in read("sparse_summary"):
        if record["unit"] == "shelf" and record["channel"] == "pooled":
            vector: Vector = ratios[int(record["max_rows"])]
            assert int(record["cases"]) == len(vector)
            assert int(record["at_least_99pct"]) == np.count_nonzero(vector >= 0.99)
            assert isclose(median(vector), float(record["median_retained"]))
    return ratios


@dataclass(frozen=True)
class Step:
    width: float
    marginal: float

    @property
    def output(self) -> float:
        return self.width * self.marginal


# These seven weighted yields define an attainable single-clock menu.
# Its j-th route has d=1/N_j, p=S_j/N_j at the corresponding endpoint.
STEPS: tuple[Step, ...] = (
    Step(1, 0.95),
    Step(2, 0.80),
    Step(1, 0.65),
    Step(1.5, 0.50),
    Step(1.5, 0.40),
    Step(1, 0.25),
    Step(2, 0.10),
)


def pooled(lo: int, hi: int) -> float:
    return fsum(s.output for s in STEPS[lo:hi]) / fsum(s.width for s in STEPS[lo:hi])


def loss(left: int, right: int) -> float:
    # Each retained route closes one block. The discarded suffix is assigned
    # to the free zero level and therefore loses its full squared yield.
    means: tuple[float, float] = pooled(0, left), pooled(left, right)
    return fsum(
        s.width
        * (s.marginal - (means[0] if j < left else means[1] if j < right else 0)) ** 2
        for j, s in enumerate(STEPS)
    )


def grouping(ax: Axes) -> None:
    candidates: list[tuple[int, int]] = list(combinations(range(1, len(STEPS) + 1), 2))
    i, j = min(candidates, key=lambda x: loss(*x))
    levels: tuple[float, float] = pooled(0, i), pooled(i, j)
    x: Vector = np.cumsum([0.0, *(s.width for s in STEPS)])
    y: Vector = np.array([s.marginal for s in STEPS])
    recovered: float = x[i] * levels[0] ** 2 + (x[j] - x[i]) * levels[1] ** 2
    assert (i, j) == (3, 6) and isclose(recovered, 3.2)
    assert isclose(float(np.diff(x) @ (y**2)) - recovered, loss(i, j))
    ax.set_title(
        "(a)  Two slots and idle", loc="left", fontsize=8.6, weight="bold", pad=8
    )
    ax.set_xlim(0, 10)
    ax.set_ylim(-0.02, 1.08)
    ax.set_xticks([0, 2, 4, 6, 8, 10])
    ax.set_yticks([0, 0.25, 0.5, 0.75, 1], ["0", "0.25", "0.5", "0.75", "1"])
    ax.set_ylabel(r"Marginal yield $m$", labelpad=2)
    ax.set_xlabel(r"Cumulative starts $N$", labelpad=3)
    for pos in (x[i], x[j]):
        ax.axvline(pos, color=GRAY, lw=0.65, ls=(0, (2, 2)), zorder=1)
    ax.stairs(y, x, baseline=None, lw=1.35, color=INK, zorder=3)
    for index, (lo, hi, level) in enumerate(
        ((0, i, levels[0]), (i, j, levels[1]), (j, len(STEPS), 0.0))
    ):
        color: str = TEAL if level else PLUM
        for pos in range(lo, hi):
            mid: float = (x[pos] + x[pos + 1]) / 2
            ax.plot([mid, mid], [level, y[pos]], color=GRAY, lw=0.7, zorder=2)
        ax.plot(
            [x[lo], x[hi]],
            [level, level],
            color=color,
            lw=2.2,
            ls="-" if level else "--",
            zorder=4,
            clip_on=False,
        )
        if level:
            ax.plot(
                x[hi], level, "o", ms=4.5, mec="white", mew=0.45, color=color, zorder=5
            )
            ax.text(
                (x[lo] + x[hi]) / 2,
                level - 0.24,
                rf"$c_{index + 1}={level:.1f}$",
                color=color,
                fontsize=8,
                ha="center",
            )
        else:
            ax.text(
                (x[lo] + x[hi]) / 2,
                0.29,
                r"$c_0=0$",
                color=color,
                fontsize=7.6,
                ha="center",
            )
    ax.annotate(
        "",
        xy=(1, 0.93),
        xytext=(3, 0.93),
        arrowprops={
            "arrowstyle": "<->",
            "lw": 0.7,
            "color": GRAY,
            "shrinkA": 0,
            "shrinkB": 0,
            "mutation_scale": 7,
        },
    )
    ax.text(2, 0.97, r"$w_2$", ha="center", fontsize=7.5, color=GRAY)


def transition(ax: Axes) -> None:
    # This is the joint asymptotic law as the range cap grows, not a
    # finite-k performance bound or an empirical fit to the following panel.
    u: Vector = np.geomspace(0.1, 10, 750)
    ax.set_title(
        r"(b)  Large range $K\to\infty$", loc="left", fontsize=8.6, weight="bold", pad=8
    )
    ax.set_xscale("log")
    ax.set_xlim(0.1, 10)
    ax.set_ylim(0, 104)
    ax.set_xticks([0.1, 0.3, 1, 3, 10], ["0.1", "0.3", "1", "3", "10"])
    ax.minorticks_off()
    ax.set_yticks([0, 25, 50, 75, 100])
    ax.set_ylabel(r"Limiting retention $T$ (%)", labelpad=2)
    ax.set_xlabel(r"$u=\log K\,/\,(2k)$", labelpad=3)
    height: float = 100 * tanh(1)
    ax.plot([0.1, 1, 1], [height, height, 0], ls=(0, (2, 2)), color=GRAY, lw=0.65)
    ax.plot(u, 100 * np.tanh(u) / u, color=INDIGO, lw=1.65)
    ax.plot(1, height, "o", color=INDIGO, mec="white", mew=0.6, ms=5)
    ax.annotate(
        f"{height:.1f}%",
        (1, height),
        xytext=(4, 4),
        textcoords="offset points",
        va="bottom",
        fontsize=7.7,
        color=INDIGO,
    )
    ax.text(
        0.31,
        46,
        r"$u\to0$" + "\n" + r"$1-T\sim u^2/3$",
        color=INK,
        fontsize=7.6,
        ha="center",
        va="center",
        linespacing=1.32,
    )
    ax.text(
        4.4,
        53,
        r"$u\to\infty$" + "\n" + r"$T\sim 1/u$",
        color=INK,
        fontsize=7.6,
        ha="center",
        va="center",
        linespacing=1.32,
    )


def distribution(ax: Axes, ratios: dict[int, Vector]) -> None:
    size: int = len(ratios[1])
    ax.set_title(
        f"(c)  {size} priced menus", loc="left", fontsize=8.6, weight="bold", pad=8
    )
    # Reverse log shortfall makes equal improvements near 100% legible.
    # At exactly 100% the shortfall is zero: those menus remain in every
    # numerator, even though no finite abscissa represents their endpoint.
    cut: Vector = np.array([0.50, 0.90, 0.99, 0.999, 0.9999])
    grid: Vector = -np.log10(1 - cut)
    ax.set_xticks(grid, ["50", "90", "99", "99.9", "99.99"])
    ax.set_xlim(grid[0], grid[-1])
    ax.set_ylim(0, 104)
    at_99: dict[int, float] = {
        k: 100 * np.count_nonzero(values >= 0.99) / size for k, values in ratios.items()
    }
    ax.set_yticks(
        [0, *at_99.values(), 100], ["0", *(f"{v:.1f}" for v in at_99.values()), "100"]
    )
    ax.set_xlabel("Target SPI retained (%)", labelpad=3)
    ax.set_ylabel("Menus meeting target (%)", labelpad=2)
    ax.axvline(2, color=GRAY, ls=(0, (2, 2)), lw=0.65, zorder=1)
    for k, color, path, mark in [
        (1, ORANGE, "--", "s"),
        (2, TEAL, "-", "o"),
        (3, PLUM, ":", "^"),
    ]:
        values: Vector = np.sort(ratios[k])
        t: Vector = np.unique(
            [cut[0], *values[(values > cut[0]) & (values < cut[-1])], cut[-1]]
        )
        x: Vector = -np.log10(1 - t)
        y: Vector = 100 * (1 - np.searchsorted(values, t, side="left") / size)
        # Equality counts as clearing the threshold: the survival function
        # at a tied observation takes its left-hand limit.
        ax.step(x, y, where="pre", color=color, lw=1.3, ls=path)
        retained: float = at_99[k]
        ax.plot(
            [grid[0], 2],
            [retained, retained],
            lw=0.6,
            color=GRAY,
            ls=(0, (2, 2)),
            zorder=1,
        )
        ax.plot(2, retained, marker=mark, color=color, ms=4.5, mec="white", mew=0.5)
        ax.annotate(
            rf"$k={k}$",
            (2, retained),
            xytext=(3, 0) if k == 2 else (3, 2),
            textcoords="offset points",
            ha="left",
            va="center" if k == 2 else "bottom",
            color=color,
            fontsize=7.5,
        )


def main() -> None:
    OUT.parent.mkdir(exist_ok=True, parents=True)
    mpl.rcParams.update(
        {
            "pdf.fonttype": 42,
            "font.family": "DejaVu Sans",
            "mathtext.fontset": "dejavusans",
            "font.size": 8,
            "axes.labelsize": 8.5,
            "xtick.labelsize": 7.5,
            "ytick.labelsize": 7.5,
            "axes.spines.right": False,
            "axes.spines.top": False,
            "text.color": INK,
            "axes.labelcolor": INK,
            "xtick.color": INK,
            "ytick.color": INK,
        }
    )
    width: float = 504
    height: float = 159.84
    fig: Figure = Figure(figsize=(width / 72, height / 72))
    panels: list[Axes] = []
    for left, w in ((35, 117), (203, 117), (368, 122)):
        ax: Axes = fig.add_axes((left / width, 34 / height, w / width, 103 / height))
        ax.set_axisbelow(True)
        for side in ("left", "bottom"):
            ax.spines[side].set_linewidth(0.65)
            ax.spines[side].set_color(GRAY)
        ax.tick_params(length=2.2, width=0.6, color=GRAY, pad=2)
        panels.append(ax)
    grouping(panels[0])
    transition(panels[1])
    distribution(panels[2], cohort())
    fig.savefig(
        OUT,
        format="pdf",
        metadata={
            "Title": "Compressing a marginal-yield staircase",
            "CreationDate": None,
            "Creator": "Matplotlib",
        },
    )


if __name__ == "__main__":
    main()
