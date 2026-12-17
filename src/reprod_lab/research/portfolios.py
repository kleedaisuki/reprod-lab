"""Reproducible saturated procurement and dispatch comparisons."""

from __future__ import annotations

import json
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import numpy as np

from reprod_lab.market.ledger import (
    REFERENCE_USD_PER_CNY,
    Listing,
    Shelf,
    encode,
    write,
)
from reprod_lab.market.sources import market
from reprod_lab.planning.budget import BudgetBook, budget_curve
from reprod_lab.planning.portfolio import (
    Objective,
    Request,
    Route,
    Solution,
    dispatch,
    solve,
)
from reprod_lab.planning.routes import from_book

type Spec = dict[str, Any]


def _families(routes: list[Route]) -> list[list[str]]:
    # These are explicit procurement policies, not claims about whether a
    # vendor permits multiple independently owned accounts.
    plans: list[str] = sorted({r.plan for r in routes if r.plan != "API"})
    families: list[list[str]] = [
        [k for k in plans if k.split()[0] == prefix]
        for prefix in sorted({k.split()[0] for k in plans})
    ]
    return [group for group in families if len(group) > 1]


def _cases(
    routes: list[Route], open_models: list[str], legacy_models: list[str]
) -> Iterator[tuple[str, Spec]]:
    families: list[list[str]] = _families(routes)
    terminal: Spec = {"workload": {"terminal": 1}, "budget": 20}
    selected: list[str] = ["GPT-6.2 Sol", "GPT-6.2 Astra"]
    small: Spec = {**terminal, "plans": ["ChatGPT Plus"], "models": selected}
    yield "gpt62-seat", small
    yield "gpt62-seat-single", {**small, "max_modes": 1}
    yield "gpt62-seat-one-model", {**small, "max_models": 1}
    yield "gpt62-seat-q625", {**small, "floor": 0.625}
    yield "gpt62-api", {**small, "plans": ["API"]}
    yield "gpt62-api-q625", {**small, "plans": ["API"], "floor": 0.625}
    yield "gpt62-63-seat", {**small, "models": [*selected, "GPT-6.3 Astra"]}
    yield (
        "gpt62-63-api",
        {**small, "models": [*selected, "GPT-6.3 Astra"], "plans": ["API"]},
    )
    yield "api-all", {**terminal, "plans": ["API"]}
    yield "api-one-model", {**terminal, "plans": ["API"], "max_models": 1}
    yield "api-two-modes", {**terminal, "plans": ["API"], "max_modes": 2}
    for label, models in (("open", open_models), ("legacy", legacy_models)):
        yield label + "-api", {**terminal, "plans": ["API"], "models": models}
        yield label + "-all", {**terminal, "models": models, "exclusive": families}
    yield "all", terminal
    yield "all-exclusive", {**terminal, "exclusive": families}
    yield "single-seat", {**terminal, "max_plans": 1}
    yield "all-q60", {**terminal, "floor": 0.6, "exclusive": families}
    yield "all-q65", {**terminal, "floor": 0.65, "exclusive": families}
    yield "all-120", {**terminal, "budget": 120}
    yield "all-120-exclusive", {**terminal, "budget": 120, "exclusive": families}
    mixed: Spec = {
        "workload": {"terminal": 0.6, "science": 0.4},
        "budget": 50,
        "max_plans": 2,
        "exclusive": families,
        "floors": {"terminal": 0.6, "science": 0.6},
    }
    yield "mixed-api", {**mixed, "plans": ["API"]}
    yield "mixed-seat", {**mixed, "exclude_plans": ["API"]}
    yield "mixed", mixed
    yield "mixed-compact", {**mixed, "max_models": 2, "max_modes": 4}
    yield (
        "three-panels",
        {
            "workload": {"terminal": 0.6, "science": 0.2, "documents": 0.2},
            "floors": {"terminal": 0.5, "science": 0.6, "documents": 0.2},
            "budget": 100,
            "exclusive": families,
            "max_models": 2,
            "max_modes": 4,
        },
    )
    yield (
        "owned-time",
        {
            "workload": {"native": 1},
            "budget": 30,
            "owned": ["ChatGPT Plus"],
            "max_models": 3,
            "max_modes": 4,
            "max_plans": 2,
            "exclusive": families,
            "agent_hours": 25,
            "review_hours": 5,
            "floor": 0.6,
        },
    )
    yield (
        "agent-time",
        {
            "workload": {"native": 1},
            "budget": 100,
            "exclusive": families,
            "agent_hours": 25,
            "review_hours": 5,
            "floor": 0.6,
        },
    )
    yield (
        "setup-fee",
        {
            **small,
            "budget": 25,
            "plans": ["API", "ChatGPT Plus"],
            "model_fees": {model: 3 for model in selected},
        },
    )
    yield (
        "cap-api",
        {
            **small,
            "budget": 25,
            "plans": ["API", "ChatGPT Plus"],
            "api_cap": 3,
            "modes": [["GPT-6.2 Sol", "high"], ["GPT-6.2 Astra", "low"]],
        },
    )


