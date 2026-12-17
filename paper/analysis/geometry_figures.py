# /// script
# requires-python = ">=3.14"
# dependencies = ["matplotlib==3.10.8"]
# ///
"""Draw two views of a three-route teaching example in physical print units."""

from __future__ import annotations

from dataclasses import dataclass
from itertools import pairwise
from math import fsum, isclose
from pathlib import Path

import matplotlib as mpl
from matplotlib.axes import Axes
from matplotlib.figure import Figure
from matplotlib.patches import Polygon, Rectangle

OUT: Path = Path(__file__).resolve().parents[1] / "figures"
INK: str = "#162F38"
GRAY: str = "#60737C"
GRID: str = "#D8E0E2"
PLUM: str = "#804372"
TEAL: str = "#00796F"
BLUE: str = "#344F89"
ORANGE: str = "#C45D22"
WIDTH: float = 7.0
type Point = tuple[float, float]


@dataclass(frozen=True)
class Route:
    key: str
    volume: float
    rate: float
    color: str
    symbol: str

    @property
    def debit(self) -> float:
        return 1 / self.volume

    @property
    def passes(self) -> float:
        return self.volume * self.rate

    def support(self, t: float) -> float:
        return self.passes - t * self.volume


# The teaching example is chosen to have integer strip areas and distinct
# switch prices. Order by increasing debit, i.e. decreasing number of starts.
ROUTES: tuple[Route, ...] = (
    Route("A", 100, 0.4, ORANGE, "s"),
    Route("B", 60, 0.6, TEAL, "o"),
    Route("C", 30, 0.8, BLUE, "^"),
)
SWITCH: tuple[float, ...] = (
    0.0,
    *((a.passes - b.passes) / (a.volume - b.volume) for a, b in pairwise(ROUTES)),
    ROUTES[-1].rate,
)
R: float = ROUTES[0].passes
PEAK: float = SWITCH[-1]
SPI: float = fsum(
    r.volume * (hi**2 - lo**2)
    for r, (lo, hi) in zip(ROUTES, pairwise(SWITCH), strict=True)
)
PRICE: float = 0.25
VALUE: float = max(r.support(PRICE) for r in ROUTES)


def setup(height: float) -> tuple[Figure, list[Axes]]:
    fig: Figure = Figure(figsize=(WIDTH, height))
    axes: list[Axes] = []
    for i in range(3):
        ax: Axes = fig.add_axes(
            (
                (0.32 + 2.35 * i) / WIDTH,
                0.58 / height,
                1.87 / WIDTH,
                (height - 0.96) / height,
            )
        )
        ax.tick_params(length=2.2, width=0.6, color=GRAY, pad=2.2)
        ax.set_axisbelow(True)
        for side in ("left", "bottom"):
            ax.spines[side].set_linewidth(0.65)
            ax.spines[side].set_color(GRAY)
        axes.append(ax)
    return fig, axes


def panel(ax: Axes, title: str, bottom: str, formula: str) -> None:
    ax.set_title(title, fontsize=8.8, weight="bold", loc="left", pad=9.0)
    ax.set_xlabel(bottom, labelpad=2)
    ax.annotate(
        formula,
        (0.5, 0),
        xycoords="axes fraction",
        xytext=(0, -35),
        textcoords="offset points",
        ha="center",
        va="baseline",
        color=PLUM,
        fontsize=8.7,
        annotation_clip=False,
    )


def identify(ax: Axes, point: Point, label: Route, offset: Point) -> None:
    ax.plot(
        *point,
        marker=label.symbol,
        ms=5.8,
        mec="white",
        mew=0.7,
        color=label.color,
        zorder=6,
        clip_on=False,
    )
    ax.annotate(
        label.key,
        point,
        xytext=offset,
        textcoords="offset points",
        ha="center",
        va="center",
        color=label.color,
        fontsize=8.2,
        weight="bold",
    )


def guide(ax: Axes, a: Point, b: Point) -> None:
    ax.plot(
        [a[0], b[0]],
        [a[1], b[1]],
        color=PLUM,
        lw=1.1,
        linestyle=(0, (3, 1.8)),
        zorder=4,
        dash_capstyle="butt",
    )


def save(fig: Figure, name: str) -> None:
    fig.savefig(
        OUT / f"{name}.pdf",
        format="pdf",
        metadata={
            "Title": name.capitalize(),
            "CreationDate": None,
            "Creator": "Matplotlib",
        },
    )


