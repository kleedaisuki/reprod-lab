# /// script
# requires-python = ">=3.14"
# dependencies = ["matplotlib==3.11.2", "numpy==2.5.5"]
# ///
"""Render the paper figures from the frozen numeric outputs."""

from __future__ import annotations

import csv
import json
from collections.abc import Iterator
from pathlib import Path

import matplotlib as mpl
import matplotlib.pyplot as plt
import numpy as np
from matplotlib.axes import Axes
from matplotlib.figure import Figure
from matplotlib.lines import Line2D
from numpy.typing import NDArray

ROOT: Path = Path(__file__).resolve().parents[2]
OUT: Path = ROOT / "results"
INK: str = "#142f41"
TEXT: str = "#456175"
JADE: str = "#00766F"
ORANGE: str = "#C0581A"
PURPLE: str = "#7655AF"
BLUE: str = "#2D6BB6"
PLANS: dict[str, str] = {
    "ChatGPT Plus": JADE,
    "Claude Pro": ORANGE,
    "Google AI Pro": BLUE,
    "OpenCode Go": PURPLE,
}
type Vector = NDArray[np.float64]
type Row = dict[str, str]


def read(name: str) -> Iterator[Row]:
    topic: str = "saturation" if name.startswith("saturat") else "workload"
    with (OUT / "baseline" / topic / f"{name}.csv").open(
        encoding="utf-8-sig", newline=""
    ) as stream:
        yield from csv.DictReader(stream)


def canvas(title: str, subtitle: str) -> tuple[Figure, Axes, Axes]:
    fig: Figure = plt.figure(figsize=(13, 6.6), dpi=160, facecolor="white")
    fig.text(0.068, 0.92, title, fontsize=19, weight="bold", color=INK)
    fig.text(0.068, 0.866, subtitle, fontsize=11.4, color=TEXT)
    left: Axes = fig.add_axes((0.075, 0.202, 0.398, 0.533))
    right: Axes = fig.add_axes((0.56, 0.202, 0.394, 0.533))
    for plot in (left, right):
        plot.spines[["top", "right", "left"]].set_visible(False)
        plot.spines["bottom"].set_color("#BDCED5")
        plot.tick_params(length=0, pad=7, labelcolor=TEXT, labelsize=10)
        plot.grid(axis="y", color="#E1E9EB", linewidth=0.7)
        plot.set_axisbelow(True)
    return fig, left, right


def finish(fig: Figure, name: str, foot: str) -> None:
    fig.text(0.068, 0.05, foot, fontsize=9.6, color=TEXT, va="center")
    (OUT / "baseline/figures").mkdir(exist_ok=True)
    fig.savefig(OUT / "baseline/figures" / f"{name}.png", dpi=160)
    plt.close(fig)


