# /// script
# requires-python = ">=3.14"
# dependencies = ["matplotlib==3.10.8"]
# ///
"""Print-scale vector figures for the decision comparison and complementary meters."""

from __future__ import annotations

import csv
import json
from collections.abc import Iterator
from math import isclose
from pathlib import Path
from typing import Literal

import matplotlib as mpl
import matplotlib.pyplot as plt
import numpy as np
from matplotlib.axes import Axes
from matplotlib.figure import Figure
from matplotlib.patches import Polygon, Rectangle
from numpy.typing import NDArray

PAPER: Path = Path(__file__).resolve().parents[1]
OUT: Path = PAPER / "figures"
INK: str = "#162F38"
MUTED: str = "#4C626A"
GRID: str = "#D8E0E2"
PALE: str = "#EBF0F1"
TEAL: str = "#00796F"
BLUE: str = "#344F89"
ORANGE: str = "#BB531D"
PLUM: str = "#804372"
type Record = dict[str, str]
type Vector = NDArray[np.float64]
type Align = Literal["left", "center", "right"]


def read(name: str) -> Iterator[Record]:
    with (PAPER / "data" / f"{name}.csv").open(encoding="utf-8-sig", newline="") as src:
        yield from csv.DictReader(src)


def save(fig: Figure, name: str) -> None:
    fig.savefig(
        OUT / f"{name}.pdf",
        metadata={"Title": name, "CreationDate": None, "Creator": "Matplotlib"},
    )
    plt.close(fig)


def measure() -> None:
    """Compare the same three actual purchases without mixing their units."""
    example: Record = next(
        r
        for r in read("commitment")
        if r["panel"] == "terminal" and int(r["budget"]) == 40
    )
    cases: tuple[str, ...] = ("spi", "quality", "uniform")
    labels: list[str] = []
    for case in cases:
        contract: list[str] = json.loads(example[f"{case}_plans"])
        labels.append(
            " + ".join(
                k.replace("Command Code GOAT", "GOAT").replace("OpenCode Go", "Go")
                if case == "uniform"
                else k
                for k in contract
            )
        )
    cols: tuple[tuple[str, str, float, str, str], ...] = (
        ("I", "Integrated value", 120, ORANGE, "SPI per week"),
        ("F600", "60% target", 80, TEAL, "passes per week"),
        ("rho", "All targets", 1, BLUE, "minimum retained"),
    )
    fig: Figure = plt.figure(figsize=(7, 1.30))
    ax: Axes = fig.add_axes((0, 0, 1, 1))
    ax.set(xlim=(0, 504), ylim=(0, 93.6))
    ax.axis("off")

    def label(
        x: float,
        y: float,
        s: str,
        size: float = 8,
        ink: str = INK,
        align: Align = "left",
        bold: bool = False,
    ) -> None:
        ax.text(
            x,
            y,
            s,
            ha=align,
            va="center",
            color=ink,
            fontsize=size,
            weight="bold" if bold else "normal",
        )

    label(0, 86, "One recurring purchase", 8.7, bold=True)
    label(0, 75, "USD 40 per month  /  terminal tasks", 7.5, MUTED)
    for i, name in enumerate(labels):
        y: float = 54 - i * 21.5
        label(0, y, name, 8.05)
    ax.plot([0, 503], [65.1, 65.1], color=INK, lw=0.7)
    for j, (key, title, limit, tint, unit) in enumerate(cols):
        x: float = 175 + j * 112.5
        label(x, 86, title, 8.7, tint, bold=True)
        label(x, 75, unit, 7.5, MUTED)
        metrics: list[float] = [float(example[f"{case}_{key}"]) for case in cases]
        assert metrics[j] == max(metrics) and max(metrics) <= limit
        for i, v in enumerate(metrics):
            y = 54 - i * 21.5
            width: float = 65
            ax.add_patch(
                Rectangle((x, y - 3.4), width, 6.8, facecolor=PALE, edgecolor="none")
            )
            ax.add_patch(
                Rectangle(
                    (x, y - 3.4),
                    width * v / limit,
                    6.8,
                    facecolor=tint if i == j else "#8DA4AE",
                    edgecolor="none",
                )
            )
            number: str = (
                f"{v:.2f}"
                if key != "rho"
                else (f"{v:.3%}" if v < 0.001 else f"{v:.1%}")
            )
            label(x + 102, y, number, 8.1, tint if i == j else INK, "right", i == j)
    ax.plot([0, 503], [0.8, 0.8], color=INK, lw=0.65)
    save(fig, "decisions")


