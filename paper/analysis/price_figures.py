# /// script
# requires-python = ">=3.14"
# dependencies = ["matplotlib==3.11.2", "numpy==2.5.5"]
# ///
"""Render matched-meter experiments and quality coverage at ACM print sizes."""

from __future__ import annotations

import csv
import json
from collections.abc import Iterator, Sequence
from dataclasses import dataclass
from itertools import combinations
from math import isclose
from pathlib import Path
from typing import Literal

import matplotlib as mpl
import numpy as np
from matplotlib.axes import Axes
from matplotlib.figure import Figure
from matplotlib.lines import Line2D
from numpy.typing import NDArray

PAPER: Path = Path(__file__).resolve().parents[1]
TABLES: Path = PAPER.parent / "results"
OUT: Path = PAPER / "figures"
INK: str = "#162F38"
GRAY: str = "#60737C"
RULE: str = "#D8E0E2"
TEAL: str = "#00796F"
PLUM: str = "#804372"
ORANGE: str = "#C45D22"
API: str = "API"
PLAN: str = "ChatGPT Plus"
EFFORTS: tuple[str, ...] = ("low", "medium", "high", "xhigh", "max", "persistent")
type Row = dict[str, str]
type Vector = NDArray[np.float64]


@dataclass(frozen=True)
class Symbol:
    model: str
    color: str
    path: Literal["-", "--", ":"]
    marker: str
    offset: float

    @property
    def label(self) -> str:
        return self.model.removeprefix("GPT-")


SOL: Symbol = Symbol("GPT-6.2 Sol", TEAL, "-", "o", -0.10)
EARLY: Symbol = Symbol("GPT-6.2 Astra", PLUM, ":", "s", -0.10)
LATE: Symbol = Symbol("GPT-6.3 Astra", ORANGE, "--", "^", 0.10)
FOCUS: tuple[Symbol, ...] = (SOL, EARLY, LATE)


@dataclass(frozen=True)
class Route:
    model: str
    effort: str
    acceptance: float
    debit: float

    @property
    def key(self) -> str:
        return self.model + " / " + self.effort

    @property
    def single(self) -> float:
        return self.acceptance**2 / self.debit


@dataclass(frozen=True)
class Price:
    api: float
    plus: float

    @property
    def gain(self) -> float:
        return self.plus / self.api


def terminal(table: str) -> Iterator[Row]:
    with (TABLES / f"{table}.csv").open(encoding="utf-8-sig", newline="") as stream:
        for record in csv.DictReader(stream):
            if record["panel"] == "terminal" and record["plan"] in (API, PLAN):
                yield record


def measurements() -> tuple[dict[str, list[Route]], dict[str, Price]]:
    pairs: dict[str, Price] = {}
    common: dict[str, set[str]] = {}
    for record in terminal("properties/exchange"):
        assert record["currency"] == "USD"
        model: str = record["model"]
        pairs[model] = Price(float(record["api"]), float(record["subscription"]))
        common[model] = set(record["efforts"].split("|"))
    routes: dict[str, list[Route]] = {API: [], PLAN: []}
    for record in terminal("market/rows"):
        if record["model"] not in {s.model for s in FOCUS}:
            continue
        if record["effort"] not in common[record["model"]]:
            continue
        # The $20 comparison is literal here. The field is a weekly share
        # of that recurring allowance; the two meters use different units.
        assert record["currency"] == "USD" and float(record["monthly_fee"]) == 20
        route: Route = Route(
            record["model"],
            record["effort"],
            float(record["p"]),
            float(record["weekly_share_per_start"]),
        )
        assert isclose(route.single, float(record["spi20"]), rel_tol=1e-10)
        routes[record["plan"]].append(route)
    for symbol in FOCUS:
        expected: set[str] = common[symbol.model]
        direct: dict[str, Route] = {
            r.effort: r for r in routes[API] if r.model == symbol.model
        }
        plus: dict[str, Route] = {
            r.effort: r for r in routes[PLAN] if r.model == symbol.model
        }
        assert direct.keys() == plus.keys() == expected
        for effort in expected:
            assert direct[effort].acceptance == plus[effort].acceptance
            assert isclose(
                direct[effort].debit / plus[effort].debit,
                pairs[symbol.model].gain,
                rel_tol=1e-6,
            )
    return routes, pairs


