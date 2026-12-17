# /// script
# requires-python = ">=3.14"
# dependencies = ["matplotlib==3.10.8", "numpy==2.5.5"]
# ///
"""Connect the two area integrals to purchases with equal peak quality."""

from __future__ import annotations

import csv
import json
from itertools import pairwise
from math import fsum, isclose, log
from pathlib import Path

import matplotlib as mpl
import numpy as np
from geometry_figures import (
    BLUE,
    GRAY,
    GRID,
    INK,
    ORANGE,
    OUT,
    PLUM,
    ROUTES,
    SPI,
    SWITCH,
    TEAL,
    WIDTH,
    save,
)
from matplotlib.axes import Axes
from matplotlib.figure import Figure
from numpy.typing import NDArray

PAPER: Path = Path(__file__).resolve().parents[1]
type Vector = NDArray[np.float64]
type Record = dict[str, str]
type Knots = list[tuple[float, float]]


def floor_rate(knots: Knots, floor: Vector) -> Vector:
    """Interpolate minimum debit first. Below the first knot use the plateau."""
    prices: Vector = np.array([d for d, _ in knots])
    quality: Vector = np.array([p for _, p in knots])
    q: Vector = np.maximum(quality[0], floor)
    return q / np.interp(q, quality, prices, right=np.inf)


def start(axis: Axes, title: str, bottom: str, conclusion: str) -> None:
    axis.set_title(title, fontsize=8.65, loc="left", weight="bold", pad=10)
    axis.tick_params(length=2.2, width=0.6, color=GRAY, pad=2)
    for side in ("bottom", "left"):
        axis.spines[side].set_linewidth(0.65)
        axis.spines[side].set_color(GRAY)
    axis.set_xlabel(bottom, labelpad=2)
    axis.annotate(
        conclusion,
        (0.5, 0),
        xycoords="axes fraction",
        xytext=(0, -35),
        textcoords="offset points",
        fontsize=8.1,
        ha="center",
        color=PLUM,
        weight="bold",
        annotation_clip=False,
    )


def teaching(axis: Axes) -> None:
    knots: Knots = [(r.debit, r.rate) for r in ROUTES]
    points: Vector = np.unique(
        np.r_[np.linspace(0, SWITCH[-1], 320), [p for _, p in knots], SWITCH]
    )
    rate: Vector = floor_rate(knots, points)
    # Duplicate ordinate changes at supporting prices to draw true vertical
    # jumps, leaving no triangular interpolation across a discontinuity.
    jumps: Vector = np.repeat(points, 2)[1:-1]
    pooled: Vector = np.repeat(rate, 2)[1:-1]
    index: NDArray[np.intp] = np.searchsorted(SWITCH[1:], points[1:])
    admitted: Vector = np.repeat(np.array([r.passes for r in ROUTES])[index], 2)
    excess: float = fsum(
        SWITCH[i]
        * (low.passes - SWITCH[i] * low.volume)
        * log(low.volume / high.volume)
        for i, (low, high) in enumerate(pairwise(ROUTES), 1)
    )
    assert isclose(float(np.trapezoid(admitted, jumps)), SPI)
    start(
        axis,
        "(a)  Two ways to admit",
        "Price or floor (%)",
        rf"$I={SPI:g}$   $\rightarrow$   $A_{{\rm pool}}={SPI + excess:.2f}$",
    )
    axis.set(xlim=(0, 80), ylim=(0, 47))
    axis.set_xticks([0, 20, 40, 60, 80])
    axis.set_yticks([0, 10, 20, 30, 40])
    axis.fill_between(jumps * 100, 0, admitted, color="#DFE6F3")
    axis.fill_between(jumps * 100, admitted, pooled, color="#F6D4B5")
    axis.plot(jumps * 100, admitted, lw=1.35, color=BLUE, linestyle=(0, (3, 1.7)))
    axis.plot(jumps * 100, pooled, lw=1.55, color=TEAL)
    axis.text(0.5, 42.8, "Pooled passes", color=TEAL, weight="bold", fontsize=7.6)
    axis.text(3, 10, "Passes at the\nmatching price", color=BLUE, fontsize=7.5)
    axis.text(
        55,
        28.7,
        f"+{100 * excess / SPI:.1f}%",
        color="#813606",
        ha="center",
        weight="bold",
        fontsize=7.5,
    )