def frontiers() -> None:
    fig, ax, bx = canvas(
        "Two questions for a subscription",
        "Same 66 Terminal-Bench 4.1 tasks, AA mini-swe-agent. One attempt per job; quota is the only resource constraint.",
    )
    knots: list[Row] = [r for r in read("knots") if r["panel"] == "terminal"]
    for title, plot in zip(
        (
            "A    Minimum pass rate among admitted jobs",
            "B    Number of distinct jobs arriving that week",
        ),
        (ax, bx),
        strict=True,
    ):
        plot.set_title(title, loc="left", pad=16, color=INK, fontsize=12, weight="bold")
        plot.set_ylim(0, 100)
        plot.set_ylabel(
            "Expected jobs passed per week", color=TEXT, fontsize=10, labelpad=9
        )
    for plan, color in PLANS.items():
        subset: list[Row] = [r for r in knots if r["plan"] == plan]
        p: Vector = np.array([float(r["p"]) for r in subset])
        jobs: Vector = np.array([float(r["starts"]) for r in subset])
        target: Vector = np.sort(np.r_[np.linspace(0.30, p[-1], 500), p])
        service: Vector = np.maximum(p[0], target) / np.interp(target, p, 1 / jobs)
        ax.plot(100 * target, service, lw=2.3, color=color)
        ax.plot(100 * p[-1], p[-1] * jobs[-1], "o", color=color, ms=5)
        bx.plot(
            [0, *jobs[::-1], 210],
            [0, *(p * jobs)[::-1], p[0] * jobs[0]],
            lw=2.3,
            color=color,
        )
    ax.set_xlim(30, 70)
    ax.set_xticks([30, 40, 50, 60, 70], labels=["30%", "40%", "50%", "60%", "70%"])
    ax.axvline(60, color=TEXT, lw=0.8, ls="--", zorder=0)
    bx.set_xlim(0, 200)
    bx.set_xticks([0, 20, 50, 100, 150, 200])
    bx.axvline(20, color=TEXT, lw=0.8, ls="--", zorder=0)
    fig.legend(
        [Line2D([0], [0], lw=3, color=c) for c in PLANS.values()],
        list(PLANS),
        ncol=4,
        loc="center",
        bbox_to_anchor=(0.51, 0.118),
        frameon=False,
        fontsize=10.4,
        labelcolor=INK,
    )
    finish(
        fig,
        "frontiers",
        "A: curves end at the highest observed rate. B: the best feasible policy can leave some jobs unserved.   •   Dec 17, 2026",
    )