def meters() -> None:
    """The resource polygon uses seconds and USD per start on the same trials."""
    k: dict[str, float] = {
        r["measure"]: float(r["sample"]) for r in read("practice-hours")
    }
    x: float = k["fixed_mix"] * (1 - k["fixed_astra_job_share"])
    y: float = k["fixed_mix"] * k["fixed_astra_job_share"]
    xcash: float = 10 / k["sol_usd"]
    ycash: float = 10 / k["astra_usd"]
    xclock: float = 3600 / k["sol_seconds"]
    yclock: float = 3600 / k["astra_seconds"]
    assert isclose(x / xcash + y / ycash, 1) and isclose(x / xclock + y / yclock, 1)
    fig, ax = plt.subplots(figsize=(3.33, 2.14))
    fig.subplots_adjust(left=0.16, right=0.975, bottom=0.22, top=0.96)
    ax.set(
        xlim=(-1, 44.5),
        ylim=(-1.5, 36.8),
        xticks=[0, 10, 20, 30, 40],
        yticks=[0, 10, 20, 30],
    )
    ax.set_axisbelow(True)
    ax.grid(color=GRID, linewidth=0.4)
    ax.spines[["top", "right"]].set_visible(False)
    ax.spines[["left", "bottom"]].set_linewidth(0.5)
    ax.tick_params(length=2.5, width=0.5, pad=2)
    ax.set_xlabel("Sol Low starts per hour", labelpad=2)
    ax.set_ylabel("Astra Low starts per hour", labelpad=2)
    ax.add_patch(
        Polygon(
            [(0, 0), (xclock, 0), (x, y), (0, ycash)],
            facecolor="#CCE7DF",
            edgecolor="none",
        )
    )
    ax.plot([0, xcash], [ycash, 0], lw=1.4, color=ORANGE)
    ax.plot([0, xclock], [yclock, 0], lw=1.4, color=BLUE)
    total: float = x + y
    ax.plot([0, total], [total, 0], color=INK, lw=1.0, ls=(0, (3, 2)))
    ax.plot([0, xclock], [ycash, 0], "o", ms=4, color=INK, clip_on=False)
    ax.plot([x], [y], marker="o", ms=6, color=TEAL, mec="white", mew=0.7, zorder=4)
    ax.text(4.6, 32.3, "One serial hour", fontsize=7.6, va="center", color=BLUE)
    ax.text(29.4, 8.7, "$10 budget", fontsize=7.6, va="center", color=ORANGE)
    ax.text(1.7, 14.7, f"{ycash:.2f}", fontsize=7.1, va="center", color=INK)
    ax.text(xclock - 3.3, 2.1, f"{xclock:.2f}", fontsize=7.1, ha="right", color=INK)
    ax.annotate(
        f"Mix: {total:.2f}",
        (x + 0.5, y + 0.5),
        xytext=(20.0, 22.0),
        fontsize=8.15,
        weight="bold",
        color=TEAL,
        arrowprops={"arrowstyle": "-", "lw": 0.8, "color": TEAL},
    )
    ax.text(2.4, 6.0, "Feasible", fontsize=7.4, color=TEAL)
    save(fig, "meters")


