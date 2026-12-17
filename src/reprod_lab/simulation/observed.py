"""Calibrate directly from disjoint account meter blocks and accepted jobs."""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Iterator
from math import fsum
from pathlib import Path
from typing import Any

from reprod_lab.capacity import Action, Allocation, Curve, project
from reprod_lab.catalog import WEEKS_PER_MONTH, Row, number, rows
from reprod_lab.saturation import Shortcuts, Spectrum


def _total(blocks: list[Row], field: str) -> float | None:
    values: list[float | None] = [number(r, field) for r in blocks]
    if all(v is None for v in values):
        return None
    if None in values:
        raise ValueError(f"{blocks[0]['policy']}: inconsistent coverage in {field}")
    return fsum(v for v in values if v is not None)


def estimate(
    source: Path,
    floor: float,
    demand: float | None,
    *,
    windows: int | None = None,
    agent_hours: float | None = None,
    review_hours: float | None = None,
) -> Iterator[dict[str, Any]]:
    """One block per policy and nonoverlapping usage measurement, in percent points.

    Pool column names are week:<id>, window:<id>, month:<id>. The same
    named pool is shared across policies. Input counts are distinct new
    tasks, and total charges must already include all retries and failures.
    """
    for cap in (windows, agent_hours, review_hours):
        if cap is not None and not 0 < cap < float("inf"):
            raise ValueError(f"Expected a positive capacity, got {cap}")
    groups: defaultdict[tuple[str, str], defaultdict[str, list[Row]]] = defaultdict(
        lambda: defaultdict(list)
    )
    for r in rows(source):
        groups[r["workload"], r["plan"]][r["policy"]].append(r)
    if not groups:
        raise ValueError(f"{source}: provide at least one measured block")
    for (workload, plan), policies in groups.items():
        values: list[Action] = []
        prices: set[tuple[str, float | None]] = set()
        for policy, blocks in policies.items():
            prices.update(
                (r.get("currency", ""), number(r, "monthly_fee")) for r in blocks
            )
            n: int = sum(int(r["admitted"]) for r in blocks)
            passed: int = sum(int(r["accepted"]) for r in blocks)
            if n <= 0 or any(
                not 0 <= int(r["accepted"]) <= int(r["admitted"]) for r in blocks
            ):
                raise ValueError(f"{plan}, {policy}: check distinct counts")
            use: dict[str, float] = {}
            for column in blocks[0]:
                if not column.startswith(("week:", "month:", "window:")):
                    continue
                total: float | None = _total(blocks, column)
                if total is None:
                    continue
                kind, name = column.split(":", 1)
                if kind == "window" and windows is None:
                    continue
                scale: float = {
                    "week": 1.0,
                    "window": 1 / (windows or 1),
                    "month": WEEKS_PER_MONTH,
                }[kind]
                use[f"{name}:{kind}"] = scale * total / (100 * n)
            for column, capacity in (
                ("agent_hours", agent_hours),
                (
                    "review_minutes",
                    60 * review_hours if review_hours is not None else None,
                ),
            ):
                if capacity is None:
                    continue
                spent: float | None = _total(blocks, column)
                if spent is None:
                    raise ValueError(
                        f"{plan} / {policy}: {column} required for this scenario"
                    )
                use[column] = spent / (capacity * n)
            if not any(use.values()):
                raise ValueError(
                    f"{plan} / {policy}: need a positive measured charge; pool more blocks or specify windows"
                )
            values.append(Action(policy, passed / n, use))
        if len(prices) != 1:
            raise ValueError(f"{plan}: separate price periods or currencies")
        currency, price = next(iter(prices))
        curve: Curve = project(values)
        spectrum: Spectrum = Spectrum.from_curve(curve)
        short: Shortcuts = spectrum.shortcuts()
        chosen: Allocation | None = curve.choose(floor, demand)
        yield {
            "workload": workload,
            "plan": plan,
            "currency": currency,
            "monthly_fee": price,
            "demand": demand,
            "floor": floor,
            "max_rate": curve.knots[-1].p,
            "feasible": chosen is not None,
            "admitted": chosen.jobs if chosen else None,
            "delivered": chosen.solved if chosen else None,
            "p_admitted": chosen.p if chosen and chosen.jobs else None,
            "fee_per_delivery": price / (WEEKS_PER_MONTH * chosen.solved)
            if price is not None and chosen and chosen.solved
            else None,
            "shares": chosen.shares if chosen else {},
            "usage": chosen.usage if chosen else {},
            "saturated": {
                "raw_passes": spectrum.raw,
                "one_mode": short.one,
                "two_modes": short.two,
                "index": spectrum.index,
                "equivalent_quality": spectrum.quality,
                "index_per_fee": spectrum.index * WEEKS_PER_MONTH / price
                if price
                else None,
            },
        }


def example(data: Path) -> Iterator[dict[str, Any]]:
    """Same-day historical Google AI Pro comparison; the two meters are linked."""
    for r in rows(data / "field/cycles.csv"):
        if (
            r["date"] == "2026-11-19"
            and r["pool"] == "gemini-weekly"
            and r["attempted_valid"] == "6"
        ):
            yield {
                "workload": "SWE-verified-core-6/2026-11-19",
                "plan": r["plan"],
                "policy": r["model_id"],
                "currency": "USD",
                "monthly_fee": "19.99",
                "admitted": r["attempted_valid"],
                "accepted": r["resolved_valid"],
                "week:gemini": r["burn_pp"],
                "window:gemini": r["proxy_5h_pp"],
                "meter_basis": r["meter_basis"],
            }