def centroid() -> None:
    fig, ax, bx = canvas(
        "A feasible mix can be cheaper than the centroid",
        "A: fitted at the same pass rate.  B: the empirical trade-off when we select on other problems, then run on held-out tasks.",
    )
    model: str = "GPT-6.3 Astra"
    ladder: Row = next(
        r
        for r in read("ladders")
        if r["plan"] == "ChatGPT Plus"
        and r["model"] == model
        and r["panel"] == "terminal"
    )
    steps: dict[str, Row] = {
        r["effort"]: r
        for r in read("charges")
        if r["plan"] == "ChatGPT Plus"
        and r["model"] == model
        and r["panel"] == "terminal"
    }
    ax.set_title(
        "A    GPT-6.3 Astra  /  AA Terminal-Bench 4.1",
        loc="left",
        pad=16,
        color=INK,
        fontsize=12,
        weight="bold",
    )
    ax.set_ylabel("Pass rate", color=TEXT, labelpad=8)
    ax.set_xlabel("API-equivalent USD per attempt", color=TEXT, labelpad=10)
    ax.set_xlim(0, 5.9)
    ax.set_ylim(45, 71)
    ax.set_yticks(range(45, 71, 5), labels=[f"{n}%" for n in range(45, 71, 5)])
    chain: list[str] = ladder["efficient_tiers"].split("|")
    for route, color, width, ls in (
        (["low", "medium", "high", "xhigh", "max"], "#9EADB5", 1.3, "--"),
        (chain, JADE, 2.4, "-"),
    ):
        ax.plot(
            [float(steps[k]["api_usd"]) for k in route],
            [100 * float(steps[k]["p"]) for k in route],
            color=color,
            linewidth=width,
            ls=ls,
            zorder=2,
        )
    offsets: dict[str, tuple[int, int]] = {
        "low": (8, -5),
        "medium": (-58, 5),
        "high": (-6, 11),
        "xhigh": (6, 7),
        "max": (-4, 9),
    }
    for key, r in steps.items():
        x, y = float(r["api_usd"]), 100 * float(r["p"])
        ax.plot(x, y, "o", ms=6, color=JADE if key in chain else "#8397A0", zorder=4)
        ax.annotate(
            key,
            (x, y),
            xytext=offsets[key],
            textcoords="offset points",
            color=INK,
            fontsize=10,
        )
    q: float = float(ladder["success_centroid_p"])
    budget: float = float(steps["low"]["api_usd"]) * float(
        steps["low"]["starts_if_alone"]
    )
    for col, name, color, location in (
        ("success_centroid_delivered", "Centroid", ORANGE, (3.25, 56.2)),
        ("optimal_at_centroid_p", "Efficient mix", JADE, (1.10, 52.3)),
    ):
        rate: float = float(ladder[col])
        x = budget * q / rate
        ax.scatter(
            [x], [100 * q], marker="D", s=58, color=color, edgecolor="white", zorder=6
        )
        ax.annotate(
            f"{name}\n{x:.2f} USD / start",
            (x, 100 * q),
            xytext=location,
            fontsize=10.2,
            color=color,
            weight="bold",
            arrowprops={"arrowstyle": "-", "color": color, "lw": 1},
            ha="left",
        )
    ax.hlines(100 * q, 1.3, 3.8, ls=":", color=TEXT, lw=1)
    bx.set_title(
        "B    Gain vs. the same model’s rank centroid",
        loc="left",
        pad=16,
        color=INK,
        fontsize=12,
        weight="bold",
    )
    bx.set_xlabel("Change in passes per dollar", color=TEXT, labelpad=10)
    bx.set_ylabel(
        "Change in pass rate (percentage points)", color=TEXT, fontsize=9.6, labelpad=8
    )
    bx.set_xlim(-4, 41)
    bx.set_ylim(-2.2, 0.8)
    bx.set_xticks([0, 10, 20, 30, 40], labels=["0%", "+10%", "+20%", "+30%", "+40%"])
    bx.axhline(0, color=TEXT, lw=1, ls="--")
    bx.axvline(0, color=TEXT, lw=1, ls="--")
    offsets_b: dict[str, tuple[int, int]] = {
        "gpt-5.5": (-4, 28),
        "claude-opus-4.8": (6, 6),
        "GPT-6 Astra": (8, -4),
        "Claude Fable 5.1": (-51, -17),
        "Claude Opus 5": (8, -7),
    }
    for key, offset in offsets_b.items():
        results: dict[str, Row] = {
            r["policy"]: r for r in read("centroid_holdout") if r["model"] == key
        }
        gain: list[float] = [
            100 * float(results[case]["rate_gain"])
            for case in ("matched_floor", "paired_1.645")
        ]
        delta: list[float] = [
            100 * float(results[case]["delta_p"])
            for case in ("matched_floor", "paired_1.645")
        ]
        bx.plot(gain, delta, color="#ACC1BE", lw=1.5)
        bx.scatter(gain, delta, c=[ORANGE, JADE], s=42, zorder=4)
        title: str = {"gpt-5.5": "GPT-5.5 (tie)", "claude-opus-4.8": "Opus 4.8"}.get(
            key, key
        )
        bx.annotate(
            title,
            (gain[0], delta[0]),
            xytext=offset,
            textcoords="offset points",
            color=INK,
            fontsize=9.5,
        )
    bx.legend(
        [
            Line2D([0], [0], marker="o", color=c, linestyle="none")
            for c in (ORANGE, JADE)
        ],
        ["Matched floor", "Paired margin, z = 1.645"],
        loc="upper right",
        fontsize=9.3,
        labelcolor=TEXT,
        frameon=False,
    )
    finish(
        fig,
        "centroid",
        "B: 20 × 5-fold splits by repository or task. Connected points share a model. Point estimates; see centroid_holdout.csv for uncertainty.",
    )


