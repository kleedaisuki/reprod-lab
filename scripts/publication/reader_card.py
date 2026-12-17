# /// script
# requires-python = ">=3.12"
# dependencies = ["reportlab==4.4.9", "pypdf==6.21.4"]
# ///
"""Print a one-page desk reference directly from the unlimited study."""

from __future__ import annotations

import csv
import json
import os
from datetime import UTC, datetime
from pathlib import Path

from pypdf import PdfReader
from reportlab.lib.colors import HexColor
from reportlab.lib.pagesizes import A4
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen.canvas import Canvas

type Row = dict[str, str]
OUT: Path = Path(__file__).resolve().parents[2] / "results"
H: float = A4[1]
L: float = 36
R: float = A4[0] - L
INK: str = "#133243"
MUTED: str = "#405C6C"
TEAL: str = "#006F66"
GOLD: str = "#995116"
LINE: str = "#CBDDDC"
BG: str = "#ECF5F2"


def sheet(name: str) -> list[Row]:
    with (OUT / "baseline/saturation" / f"{name}.csv").open(encoding="utf-8-sig") as f:
        return [
            r
            for r in csv.DictReader(f)
            if r["panel"] == "terminal" and r["plan"] == "ChatGPT Plus"
        ]


def main() -> None:
    snapshot: str = json.loads(
        (OUT / "baseline/saturation/saturation.json").read_text(encoding="utf-8")
    )["snapshot"]
    stamp: datetime = datetime.fromisoformat(snapshot).replace(tzinfo=UTC)
    os.environ.setdefault("SOURCE_DATE_EPOCH", str(int(stamp.timestamp())))
    fonts: Path = Path(os.environ.get("WINDIR", "C:/Windows")) / "Fonts"
    for label, filename in (("normal", "msyh.ttc"), ("bold", "msyhbd.ttc")):
        pdfmetrics.registerFont(TTFont(label, str(fonts / filename), subfontIndex=0))
    target: Path = OUT / "saturation-card.pdf"
    cv: Canvas = Canvas(str(target), pagesize=A4, invariant=True, pageCompression=1)
    cv.setTitle("AI 套餐满载生产力 | 读榜速查")
    cv.setAuthor("reprod-lab")
    cv.setCreator("reprod-lab")
    cv.setSubject("从成功率、任务成本和可持续周额度估算订阅的满载生产力")

    def write(
        x: float,
        y: float,
        s: str,
        size: float = 10,
        color: str = INK,
        face: str = "normal",
        right: bool = False,
    ) -> None:
        face_obj: TTFont = pdfmetrics.getFont(face)
        missing: set[str] = {a for a in s if ord(a) not in face_obj.face.charWidths}
        if missing:
            raise ValueError(f"{face} missing {missing}")
        width: float = pdfmetrics.stringWidth(s, face, size)
        if right:
            x -= width
        if x < L - 1 or x + width > R + 1:
            raise ValueError(f"Text width {width:.1f} at x={x}: {s}")
        cv.setFont(face, size)
        cv.setFillColor(HexColor(color))
        cv.drawString(x, H - y, s)

    def bar(y: float, color: str = LINE) -> None:
        cv.setLineWidth(0.7)
        cv.setStrokeColor(HexColor(color))
        cv.line(L, H - y, R, H - y)

    def fill(y: float, h: float, color: str) -> None:
        cv.setFillColor(HexColor(color))
        cv.rect(L, H - y - h, R - L, h, stroke=0, fill=1)

    def head(y: float, n: str, title: str) -> None:
        write(L, y, n, 12, TEAL, "bold")
        write(L + 28, y, title, 13, INK, "bold")

    write(L, 34, "REPROD LAB    /    读榜速查", 9, TEAL, "bold")
    write(R, 34, "模型与套餐    ·    2026.12.17", 9, MUTED, right=True)
    bar(44, TEAL)
    write(L, 79, "一份套餐，满载时能产出多少？", 23, INK, "bold")
    write(
        L,
        101,
        "条件：同一榜单、持续有新任务、额度可充分利用。按任务通过验收计产出，价格另行比较。",
        10,
        MUTED,
    )
    fill(117, 84, BG)
    write(L + 14, 138, "单档速算   /   质量折算指数", 10, TEAL, "bold")
    write(L + 14, 166, "H = B × p² / c", 20, INK, "bold")
    write(L + 14, 187, "单档周通过量 R = B × p / c", 10, INK)
    write(265, 138, "p   一次通过率，60% 写成 0.60", 10)
    write(265, 159, "c   每次尝试的平均消耗，含失败", 10)
    write(265, 180, "B   全用该档时的可持续周额，单位与 c 一致", 10)
    write(
        L,
        220,
        "若榜单给的是每件成功成本 C = 总消耗 / 通过数，直接算 H = B × p / C。",
        10,
        MUTED,
    )
    write(
        L,
        237,
        "比较性价比：综合指数 × 4.348 / 月费。同样的周额下，成功率相对提高 20% 可抵消 44% 的成本涨幅。",
        9.5,
        MUTED,
    )
    head(267, "01", "多档合算：看每一笔追加消耗换来多少成功率")
    write(
        L,
        289,
        "先算 d = c / B。以 d 为横轴、p 为纵轴，从原点起，每一步选右侧 Δp / Δd 最大的正斜率档。",
        10,
    )
    write(L, 309, "I = Σ (Δp)² / Δd", 14, TEAL, "bold")
    write(201, 309, "各档 B 相同时，等价于 I = B × Σ (Δp)² / Δc。", 10)
    write(
        L,
        328,
        "只读一行时取最高 H。想提高精度，比较互补的两档：高吞吐档打底，再加上更准档的升级贡献。",
        9.5,
        MUTED,
    )
    head(359, "02", "实例：ChatGPT Plus · GPT-6.3 Astra")
    rows: dict[str, Row] = {
        r["effort"]: r
        for r in sheet("saturation_rows")
        if r["model"] == "GPT-6.3 Astra"
    }
    info: Row = sheet("saturation")[0]
    bands: dict[str, Row] = {
        next(iter(json.loads(b["recipe"]))).split(" / ")[-1]: b
        for b in sheet("saturation_bands")
    }
    fee: float = float(rows["low"]["starts"]) * float(
        rows["low"]["benchmark_usd_per_attempt"]
    )
    write(
        L,
        379,
        f"AA Terminal-Bench 4.1，周额按社区样本 {fee:.2f} 美元等值估算。先逐档算，再沿有效边界求增量。",
        9.3,
        MUTED,
    )
    fill(391, 21, INK)
    xs: list[float] = [L + 8, 188, 279, 358, 446, R - 8]
    for j, title in enumerate(
        ["推理档", "通过率 p", "消耗 c ($)", "周通过 R", "单档 H", "计入 I 的增量"]
    ):
        write(xs[j], 405, title, 9, "#FFFFFF", "bold", j > 0)
    for j, name in enumerate(("low", "medium", "high", "xhigh", "max")):
        row: Row = rows[name]
        y: float = 427 + j * 21
        if name in bands:
            fill(y - 14, 20, "#F1F7F5")
        cells: list[str] = [
            "XHigh" if name == "xhigh" else name.capitalize(),
            f"{float(row['p']):.2%}",
            f"{float(row['benchmark_usd_per_attempt']):.4f}",
            f"{float(row['passes']):.2f}",
            f"{float(row['index']):.2f}",
            f"+{float(bands[name]['cost_view_contribution']):.3f}"
            if name in bands
            else "省略",
        ]
        for k, entry in enumerate(cells):
            write(
                xs[k],
                y,
                entry,
                9.5,
                TEAL if k == 5 and name in bands else INK if name in bands else MUTED,
                "bold" if (k == 0 or k == 5) and name in bands else "normal",
                k > 0,
            )
    bar(520)
    write(
        L,
        541,
        f"单档 {float(info['one_mode']):.2f}    /    最优双档 {float(info['two_modes']):.2f}    /    全档 I = {float(info['index']):.2f}",
        12,
        TEAL,
        "bold",
    )
    write(
        L,
        560,
        "High 在 Medium 与 XHigh 的连线下方；Max 的通过率略低于 XHigh。按未舍入值计算。",
        9.4,
        MUTED,
    )
    head(591, "03", "怎么用：实际返工成本决定开哪一档")
    write(
        L,
        613,
        "λ = 一次失败额外耗时 / 一次成功净节省时间。取净值最大的方案，并与暂停执行的零值比较。",
        9.7,
    )
    write(L, 638, "净值 = N × [ p − λ (1 − p) ]", 13, INK, "bold")
    write(303, 638, "其中 N = B / c，单位为次 / 周。", 9.7, MUTED)
    low: float = float(bands["low"]["penalty_to"])
    mid: float = float(bands["medium"]["penalty_to"])
    high: float = float(bands["xhigh"]["penalty_to"])
    fill(653, 27, "#FCF2E7")
    write(
        L + 10,
        671,
        f"本例    λ < {low:.2f}  选 Low      {low:.2f} 至 {mid:.2f}  选 Medium      {mid:.2f} 至 {high:.2f}  选 XHigh      更高时暂停",
        9.6,
        GOLD,
        "bold",
    )
    write(
        L,
        702,
        "想固定混用：令 r 为有效边界各段的 Δp / Δd，末段之后补 0。每档的任务份额 = 本档与下一档",
        9.5,
    )
    write(
        L,
        720,
        "的斜率之差 / 首段斜率。它给出质心策略。若要在相同通过率下增产，再沿上边界插值。",
        9.5,
    )
    write(
        L,
        742,
        f"本例质心混用：通过率 {float(info['equivalent_quality']):.2%}，每周 {float(info['center_passes']):.2f} 件；同通过率的最优配比可达 {float(info['optimized_center_passes']):.2f} 件。",
        9.6,
        TEAL,
        "bold",
    )
    bar(762)
    write(
        L,
        779,
        "指数 I 是按统一价值尺度折算的比较数。实际件数取决于选档、工作分布、计量规则和可用并发。",
        8.8,
        MUTED,
    )
    for x, label, url in (
        (
            L,
            "Artificial Analysis · 终端评测",
            "https://artificialanalysis.ai/evaluations/terminalbench-4-1",
        ),
        (
            L + 170,
            "GPT-6.3 Astra · 评测分项",
            "https://artificialanalysis.ai/models/gpt-6-3-astra",
        ),
        (
            L + 330,
            "Codex · 周额度观测",
            "https://www.reddit.com/r/codex/comments/1yj2zmz/astra_63_allowance_measured_its_good_gpt_models/",
        ),
    ):
        write(x, 801, label, 8.5, TEAL, "bold")
        cv.linkURL(
            url,
            (x, H - 805, x + pdfmetrics.stringWidth(label, "bold", 8.5), H - 791),
            relative=0,
            thickness=0,
        )
    write(R, 801, "1 / 1", 8.5, MUTED, right=True)
    cv.showPage()
    cv.save()
    doc: PdfReader = PdfReader(target)
    assert len(doc.pages) == 1
    text: str = doc.pages[0].extract_text()
    assert (
        "一份套餐" in text
        and "质心策略" in text
        and "Δ" in text
        and f"{float(info['index']):.2f}" in text
    )
    print(target)


if __name__ == "__main__":
    main()