def certificate() -> None:
    """Draw the price and quality ratios of the fixed uniform purchase.

    The upper endpoints of the fixed inverse segments suffice to evaluate
    the best exposed line. Evaluate each quality segment separately to
    preserve jumps at the right side of an attainable peak.
    """
    info: Record = next(
        r for r in read("commitment") if r["case_id"] == "terminal-usd-40"
    )
    path: Path = PAPER.parent / "results/portfolio/quality.csv"
    with path.open(encoding="utf-8-sig", newline="") as src:
        market: list[Record] = [
            r
            for r in csv.DictReader(src)
            if r["panel"] == "terminal" and r["budget"] == "40"
        ]
    chosen: list[Record] = [
        r for r in read("commitment-cover") if r["policy"] == "uniform"
    ]
    t: float = float(info["uniform_t"])
    q: float = float(info["uniform_q"])
    rho: float = 100 * float(info["uniform_rho"])
    peak: float = float(info["peak_q"])

    def support(rows: list[Record], pressure: Vector) -> Vector:
        return np.maximum.reduce(
            [(float(row["q_hi"]) - pressure) / float(row["d_hi"]) for row in rows]
        )

    def debit(row: Record, p: Vector) -> Vector:
        return np.interp(
            p,
            [float(row["q_lo"]), float(row["q_hi"])],
            [float(row["d_lo"]), float(row["d_hi"])],
        )

    fig, ax = plt.subplots(figsize=(3.33, 2.0))
    fig.subplots_adjust(left=0.151, right=0.976, bottom=0.218, top=0.835)
    ax.set(
        xlim=(0, 70),
        ylim=(60, 102),
        xticks=[0, 10, 20, 30, 40, 50, 60, 70],
        yticks=[70, 80, 90, 100],
    )
    ax.spines[["top", "right"]].set_visible(False)
    ax.spines[["left", "bottom"]].set_linewidth(0.5)
    ax.grid(axis="y", color=GRID, linewidth=0.45)
    ax.tick_params(length=2.3, width=0.45, pad=2)
    ax.set_xlabel(r"Admission price $t$ or quality floor $q$ (%)", labelpad=1.5)
    ax.set_ylabel("Value retained (%)", labelpad=3)
    grid: Vector = np.sort(np.append(np.linspace(0, peak - 1e-8, 2500), t))
    ratio: Vector = 100 * support(chosen, grid) / support(market, grid)
    assert isclose(float(ratio.min()), rho, abs_tol=1e-7)
    ax.plot(100 * grid, ratio, color=BLUE, lw=1.55, label=r"Surplus $U_C/U_b^*$")
    first: bool = True
    min_seen: float = 100.0
    for candidate in chosen:
        for rival in market:
            low: float = max(float(r["q_lo"]) for r in (candidate, rival))
            high: float = min(float(r["q_hi"]) for r in (candidate, rival))
            if high <= low:
                continue
            p: Vector = np.linspace(max(low, 1e-10), high, 201)
            retained: Vector = 100 * debit(rival, p) / debit(candidate, p)
            min_seen = min(min_seen, float(retained.min()))
            ax.plot(
                100 * p,
                retained,
                color=TEAL,
                lw=1.45,
                ls=(0, (3, 1.35)),
                label=r"Passes $F_C/F_b^{\rm fix}$" if first else None,
            )
            first = False
    assert isclose(min_seen, rho, abs_tol=1e-7)
    ax.axhline(rho, color=MUTED, lw=0.75, ls=(0, (2, 2)), zorder=1)
    ax.text(
        2, rho + 1.6, f"Guarantee: {rho:.1f}%", color=INK, fontsize=7.6, weight="bold"
    )
    for value, shape, hue, variable in ((t, "o", BLUE, "t"), (q, "s", TEAL, "q")):
        ax.plot(
            100 * value, rho, marker=shape, ms=4.8, color=hue, mec="white", mew=0.55
        )
        ax.annotate(
            "$" + variable + "$",
            (100 * value, rho),
            xytext=(100 * value + (0.25 if variable == "t" else -4), rho + 4.2),
            color=hue,
            fontsize=8.5,
            ha="center",
        )
    ax.legend(
        loc="lower center",
        bbox_to_anchor=(0.50, 1.004),
        frameon=False,
        ncol=2,
        handlelength=1.5,
        handletextpad=0.45,
        columnspacing=1.2,
        borderaxespad=0,
        fontsize=7.25,
    )
    save(fig, "certificate")


def main() -> None:
    mpl.rcParams.update(
        {
            "pdf.fonttype": 42,
            "font.family": "DejaVu Sans",
            "text.color": INK,
            "axes.labelcolor": INK,
            "axes.edgecolor": INK,
            "axes.labelsize": 8.0,
            "xtick.labelsize": 7.25,
            "ytick.labelsize": 7.25,
            "xtick.color": INK,
            "ytick.color": INK,
        }
    )
    OUT.mkdir(exist_ok=True, parents=True)
    measure()
    meters()
    certificate()


if __name__ == "__main__":
    main()