def inputs() -> None:
    fig, ax, bx = canvas(
        "Reading the subscription directly from three efficient rows",
        "ChatGPT Plus   /   GPT-6.3 Astra   /   AA Terminal-Bench 4.1   /   per-attempt costs matched to a sustainable weekly allowance",
    )
    points: list[Row] = [
        r
        for r in read("saturation_rows")
        if r["panel"] == "terminal"
        and r["plan"] == "ChatGPT Plus"
        and r["model"] == "GPT-6.3 Astra"
    ]
    steps: list[Row] = [
        r
        for r in read("saturation_bands")
        if r["panel"] == "terminal" and r["plan"] == "ChatGPT Plus"
    ][::-1]
    ax.set_title(
        "A    Success frontier by share of weekly credit",
        loc="left",
        pad=16,
        color=INK,
        fontsize=12,
        weight="bold",
    )
    bx.set_title(
        "B    Marginal return of extra credit",
        loc="left",
        pad=16,
        color=INK,
        fontsize=12,
        weight="bold",
    )
    x0: float = 0.0
    y0: float = 0.0
    moment: float = 0.0
    energy: float = 0.0
    for r, col in zip(steps, [ORANGE, JADE, BLUE], strict=True):
        x: float = 100 * float(r["weekly_share_per_start"])
        y: float = float(r["p"])
        slope: float = float(r["marginal_return"])
        value: float = float(r["cost_view_contribution"])
        cx: float = (x0 + x) / 2
        moment += cx * (y - y0)
        energy += value
        ax.plot([x0, x], [y0, y], lw=2.7, color=col)
        ax.scatter(x, y, s=49, color=col, zorder=3)
        bx.fill_between([x0, x], 0, slope, color=col, alpha=0.16, lw=0)
        bx.plot([x0, x], [slope, slope], color=col, lw=2.7)
        bx.text(
            cx,
            slope + 2.6,
            f"{slope:.2f}",
            ha="center",
            color=col,
            weight="bold",
            fontsize=10,
        )
        x0, y0 = x, y
    for row in points:
        key: str = row["effort"]
        x, y = 100 * float(row["weekly_share_per_start"]), float(row["p"])
        if key in ("high", "max"):
            ax.scatter(x, y, marker="x", color=TEXT, s=31, zorder=3)
        dx, dy = {
            "low": (4, -16),
            "medium": (-10, 11),
            "high": (-16, -17),
            "max": (-16, -18),
            "xhigh": (1, 11),
        }[key]
        ax.annotate(
            "XHigh" if key == "xhigh" else key.capitalize(),
            (x, y),
            xytext=(dx, dy),
            textcoords="offset points",
            color=INK,
            fontsize=10,
        )
    ax.set_ylim(0, 0.82)
    ax.set_xlim(0, 5.25)
    ax.set_xticks(range(6), labels=[f"{n}%" for n in range(6)])
    ax.set_yticks([0, 0.2, 0.4, 0.6, 0.8], labels=["0", "20%", "40%", "60%", "80%"])
    ax.set_ylabel("Pass probability", color=TEXT, labelpad=9)
    ax.text(2.1, 0.145, "×  off the upper frontier", fontsize=10, color=TEXT)
    bx.set_xlim(0, 3.05)
    bx.set_ylim(0, 108)
    bx.set_xticks(
        [0, 0.5, 1, 1.5, 2, 2.5, 3],
        labels=["0", "0.5%", "1%", "1.5%", "2%", "2.5%", "3%"],
    )
    bx.set_ylabel("Pass gain / extra week of credit", color=TEXT, labelpad=9)
    cy: float = energy / 2 / y0
    bx.scatter(moment / y0, cy, marker="D", s=46, color=INK, zorder=4)
    bx.annotate(
        f"centroid height = {cy:.2f}",
        (moment / y0, cy),
        xytext=(13, 2),
        textcoords="offset points",
        fontsize=10,
        color=INK,
    )
    bx.axhline(2 * cy, ls="--", color=INK, lw=0.9)
    bx.text(
        2.98,
        2 * cy + 3.5,
        f"saturated mix: {2 * cy:.2f} passes / week",
        ha="right",
        color=INK,
        fontsize=10,
    )
    for plot in (ax, bx):
        plot.set_xlabel("Share of the weekly pool per attempt", color=TEXT, labelpad=10)
    credits: str = " + ".join(
        f"{float(r['cost_view_contribution']):.3f}" for r in steps
    )
    finish(
        fig,
        "saturation-inputs",
        f"Integral of the squared slope: {credits} ≈ {energy:.2f} perfect-job equivalents per week.   •   Computed before rounding.",
    )


