"""Common-menu counterfactuals and robust plans across evaluation implementations."""

from __future__ import annotations

import json
from collections import defaultdict
from collections.abc import Iterator, Sequence
from dataclasses import dataclass
from math import fsum
from pathlib import Path
from typing import Any

from scipy.optimize import OptimizeResult, linprog

from reprod_lab.capacity import Action, Allocation, Curve, allocation, project
from reprod_lab.catalog import PANELS, Catalog, rows
from reprod_lab.metering import Quote, Scenario, price_actions

type Result = dict[str, Any]
type Menu = dict[str, Action]


def _portable(
    plan: Allocation | None, target: Menu, demand: float | None
) -> Allocation | None:
    """Freeze task shares but permit delivery volume to adapt to realized costs."""
    if not plan:
        return None
    one: Allocation = allocation(target, plan.shares)
    jobs: float = min(
        1 / max(one.usage.values()), demand if demand is not None else float("inf")
    )
    return allocation(target, {k: v * jobs for k, v in plan.shares.items()})


def robust(
    menus: Sequence[Menu], floor: float, demand: float | None
) -> list[Allocation]:
    """Maximize worst-case passes with one ex ante count vector in every state."""
    labels: list[str] = sorted(set.intersection(*(set(m) for m in menus)))
    if not labels:
        return []
    bounds: list[list[float]] = []
    rhs: list[float] = []
    for m in menus:
        for resource in sorted({key for k in labels for key in m[k].use}):
            bounds.append([m[k].use.get(resource, 0) for k in labels] + [0.0])
            rhs.append(1.0)
        bounds.append([floor - m[k].p for k in labels] + [0.0])
        bounds.append([-m[k].p for k in labels] + [1.0])
        rhs.extend([0.0, 0.0])
    if demand is not None:
        bounds.append([1.0] * len(labels) + [0.0])
        rhs.append(demand)
    result: OptimizeResult = linprog(
        [0.0] * len(labels) + [-1.0], A_ub=bounds, b_ub=rhs, method="highs"
    )
    if not result.success:
        raise ArithmeticError(result.message)
    if -result.fun <= 1e-10:
        return []
    counts: dict[str, float] = {
        label: float(n)
        for label, n in zip(labels, result.x[:-1], strict=True)
        if n > 1e-9
    }
    return [allocation(menu, counts) for menu in menus]


def _menu(quotes: list[Quote]) -> Menu:
    return {q.action.label: q.action for q in quotes}


def within_class(
    actions: Sequence[Action],
    proportions: dict[str, float],
    minimum: dict[str, float],
    pooled_floor: float,
    demand: float | None,
) -> Allocation | None:
    """Keep admission proportions fixed and enforce each workflow's own floor."""
    resources: list[str] = sorted({r for a in actions for r in a.use})
    a_ub: list[list[float]] = [[a.use.get(r, 0) for a in actions] for r in resources]
    limits: list[float] = [1.0] * len(resources)
    if demand is not None:
        a_ub.append([1.0] * len(actions))
        limits.append(demand)
    a_ub.append([pooled_floor - a.p for a in actions])
    limits.append(0.0)
    for group, target in minimum.items():
        a_ub.append([target - a.p if a.group == group else 0.0 for a in actions])
        limits.append(0.0)
    a_eq: list[list[float]] = [
        [float(a.group == g) - fraction for a in actions]
        for g, fraction in list(proportions.items())[:-1]
    ]
    result: OptimizeResult = linprog(
        [-a.p for a in actions],
        A_ub=a_ub,
        b_ub=limits,
        A_eq=a_eq,
        b_eq=[0.0] * len(a_eq),
        method="highs",
    )
    if not result.success:
        raise ArithmeticError(result.message)
    if -result.fun <= 1e-10:
        return None
    return allocation(
        {a.label: a for a in actions},
        {a.label: float(n) for a, n in zip(actions, result.x, strict=True) if n > 1e-9},
    )


def class_performance(offer: Allocation | None, choices: Sequence[Action]) -> str:
    if not offer:
        return ""
    rates: dict[str, float] = {}
    for group in sorted({a.group for a in choices}):
        population: list[Action] = [a for a in choices if a.group == group]
        volume: float = fsum(offer.counts.get(a.label, 0) for a in population)
        if volume:
            rates[group] = (
                fsum(offer.counts.get(a.label, 0) * a.p for a in population) / volume
            )
    return json.dumps(rates, sort_keys=True)


def implementations(catalog: Catalog) -> Iterator[Result]:
    """Match both model AND effort, varying only the source evaluation table."""
    a: dict[str, list[Quote]] = price_actions(catalog, "terminal", Scenario())
    for panel in ("vals", "native"):
        b: dict[str, list[Quote]] = price_actions(catalog, panel, Scenario())
        for plan in sorted(a.keys() & b.keys()):
            source, target = _menu(a[plan]), _menu(b[plan])
            labels: list[str] = sorted(set(source) & set(target))
            if not labels:
                continue
            first: Curve = project([source[k] for k in labels])
            second: Curve = project([target[k] for k in labels])
            for q in (0.0, 0.55, 0.60, 0.65):
                for demand in (20, None):
                    fitted: Allocation | None = first.choose(q, demand)
                    transferred: Allocation | None = _portable(fitted, target, demand)
                    if_known: Allocation | None = second.choose(q, demand)
                    joint: list[Allocation] = robust([source, target], q, demand)
                    yield {
                        "plan": plan,
                        "train": "terminal",
                        "test": panel,
                        "common_choices": len(labels),
                        "floor": q,
                        "demand": demand,
                        "in_sample": fitted.solved if fitted else None,
                        "transferred": transferred.solved if transferred else None,
                        "transferred_p": transferred.p if transferred else None,
                        "transferred_meets_floor": int(transferred.p >= q - 1e-9)
                        if transferred
                        else None,
                        "target_optimum": if_known.solved if if_known else None,
                        "robust_worst": min(x.solved for x in joint) if joint else None,
                        "robust_task_shares": json.dumps(
                            joint[0].shares, sort_keys=True
                        )
                        if joint
                        else "",
                        "train_task_shares": json.dumps(fitted.shares, sort_keys=True)
                        if fitted
                        else "",
                    }