def axes(fig: Figure, x: float, y: float, w: float, h: float) -> Axes:
    width: float = fig.get_figwidth() * 72
    height: float = fig.get_figheight() * 72
    ax: Axes = fig.add_axes((x / width, y / height, w / width, h / height))
    ax.set_axisbelow(True)
    for side in ("left", "bottom"):
        ax.spines[side].set_linewidth(0.65)
        ax.spines[side].set_color(GRAY)
    ax.tick_params(length=2.2, width=0.6, color=GRAY, pad=2)
    return ax


def save(fig: Figure, name: str, title: str) -> None:
    fig.savefig(
        OUT / f"{name}.pdf",
        format="pdf",
        metadata={"Title": title, "CreationDate": None, "Creator": "Matplotlib"},
    )


def effort_profile(ax: Axes, routes: list[Route], caption: str, step: float) -> None:
    ax.set_title(caption, loc="left", fontsize=8.7, weight="bold", pad=8)
    ax.set_xticks(range(len(EFFORTS)), ["Low", "Med", "High", "XH", "Max", "P"])
    ax.set_xlim(-0.43, 5.34)
    ax.set_ylim(0, 4.93 * step)
    ax.set_yticks([i * step for i in range(5)], [f"{i * step:g}" for i in range(5)])
    ax.grid(axis="y", color=RULE, linewidth=0.48)
    for symbol in FOCUS:
        scores: dict[str, float] = {
            r.effort: r.single for r in routes if r.model == symbol.model
        }
        # Separate coincident markers within the same nominal category.
        x: list[float] = [
            i + symbol.offset for i, e in enumerate(EFFORTS) if e in scores
        ]
        y: list[float] = [scores[e] for e in EFFORTS if e in scores]
        ax.plot(
            x,
            y,
            color=symbol.color,
            linestyle=symbol.path,
            marker=symbol.marker,
            lw=1.2,
            ms=3.5,
            mec=symbol.color,
            mew=0.9,
            mfc="white",
            zorder=3,
        )
        i: int = y.index(max(y))
        ax.plot(
            x[i],
            y[i],
            marker=symbol.marker,
            ms=5.1,
            color=symbol.color,
            mec="white",
            mew=0.5,
            zorder=5,
        )


def contours(ax: Axes, pairs: dict[str, Price]) -> None:
    ax.set_title(
        "(c)  Equal SPI on Plus", loc="left", fontsize=8.7, weight="bold", pad=8
    )
    ax.set_ylabel(r"Plus / API gain, $G$", labelpad=2)
    ax.set_xlabel(r"Direct API $I_{20}$ per week", labelpad=3.5)
    ax.set_xlim(0, 2.64)
    ax.set_xticks([0, 0.5, 1, 1.5, 2, 2.5], ["0", "0.5", "1", "1.5", "2", "2.5"])
    ax.set_ylim(0, 27.5)
    ax.set_yticks([0, 5, 10, 15, 20, 25])
    ax.grid(axis="y", color=RULE, linewidth=0.4)
    for model, result in pairs.items():
        if model not in {s.model for s in FOCUS}:
            ax.plot(result.api, result.gain, "D", color=GRAY, ms=3.7, mew=0, zorder=4)
    for symbol in FOCUS:
        p: Price = pairs[symbol.model]
        x: Vector = np.linspace(p.plus / ax.get_ylim()[1], ax.get_xlim()[1], 230)
        ax.plot(
            x, p.plus / x, color=symbol.color, lw=0.95, linestyle=symbol.path, zorder=2
        )
        ax.annotate(
            f"{p.plus:.2f}",
            (x[-1], p.plus / x[-1]),
            xytext=(2.2, 0),
            textcoords="offset points",
            color=symbol.color,
            va="center",
            ha="left",
            fontsize=7.4,
            annotation_clip=False,
        )
        ax.plot(
            p.api,
            p.gain,
            symbol.marker,
            color=symbol.color,
            ms=5.4,
            mec="white",
            mew=0.6,
            zorder=5,
        )