def _summary(name: str, req: Request, out: Solution) -> Spec:
    return {
        "scenario": name,
        "access_policy": "one seat total"
        if req.max_plans == 1
        else (
            "one tier per brand" if req.exclusive else "independently available seats"
        ),
        "objective": req.objective,
        "method": out.method,
        "status": out.status,
        "iterations": out.iterations,
        "value": out.value,
        "upper_bound": out.upper_bound,
        "relative_gap": out.gap,
        "starts": out.starts,
        "passes": out.passes,
        "failures": out.failures,
        "quality": out.quality,
        "monthly_budget": req.budget,
        "monthly_spend": out.spend,
        **out.costs,
        "plans": encode(sorted({r["plan"] for r in out.choices})),
        "models": encode(sorted({r["model"] for r in out.choices})),
        "modes": len({(r["model"], r["effort"]) for r in out.choices}),
        "binding": encode(
            [(r["plan"], r["name"]) for r in out.resources if r["binding"]]
        ),
        "diagnostics": encode(out.diagnostics),
    }


def _lanes(panel: str, book: BudgetBook) -> Iterator[Spec]:
    for plan, menu in book.spectra.items():
        fee: float = 1.0 if plan == "API" else float(book.fees[plan])
        header: Spec = {"panel": panel, "plan": plan, "monthly_fee": fee}
        if not menu.bands:
            yield {
                **header,
                "price_from": 0.0,
                "price_to": 0.0,
                "starts": 0.0,
                "passes": 0.0,
                "choices": "[]",
            }
        for i in reversed(range(len(menu.bands))):
            low, high = menu.price_span(i)
            point = menu.bands[i].endpoint
            shares: dict[str, float] = menu.curve.recipes[point.label]
            picks: list[Route] = [book.routes[int(key)] for key in shares]
            yield {
                **header,
                "price_from": low,
                "price_to": high,
                "starts": 1 / point.cost,
                "passes": point.rate,
                "choices": encode(
                    dispatch(picks, np.array(list(shares.values())) / point.cost)
                ),
            }


def _budgets(routes: list[Route], lanes: list[Spec]) -> Iterator[Spec]:
    objectives: tuple[Objective, ...] = ("spi", "passes", "net")
    for panel in sorted({r.panel for r in routes}):
        selected: list[Route] = [r for r in routes if r.panel == panel]
        book: BudgetBook = BudgetBook.of(selected)
        lanes.extend(_lanes(panel, book))
        for objective in objectives:
            for band in budget_curve(
                book, objective=objective, exclusive=_families(selected)
            ):
                yield {
                    "panel": panel,
                    "objective": objective,
                    "monthly_from_inclusive": band.start,
                    "monthly_to_exclusive": band.stop,
                    "plans": encode(band.plans),
                    "weekly_value_at_start": band.value(band.start),
                    "api_weekly_per_monthly_usd": band.marginal,
                    "gain_over_pure_api": band.gain,
                }


def run(data: Path, destination: Path) -> None:
    """Write all optimal operating points and SPI price intervals."""
    (destination / "examples").mkdir(parents=True, exist_ok=True)
    book: dict[Shelf, list[Listing]] = market(data)
    records: list[Route] = from_book(book)
    converted: list[Route] = from_book(
        {k: v for k, v in book.items() if k[0] == "terminal"},
        usd_per_cny=REFERENCE_USD_PER_CNY,
    )
    terminal: list[Listing] = [
        r
        for (panel, lane, _), menu in book.items()
        if panel == "terminal" and lane in ("api", "subscription")
        for r in menu
    ]
    open_models: list[str] = sorted(
        {r.model for r in terminal if r.api.weights == "open"}
    )
    legacy_models: list[str] = sorted(
        {r.model for r in terminal if r.api.status == "legacy"}
    )
    cases: dict[str, Spec] = dict(_cases(records, open_models, legacy_models))
    cases["xcurrency"] = {
        "workload": {"terminal": 1},
        "budget": 20,
        "exclusive": _families(converted),
        "usd_per_cny": REFERENCE_USD_PER_CNY,
    }
    cases["xcurrency-open"] = {**cases["xcurrency"], "models": open_models}
    summaries: list[Spec] = []
    panels: list[Spec] = []
    dispatches: list[Spec] = []
    frontier: list[Spec] = []
    for name, spec in cases.items():
        terms: Spec = dict(spec)
        fx: float | None = terms.pop("usd_per_cny", None)
        for goal in ("passes", "net", "spi"):
            config: Spec = {**terms, "objective": goal}
            req: Request = Request.from_dict(config)
            out: Solution = solve(records if fx is None else converted, req)
            summaries.append({**_summary(name, req, out), "usd_per_cny": fx})
            for panel in out.panels:
                panels.append({"scenario": name, "objective": goal, **panel})
            for choice in out.choices:
                dispatches.append({"scenario": name, "objective": goal, **choice})
            for interval in out.frontier:
                frontier.append(
                    {
                        "scenario": name,
                        **interval,
                        "choices": encode(interval["choices"]),
                    }
                )
            if name in (
                "gpt62-seat-q625",
                "mixed-compact",
                "owned-time",
                "xcurrency",
            ) and goal in (
                "passes",
                "spi",
            ):
                (destination / "examples" / f"{name}-{goal}.json").write_text(
                    json.dumps(
                        {**spec, "objective": goal}, indent=2, ensure_ascii=False
                    )
                    + "\n",
                    encoding="utf-8",
                    newline="\n",
                )
    (destination / "scenarios.json").write_text(
        json.dumps(cases, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
        newline="\n",
    )
    write(destination / "summary.csv", summaries)
    write(destination / "panels.csv", panels)
    write(destination / "dispatch.csv", dispatches)
    write(destination / "frontier.csv", frontier)
    lanes: list[Spec] = []
    write(destination / "budgets.csv", _budgets(records, lanes))
    write(destination / "lanes.csv", lanes)