def menu_effect(catalog: Catalog) -> Iterator[Result]:
    """Decompose a quota-source or upgrade change into menu and meter effects."""
    for panel in PANELS:
        base: dict[str, list[Quote]] = price_actions(catalog, panel, Scenario())
        alternate: dict[str, list[Quote]] = price_actions(
            catalog, panel, Scenario(openai_source="md")
        )
        for old, new, kind in (
            ("ChatGPT Plus", "ChatGPT Plus", "ip_to_md"),
            ("ChatGPT Plus", "ChatGPT Pro 100", "upgrade"),
            ("Claude Pro", "Claude Max", "upgrade"),
            ("Claude Max", "Claude Ultra", "upgrade"),
            ("Google AI Pro", "Google AI Ultra 5x", "upgrade"),
            ("OpenCode Go", "OpenCode Go Plus", "upgrade"),
            ("GitHub Copilot Pro", "GitHub Copilot Pro+", "upgrade"),
        ):
            if old not in base or new not in base:
                continue
            a, b = (
                _menu(base[old]),
                _menu((alternate if kind == "ip_to_md" else base)[new]),
            )
            labels: list[str] = sorted(set(a) & set(b))
            if not labels:
                continue
            curves: list[Curve] = [
                project(list(menu.values()))
                for menu in (
                    a,
                    {k: a[k] for k in labels},
                    {k: b[k] for k in labels},
                    b,
                )
            ]
            for q, d in ((0.0, None), (0.6, None), (0.0, 20)):
                allocations: list[Allocation | None] = [c.choose(q, d) for c in curves]
                v: list[float | None] = [x.solved if x else None for x in allocations]
                yield {
                    "panel": panel,
                    "change": kind,
                    "from": old,
                    "to": new,
                    "demand": d,
                    "floor": q,
                    "n_from": len(a),
                    "n_intersection": len(labels),
                    "n_to": len(b),
                    "old": v[0],
                    "old_common": v[1],
                    "new_common": v[2],
                    "new": v[3],
                    "change_on_common": v[2] / v[1] - 1
                    if v[1] and v[2] is not None
                    else None,
                    "increment_per_week": v[3] - v[0]
                    if v[3] is not None and v[0] is not None
                    else None,
                }


@dataclass(frozen=True)
class ExpertRange:
    lower: float
    proportional: float
    upper: float


def category_bounds(data: Path) -> dict[tuple[str, str], ExpertRange]:
    """Sharp bounds using three trials per task and published category counts.

    Pair each category's successes with the shortest or longest task slots.
    The middle value assumes random matching within each category.
    """
    estimates: defaultdict[str, list[float]] = defaultdict(list)
    for r in rows(data / "observations/expert_hours.csv"):
        estimates[r["category"].lower()].append(float(r["hours"]))
    values: defaultdict[tuple[str, str], list[ExpertRange]] = defaultdict(list)
    for r in rows(data / "observations/vals_categories.csv"):
        slots: list[float] = sorted(3 * estimates[r["category"]])
        n: int = int(r["successes"])
        if len(slots) != int(r["trials"]) or not 0 <= n <= len(slots):
            raise ValueError(f"Unmatched category {r}")
        values[r["model"], r["effort"]].append(
            ExpertRange(
                fsum(slots[:n]),
                n * fsum(slots) / len(slots),
                fsum(slots[len(slots) - n :]),
            )
        )
    return {
        label: ExpertRange(
            *(
                fsum(getattr(v, col) for v in group) / 198
                for col in (
                    "lower",
                    "proportional",
                    "upper",
                )
            )
        )
        for label, group in values.items()
    }


def hours_by_policy(catalog: Catalog, data: Path, s: Scenario) -> Iterator[Result]:
    """Keep the original quantity-optimal allocation fixed for every valuation."""
    bounds: dict[tuple[str, str], ExpertRange] = category_bounds(data)
    for plan, quotes in sorted(price_actions(catalog, "vals", s).items()):
        solution: Allocation | None = project([q.action for q in quotes]).choose(
            demand=20
        )
        assert solution
        totals: dict[str, float] = {}
        for col in ("lower", "proportional", "upper"):
            totals[col] = fsum(
                solution.counts.get(q.action.label, 0)
                * getattr(bounds[q.obs.model, q.obs.effort], col)
                for q in quotes
            )
        yield {
            "plan": plan,
            "incoming": 20,
            "admitted": solution.jobs,
            "delivered": solution.solved,
            "allocated_review_hours": (s.review_hours or 0)
            * solution.usage.get("review-hours", 0),
            **{f"passed_expert_hours_{k}": v for k, v in totals.items()},
        }