def prices(routes: dict[str, list[Route]], pairs: dict[str, Price]) -> None:
    fig: Figure = Figure(figsize=(7.0, 2.26))
    a: Axes = axes(fig, 31, 39, 118, 102)
    b: Axes = axes(fig, 177, 39, 118, 102)
    c: Axes = axes(fig, 341, 39, 134, 102)
    effort_profile(a, routes[API], "(a)  Direct API", 0.5)
    effort_profile(b, routes[PLAN], "(b)  ChatGPT Plus", 10)
    a.set_ylabel(r"Single-effort $H_i$ per week", labelpad=2.5)
    fig.text(
        163 / 504,
        15 / 162.72,
        "Reasoning effort at USD 20 per month",
        ha="center",
        fontsize=8.5,
    )
    contours(c, pairs)
    keys: list[Line2D] = [
        Line2D(
            [],
            [],
            linestyle=s.path,
            marker=s.marker,
            color=s.color,
            lw=1.25,
            ms=4.5,
            label=s.label,
        )
        for s in FOCUS
    ]
    keys.append(
        Line2D([], [], linestyle="none", marker="D", color=GRAY, ms=3.7, label="Others")
    )
    fig.legend(
        handles=keys,
        loc="lower center",
        bbox_to_anchor=(157 / 504, 0.012),
        frameon=False,
        handlelength=1.65,
        columnspacing=1.2,
        handletextpad=0.5,
        borderpad=0,
        borderaxespad=0.2,
        fontsize=7.8,
        ncol=4,
    )
    save(
        fig,
        "prices",
        "Matched efforts at USD 20 per month: direct API versus ChatGPT Plus",
    )


def throughput(routes: Sequence[Route], q: float) -> float:
    # Under a single clock and one mean-quality constraint, either a pure
    # route clears q or a pair binds it. Interpolate debit, not completions.
    best: float = max(
        (r.acceptance / r.debit for r in routes if r.acceptance >= q), default=0.0
    )
    for a, b in combinations(routes, 2):
        if min(a.acceptance, b.acceptance) < q < max(a.acceptance, b.acceptance):
            w: float = (q - a.acceptance) / (b.acceptance - a.acceptance)
            best = max(best, q / ((1 - w) * a.debit + w * b.debit))
    return best


def admission_line(routes: Sequence[Route], q: float) -> tuple[float, float]:
    """Find the price supporting an incumbent's quality commitment.

    Intersections of two pure policies and the zero price suffice. All
    incumbent menus in this experiment reach the requested positive grade.
    """
    switches: set[float] = {0.0}
    for a, b in combinations(routes, 2):
        if a.debit != b.debit:
            t: float = (a.debit * b.acceptance - b.debit * a.acceptance) / (
                a.debit - b.debit
            )
            if 0 < t < q:
                switches.add(t)

    def support(price: float) -> float:
        return max((r.acceptance - price) / r.debit for r in routes)

    price: float = min(switches, key=lambda x: support(x) / (q - x))
    surplus: float = support(price)
    assert isclose(q * surplus / (q - price), throughput(routes, q), rel_tol=1e-10)
    return price, surplus