def spectrum() -> None:
    """Illustrate why the integration variable is additional work, not an effort label."""
    plan: str = "ChatGPT Plus"
    points: list[Row] = [
        r
        for r in read("saturation_rows")
        if r["panel"] == "terminal"
        and r["plan"] == plan
        and r["model"] == "GPT-6.3 Astra"
    ]
    bands: list[Row] = [
        r
        for r in read("saturation_bands")
        if r["panel"] == "terminal" and r["plan"] == plan
    ]
    fig, ax, bx = canvas(
        "One saturated subscription, two views of the same frontier",
        "ChatGPT Plus   /   AA Terminal-Bench 4.1   /   unlimited backlog, weekly quota replenishment, enough execution slots",
    )
    ax.set_title(
        "A    Attainable successes per week",
        loc="left",
        pad=16,
        color=INK,
        fontsize=12,
        weight="bold",
    )
    bx.set_title(
        "B    Marginal yield of each extra start",
        loc="left",
        pad=16,
        color=INK,
        fontsize=12,
        weight="bold",
    )
    colors: list[str] = [BLUE, JADE, ORANGE]
    left: float = 0.0
    bottom: float = 0.0
    moment: float = 0.0
    power: float = 0.0
    for r, col in zip(bands, colors, strict=True):
        x: float = float(r["starts"])
        y: float = float(r["passes"])
        m: float = float(r["marginal_yield"])
        center: float = (x + left) / 2
        moment += center * (y - bottom)
        power += float(r["index_contribution"])
        ax.plot([left, x], [bottom, y], color=col, lw=2.8)
        ax.scatter(x, y, color=col, s=51, zorder=3)
        bx.fill_between([left, x], 0, m, color=col, alpha=0.16, lw=0)
        bx.plot([left, x], [m, m], color=col, lw=2.6)
        if left:
            bx.plot([left, left], [0, m], color=col, lw=0.8, ls=":")
        bx.text(
            center,
            m + 0.018,
            f"{100 * m:.1f}%",
            ha="center",
            va="bottom",
            fontsize=10,
            color=col,
            weight="bold",
        )
        bx.text(
            center,
            0.065,
            f"+{float(r['index_contribution']):.2f}",
            fontsize=10,
            ha="center",
            color=col,
            weight="bold",
        )
        left, bottom = x, y
    for item in points:
        effort: str = item["effort"]
        x, y = float(item["starts"]), float(item["passes"])
        dx, dy = {
            "max": (4, -14),
            "high": (4, -10),
            "low": (-25, 9),
            "medium": (-37, 10),
            "xhigh": (-42, 10),
        }[effort]
        if effort in ("max", "high"):
            ax.scatter(x, y, marker="x", color=TEXT, s=27, zorder=3)
        ax.annotate(
            "XHigh" if effort == "xhigh" else effort.capitalize(),
            (x, y),
            xytext=(dx, dy),
            textcoords="offset points",
            color=INK,
            fontsize=10,
        )
    ax.set_ylabel("Passed jobs", color=TEXT, labelpad=9)
    ax.set_ylim(0, 104)
    for plot in (ax, bx):
        plot.set_xlim(0, 200)
        plot.set_xlabel("Starts per week", color=TEXT, labelpad=9)
        plot.set_xticks([0, 50, 100, 150, 200])
    bx.set_yticks([0, 0.2, 0.4, 0.6, 0.8], labels=["0", "20%", "40%", "60%", "80%"])
    bx.set_ylim(0, 0.82)
    cx: float = moment / bottom
    cy: float = power / 2 / bottom
    bx.scatter(cx, cy, s=47, color=INK, marker="D", zorder=4)
    bx.annotate(
        f"centroid: {cy:.1%} high",
        (cx, cy),
        xytext=(15, 5),
        textcoords="offset points",
        color=INK,
        fontsize=10,
    )
    bx.axhline(cy * 2, ls="--", color=INK, lw=0.9)
    bx.text(
        197,
        cy * 2 + 0.024,
        f"2 × height = {2 * cy:.1%}",
        ha="right",
        color=INK,
        fontsize=10,
    )
    ax.text(8, 94, "×  off the upper frontier", fontsize=10, color=TEXT)
    finish(
        fig,
        "spectrum",
        f"Shaded area R = {bottom:.2f} expected passes/week.    Index I = R × {power / bottom:.1%} = {power:.2f} perfect-job equivalents/week.    + values: contributions to I.",
    )


