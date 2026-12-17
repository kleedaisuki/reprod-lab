# /// script
# requires-python = ">=3.14"
# dependencies = ["matplotlib==3.11.2", "numpy==2.5.5"]
# ///
"""Show finite-horizon purchase and dispatch choices at a pooled 67% floor."""

from __future__ import annotations

import csv
from pathlib import Path

import matplotlib as mpl
import matplotlib.pyplot as plt
import numpy as np
from matplotlib.axes import Axes
from matplotlib.figure import Figure
from matplotlib.patches import Rectangle
from numpy.typing import NDArray

ROOT: Path = Path(__file__).resolve().parents[1]
OUT: Path = ROOT / "figures" / "finite-horizon.pdf"
TEAL: str = "#00796F"
INDIGO: str = "#344F89"
ORANGE: str = "#C45D22"
PLUM: str = "#804372"
INK: str = "#162F38"
GRAY: str = "#60737C"
LINE: str = "#D8E0E2"
type Vector = NDArray[np.float64]
type Row = dict[str, str]


def main() -> None:
    with (ROOT / "data" / "finite-cycles.csv").open(
        encoding="utf-8-sig", newline=""
    ) as stream:
        rows: list[Row] = [r for r in csv.DictReader(stream) if int(r["cycles"]) <= 24]

    def values(field: str) -> Vector:
        return np.array([float(r[field]) for r in rows])

    cycles: Vector = values("cycles")
    optimal: Vector = values("optimum")
    prefix: Vector = values("prefix_policy")
    rounded: Vector = values("two_ray_policy")
    residual: Vector = values("dispatch_gain_over_rays")
    limit: float = float(rows[0]["rotation_limit"])
    assert np.array_equal(cycles, np.arange(1, 25))
    assert np.allclose(optimal - rounded, residual)
    assert np.allclose(optimal[2], optimal[11]) and np.allclose(prefix[2], prefix[11])
    assert np.all(values("rotation_limit") == limit)
    assert np.all((values("monthly_budget") == 20) & (values("floor") == 0.67))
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
        }
    )
    width: float = 240
    height: float = 156
    fig: Figure = plt.figure(figsize=(width / 72, height / 72), facecolor="white")
    ax: Axes = fig.add_axes((33 / width, 66 / height, 200 / width, 70 / height))
    gap: Axes = fig.add_axes(
        (33 / width, 26 / height, 200 / width, 31 / height), sharex=ax
    )
    for panel in [ax, gap]:
        panel.spines[["top", "right", "left"]].set_visible(False)
        panel.spines["bottom"].set_color(GRAY)
        panel.spines["bottom"].set_linewidth(0.5)
        panel.tick_params(axis="both", width=0.5, color=GRAY, length=2.2, pad=2)
        panel.tick_params(axis="y", length=0, pad=3)
        panel.set_axisbelow(True)
        panel.grid(axis="y", color=LINE, linewidth=0.55)
        panel.set_xlim(0.4, 24.6)
        panel.set_xticks([1, 2, 3, 6, 9, 12, 15, 18, 21, 24])
    ax.tick_params(axis="x", labelbottom=False)
    ax.set_ylim(3.0, 11.1)
    ax.set_yticks([4.0, 6.0, 8.0, 10.0])
    ax.set_ylabel("Successes/week", labelpad=3.0)
    ax.plot(
        cycles,
        optimal,
        marker="o",
        ms=3,
        mew=0,
        color=TEAL,
        lw=1.2,
        label="Exact optimum",
        zorder=4,
    )
    ax.plot(
        cycles,
        prefix,
        marker="s",
        mfc="white",
        mec=ORANGE,
        mew=0.8,
        ms=4.5,
        color=ORANGE,
        ls=(0, (3, 1.8)),
        lw=1,
        label="Prefix rule",
        zorder=3,
    )
    ax.axhline(limit, color=INDIGO, ls=(0, (4, 2)), lw=1, label=f"Limit {limit:.3f}")
    fig.legend(
        loc="upper center",
        bbox_to_anchor=(0.50, 1.006),
        frameon=False,
        handlelength=1.6,
        handletextpad=0.45,
        columnspacing=0.9,
        ncol=3,
        fontsize=7.4,
    )
    # At horizons 3 and 12 the policy markers almost coincide. Preserve
    # the numerical difference without stretching a narrow part of the axis.
    ax.add_patch(
        Rectangle((7.55, 3.10), 16.7, 4.30, facecolor="white", edgecolor="none")
    )
    for x, label, color in [
        (12.2, "Cycles", INK),
        (17.65, "Exact", TEAL),
        (23.1, "Prefix", ORANGE),
    ]:
        ax.text(
            x,
            6.86,
            label,
            color=color,
            va="center",
            ha="right",
            weight="bold",
            fontsize=7.4,
        )
    for i, period in enumerate(("1", "2", "3 and 12")):
        y: float = 5.75 - i * 1.04
        ax.text(12.2, y, period, ha="right", va="center", fontsize=7.4)
        ax.text(17.65, y, f"{optimal[i]:.3f}", ha="right", va="center", fontsize=7.4)
        ax.text(23.1, y, f"{prefix[i]:.3f}", ha="right", va="center", fontsize=7.4)

    # The two-sided rounding rule is visually indistinguishable from the
    # exact optimum at many horizons. Show its residual in the same units.
    gap.bar(cycles, residual, color=PLUM, width=0.60)
    gap.set_ylim(0, 0.27)
    gap.set_yticks([0, 0.1, 0.2])
    gap.set_yticklabels(["0", ".10", ".20"])
    gap.set_ylabel("Gain", labelpad=3.0)
    gap.set_xlabel("Number of billing cycles", labelpad=2.5)
    gap.text(
        3,
        0.19,
        "Exact gain over two-sided rounding",
        color=PLUM,
        va="center",
        fontsize=7.5,
        bbox={"facecolor": "white", "edgecolor": "none", "pad": 1.0},
    )
    fig.align_ylabels([ax, gap])
    OUT.parent.mkdir(exist_ok=True, parents=True)
    fig.savefig(OUT, backend="pdf", metadata={"CreationDate": None})
    plt.close(fig)


if __name__ == "__main__":
    main()