def displacement(routes: dict[str, list[Route]]) -> None:
    """Hold the proposed route fixed and change only what its jobs displace."""
    fig: Figure = Figure(figsize=(3.33, 2.24))
    ax: Axes = axes(fig, 32, 28, 197, 124)
    q: float = 0.60
    ax.set(xlim=(0, 2.1), ylim=(36, 80))
    ax.set_xticks([0, 0.5, 1, 1.5, 2])
    ax.set_yticks([40, 50, 60, 70, 80])
    ax.set_ylabel("Pass rate (%)", labelpad=2)
    ax.set_xlabel("Weekly allowance per new job (%)", labelpad=2)
    axis: Vector = np.linspace(0, 2.1, 241)
    thresholds: list[Vector] = []
    candidate: Route
    for channel, menu in routes.items():
        candidate = next(r for r in menu if r.model == SOL.model and r.effort == "high")
        for rival in (EARLY, LATE):
            incumbents: list[Route] = [r for r in menu if r.model == rival.model]
            t, u = admission_line(incumbents, q)
            before: float = throughput(incumbents, q)
            after: float = throughput([*incumbents, candidate], q)
            cutoff: float = t + u * candidate.debit
            assert (candidate.acceptance > cutoff) == (after > before + 1e-10)
            print(
                channel,
                rival.model,
                "price",
                t,
                "surplus",
                u,
                "required p",
                cutoff,
                "before/after",
                before,
                after,
            )
            if channel == PLAN:
                y: Vector = 100 * t + u * axis
                thresholds.append(y)
                ax.plot(axis, y, color=rival.color, ls=rival.path, lw=1.5)
    candidate = next(
        r for r in routes[PLAN] if r.model == SOL.model and r.effort == "high"
    )
    x: float = 100 * candidate.debit
    y0: float = 100 * candidate.acceptance
    lo, hi = thresholds
    ax.fill_between(
        axis, lo, hi, where=(lo < hi).tolist(), color="#F2EDF3", interpolate=True
    )
    ax.axhline(100 * q, ls=(0, (3, 1.7)), lw=0.75, color=GRAY, zorder=1)
    ax.text(0.025, 61.3, "60% floor", color=GRAY, fontsize=7.6)
    ax.vlines(
        x, 36, float(np.interp(x, axis, hi)), color=TEAL, lw=0.8, ls=(0, (2, 1.8))
    )
    ax.scatter([x], [y0], s=22, marker=SOL.marker, color=TEAL, zorder=6)
    ax.annotate(
        "Sol High",
        xy=(x, y0),
        xytext=(-6, -7.7),
        textcoords="offset points",
        fontsize=7.75,
        weight="bold",
        ha="right",
        color=TEAL,
    )
    ax.text(0.04, 50.6, "6.2 Astra", color=PLUM, fontsize=7.6, weight="bold")
    ax.text(1.09, 73.2, "6.3 Astra", color=ORANGE, fontsize=7.6, weight="bold")
    ax.text(0.04, 67.0, "Adds to both", color=INK, fontsize=7.5)
    ax.text(0.81, 40.5, "Adds to neither", color=INK, fontsize=7.5)
    save(
        fig,
        "displacement",
        "The pass rate a new route must exceed depends on what it displaces",
    )