def disk(axis: Axes, rows: list[Record]) -> None:
    shapes: dict[str, Record] = {row["shape_id"]: row for row in rows}
    pairs: set[tuple[float, float]] = {
        (round(float(r["best_over_I"]), 12), round(float(r["premium"]), 12))
        for r in shapes.values()
    }
    start(
        axis,
        "(b)  A sharp trade-off",
        r"Best point, $H/I$ (%)",
        f"{len(shapes):,} frontier shapes",
    )
    axis.set(xlim=(0, 100), ylim=(0, 100), aspect="equal")
    axis.set_xticks([0, 25, 50, 75, 100])
    axis.set_yticks([0, 25, 50, 75, 100])
    theta: Vector = np.linspace(0, np.pi / 2, 201)
    axis.fill_between(100 * np.cos(theta), 0, 100 * np.sin(theta), color="#F0F5F6")
    axis.plot(
        100 * np.cos(theta), 100 * np.sin(theta), color=BLUE, lw=1.3, clip_on=False
    )
    coords: Vector = 100 * np.array(sorted(pairs))
    axis.scatter(
        coords[:, 0],
        coords[:, 1],
        s=3.0,
        c=TEAL,
        linewidths=0,
        clip_on=False,
        alpha=0.44,
    )
    x, y = max(pairs, key=lambda pt: pt[1])
    axis.scatter([x * 100], [y * 100], s=15, color=ORANGE, marker="D", zorder=5)
    axis.annotate(
        f"{y:.1%}",
        xy=(x * 100, y * 100),
        xytext=(6, 48),
        fontsize=7.5,
        color=ORANGE,
        weight="bold",
        arrowprops={"arrowstyle": "-", "color": ORANGE, "lw": 0.75},
    )
    axis.text(7, 76, "Pooling", fontsize=7.5, color=BLUE)
    axis.text(7, 65, "premium (%)", fontsize=7.5, color=BLUE)


def documents(axis: Axes, rows: list[Record]) -> None:
    plans: dict[str, Record] = {
        r["plan"]: r
        for r in rows
        if r["scope"] == "plan"
        and r["panel"] == "documents"
        and r["channel"] == "subscription"
        and r["currency"] == "USD"
        and float(r["monthly_fee"]) == 20
    }
    plus: Record = plans["ChatGPT Plus"]
    command: Record = plans["Command Code Pro"]
    left: Knots = json.loads(plus["knots"])
    right: Knots = json.loads(command["knots"])
    knots: list[float] = sorted({0.0, *(p for _, p in left + right)})
    assert left[-1][1] == right[-1][1]
    q: Vector = np.unique(
        np.concatenate([np.linspace(a, b, 61) for a, b in pairwise(knots)])
    )
    delta: Vector = floor_rate(left, q) - floor_rate(right, q)
    diff: float = float(plus["A"]) - float(command["A"])
    assert diff > 0 and float(plus["I"]) < float(command["I"])
    start(
        axis,
        r"(c)  GDP.pdf, \$20/month",
        "Required pass rate (%)",
        f"Area difference: {diff:+.2f}",
    )
    axis.set(xlim=(0, 34), ylim=(-100, 56))
    axis.set_xticks([0, 10, 20, 30])
    axis.set_yticks([-80, -40, 0, 40])
    axis.grid(axis="y", color=GRID, lw=0.45)
    axis.set_axisbelow(True)
    for positive, color in [(True, TEAL), (False, PLUM)]:
        axis.fill_between(
            100 * q,
            0,
            delta,
            where=(delta > 0) == positive,
            interpolate=True,
            color=color,
            alpha=0.28,
            lw=0,
        )
    axis.axhline(0, lw=0.6, color=GRAY)
    axis.plot(100 * q, delta, color=INK, lw=1.1)
    axis.text(1, 31, "Plus ahead", color=TEAL, weight="bold", fontsize=7.5)
    axis.text(
        1,
        -60,
        "Command\nCode Pro ahead",
        color=PLUM,
        weight="bold",
        linespacing=1.2,
        fontsize=7.4,
    )
    axis.text(1, -21, "Passes/week", color=INK, fontsize=7.5)


def main() -> None:
    with (PAPER / "data/pooling.csv").open(
        "r", encoding="utf-8-sig", newline=""
    ) as src:
        rows: list[Record] = [row for row in csv.DictReader(src) if row["premium"]]
    mpl.rcParams.update(
        {
            "pdf.fonttype": 42,
            "font.family": "DejaVu Sans",
            "mathtext.fontset": "dejavusans",
            "font.size": 8,
            "axes.labelsize": 8,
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
    height: float = 2.45
    fig: Figure = Figure(figsize=(WIDTH, height))
    left: Axes = fig.add_axes(
        (0.27 / WIDTH, 0.59 / height, 2.03 / WIDTH, 1.52 / height)
    )
    middle: Axes = fig.add_axes(
        (2.88 / WIDTH, 0.59 / height, 1.52 / WIDTH, 1.52 / height)
    )
    right: Axes = fig.add_axes(
        (4.98 / WIDTH, 0.59 / height, 1.97 / WIDTH, 1.52 / height)
    )
    teaching(left)
    disk(middle, rows)
    documents(right, rows)
    OUT.mkdir(exist_ok=True, parents=True)
    save(fig, "pooling")


if __name__ == "__main__":
    main()
