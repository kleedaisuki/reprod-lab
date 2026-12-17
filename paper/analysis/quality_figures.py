# /// script
# requires-python = ">=3.14"
# dependencies = ["matplotlib==3.11.2", "numpy==2.5.5"]
# ///
"""Render fixed-purchase and renewal comparisons from the archived quality bands."""

from __future__ import annotations

import csv
import json
from collections.abc import Iterator, Sequence
from dataclasses import dataclass
from itertools import groupby
from math import floor, isclose
from pathlib import Path
from typing import Literal

import matplotlib as mpl
import matplotlib.pyplot as plt
import numpy as np
from matplotlib.axes import Axes
from matplotlib.figure import Figure
from matplotlib.lines import Line2D
from matplotlib.patches import Rectangle
from numpy.typing import NDArray

ROOT: Path = Path(__file__).resolve().parents[2]
RESULTS: Path = ROOT / "results" / "portfolio"
FIGURES: Path = ROOT / "paper" / "figures"
WIDTH: float = 504.0  # PDF points (bp); the full text width of the paper.
TEAL: str = "#00796F"
INDIGO: str = "#344F89"
ORANGE: str = "#C45D22"
PLUM: str = "#804372"
INK: str = "#162F38"
GRAY: str = "#60737C"
LINE: str = "#D8E0E2"
type Row = dict[str, str]
type Vector = NDArray[np.float64]
type Align = Literal["left", "center", "right"]


def read(name: str) -> Iterator[Row]:
    with (RESULTS / f"{name}.csv").open(encoding="utf-8-sig", newline="") as stream:
        yield from csv.DictReader(stream)


@dataclass(frozen=True)
class Piece:
    q0: float
    q1: float
    d0: float
    d1: float
    cart: tuple[str, ...]

    def passes(self, q: float) -> float:
        if q <= 0.0:
            return self.q1 / self.d1
        return q / (self.d0 + (self.d1 - self.d0) * (q - self.q0) / (self.q1 - self.q0))

    def samples(self, left: float, right: float) -> tuple[Vector, Vector]:
        q: Vector = np.linspace(max(left, self.q0), min(right, self.q1), 129)
        d: Vector = self.d0 + (self.d1 - self.d0) * (q - self.q0) / (self.q1 - self.q0)
        return 100 * q, q / d


def terminal(budget: int, name: str = "quality") -> list[Piece]:
    return [
        Piece(
            float(r["q_lo"]),
            float(r["q_hi"]),
            float(r["d_lo"]),
            float(r["d_hi"]),
            tuple(json.loads(r["plans"])),
        )
        for r in read(name)
        if r["panel"] == "terminal" and int(r["budget"]) == budget
    ]


def at(bands: Sequence[Piece], q: float) -> Piece:
    # Each band's right end is attainable. Its left end is the right limit.
    return next(b for b in bands if q <= b.q1)


def figure(height: float) -> Figure:
    return plt.figure(figsize=(WIDTH / 72.0, height / 72.0), facecolor="white")


def box(fig: Figure, x: float, y: float, width: float, height: float) -> Axes:
    total: float = 72.0 * fig.get_figheight()
    return fig.add_axes((x / WIDTH, y / total, width / WIDTH, height / total))


def tag(
    ax: Axes,
    x: float,
    y: float,
    text: str,
    color: str = INK,
    *,
    align: Align = "left",
    bold: bool = False,
    size: float = 7.6,
) -> None:
    ax.text(
        x,
        y,
        text,
        va="center",
        ha=align,
        color=color,
        fontsize=size,
        fontweight="bold" if bold else "normal",
        clip_on=False,
        zorder=10,
    )


def title(ax: Axes, text: str, pad: float = 9) -> None:
    ax.set_title(text, loc="left", pad=pad, weight="bold", fontsize=8.8)


def frame(
    ax: Axes,
    xlim: tuple[float, float],
    ylim: tuple[float, float],
    xs: Sequence[float],
    ys: Sequence[float],
    *,
    ylabel: bool = True,
) -> None:
    ax.spines[["top", "right", "left"]].set_visible(False)
    ax.spines["bottom"].set_color(GRAY)
    ax.spines["bottom"].set_linewidth(0.5)
    ax.set_axisbelow(True)
    ax.grid(axis="y", color=LINE, linewidth=0.55)
    ax.set_xticks(xs)
    ax.set_yticks(ys)
    ax.set_xlim(xlim)
    ax.set_ylim(ylim)
    ax.tick_params(axis="both", width=0.5, color=GRAY, length=2.2, pad=2)
    ax.tick_params(axis="y", length=0, pad=3)
    ax.set_xlabel("Required pass rate q (%)", labelpad=3.0)
    if ylabel:
        ax.set_ylabel("Successes per week", labelpad=3.0)


