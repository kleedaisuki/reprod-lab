# /// script
# requires-python = ">=3.14"
# dependencies = ["matplotlib==3.11.2", "numpy==2.5.5"]
# ///
"""Trace the same models through three workloads on a common ordinal scale."""

from __future__ import annotations

import csv
from collections import defaultdict
from collections.abc import Iterator
from itertools import combinations, pairwise
from pathlib import Path
from typing import Literal

import matplotlib as mpl
import matplotlib.pyplot as plt
from matplotlib.axes import Axes
from matplotlib.figure import Figure
from matplotlib.patches import Rectangle

PAPER: Path = Path(__file__).resolve().parents[1]
TABLES: Path = PAPER.parent / "results/properties"
PANELS: tuple[str, ...] = ("terminal", "science", "documents")
NAMES: tuple[str, ...] = ("Terminal", "Science", "Documents")
INK: str = "#162F38"
GRAY: str = "#60737C"
PLUM: str = "#804372"
THIN: str = "#9FAFB5"
RULE: str = "#D8E0E2"
WIDTH: float = 504
HEIGHT: float = 205.2
CENTER: float = WIDTH / 2
PINS: tuple[float, ...] = (89.0, CENTER, WIDTH - 89.0)
type Row = dict[str, str]
type Records = dict[str, dict[str, Row]]
type Style = tuple[str, str, str]
type HAlign = Literal["left", "center", "right"]
STYLES: tuple[Style, ...] = (
    ("#00796F", "o", "-"),
    ("#C45D22", "D", "--"),
    ("#344F89", "s", "-."),
)


def selected(table: str) -> Iterator[Row]:
    with (TABLES / f"{table}.csv").open(encoding="utf-8-sig", newline="") as stream:
        for record in csv.DictReader(stream):
            if (record["channel"], record["block"], record["scope"]) == (
                "api",
                "domains",
                "menu",
            ):
                yield record


def label(
    ax: Axes,
    x: float,
    y: float,
    s: str,
    size: float,
    ink: str = INK,
    align: HAlign = "center",
    *,
    bold: bool = False,
) -> None:
    ax.text(
        x,
        y,
        s,
        ha=align,
        va="center",
        fontsize=size,
        color=ink,
        fontweight="bold" if bold else "normal",
        zorder=8,
    )


def compare(ax: Axes, x: float, summary: Row, records: Records) -> None:
    first: str = summary["panel_a"]
    last: str = summary["panel_b"]
    # Reconstruct the reversals depicted by the lines. A price shock can
    # shrink the numerator by 1/1.1 and stretch the denominator by 1/0.9.
    flips: int = 0
    strong: int = 0
    for a, b in combinations(records.values(), 2):
        x1, x2 = (float(a[t]["spi"]) for t in (first, last))
        y1, y2 = (float(b[t]["spi"]) for t in (first, last))
        if (x1 - y1) * (x2 - y2) < 0:
            flips += 1
            if 9 * max(x1, y1) > 11 * min(x1, y1) and 9 * max(x2, y2) > 11 * min(
                x2, y2
            ):
                strong += 1
    if (flips, strong) != (int(summary["flips"]), int(summary["robust_flips"])):
        raise ValueError(
            f"{first} to {last}: displayed and calculated reversals differ"
        )
    total: int = int(summary["pairs"])
    length: float = 108
    label(ax, x, 6.6, f"{flips} reversals, {strong} robust", 7.5)
    for count, color in ((total, RULE), (flips, THIN), (strong, PLUM)):
        ax.add_patch(
            Rectangle(
                (x - length / 2, 13),
                length * count / total,
                3.8,
                facecolor=color,
                edgecolor="none",
            )
        )


def draw(ax: Axes, records: Records) -> None:
    # Each endpoint has a unique rank. The middle axis keeps both adjacent
    # comparisons aligned at the same model without hiding a line crossing.
    n: int = len(records)
    pitch: float = (HEIGHT - 31) / (n - 1)

    def y(rank: int) -> float:
        return 25.5 + (rank - 1) * pitch

    standout: dict[str, Style] = {}
    for panel, title, pin, style in zip(PANELS, NAMES, PINS, STYLES, strict=True):
        order: list[str] = sorted(
            records, key=lambda m: float(records[m][panel]["rank"])
        )
        if any(float(records[m][panel]["rank"]) != j for j, m in enumerate(order, 1)):
            raise ValueError(f"{panel}: draw a shared midpoint for tied ranks")
        standout[order[0]] = style
        label(ax, pin, 10.0, title, 9, bold=True)
    for ix, key in enumerate(pairwise(PANELS)):
        summary: Row = next(
            r for r in selected("balanced") if (r["panel_a"], r["panel_b"]) == key
        )
        compare(ax, (PINS[ix] + PINS[ix + 1]) / 2, summary, records)
    ax.plot([2, WIDTH - 2], [19.9, 19.9], color=RULE, lw=0.6)
    for rank in range(1, n + 1):
        for x in (CENTER, 7, WIDTH - 7):
            label(ax, x, y(rank), str(rank), 7.1, GRAY)
        if rank % 5 == 0 and rank < n:
            ax.plot(
                [2, WIDTH - 2], [y(rank) + pitch / 2] * 2, color=RULE, lw=0.43, zorder=0
            )
    for model in sorted(records, key=lambda name: name in standout):
        focus: bool = model in standout
        color, marker, line = standout.get(model, (THIN, "o", "-"))
        levels: list[float] = [y(int(float(records[model][k]["rank"]))) for k in PANELS]
        for x0, x1, y0, y1 in (
            (PINS[0], CENTER - 9, levels[0], levels[1]),
            (CENTER + 9, PINS[2], levels[1], levels[2]),
        ):
            if focus:
                ax.plot([x0, x1], [y0, y1], lw=3.0, color="white", zorder=3)
            ax.plot(
                [x0, x1],
                [y0, y1],
                lw=1.47 if focus else 0.72,
                color=color,
                linestyle=line,
                solid_capstyle="round",
                zorder=4 if focus else 1,
            )
            ax.plot(
                [x0, x1],
                [y0, y1],
                marker=marker,
                ms=4.2 if focus else 2.7,
                markeredgewidth=0,
                linestyle="none",
                color=color if focus else GRAY,
                zorder=5,
            )
        text_color: str = color if focus else INK
        label(ax, PINS[0] - 5.0, levels[0], model, 7.3, text_color, "right", bold=focus)
        label(ax, PINS[2] + 5.0, levels[2], model, 7.3, text_color, "left", bold=focus)


def main() -> None:
    records: Records = defaultdict(dict)
    for row in selected("profiles"):
        records[row["model"]][row["panel"]] = row
    output: Path = PAPER / "figures/transfer.pdf"
    output.parent.mkdir(exist_ok=True, parents=True)
    with mpl.rc_context(
        {"pdf.fonttype": 42, "font.family": "DejaVu Sans", "pdf.compression": 9}
    ):
        fig: Figure = plt.figure(figsize=(WIDTH / 72, HEIGHT / 72))
        ax: Axes = fig.add_axes((0, 0, 1, 1))
        ax.set_xlim(0, WIDTH)
        ax.set_ylim(HEIGHT, 0)
        ax.set_axis_off()
        draw(ax, records)
        fig.savefig(
            output,
            metadata={
                "Title": "Model SPI ranks across three workloads",
                "CreationDate": None,
                "Creator": "Matplotlib",
            },
        )
        plt.close(fig)


if __name__ == "__main__":
    main()
