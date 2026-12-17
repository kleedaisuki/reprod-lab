"""Produce the purchase guarantees and transfer-accounting tables from the ledgers."""

from __future__ import annotations

import csv
from collections.abc import Callable
from math import isclose
from pathlib import Path
from statistics import median

type Row = dict[str, str]
ROOT: Path = Path(__file__).resolve().parents[1]
PANELS: dict[str, str] = {
    "terminal": "Terminal",
    "native": "Native",
    "vals": "Vals",
    "science": "Science",
    "documents": "Documents",
    "automation": "Automation",
}


def read(name: str) -> list[Row]:
    with (ROOT / "data" / f"{name}.csv").open(encoding="utf-8-sig", newline="") as src:
        return list(csv.DictReader(src))


def save(name: str, text: list[str]) -> None:
    out: Path = ROOT / "tables" / f"{name}.tex"
    out.parent.mkdir(exist_ok=True, parents=True)
    out.write_text("\n".join(text) + "\n", encoding="utf-8", newline="\n")


def pct(v: float) -> str:
    if isclose(v, 1, rel_tol=1e-10):
        return "100"
    if abs(v) < 1e-12:
        return "0"
    if v < 0.0005:
        return r"$<0.05$"
    if v > 0.9995:
        return r"$>99.95$"
    return f"{100 * v:.1f}"


def commitment() -> None:
    obs: list[Row] = read("commitment")
    lines: list[str] = [
        r"\begin{tabular*}{\textwidth}{@{\extracolsep{\fill}}lrrrrrrrrrrrr@{}}",
        r"\toprule",
        r" & &\multicolumn{3}{c}{Market} & \multicolumn{3}{c}{SPI choice} &\multicolumn{4}{c}{Uniform choice} & Hedge\\",
        r"\cmidrule(lr){3-5}\cmidrule(lr){6-8}\cmidrule(lr){9-12}\cmidrule(l){13-13}",
        r"Workload & $b$ & $E$ & $J$ & $E/J$ & $\rho_I$ & $M_{90}$ & $L_{90}$ & $\rho^*$ & $I/E$ & $t$ & $q$ & $I/E$ \\",
        r"\midrule",
    ]
    for i, (panel, label) in enumerate(PANELS.items()):
        group: list[Row] = sorted(
            (r for r in obs if r["panel"] == panel), key=lambda r: float(r["budget"])
        )
        if i:
            lines.append(r"\midrule")
        for j, r in enumerate(group):
            cells: list[str] = [
                label if j == 0 else "",
                r["budget"],
                f"{float(r['E']):,.2f}",
                f"{float(r['J']):,.2f}",
            ]
            keys: tuple[str, ...] = (
                "E_over_J",
                "spi_rho",
                "spi_value90",
                "spi_span90",
                "uniform_rho",
                "uniform_over_E",
                "uniform_t",
                "uniform_q",
                "hedge_over_E",
            )
            cells.extend(pct(float(r[key])) for key in keys)
            lines.append(" & ".join(cells) + r" \\")
            assert float(r["uniform_rho"]) >= float(r["spi_rho"]) - 1e-9
            assert float(r["spi_rho"]) <= float(r["E_over_J"]) + 1e-9
        assert len(group) == 7
    lines.extend([r"\bottomrule", r"\end{tabular*}"])
    save("commitment", lines)


def transfers() -> None:
    obs: list[Row] = read("exposure")
    columns: list[str] = [
        r"\begin{tabular*}{\columnwidth}{@{\extracolsep{\fill}}lrrrr@{}}",
        r"\toprule",
        r"Repricing & $n$ & $\Delta_I$ & $n_{.6}$ & $\Delta_{.6}$ \\",
        r"\midrule",
    ]
    selections: tuple[tuple[str, Callable[[Row], bool]], ...] = (
        ("API to seat", lambda r: r["old"] == "API"),
        (r"\quad all token-priced", lambda r: r["exact_api"] == "1"),
        (
            r"\quad terminal (AA)",
            lambda r: r["old"] == "API" and r["panel"] == "terminal",
        ),
        ("Upgrade", lambda r: r["old"] != "API"),
        (
            r"\quad terminal (AA)",
            lambda r: r["old"] != "API" and r["panel"] == "terminal",
        ),
    )
    for label, check in selections:
        group: list[Row] = [r for r in obs if check(r)]
        sub: list[Row] = [r for r in group if r["q_gain"]]
        count: int = sum(float(r["redispatch_share"]) > 0.10 + 1e-9 for r in group)
        feasible: int = sum(float(r["q_redispatch_share"]) > 0.10 + 1e-9 for r in sub)
        columns.append(
            f"{label} & {len(group)} & {count} & {len(sub)} & {feasible}" + r" \\"
        )
    columns.extend([r"\bottomrule", r"\end{tabular*}"])
    save("exposure", columns)
    qualifying: list[Row] = [r for r in obs if r["old"] == "API"]
    recover: list[float] = [float(r["new_centroid_gain"]) for r in qualifying]
    assert all(
        (float(r["new_centroid_gain"]) > 1 + 1e-8) == (int(r["new_hull"]) >= 3)
        for r in qualifying
    )
    print(
        "API/seat: centroid efficiency ratios",
        len(recover),
        median(recover),
        sum(v > 1.10 for v in recover),
    )


def main() -> None:
    commitment()
    transfers()


if __name__ == "__main__":
    main()