def save(fig: Figure, name: str) -> None:
    fig.savefig(FIGURES / f"{name}.pdf", backend="pdf", metadata={"CreationDate": None})
    plt.close(fig)


def renewal() -> None:
    bands: list[Piece] = terminal(20)
    groups: list[list[Piece]] = [
        list(g) for _, g in groupby(bands, key=lambda b: b.cart)
    ]
    assert [g[0].cart for g in groups] == [
        ("ChatGPT Plus",),
        ("Command Code GOAT", "OpenCode Go"),
    ] * 2
    # The last two active endpoints span a supporting edge in inverse space.
    low: Piece = groups[2][-1]
    high: Piece = groups[3][-1]
    bridge: Piece = Piece(low.q1, high.q1, low.d1, high.d1, ())
    q: float = 0.67
    fixed: float = at(bands, q).passes(q)
    rotated: float = bridge.passes(q)
    starts: float = (high.q1 - q) / (high.q1 - low.q1)
    time: float = starts * low.d1 / (starts * low.d1 + (1 - starts) * high.d1)
    assert isclose(
        rotated, time * low.passes(low.q1) + (1 - time) * high.passes(high.q1)
    )
    assert isclose(low.q1, 2 / 3)
    assert all(
        b.d1
        >= low.d1 + (b.q1 - low.q1) * (high.d1 - low.d1) / (high.q1 - low.q1) - 1e-12
        for b in bands
    )

    fig: Figure = figure(176)
    colors: tuple[str, str] = (TEAL, PLUM)
    keys: tuple[Line2D, ...] = (
        Line2D([], [], color=TEAL, linewidth=1.6, marker="o", markersize=4),
        Line2D([], [], color=PLUM, linewidth=1.6, marker="s", markersize=4),
        Line2D(
            [], [], color=INDIGO, linewidth=1.5, ls="--", marker="D", markersize=3.5
        ),
    )
    fig.legend(
        keys,
        [
            "A   ChatGPT Plus",
            "B   Command Code GOAT + OpenCode Go",
            "Rotation at renewals",
        ],
        loc="upper center",
        bbox_to_anchor=(0.50, 1.005),
        frameon=False,
        ncols=3,
        columnspacing=2,
        handlelength=2.1,
        fontsize=8,
    )
    ax: Axes = box(fig, 31, 28, 158, 103)
    title(ax, "(a)   Fixed purchase, $20/month", pad=18)
    frame(ax, (47, 68.55), (0, 100), [48, 52, 56, 60, 64, 68], [0, 25, 50, 75, 100])
    for i, group in enumerate(groups):
        color: str = colors[i % 2]
        lo: float = max(47.0, 100 * group[0].q0)
        hi: float = 100 * group[-1].q1
        for b in group:
            ax.plot(*b.samples(0.47, 0.69), color=color, lw=1.65, zorder=4)
        ax.add_patch(
            Rectangle((lo, 103), hi - lo, 10, clip_on=False, facecolor=color, lw=0)
        )
        tag(
            ax,
            (lo + hi) / 2,
            108,
            "AB"[i % 2],
            "white",
            align="center",
            bold=True,
            size=7.4,
        )
        if i < 3:
            ax.vlines(
                hi,
                0 if i < 2 else low.passes(low.q1),
                100,
                color=GRAY,
                lw=0.6,
                ls=(0, (2, 2)),
                zorder=1,
            )
        if i < 2:
            ax.plot(
                hi,
                group[-1].passes(group[-1].q1),
                "o",
                mfc=INK,
                mec="white",
                ms=4.2,
                mew=0.6,
                zorder=6,
            )
            tag(
                ax,
                hi + (-0.35 if i == 0 else 0.35),
                39.5,
                f"{hi:.2f}",
                align="right" if i == 0 else "left",
            )
    ax.plot(100 * low.q1, low.passes(low.q1), "o", ms=4, color=TEAL)
    ax.plot(
        100 * low.q1, high.passes(low.q1), "o", ms=3.8, mfc="white", mec=PLUM, zorder=7
    )
    ax.plot(100 * high.q1, high.passes(high.q1), "s", ms=3.6, color=PLUM)

    zoom: Axes = box(fig, 212, 28, 125, 103)
    title(zoom, "(b)   At A’s quality limit", pad=18)
    frame(
        zoom,
        (66.00, 68.25),
        (0, 26),
        [100 * low.q1, 67, 68],
        [0, 5, 10, 15, 20, 25],
        ylabel=False,
    )
    zoom.set_xticklabels(["66⅔", "67", "68"])
    zoom.vlines(100 * q, 0, 20, color=GRAY, ls=(0, (2, 2)), lw=0.65)
    zoom.plot(*low.samples(0.66, low.q1), color=TEAL, lw=1.65)
    zoom.plot(*high.samples(low.q1, high.q1), color=PLUM, lw=1.65)
    zoom.plot(*bridge.samples(low.q1, high.q1), color=INDIGO, lw=1.6, ls=(0, (3, 1.8)))
    zoom.plot(100 * low.q1, low.passes(low.q1), "o", ms=5, color=TEAL)
    zoom.plot(
        100 * low.q1, high.passes(low.q1), "o", ms=4.8, mfc="white", mec=PLUM, mew=1.2
    )
    zoom.plot(100 * high.q1, high.passes(high.q1), "s", ms=3.6, color=PLUM)
    zoom.plot(100 * q, rotated, "D", color=INDIGO, ms=4.5)
    zoom.plot(100 * q, fixed, "s", color=PLUM, ms=4.6)
    tag(zoom, 66.77, 23.2, f"{low.passes(low.q1):.2f}", TEAL, bold=True)
    tag(zoom, 66.56, 3.98, f"{high.passes(low.q1):.2f}", PLUM, align="right")
    tag(zoom, 67.10, 12.5, f"{rotated:.2f}  rotation", INDIGO, bold=True)
    tag(zoom, 67.10, 1.72, f"{fixed:.2f}  fixed", PLUM, bold=True)

    mix: Axes = box(fig, 357, 28, 145, 103)
    mix.set_xlim(0, 1)
    mix.set_ylim(0, 103)
    mix.set_axis_off()
    title(mix, "(c)   Achieving 67% overall", pad=18)
    tag(mix, 0, 107, "Starts/week", bold=True)
    tag(mix, 0.555, 107, f"A  {1 / low.d1:.2f}", TEAL, align="center", bold=True)
    tag(mix, 0.855, 107, f"B  {1 / high.d1:.2f}", PLUM, align="center", bold=True)
    for y, share, label, precision in [
        (74, starts, "Share of attempts", 0),
        (40, time, "Share of time", 2),
    ]:
        tag(mix, 0, y + 21, label)
        for k, (begin, fraction) in enumerate(((0.0, share), (share, 1 - share))):
            mix.add_patch(
                Rectangle((begin, y), fraction, 14, facecolor=colors[k], ec="none")
            )
            tag(
                mix,
                begin + fraction / 2,
                y + 7,
                f"{'AB'[k]} {fraction:.{precision}%}",
                "white",
                bold=True,
                align="center",
            )
    tag(mix, 0, 25, "First 12 renewal periods")
    for j in range(12):
        phase: int = int(floor((j + 1) * time) == floor(j * time))
        mix.add_patch(
            Rectangle((j / 12, 5), 0.078, 13, facecolor=colors[phase], ec="none")
        )
        tag(
            mix, (j + 0.465) / 12, 11.5, "AB"[phase], "white", bold=True, align="center"
        )
    save(fig, "renewal")