def decisions() -> None:
    fig, ax, bx = canvas(
        "The cost of a failed job changes what a subscription buys",
        "AA Terminal-Bench 4.1   /   monthly US prices   /   same menu and failure penalties in both panels",
    )
    fees: dict[str, float] = {
        r["plan"]: float(r["monthly_fee"])
        for r in read("saturation")
        if r["panel"] == "terminal"
    }
    for plan, color in PLANS.items():
        bands: list[Row] = [
            r
            for r in read("saturation_bands")
            if r["panel"] == "terminal" and r["plan"] == plan
        ]
        rates: Vector = np.array([float(r["passes"]) for r in bands])
        errors: Vector = np.array([float(r["starts"]) for r in bands]) - rates
        prices: Vector = np.array(
            sorted(
                {
                    0.0,
                    1.5,
                    *(
                        float(r["penalty_to"])
                        for r in bands
                        if r["penalty_to"] and float(r["penalty_to"]) < 1.5
                    ),
                }
            )
        )
        value: Vector = np.maximum(0, (rates - prices[:, None] * errors).max(axis=1))
        ax.plot(prices, value, color=color, lw=2.4)
        bx.plot(prices, value * 365.2425 / 84 / fees[plan], color=color, lw=2.4)
    records: list[Row] = [
        r for r in read("saturation_pairs") if r["panel"] == "terminal"
    ]
    for plot, head, a, b, key in (
        (
            ax,
            "A    Net successes / week",
            "Claude Pro",
            "Google AI Pro",
            "volume_crossings",
        ),
        (
            bx,
            "B    Net successes / subscription dollar",
            "ChatGPT Plus",
            "OpenCode Go",
            "per_fee_crossings",
        ),
    ):
        marker: float = json.loads(
            next(r[key] for r in records if r["left"] == a and r["right"] == b)
        )[0]
        plot.axvline(marker, lw=1, color=TEXT, ls="--", zorder=0)
        plot.set_title(head, loc="left", pad=16, color=INK, fontsize=12, weight="bold")
        plot.set_xlim(0, 1.5)
        plot.set_ylim(bottom=0)
        plot.text(
            marker + 0.025,
            plot.get_ylim()[1] * 0.87,
            f"{a.split()[-2]} vs {b.split()[0]}\nλ = {marker:.3f}",
            fontsize=9.8,
            color=INK,
        )
        plot.set_xlabel(
            "Loss per failure, relative to one success (λ)", color=TEXT, labelpad=9
        )
    fig.legend(
        [Line2D([0], [0], lw=3, color=c) for c in PLANS.values()],
        list(PLANS),
        ncol=4,
        loc="center",
        bbox_to_anchor=(0.51, 0.835),
        frameon=False,
        fontsize=10.4,
        labelcolor=INK,
    )
    finish(
        fig,
        "saturated-decisions",
        "Decision rule: maximize successful jobs minus λ × failed jobs, with the option to abstain.   •   Each line already optimizes over efforts.",
    )


def main() -> None:
    mpl.rcParams.update({"font.family": "DejaVu Sans", "axes.labelsize": 10.2})
    frontiers()
    centroid()
    inputs()
    spectrum()
    decisions()


if __name__ == "__main__":
    main()
