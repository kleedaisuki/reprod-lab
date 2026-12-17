"""Export an offline, interactive reader for the computed binary-task frontiers."""

from __future__ import annotations

import json
from itertools import combinations
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

from reprod_lab.capacity import Curve, allocation, project, single_pool
from reprod_lab.catalog import WEEKS_PER_MONTH, Catalog, rows
from reprod_lab.metering import Scenario
from reprod_lab.study.baseline import KEY_PLANS, WORKWEEK, Offer, compare

PANELS: dict[str, str] = {
    "terminal": "终端任务 · AA 统一框架",
    "native": "终端任务 · 官方榜单",
    "vals": "终端任务 · Vals AI",
    "science": "科研任务 · AA",
    "automation": "业务自动化 · Zapier",
    "documents": "长文档问答 · AA",
    "rebench": "代码修复 · SWE-rebench",
}


def _offer(offer: Offer, sources: dict[str, int], *, breakdown: bool) -> dict[str, Any]:
    def link(url: str) -> int:
        if urlparse(url).scheme not in {"https", "http"}:
            raise ValueError(f"{offer.plan}: expected public source URL, got {url!r}")
        return sources.setdefault(url, len(sources))

    labels: dict[str, int] = {q.action.label: i for i, q in enumerate(offer.quotes)}

    def knots(curve: Curve) -> list[dict[str, Any]]:
        return [
            {
                "p": k.p,
                "c": k.cost,
                "binding": [
                    key.split(":")[-1]
                    for key in allocation(
                        curve.actions,
                        {
                            label: share / k.cost
                            for label, share in curve.recipes[k.label].items()
                        },
                    ).binding
                ],
                "shares": {
                    labels[label]: share
                    for label, share in curve.recipes[k.label].items()
                },
            }
            for k in curve.knots
        ]

    groups: dict[str, list[int]] = {}
    joint: dict[str, list[dict[str, Any]]] = {}
    if breakdown:
        for i, quote in enumerate(offer.quotes):
            groups.setdefault(quote.obs.model, []).append(i)
        # A pair may share the weekly pool while only one model also hits
        # a subcap. Retain the joint LP in that case; otherwise the reader
        # can merge the rows directly without a quadratic snapshot.
        if len(groups) > 1 and not single_pool([q.action for q in offer.quotes]):
            for left, right in combinations(groups.values(), 2):
                joint[f"{left[0]}:{right[0]}"] = knots(
                    project([offer.quotes[i].action for i in left + right])
                )
    return {
        "joint": joint,
        "fee": offer.quotes[0].meter.price,
        "actions": [
            [
                q.action.label,
                q.action.p,
                max(q.action.use.values()),
                link(q.obs.source),
                link(q.meter.row["source_url"]),
                q.obs.harness,
                q.obs.usd,
            ]
            for q in offer.quotes
        ],
        "knots": knots(offer.curve),
        "models": {
            name: {
                "ids": indices,
                "knots": knots(project([offer.quotes[i].action for i in indices])),
            }
            for name, indices in groups.items()
        },
    }


def _replay(path: Path) -> dict[str, Any]:
    """Keep the holdout runs distinct from the adjustable mean-cost envelopes."""
    base: dict[str, dict[str, Any]] = {}
    interactive: float | None = None
    methods: set[str] = {
        "feedback_then_retry",
        "feedback",
        "mixed_for_week",
        "maximum_pass_rate",
        "maximum_pass_then_retry",
        "rate_then_retry",
        "rate_then_recover",
        "feedback_then_recover",
    }
    for r in rows(path):
        if (r["scenario"], r["method"], r["plan"]) == (
            "interactive",
            "feedback_then_retry",
            "Claude Pro",
        ):
            interactive = float(r["mean"])
        if r["scenario"] != "base" or r["method"] not in methods:
            continue
        base.setdefault(r["method"], {})[r["plan"]] = {
            "n": int(r["n_weeks"]),
            "k": int(r["actions"]),
            "mean": float(r["mean"]),
            "p10": float(r["p10"]),
            "p90": float(r["p90"]),
            "pr": float(r["pr_at_least_12"]),
            "reaches": json.loads(r.get("weeks_reaching_each_target") or "null"),
            "steady": float(r["lower_of_two_weeks"])
            if r.get("lower_of_two_weeks")
            else None,
            "at90": int(r["jobs_at_90pct"]) if r.get("jobs_at_90pct") else None,
            "unmetered": float(r["unmetered_fixed"])
            if r.get("unmetered_fixed")
            else None,
            "unconstrained": float(r["unconstrained_fixed"])
            if r.get("unconstrained_fixed")
            else None,
            "hours": float(r["review_hours"]),
            "checks": float(r["checks"]),
            "shares": json.loads(r["planned_first_shares"]),
            "retry": json.loads(r.get("conditional_retry_shares") or "{}"),
        }
    if "feedback_then_retry" not in base:
        raise ValueError(f"{path}: missing the primary held-out replay")
    return {"base": base, "interactive": interactive}


def build(
    catalog: Catalog, destination: Path, *, replay_path: Path | None = None
) -> None:
    """Write all quoted alternatives and exact attainable knots into one document."""
    data: dict[str, dict[str, Any]] = {}
    sources: dict[str, int] = {}
    for panel in PANELS:
        cases: dict[str, Scenario] = {"base": Scenario(), "five": Scenario(windows=5)}
        if panel in ("native", "vals", "rebench"):
            cases["work"] = WORKWEEK
        data[panel] = {
            case: {
                x.plan: _offer(x, sources, breakdown=case == "base")
                for x in compare(catalog, panel, scenario)
            }
            for case, scenario in cases.items()
        }
    payload: str = json.dumps(
        {
            "data": data,
            "urls": list(sources),
            "labels": PANELS,
            "main": (*KEY_PLANS[:6], *KEY_PLANS[8:11]),
            "weeks": WEEKS_PER_MONTH,
            "replay": _replay(replay_path) if replay_path is not None else None,
        },
        ensure_ascii=False,
        allow_nan=False,
        separators=(",", ":"),
    ).replace("<", "\\u003c")
    template: str = (
        Path(__file__).with_name("calculator.html").read_text(encoding="utf-8")
    )
    destination.parent.mkdir(exist_ok=True, parents=True)
    destination.write_text(
        template.replace("{{FROZEN}}", payload), encoding="utf-8", newline="\n"
    )