def geometry() -> None:
    fig, axes = setup(2.35)
    debit, output, support = axes
    panel(
        debit,
        "(a)   Acceptance  $P(d)$",
        "Debit per start, $d$",
        rf"$p = {PRICE:g} + {VALUE:g}d$",
    )
    panel(
        output,
        "(b)   Passes  $s(N)$",
        "Starts per week, $N$",
        rf"$S = {VALUE:g} + {PRICE:g}N$",
    )
    panel(
        support,
        "(c)   Surplus  $U(t)$",
        "Admission price, $t$",
        rf"$U({PRICE:g}) = {VALUE:g}$",
    )
    for ax in axes:
        ax.grid(axis="y", color=GRID, lw=0.5)
    x_end: float = 0.037
    debit.set(xlim=(0, x_end), ylim=(0, 1.0))
    debit.set_xticks([0, 0.01, 0.02, 0.03], ["0", "1%", "2%", "3%"])
    debit.set_yticks([0, 0.25, 0.5, 0.75, 1], ["0", ".25", ".50", ".75", "1"])
    debit.get_yticklabels()[1].set_color(PLUM)
    debit.plot(
        [0, *(r.debit for r in ROUTES), x_end],
        [0, *(r.rate for r in ROUTES), PEAK],
        lw=1.55,
        color=INK,
    )
    guide(debit, (0, PRICE), ((1 - PRICE) / VALUE, 1))
    for r, adjust in zip(ROUTES, [(7, -4), (-6, 6), (5, 8)], strict=True):
        identify(debit, (r.debit, r.rate), r, adjust)
    output.set(xlim=(0, 106), ylim=(0, 48))
    output.set_xticks([0, 30, 60, 100])
    output.set_yticks([0, 10, VALUE, 30, 40])
    output.get_yticklabels()[2].set_color(PLUM)
    x: list[float] = [0, *(r.volume for r in reversed(ROUTES))]
    y: list[float] = [0, *(r.passes for r in reversed(ROUTES))]
    output.fill(x, y, color="#EDF2F3")
    output.plot([0, 100], [0, 40], color=GRAY, lw=0.7)
    output.plot(x, y, color=INK, lw=1.55)
    guide(output, (0, VALUE), (106, VALUE + 106 * PRICE))
    for r, adjust in zip(ROUTES, [(-1, -9), (-2, 9), (0, -8)], strict=True):
        identify(output, (r.volume, r.passes), r, adjust)
    support.set(xlim=(0, 1), ylim=(0, 48))
    support.set_xticks(
        [0, 0.1, 0.25, 0.4, 0.6, 0.8, 1], ["0", ".1", ".25", ".4", ".6", ".8", "1"]
    )
    support.set_yticks([0, 10, VALUE, 30, 40])
    support.get_yticklabels()[2].set_color(PLUM)
    support.get_xticklabels()[2].set_color(PLUM)
    for r in ROUTES:
        support.plot(
            [0, r.rate], [r.passes, 0], lw=0.75, color=GRAY, linestyle=(0, (1.7, 2))
        )
    for r, (lo, hi) in zip(ROUTES, pairwise(SWITCH), strict=True):
        support.fill(
            [lo, hi, hi, lo],
            [0, 0, r.support(hi), r.support(lo)],
            color=r.color,
            alpha=0.16,
            lw=0,
        )
        support.plot(
            [lo, hi],
            [r.support(lo), r.support(hi)],
            color=r.color,
            lw=2.1,
            solid_capstyle="butt",
        )
    support.plot([PEAK, 1], [0, 0], lw=1.7, color=INK, clip_on=False)
    for r, t in zip(ROUTES, [0.05, PRICE, 0.59], strict=True):
        identify(support, (t, r.support(t)), r, (7, 5))
    guide(support, (0, VALUE), (PRICE, VALUE))
    guide(support, (PRICE, 0), (PRICE, VALUE))
    support.text(
        0.69, 34, rf"$I/2 = {SPI / 2:g}$", fontsize=8.6, color=INK, ha="center"
    )
    support.annotate(
        "",
        xy=(0.34, 9),
        xytext=(0.67, 32),
        arrowprops={
            "arrowstyle": "->",
            "lw": 0.7,
            "color": GRAY,
            "connectionstyle": "arc3,rad=-.2",
        },
    )
    save(fig, "geometry")


