# /// script
# requires-python = ">=3.14"
# dependencies = ["reportlab==4.4.9", "pypdf==6.21.4", "numpy>=2.5.5", "scipy>=1.18.1"]
# ///
"""Print the purchase and renewal decisions from the published evidence."""

from __future__ import annotations

import json
import os
import sys
from datetime import UTC, datetime
from fractions import Fraction
from itertools import groupby
from math import fsum, isclose
from pathlib import Path

from pypdf import PdfReader
from reportlab.lib.colors import HexColor
from reportlab.lib.pagesizes import A4
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen.canvas import Canvas

ROOT: Path = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))

from reprod_lab.catalog import Row, rows
from reprod_lab.planning.quality import QualityBand, at_floor
from reprod_lab.planning.rotation import Rotation, rotation_at
from reprod_lab.research.quality_summary import curve_from_rows

RESULTS: Path = ROOT / "results"
OUT: Path = RESULTS / "portfolio"
L: float = 34.0
R: float = A4[0] - L
H: float = A4[1]
MID: float = A4[0] / 2
INK: str = "#12323C"
FADE: str = "#405865"
TEAL: str = "#00665D"
GOLD: str = "#914A12"
LINE: str = "#C7D9D5"
MINT: str = "#E8F4EF"
SAND: str = "#FCF1E1"


def curve(name: str, budget: int) -> tuple[QualityBand, ...]:
    return curve_from_rows(
        [
            row
            for row in rows(OUT / f"{name}.csv")
            if row["panel"] == "terminal" and float(row["budget"]) == budget
        ]
    )


def purchase(bands: tuple[QualityBand, ...], q: float) -> QualityBand:
    band: QualityBand | None = at_floor(bands, q)
    if band is None:
        raise ValueError(f"No attainable purchase at {q=}")
    return band


def threshold(value: float) -> str:
    # Rounding an attainable peak up to a percentage can change the purchase.
    exact: Fraction = Fraction(value).limit_denominator(24)
    if isclose(value, float(exact), rel_tol=1e-14):
        return str(exact)
    return f"{value:.3%}"