def shortlist(routes: list[Route]) -> None:
    data: Row = next(
        r
        for r in terminal("market/sparse")
        if r["scope"] == "gpt-6.2"
        and r["plan"] == PLAN
        and r["max_rows"] == "2"
        and not r["max_models"]
    )
    full: list[Route] = [r for r in routes if r.model in {SOL.model, EARLY.model}]
    highest: list[Route] = [
        r for r in full if r.key in json.loads(data["selected_rows"])
    ]
    uniform: list[Route] = [r for r in full if r.key in json.loads(data["robust_rows"])]
    assert len(full) == 10 and len(highest) == len(uniform) == 2
    assert {r.key for r in highest} == {SOL.model + " / low", SOL.model + " / high"}
    assert {r.key for r in uniform} == {SOL.model + " / high", EARLY.model + " / xhigh"}
    limit: float = max(r.acceptance for r in highest)
    peak: float = max(r.acceptance for r in full)
    # Include every measured effort exactly. The right limit at the last
    # reachable quality differs from the value at that quality.
    x: Vector = np.unique([*np.linspace(0, peak, 701), *(r.acceptance for r in full)])
    base: Vector = np.array([throughput(full, q) for q in x])
    spi: Vector = np.array([throughput(highest, q) for q in x]) / base
    safe: Vector = np.array([throughput(uniform, q) for q in x]) / base
    assert isclose(float(min(safe)), float(data["robust_retention"]), rel_tol=1e-9)
    assert np.allclose(spi[x <= limit], 1.0) and np.all(spi[x > limit] == 0.0)
    k: float = float(data["retention"])
    u: float = float(data["robust_spi"]) / float(data["full_spi"])
    fig: Figure = Figure(figsize=(3.33, 2.18))
    ax: Axes = axes(fig, 34, 33, 191, 113)
    ax.set_xlim(0, 100 * peak)
    ax.set_ylim(0, 104)
    ax.set_xticks(
        [0, 20, 40, 100 * limit, 100 * peak],
        ["0", "20", "40", f"{limit * 100:.2f}", f"{peak * 100:.2f}"],
    )
    ax.get_xticklabels()[-2].set_horizontalalignment("right")
    ax.set_yticks([0, 25, 50, 75, 100])
    ax.set_ylabel("Weekly passes retained (%)", labelpad=2)
    ax.set_xlabel(r"Required mean acceptance $q$ (%)", labelpad=3)
    ax.axvline(100 * limit, lw=0.75, color=GRAY, linestyle=":", zorder=1)
    ax.plot(x * 100, safe * 100, color=TEAL, lw=1.65, zorder=3)
    ax.plot(
        x[x <= limit] * 100,
        spi[x <= limit] * 100,
        color=ORANGE,
        lw=1.4,
        linestyle="--",
        zorder=4,
    )
    ax.plot(
        [100 * limit, 100 * peak],
        [0, 0],
        color=ORANGE,
        lw=1.4,
        linestyle="--",
        zorder=4,
        clip_on=False,
    )
    ax.plot([100 * limit], [100], marker="s", ms=4.3, color=ORANGE, zorder=5)
    ax.plot(
        [100 * limit],
        [0],
        marker="s",
        mfc="white",
        mec=ORANGE,
        mew=1,
        ms=4.3,
        clip_on=False,
        zorder=5,
    )
    ax.plot([100 * peak], [100], "o", ms=4, color=TEAL, zorder=6, clip_on=False)
    ax.plot([100 * peak], [0], "s", ms=3.8, color=ORANGE, zorder=6, clip_on=False)
    heads: list[str] = ["Two routes", "SPI", "Worst"]
    for column, header in enumerate(heads):
        ax.text(
            [6.7, 40.1, 53.8][column],
            48,
            header,
            ha="left" if column == 0 else "right",
            fontsize=7.5,
            color=INK,
            weight="bold",
        )
    ax.plot([1.8, 54], [44.8, 44.8], color=RULE, lw=0.6)
    for y, desc, avg, worst, color, path, marker in [
        (31, "S Low + S High", k, 0.0, ORANGE, "--", "s"),
        (16, "S High + A XHigh", u, min(safe), TEAL, "-", "o"),
    ]:
        ax.plot([1.8, 5.7], [y + 2.6, y + 2.6], lw=1.25, linestyle=path, color=color)
        ax.plot(3.75, y + 2.6, marker=marker, ms=3.5, color=color)
        ax.text(6.7, y, desc, ha="left", color=INK, fontsize=7.4)
        ax.text(40.1, y, f"{avg:.2%}", ha="right", color=INK, fontsize=7.4)
        ax.text(
            53.8,
            y,
            "0%" if not worst else f"{worst:.2%}",
            ha="right",
            color=INK,
            fontsize=7.4,
        )
    save(
        fig,
        "shortlist",
        "Quality coverage of two-route menus on a twenty-dollar monthly Plus seat",
    )


def main() -> None:
    OUT.mkdir(exist_ok=True, parents=True)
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
    routes, pairs = measurements()
    prices(routes, pairs)
    shortlist(routes[PLAN])
    displacement(routes)


if __name__ == "__main__":
    main()