def centroid() -> None:
    fig, axes = setup(2.25)
    left, middle, right = axes
    panel(
        left,
        "(a)   Marginal yield  $m(N)$",
        "Starts per week, $N$",
        rf"$2\bar y=I/R={SPI / R:g}$",
    )
    panel(
        middle,
        "(b)   Price bands  $t$",
        "Optimal starts, $N$",
        rf"$R=\int N(t)\,dt={R:g}$",
    )
    panel(right, "(c)   Centroid policy", "", "")
    edge: list[Point] = [(0.0, PEAK)]
    lower: float = 0.0
    for r, (base, height) in reversed(list(zip(ROUTES, pairwise(SWITCH), strict=True))):
        delta: float = r.volume - lower
        edge.extend([(r.volume, height), (r.volume, base)])
        left.add_patch(
            Rectangle(
                (lower, 0),
                delta,
                height,
                facecolor="#DBE6E9",
                edgecolor="white",
                lw=0.8,
            )
        )
        left.text(
            lower + delta / 2,
            height / 2,
            f"{delta * height:g}",
            ha="center",
            va="center",
            fontsize=8.1,
            weight="bold",
        )
        lower = r.volume
    for ax in (left, middle):
        ax.set(xlim=(0, 103), ylim=(0, 0.85))
        ax.set_xticks([0, 30, 60, 100])
        ax.set_yticks([0, 0.1, 0.4, 0.8], ["0", ".1", ".4", ".8"])
        ax.plot([q[0] for q in edge], [q[1] for q in edge], lw=1.5, color=INK, zorder=3)
    time: float = 0
    starts: float = 0
    right.set(xlim=(0, 1), ylim=(0, 1))
    right.axis("off")
    for r, (lo, hi) in zip(ROUTES, pairwise(SWITCH), strict=True):
        area: float = (hi - lo) * r.volume
        middle.add_patch(
            Rectangle((0, lo), r.volume, hi - lo, facecolor=r.color, alpha=0.18, lw=0)
        )
        middle.plot([0, r.volume], [hi, hi], color=r.color, lw=1)
        middle.text(
            r.volume / 2,
            (lo + hi) / 2,
            f"{area:g}",
            ha="center",
            va="center",
            fontsize=8.1,
            weight="bold",
        )
        middle.text(
            r.volume + 4,
            (lo + hi) / 2,
            r.key,
            color=r.color,
            weight="bold",
            ha="left",
            va="center",
            fontsize=8.2,
        )
        dt: float = (hi - lo) / PEAK
        dn: float = area / R
        right.add_patch(
            Polygon(
                [(0.39, time), (0.61, starts), (0.61, starts + dn), (0.39, time + dt)],
                facecolor=r.color,
                alpha=0.15,
                lw=0,
            )
        )
        for x, y, h in ((0.22, time, dt), (0.61, starts, dn)):
            right.add_patch(
                Rectangle(
                    (x, y), 0.17, h, facecolor=r.color, edgecolor="white", lw=0.75
                )
            )
            right.text(
                x + 0.085,
                y + h / 2,
                r.key,
                weight="bold",
                color="white",
                ha="center",
                va="center",
                fontsize=7.6,
            )
        right.text(
            0.194,
            time + dt / 2,
            f"{dt * 100:g}%",
            ha="right",
            va="center",
            fontsize=7.6,
        )
        right.text(
            0.807,
            starts + dn / 2,
            f"{dn * 100:g}%",
            ha="left",
            va="center",
            fontsize=7.6,
        )
        time += dt
        starts += dn
    for x, label in ((0.275, "Active time"), (0.725, "Starts")):
        right.annotate(
            label,
            (x, 0),
            xytext=(0, -20.5),
            textcoords="offset points",
            ha="center",
            fontsize=8,
        )
    right.annotate(
        rf"$(\bar N,\bar S)=({R / PEAK:g},{SPI / PEAK:g})$",
        (0.5, 0),
        xytext=(0, -35),
        textcoords="offset points",
        ha="center",
        color=PLUM,
        fontsize=8.7,
    )
    center_y: float = SPI / (2 * R)
    center_x: float = fsum(
        (hi - lo) * r.volume**2
        for r, (lo, hi) in zip(ROUTES, pairwise(SWITCH), strict=True)
    ) / (2 * R)
    guide(left, (center_x, center_y), (100, center_y))
    left.plot(
        [center_x],
        [center_y],
        color=PLUM,
        marker="o",
        mec="white",
        mew=0.7,
        ms=5.2,
        zorder=6,
    )
    left.text(
        80,
        center_y + 0.045,
        rf"$\bar y={center_y:g}$",
        ha="center",
        color=PLUM,
        fontsize=8.1,
    )
    assert isclose(time, 1) and isclose(starts, 1)
    save(fig, "centroid")


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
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
    geometry()
    centroid()


if __name__ == "__main__":
    main()