def main() -> None:
    stamp: datetime = datetime.fromisoformat(
        json.loads(
            (RESULTS / "baseline/saturation/saturation.json").read_text(
                encoding="utf-8"
            )
        )["snapshot"]
    ).replace(tzinfo=UTC)
    os.environ.setdefault("SOURCE_DATE_EPOCH", str(int(stamp.timestamp())))
    fonts: Path = Path(os.environ.get("WINDIR", "C:/Windows")) / "Fonts"
    faces: dict[str, TTFont] = {}
    for label, file in (("normal", "msyh.ttc"), ("bold", "msyhbd.ttc")):
        faces[label] = TTFont(label, str(fonts / file), subfontIndex=0)
        pdfmetrics.registerFont(faces[label])

    q: float = 0.60
    high: float = 0.67
    best: QualityBand = purchase(curve("quality", 40), q)
    reference: QualityBand = purchase(curve("quality_spi", 40), q)
    fixed: tuple[QualityBand, ...] = curve("quality", 20)
    single: QualityBand = purchase(fixed, high)
    mix: Rotation | None = rotation_at(fixed, high)
    if mix is None or len(mix.phases) != 2:
        raise ValueError(
            "The chosen calibration no longer illustrates two-phase rotation"
        )
    a, b = mix.phases
    names: dict[tuple[str, ...], str] = {a.band.plans: "A", b.band.plans: "B"}
    # A payment cart can survive many changes of model or effort. Print the
    # end of each run, not the endpoints of its individual operating bands.
    stops: list[tuple[str, float]] = [
        (names[plans], list(group)[-1].stop)
        for plans, group in groupby(fixed, key=lambda band: band.plans)
    ]
    schedule: tuple[int, ...] = mix.schedule(12)
    avg: float = fsum(mix.phases[i].passes for i in schedule) / len(schedule)
    realized_q: float = (
        avg * len(schedule) / fsum(mix.phases[i].starts for i in schedule)
    )
    level: Row = next(
        row
        for row in rows(RESULTS / "tiers/levels.csv")
        if row["panel"] == "terminal"
        and row["plan"] == "ChatGPT Plus"
        and row["scope"] == "effort"
        and row["model"] == "GPT-6.3 Astra"
        and row["effort"] == "medium"
    )
    gain: float = float(level["direct_cost"]) / float(level["effort_cost"])
    if not isclose(gain, float(level["api_same_gain"])):
        raise ValueError("The price comparison requires identical model and effort")
    menu: Row = next(
        row
        for row in rows(RESULTS / "robust/menus.csv")
        if row["suite"] == "work4"
        and row["plan"] == "ChatGPT Plus"
        and row["group_by"] == "model"
        and row["k"] == "2"
        and not float(row["baseline"])
        and row["weights"] == "unknown"
        and row["missing"] == "available"
    )
    target: Path = OUT / "decision-card.pdf"
    cv: Canvas = Canvas(str(target), pagesize=A4, invariant=True, pageCompression=1)
    cv.setTitle("两种采购决策与榜单速查")
    cv.setSubject("综合生产力、平均通过率门槛与续费轮换")
    cv.setCreator("reprod-lab")
    cv.setAuthor("reprod-lab")

    def text(
        x: float,
        y: float,
        value: str,
        size: float = 10,
        color: str = INK,
        bold: bool = False,
        *,
        end: float = R,
        align: str = "left",
    ) -> None:
        face: str = "bold" if bold else "normal"
        widths: dict[int, float] = faces[face].face.charWidths or {}
        missing: set[str] = {c for c in value if ord(c) not in widths}
        width: float = pdfmetrics.stringWidth(value, face, size)
        if align == "center":
            x -= width / 2
        elif align == "right":
            x -= width
        if missing or x < L - 0.1 or x + width > end + 0.1:
            raise ValueError(
                f"{missing=} span {x:.1f}–{x + width:.1f} (limit {end:.1f}): {value}"
            )
        cv.setFont(face, size)
        cv.setFillColor(HexColor(color))
        cv.drawString(x, H - y, value)

    def patch(x: float, y: float, width: float, height: float, color: str) -> None:
        cv.setFillColor(HexColor(color))
        cv.roundRect(x, H - y - height, width, height, 5, stroke=0, fill=1)

    def divider(y: float, color: str = LINE) -> None:
        cv.setStrokeColor(HexColor(color))
        cv.setLineWidth(0.8)
        cv.line(L, H - y, R, H - y)

    def title(y: float, number: str, value: str) -> None:
        text(L, y, number, 11, TEAL, True)
        text(L + 23, y, value, 13, INK, True)

    text(L, 31, "REPROD LAB    /    采购与计量", 9, TEAL, True)
    text(R, 31, f"终端任务 · AA    /    {stamp:%Y.%m.%d}", 9, FADE, align="right")
    divider(41, TEAL)
    text(L, 73, "两种采购决策与榜单速查", 22, INK, True)
    text(
        L,
        94,
        "失败代价尚未确定，看综合生产力 SPI；已有平均通过率底线 q，直接比较达标后每周能通过多少件。",
        10,
        FADE,
    )

    patch(L, 108, R - L, 88, MINT)
    for i, (metric, formula) in enumerate(
        (
            ("满载尝试数 / 周", "N = B / c"),
            ("预计通过数 / 周", "R = Np"),
            ("单档 SPI / 周", "H = Np²"),
            ("同档补贴倍率", "G = 直连价 / 分摊价"),
        )
    ):
        x: float = L + 13 + i * 121
        text(x, 127, metric, 9.5, TEAL, True)
        text(x, 148, formula, 13 if i == 3 else 14, INK, True)
    text(
        L + 13,
        167,
        "B 是可持续周额度，c 是每次尝试的平均消耗（含失败），两者同单位。p 是一次通过率，用小数。",
        9.5,
    )
    text(
        L + 13,
        184,
        f"同榜同档单次成本。ChatGPT Plus · {level['model']} {level['effort']}：${float(level['direct_cost']):.5f} ÷ ${float(level['effort_cost']):.5f} ≈ {gain:.2f} 倍。",
        9.5,
    )

    title(222, "01", f"每月 $40，门槛 q = {q:.0%}：先买再调，还是按门槛买？")
    text(
        L,
        242,
        "两个方案都允许在已购组合内重新调度。按全部尝试合并计算：预期通过总数 ÷ 预期尝试总数 ≥ q。",
        9.7,
    )
    for x, band, fill, accent, label in (
        (L, reference, SAND, GOLD, "先选 SPI 最高的组合，再调度达标"),
        (MID + 5, best, MINT, TEAL, "直接最大化达标后的周通过量"),
    ):
        width: float = MID - L - 5
        patch(x, 254, width, 80, fill)
        text(x + 12, 273, label, 10, accent, True)
        text(x + 12, 300, f"{band.value(q):.2f}", 22, accent, True)
        text(x + 93, 299, "件 / 周", 10, accent)
        cart: str = " + ".join(band.plans)
        if band.api_budget:
            cart += f" + ${band.api_budget:.2f} API"
        text(x + 12, 321, cart, 9.2, INK, end=x + width - 6)
    text(
        L,
        353,
        f"按门槛采购的达标产出为前者的 {best.value(q) / reference.value(q):.2f} 倍。SPI 是质量折算当量；共享额度的各档按可行组合计算。",
        9.7,
        FADE,
    )

    title(383, "02", "每月 $20，固定续订：通过率底线升高，最优组合会来回切换")
    text(
        L,
        404,
        f"A   {' + '.join(a.band.plans)}       /       B   {' + '.join(b.band.plans)}",
        10,
        INK,
        True,
    )
    step: float = (R - L + 5) / len(stops)
    low: float = 0
    for i, (code, upper) in enumerate(stops):
        x = L + i * step
        patch(x, 415, step - 5, 43, MINT if code == "A" else SAND)
        text(
            x + (step - 5) / 2,
            431,
            code,
            11,
            TEAL if code == "A" else GOLD,
            True,
            align="center",
        )
        left: str = f"{threshold(low)} <" if i else "0 ≤"
        interval: str = f"{left} q ≤ {threshold(upper)}"
        text(x + (step - 5) / 2, 448, interval, 8.8, align="center", end=x + step - 5)
        low = upper
    text(
        L,
        475,
        f"前两个交点为近似值。{threshold(stops[-2][1])} 是 A 的上限，写成 {stops[-2][1]:.2%} 就越过了它；B 最高约为 {stops[-1][1]:.2%}。",
        9.5,
        FADE,
    )

    title(505, "03", f"仍是 $20，q = {high:.0%}：验收周期决定能否轮换")
    text(L, 531, f"{single.value(high):.2f} → {mix.passes:.2f} 件 / 周", 17, TEAL, True)
    text(
        L + 182,
        529,
        f"左：固定买 {names[single.plans]} 或逐期达标。右：每期守预算，跨期合并验收。",
        9.8,
    )
    text(
        L,
        551,
        f"长期按时间分配 A {a.time_share:.2%}、B {b.time_share:.2%}；按尝试数却是 A {a.task_share:.1%}、B {b.task_share:.1%}。每次续费都买整份。",
        9.8,
    )
    text(L, 577, "前 12 期", 10, INK, True)
    for i, phase in enumerate(schedule):
        x = L + 54 + i * 22
        patch(x, 562, 19, 21, MINT if phase == 0 else SAND)
        text(
            x + 9.5,
            577,
            names[mix.phases[phase].band.plans],
            10,
            TEAL if phase == 0 else GOLD,
            True,
            align="center",
        )
    text(
        R,
        577,
        f"平均 {avg:.2f} 件 / 周，合并通过率 {realized_q:.2%}",
        9.5,
        INK,
        align="right",
    )
    text(
        L,
        599,
        "假设等长续费期、价格与资格稳定、额度独立重置、切换零损耗。以上均为期望值，单期实绩会波动。",
        9.4,
        FADE,
    )

    divider(615)
    title(640, "04", "跨榜选模型：先在每个榜内归一，再看最弱一项")
    text(
        L,
        660,
        "任务占比未知时，先固定同一套模型，再最大化各榜「组合 SPI ÷ 本套餐全菜单 SPI」的最小值。",
        9.7,
    )
    text(
        L,
        679,
        f"ChatGPT Plus · Work4：{' + '.join(json.loads(menu['selected']))}，最弱榜保留 {float(menu['score']):.2%}。",
        10,
        TEAL,
        True,
    )
    text(
        L,
        696,
        "Work4 覆盖终端、科研、文档和自动化。保留率衡量精简后的损失，绝对产能仍需同榜比较。",
        9.5,
        FADE,
    )

    patch(L, 709, R - L, 55, "#F0F4F5")
    for i, (label, cmd) in enumerate(
        (
            ("按门槛采购", f"quality --budget 40 --floor {q:.2f}"),
            ("续费轮换", f"quality --budget 20 --floor {high:.2f} --rotation"),
            ("跨榜两模型", 'robust --channel subscription --plan "ChatGPT Plus" --k 2'),
        )
    ):
        text(L + 11, 723 + i * 15, label, 8.8, TEAL, True)
        text(L + 86, 723 + i * 15, "uv run reprod-lab " + cmd, 9, INK)
    text(
        L,
        781,
        "口径：当期美元个人套餐，每个产品族最多一档，余额可买直连 API，未计独立赠额。长期满载，额度可用尽。",
        8.8,
        FADE,
    )
    text(
        L,
        797,
        "来源：AA Terminal-Bench 4.1、公开费率与社区额度观测。复算请在项目根目录执行上方命令。",
        8.8,
        FADE,
    )
    text(
        L,
        812,
        "results/    portfolio/quality.csv  ·  portfolio/quality_spi.csv  ·  tiers/levels.csv  ·  robust/menus.csv",
        8.3,
        FADE,
    )
    text(R, 812, "1 / 1", 8.3, TEAL, True, align="right")
    cv.showPage()
    cv.save()
    document: PdfReader = PdfReader(target)
    rendered: str = document.pages[0].extract_text()
    if len(document.pages) != 1 or not all(
        token in rendered
        for token in (
            "两种采购决策",
            "Np²",
            f"{mix.passes:.2f}",
            f"{best.value(q):.2f}",
        )
    ):
        raise ValueError(f"Unexpected rendered content in {target}")
    print(target)


if __name__ == "__main__":
    main()