def procurement() -> None:
    optimal: list[Piece] = terminal(40)
    spi: list[Piece] = terminal(40, "quality_spi")
    q: float = 0.60
    assert at(spi, q).cart == ("OpenCode Go Plus",)
    assert at(optimal, q).cart == ("ChatGPT Plus", "Google AI Pro")
    fig: Figure = figure(140)
    ax: Axes = box(fig, 31, 28, 186, 92)
    title(ax, "(a)   Terminal tasks, $40/month")
    frame(ax, (47, 68.55), (0, 229), [48, 54, 60, 64, 68], [0, 50, 100, 150, 200])
    ax.vlines(60, 0, 115, color=GRAY, lw=0.65, ls=(0, (2, 2)))
    for curve, color, dash, marker in (
        (optimal, TEAL, "-", "o"),
        (spi, ORANGE, "--", "s"),
    ):
        for b in curve:
            ax.plot(*b.samples(0.47, 0.685), lw=1.65, color=color, ls=dash)
        value: float = at(curve, q).passes(q)
        ax.plot(100 * q, value, marker, ms=4.4, color=color)
    tag(ax, 53.35, 185, "Ember 1.1", align="right")
    tag(ax, 53.35, 163, f"{spi[0].q1:.2%}", align="right")
    tag(ax, 60.60, 85, f"{at(optimal, q).passes(q):.2f}", TEAL, bold=True)
    tag(ax, 60.60, 29, f"{at(spi, q).passes(q):.2f}", ORANGE, bold=True)
    legend: tuple[Line2D, ...] = (
        Line2D([], [], color=TEAL, lw=1.65, marker="o", ms=4),
        Line2D([], [], color=ORANGE, lw=1.65, ls="--", marker="s", ms=4),
    )
    ax.legend(
        legend,
        ["Buy for q", "SPI-first: Go Plus"],
        ncols=1,
        loc="upper right",
        bbox_to_anchor=(1, 1.01),
        fontsize=7.6,
        frameon=True,
        framealpha=1,
        facecolor="white",
        edgecolor="none",
        handlelength=2.1,
        handletextpad=0.6,
    )

    panels: dict[str, str] = {
        "terminal": "Terminal / AA",
        "native": "Terminal / native",
        "vals": "Terminal / Vals",
        "science": "Science",
        "automation": "Automation",
        "documents": "Documents",
    }
    budgets: list[int] = [10, 20, 40, 50, 100, 200, 500]
    rows: dict[tuple[str, int], Row] = {
        (r["panel"], int(r["budget"])): r for r in read("quality_summary")
    }
    matrix: Axes = box(fig, 230, 24, 271, 85)
    title(matrix, "(b)   SPI-first: output retained at a 60% floor (%)", pad=20)
    matrix.set_axis_off()
    matrix.set_xlim(-2.60, 7)
    matrix.set_ylim(6, 0)
    for i, budget in enumerate(budgets):
        tag(matrix, i + 0.5, -0.48, "$" + str(budget), align="center", bold=True)
    for j, (panel, name) in enumerate(panels.items()):
        tag(matrix, -0.17, j + 0.5, name, align="right")
        for i, budget in enumerate(budgets):
            row: Row = rows[(panel, budget)]
            fraction: float = float(row["retained_600"] or 0)
            shown: str
            fill: str
            if not row["passes_600"]:
                shown, fill = "–", "#EFF2F3"
            elif not row["spi_passes_600"]:
                shown, fill = "×", "#EBE1EC"
            elif isclose(fraction, 1.0):
                shown, fill = "100", "#DBF0EB"
            else:
                shown, fill = (
                    f"{fraction * 100:.1f}",
                    "#FBE8D9" if fraction < 0.5 else "#ECF5F2",
                )
            focal: bool = panel == "terminal" and budget == 40
            matrix.add_patch(
                Rectangle(
                    (i + 0.025, j + 0.04),
                    0.95,
                    0.92,
                    facecolor=fill,
                    edgecolor=(ORANGE if focal else "none"),
                    lw=1.3,
                )
            )
            tag(matrix, i + 0.5, j + 0.5, shown, bold=focal, align="center")
    tag(matrix, -2.5, 6.83, "×  Only the SPI cart falls short", color=GRAY, size=7.3)
    tag(matrix, 2.1, 6.83, "–  No cart reaches 60%", color=GRAY, size=7.3)
    save(fig, "procurement")


def main() -> None:
    FIGURES.mkdir(parents=True, exist_ok=True)
    mpl.rcParams.update(
        {
            "font.family": "DejaVu Sans",
            "font.size": 7.6,
            "axes.labelsize": 8,
            "text.color": INK,
            "axes.labelcolor": INK,
            "xtick.color": INK,
            "ytick.color": INK,
            "xtick.labelsize": 7.5,
            "ytick.labelsize": 7.5,
            "pdf.fonttype": 42,
            "ps.fonttype": 42,
            "text.parse_math": False,
            "lines.solid_capstyle": "round",
            "path.simplify": False,
        }
    )
    renewal()
    procurement()


if __name__ == "__main__":
    main()
