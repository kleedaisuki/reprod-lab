"""Export an offline reader for budget, quality and constrained purchase studies."""

from __future__ import annotations

import json
from collections.abc import Mapping
from math import fsum, isclose
from pathlib import Path
from typing import Any

from reprod_lab.catalog import rows
from reprod_lab.market.ledger import PANELS_ZH

type Data = dict[str, Any]
type Item = tuple[str, str, str, str]


def _quality(path: Path, lanes: Mapping[str, Data]) -> dict[str, dict[str, list[Data]]]:
    """Keep the original precision on both sides of every purchase switch."""
    curves: dict[str, dict[str, list[Data]]] = {}
    if not path.is_file():
        return curves  # Older publications contain only the budget and scenario views.
    for r in rows(path):
        panel: str = r["panel"]
        budget: float = float(r["budget"])
        plans: list[str] = json.loads(r["plans"])
        amount: str = str(int(budget)) if budget.is_integer() else str(budget)
        bands: list[Data] = curves.setdefault(panel, {}).setdefault(amount, [])
        row: Data = {
            key: float(r[key])
            for key in (
                "q_lo",
                "q_hi",
                "d_lo",
                "d_hi",
                "passes_lo",
                "passes_hi",
                "subscriptions",
                "api",
            )
        }
        fee: float = fsum(lanes[panel][plan]["fee"] for plan in plans)
        if (
            not isclose(fee, row["subscriptions"], abs_tol=1e-8)
            or not isclose(fee + row["api"], budget, abs_tol=1e-8)
            or not isclose(
                row["q_lo"], bands[-1]["q_hi"] if bands else 0.0, abs_tol=1e-12
            )
            or row["q_hi"] <= row["q_lo"]
        ):
            raise ValueError(
                f"Inconsistent quality band: {panel} {budget} {row['q_lo']}"
            )
        bands.append({**row, "plans": plans})
    return curves


def _snapshot(portfolio: Path, market: Path) -> Data:
    specs: Data = json.loads((portfolio / "scenarios.json").read_text(encoding="utf-8"))
    items: dict[tuple[Item, str], int] = {}

    def pick(value: Mapping[str, Any]) -> tuple[int, float]:
        key: Item = value["panel"], value["plan"], value["model"], value["effort"]
        i: int = items.setdefault((key, value.get("lane") or "main"), len(items))
        return i, float(value["starts"])

    probabilities: dict[int, float] = {}

    def allocation(r: Mapping[str, Any]) -> tuple[int, float]:
        i, n = pick(r)
        p: float = float(r["p"])
        if not isclose(probabilities.setdefault(i, p), p, abs_tol=1e-10):
            raise ValueError(f"{r['model']} / {r['effort']}: mismatched outcome")
        return i, n

    lanes: dict[str, Data] = {}
    for r in rows(portfolio / "lanes.csv"):
        lane: Data = lanes.setdefault(r["panel"], {}).setdefault(
            r["plan"], {"fee": float(r["monthly_fee"]), "policy": []}
        )
        lane["policy"].append(
            [
                float(r["price_from"]),
                float(r["price_to"]),
                [allocation(q) for q in json.loads(r["choices"])],
            ]
        )
    schedules: dict[str, Data] = {}
    for r in rows(portfolio / "budgets.csv"):
        panel: str = r["panel"]
        objective: str = r["objective"]
        slope: float = float(r["api_weekly_per_monthly_usd"])
        curve: Data = schedules.setdefault(panel, {}).setdefault(
            objective, {"slope": slope, "bands": []}
        )
        lo: float = float(r["monthly_from_inclusive"])
        hi: float | None = (
            float(r["monthly_to_exclusive"]) if r["monthly_to_exclusive"] else None
        )
        gain: float = float(r["gain_over_pure_api"])
        plans: list[str] = json.loads(r["plans"])
        if (
            not isclose(fsum(lanes[panel][p]["fee"] for p in plans), lo, abs_tol=1e-8)
            or not isclose(slope, curve["slope"])
            or not isclose(
                gain + slope * lo, float(r["weekly_value_at_start"]), abs_tol=1e-8
            )
            or (curve["bands"] and curve["bands"][-1][1] != lo)
        ):
            raise ValueError(f"Inconsistent budget segment: {panel} {objective} {lo}")
        curve["bands"].append([lo, hi, gain, plans])
    cases: dict[str, Data] = {}
    for r in rows(portfolio / "summary.csv"):
        stats: Data = {
            k: float(r[k])
            for k in (
                "value",
                "upper_bound",
                "relative_gap",
                "monthly_spend",
                "subscriptions",
                "model_fees",
                "api",
            )
        }
        cases.setdefault(r["scenario"], {})[r["objective"]] = {
            **stats,
            "status": r["status"],
            "method": r["method"],
            "dispatch": [],
            "intervals": [],
            "binding": json.loads(r["binding"]),
            "diagnostics": json.loads(r["diagnostics"]),
        }
    for r in rows(portfolio / "dispatch.csv"):
        cases[r["scenario"]][r["objective"]]["dispatch"].append(allocation(r))
    for r in rows(portfolio / "frontier.csv"):
        cases[r["scenario"]]["spi"]["intervals"].append(
            [
                float(r["price_from"]),
                float(r["price_to"]),
                [allocation(q) for q in json.loads(r["choices"])],
            ]
        )

    # Match the underlying valuation only on the same panel, model and effort.
    # Prices supplement the frozen choices and never recompute a purchase.
    rates: dict[Item, float] = {}
    fees: dict[str, tuple[str, float]] = {}
    if (market / "rows.csv").exists():
        for r in rows(market / "rows.csv"):
            if r["channel"] in {"api", "subscription"} and r.get("cost_per_attempt"):
                fees[r["plan"]] = (r["currency"], float(r["monthly_fee"]))
                rates[(r["panel"], r["plan"], r["model"], r["effort"])] = float(
                    r["cost_per_attempt"]
                )
    labels: dict[str, tuple[str, str]] = PANELS_ZH.copy()
    if (market / "panels.csv").exists():
        for r in rows(market / "panels.csv"):
            labels[r["panel"]] = (r["label"], r["unit"])
    return {
        "labels": labels,
        "fees": fees,
        "schedules": schedules,
        "quality": _quality(portfolio / "quality.csv", lanes),
        "qualitySPI": _quality(portfolio / "quality_spi.csv", lanes),
        "lanes": lanes,
        "cases": cases,
        "specs": specs,
        "items": [
            [
                *key,
                probabilities[i],
                rates.get(key) if lane == "main" else None,
                rates.get((key[0], "API", key[2], key[3])),
                lane,
            ]
            for (key, lane), i in items.items()
        ],
    }


def build(portfolio: Path, destination: Path, *, market: Path | None = None) -> None:
    """Create one portable file, with links to the larger atlas when nearby."""
    data: str = json.dumps(
        _snapshot(portfolio, market or portfolio.parent / "market"),
        ensure_ascii=False,
        allow_nan=False,
        separators=(",", ":"),
    ).replace("<", "\\u003c")
    template: str = Path(__file__).with_suffix(".html").read_text(encoding="utf-8")
    destination.parent.mkdir(exist_ok=True, parents=True)
    destination.write_text(
        template.replace("{{SNAPSHOT}}", data), encoding="utf-8", newline="\n"
    )
