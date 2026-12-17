"""Reproducible plan comparisons and identification experiments (offline)."""

from __future__ import annotations

import csv
import hashlib
import json
import platform
from collections import defaultdict
from collections.abc import Iterable, Iterator, Sequence
from dataclasses import dataclass, replace
from itertools import pairwise
from math import fsum
from pathlib import Path
from typing import Any

import numpy as np
import scipy

from reprod_lab.capacity import Action, Allocation, Curve, integer_week, project
from reprod_lab.catalog import (
    EFFORTS,
    PANELS,
    PARTIAL_CREDIT,
    WEEKS_PER_MONTH,
    Catalog,
    rows,
)
from reprod_lab.frontier import Mix, Moments, Point, hull, interpolation_mix, moments
from reprod_lab.metering import Quote, Scenario, price_actions
from reprod_lab.simulation import observed, paired, replay
from reprod_lab.simulation import variants as replay_variants
from reprod_lab.simulation.reliability import recover_curves
from reprod_lab.simulation.service import WeeklyOutput
from reprod_lab.study import centroid as centroid_study
from reprod_lab.study import clocks as saturated_clocks
from reprod_lab.study import holdout as saturation_holdout
from reprod_lab.study import records as saturation_records
from reprod_lab.study import transfer
from reprod_lab.study import work as saturated_work

type Result = dict[str, Any]
WORKWEEK: Scenario = Scenario(windows=5, agent_hours=20, review_hours=3)
KEY_PLANS: tuple[str, ...] = (
    "ChatGPT Plus",
    "Claude Pro",
    "Google AI Pro",
    "OpenCode Go",
    "OpenCode Go Plus",
    "GitHub Copilot Pro+",
    "Kilo Pass Starter",
    "Command Code Pro",
    "ChatGPT Pro 100",
    "Claude Max",
    "Google AI Ultra 5x",
    "ChatGPT Pro 200",
    "Claude Ultra",
    "Google AI Ultra 20x",
)


def _mapping(d: dict[str, float]) -> str:
    return json.dumps(
        {k: round(v, 10) for k, v in sorted(d.items()) if v > 1e-10}, ensure_ascii=False
    )


def save(path: Path, records: Iterable[Result]) -> None:
    data: Iterator[Result] = iter(records)
    first: Result = next(data)
    path.parent.mkdir(exist_ok=True, parents=True)
    with path.open("w", encoding="utf-8", newline="") as stream:
        writer: csv.DictWriter = csv.DictWriter(
            stream, fieldnames=list(first), lineterminator="\n"
        )
        writer.writeheader()
        writer.writerow(first)
        writer.writerows(data)


@dataclass(frozen=True)
class Offer:
    panel: str
    plan: str
    quotes: list[Quote]
    curve: Curve
    burst: bool = False

    @property
    def identity(self) -> Result:
        currency, fee = self.quotes[0].meter.price
        return {
            "panel": self.panel,
            "plan": self.plan,
            "currency": currency,
            "monthly_fee": fee,
            "choices": len(self.quotes),
            "units": "credit_equivalents"
            if self.panel in PARTIAL_CREDIT
            else "expected_passes",
        }

    def result(
        self,
        floor: float,
        demand: float | None = None,
        *,
        integer: bool = False,
        atomic_windows: int | None = None,
    ) -> Result:
        selected: Allocation | None
        if integer or atomic_windows is not None:
            if demand is not None and not float(demand).is_integer():
                raise ValueError("Integer-week demand must be a whole number")
            selected = integer_week(
                list(self.curve.actions.values()),
                floor,
                int(demand) if demand is not None else None,
                atomic_windows=atomic_windows,
            )
        else:
            selected = self.curve.choose(floor, demand)
        starts: float | None = None
        utility: float | None = None
        price: float = self.quotes[0].meter.price[1]
        if selected:
            starts = fsum(
                selected.counts.get(q.action.label, 0) * q.starts for q in self.quotes
            )
            exhausts_month: bool = self.burst and any(
                k.endswith(":month") and u * WEEKS_PER_MONTH > 1 + 1e-9
                for k, u in selected.usage.items()
            )
            if selected.solved > 0 and not exhausts_month:
                utility = price / (WEEKS_PER_MONTH * selected.solved)
        return {
            **self.identity,
            "demand": demand,
            "floor": floor,
            "integer_week": int(integer or atomic_windows is not None),
            "atomic_windows": atomic_windows,
            "feasible": int(selected is not None),
            "max_rate": self.curve.knots[-1].p,
            "admitted": selected.jobs if selected else None,
            "attempts": starts,
            "p_admitted": selected.p if selected and selected.jobs else None,
            "delivered": selected.solved if selected else None,
            "incoming_share": selected.solved / demand if selected and demand else None,
            "fee_per_delivery": utility,
            "binding": " | ".join(
                sorted(
                    selected.binding
                    + (
                        ["demand"]
                        if demand is not None and abs(selected.jobs - demand) < 1e-7
                        else []
                    )
                )
            )
            if selected
            else "",
            "shares": _mapping(selected.shares) if selected else "",
            "usage": _mapping(selected.usage) if selected else "",
        }

    def summary(self) -> Result:
        chain: tuple[Point, ...] = self.curve.knots
        shape: Moments = moments(chain)
        pure: list[Point] = [
            Point(q.action.label, q.action.p, max(q.action.use.values()))
            for q in self.quotes
        ]
        # Threshold chosen after observing service requirements, restricted
        # to a single policy. Area is exactly a sum of rectangles.
        envelope: tuple[Point, ...] = tuple(sorted(pure, key=lambda a: a.p))
        single_area: float = 0.0
        best: float = 0.0
        for j in range(len(envelope) - 1, -1, -1):
            best = max(best, envelope[j].rate)
            single_area += best * (envelope[j].p - (envelope[j - 1].p if j else 0))
        result: Result = {
            **self.identity,
            "max_rate": chain[-1].p,
            "capacity": chain[0].rate,
            "saturation_demand": 1 / chain[0].cost,
            "quality_area": shape.area,
            "centroid_q": shape.centroid_q,
            "centroid_y": shape.centroid_y,
            "single_choice_area": single_area,
            "best_fixed_p2_per_cost": max(r.p * r.rate for r in pure),
            "mean_at_uniform_demand_0_100": self.curve.mean_over_demand(100),
        }
        for d in (5, 10, 20, 50, 100):
            value: Allocation | None = self.curve.choose(demand=d)
            result[f"arrivals_{d}"] = value.solved if value else None
        for j in (30, 40, 50, 55, 60, 65, 70, 75, 80):
            value = self.curve.choose(floor=j / 100)
            result[f"floor_{j}"] = value.solved if value else None
        return result


def compare(
    catalog: Catalog,
    panel: str,
    scenario: Scenario,
    plans: Sequence[str] = (),
    *,
    per_action_floor: float = 0,
) -> Iterator[Offer]:
    priced: dict[str, list[Quote]] = price_actions(catalog, panel, scenario)
    for plan in plans or sorted(priced):
        choices: list[Quote] = [
            q for q in priced.get(plan, []) if q.action.p >= per_action_floor
        ]
        if choices:
            yield Offer(
                panel,
                plan,
                choices,
                project([q.action for q in choices]),
                scenario.burst,
            )


def _knots(offers: Sequence[Offer]) -> Iterator[Result]:
    for offer in offers:
        for i, vertex in enumerate(offer.curve.knots):
            yield {
                "panel": offer.panel,
                "plan": offer.plan,
                "vertex": i,
                "p": vertex.p,
                "starts": 1 / vertex.cost,
                "delivered": vertex.rate,
                "shares": _mapping(offer.curve.recipes[vertex.label]),
            }


def _charges(offers: Sequence[Offer]) -> Iterator[Result]:
    for offer in offers:
        for q in offer.quotes:
            yield {
                "panel": offer.panel,
                "plan": offer.plan,
                "model": q.obs.model,
                "effort": q.obs.effort,
                "harness": q.obs.harness,
                "observation_id": q.obs.source_id,
                "meter_id": q.meter.key,
                "p": q.action.p,
                "api_usd": q.obs.usd,
                "method": q.method,
                "charges": json.dumps(q.action.use, sort_keys=True),
                "starts_if_alone": 1 / max(q.action.use.values()),
                "delivered_if_alone": q.action.p / max(q.action.use.values()),
                "benchmark_url": q.obs.source,
                "quota_url": q.meter.row["source_url"],
            }


def _ladders(offers: Sequence[Offer]) -> Iterator[Result]:
    """Two genuine centroid policies, their geometry, and attainable envelopes."""
    for offer in offers:
        groups: defaultdict[str, list[Point]] = defaultdict(list)
        for q in offer.quotes:
            if q.obs.effort in EFFORTS and q.obs.effort not in ("none", "persistent"):
                groups[q.obs.model].append(
                    Point(q.obs.effort, q.action.p, max(q.action.use.values()))
                )
        for model, points in sorted(groups.items()):
            if len(points) < 2 or not any(r.p for r in points):
                continue
            points.sort(key=lambda r: EFFORTS.index(r.label))
            asc: Mix = interpolation_mix(points)
            centroid: Mix = interpolation_mix(points, weight_by_success=True)
            in_cost: Mix = interpolation_mix(
                points, by_cost=True, weight_by_success=True
            )
            chain: tuple[Point, ...] = hull(points)
            shape: Moments = moments(chain)
            # Directly compare the curve centroid with the most productive
            # feasible policy at the centroid's own achieved mean success.
            curve: Curve = project(
                [Action(r.label, r.p, {"meter": r.cost}) for r in points]
            )
            matched: Allocation | None = curve.choose(min(centroid.p, chain[-1].p))
            assert matched is not None
            yield {
                "panel": offer.panel,
                "plan": offer.plan,
                "model": model,
                "k": len(points),
                "efficient_tiers": "|".join(r.label for r in chain),
                "simple_capacity": chain[0].rate,
                "max_p": chain[-1].p,
                "uniform_rank_p": asc.p,
                "uniform_rank_delivered": asc.rate,
                "success_centroid_p": centroid.p,
                "region_centroid_p": centroid.p / 2,
                "success_centroid_charge": centroid.cost,
                "success_centroid_delivered": centroid.rate,
                "cost_centroid_p": in_cost.p,
                "cost_centroid_delivered": in_cost.rate,
                "optimal_at_centroid_p": matched.solved,
                "gain_at_matched_floor": matched.solved / centroid.rate - 1,
                "optimal_shares": _mapping(matched.shares),
                "centroid_shares": _mapping(centroid.shares),
                "frontier_area": shape.area,
                "frontier_centroid_q": shape.centroid_q,
                "frontier_centroid_y": shape.centroid_y,
            }


def _stress_offers(
    catalog: Catalog, *, sustained: bool = False
) -> Iterator[tuple[str, Offer]]:
    """Each sensitivity holds the panel and goal fixed within one comparison."""
    scenarios: dict[str, Scenario] = {
        "base": Scenario(),
        "three_windows": Scenario(windows=3),
        "five_windows": Scenario(windows=5),
        "ten_windows": Scenario(windows=10),
        "interactive_five": Scenario(windows=5, claude_mode="interactive"),
        "interactive": Scenario(claude_mode="interactive"),
        "first_party_api_proxy": Scenario(reference=True),
        "google_p25": Scenario(google_source="p25"),
        "google_p75": Scenario(google_source="p75"),
        "modeldial": Scenario(openai_source="md"),
        "pro200_hn": Scenario(openai_source="hn"),
        "pro200_sa": Scenario(openai_source="sa"),
        "separate_pools": Scenario(extras=True),
        "no_ember": Scenario(omit=frozenset({"Muse Ember 1.1"})),
        "no_ember_or_deepseek": Scenario(
            omit=frozenset({"Muse Ember 1.1", "DeepSeek V4.1 Flash 1214"})
        ),
        "peak_prices": Scenario(peak_share=1.0),
        "busy_week": Scenario(burst=True),
        "welcome": Scenario(starter=True),
        "no_flex": Scenario(github_base=True),
        "fusion_promo": Scenario(fusion_discount=True),
    }
    for panel in ("terminal", "native", "vals"):
        variants: dict[str, Scenario] = scenarios.copy()
        if panel in ("native", "vals"):
            variants.update(
                {
                    "personal": WORKWEEK,
                    "personal_interactive": replace(
                        WORKWEEK, claude_mode="interactive"
                    ),
                    "personal_half_capacity": replace(WORKWEEK, available=0.5),
                    "personal_no_ember": replace(
                        WORKWEEK, omit=frozenset({"Muse Ember 1.1"})
                    ),
                    "personal_no_ember_or_deepseek": replace(
                        WORKWEEK,
                        omit=frozenset({"Muse Ember 1.1", "DeepSeek V4.1 Flash 1214"}),
                    ),
                    "personal_peak": replace(WORKWEEK, peak_share=1.0),
                    "serial_40h": Scenario(agent_hours=40),
                    "serial_168h": Scenario(agent_hours=168),
                }
            )
        if panel == "native":
            variants.update(
                {
                    "two_tries": Scenario(max_tries=2),
                    "five_tries": Scenario(max_tries=5),
                    "personal_two_tries": replace(WORKWEEK, max_tries=2),
                }
            )
        for label, scenario in variants.items():
            if sustained and (scenario.burst or label.startswith("personal")):
                continue
            for offer in compare(catalog, panel, scenario):
                if label.startswith("google_") and not offer.plan.startswith("Google"):
                    continue
                if label.startswith("pro200_") and offer.plan != "ChatGPT Pro 200":
                    continue
                if label == "modeldial" and offer.plan != "ChatGPT Plus":
                    continue
                if label.startswith("interactive") and not offer.plan.startswith(
                    "Claude"
                ):
                    continue
                if label == "welcome" and not offer.plan.startswith("Kilo"):
                    continue
                if label in ("no_flex", "fusion_promo") and not offer.plan.startswith(
                    "GitHub"
                ):
                    continue
                if "no_ember" in label and not offer.plan.startswith("OpenCode"):
                    continue
                if label == "peak_prices" and not offer.plan.startswith(
                    ("OpenCode", "Command", "GLM")
                ):
                    continue
                yield label, offer


def _stress(catalog: Catalog) -> Iterator[Result]:
    for label, offer in _stress_offers(catalog):
        for q, d in ((0.0, None), (0.6, None), (0.0, 20), (0.6, 20)):
            yield {"scenario": label, **offer.result(q, d)}


def _office(catalog: Catalog) -> Iterator[Result]:
    for panel in ("native", "vals"):
        for offer in compare(catalog, panel, WORKWEEK):
            for floor in (0.0, 0.6):
                yield offer.result(floor, 20)
                yield offer.result(floor, 20, integer=True)
                yield offer.result(floor, 20, atomic_windows=WORKWEEK.windows)


def _routing(catalog: Catalog) -> Iterator[Result]:
    """Keep the incoming mix fixed; compare blind allocation to a known class."""
    mix: dict[str, float] = {"terminal": 0.50, "science": 0.25, "documents": 0.25}
    inputs: dict[str, dict[str, list[Quote]]] = {
        panel: price_actions(catalog, panel, Scenario()) for panel in mix
    }
    for plan in sorted(set.intersection(*(set(tab) for tab in inputs.values()))):
        per_group: dict[str, dict[str, Action]] = {
            group: {q.action.label: q.action for q in plans[plan]}
            for group, plans in inputs.items()
        }
        common: list[str] = sorted(
            set.intersection(*(set(d) for d in per_group.values()))
        )
        if not common:
            continue
        blind: list[Action] = []
        routed: list[Action] = []
        for label in common:
            resource: defaultdict[str, float] = defaultdict(float)
            mean: float = 0.0
            for group, proportion in mix.items():
                action: Action = per_group[group][label]
                routed.append(replace(action, group=group, label=f"{group}: {label}"))
                mean += proportion * action.p
                for k, u in action.use.items():
                    resource[k] += proportion * u
            blind.append(Action(label, mean, dict(resource)))
        naive: Curve = project(blind)
        tailored: Curve = project(routed, mix)
        for q, d in ((0.0, None), (0.50, None), (0.0, 20), (0.50, 20)):
            a: Allocation | None = naive.choose(q, d)
            b: Allocation | None = tailored.choose(q, d)
            guarded: Allocation | None = transfer.within_class(
                routed,
                mix,
                {"terminal": 0.55, "science": 0.50, "documents": 0.20},
                q,
                d,
            )
            yield {
                "plan": plan,
                "common_choices": len(common),
                "floor": q,
                "demand": d,
                "blind": a.solved if a else None,
                "class_routed": b.solved if b else None,
                "gain": b.solved / a.solved - 1 if a and a.solved and b else None,
                "blind_admitted_p": a.p if a else None,
                "class_routed_admitted_p": b.p if b else None,
                "blind_shares": _mapping(a.shares) if a else "",
                "by_class_shares_of_total": _mapping(b.shares) if b else "",
                "by_class_p": transfer.class_performance(b, routed),
                "local_floors_delivered": guarded.solved if guarded else None,
                "local_floors_p": transfer.class_performance(guarded, routed),
                "local_floors_shares": _mapping(guarded.shares) if guarded else "",
            }


def _slippage(catalog: Catalog) -> Iterator[Result]:
    """Change one thing: the evaluation provider and its harness on the same suite."""
    panels: dict[str, dict[str, list[Quote]]] = {
        panel: price_actions(catalog, panel, Scenario())
        for panel in ("terminal", "native")
    }
    for name in sorted(panels["terminal"].keys() & panels["native"].keys()):
        a, b = (
            {q.action.label: q for q in panels[panel][name]}
            for panel in ("terminal", "native")
        )
        for label in sorted(a.keys() & b.keys()):
            x: Quote = a[label]
            y: Quote = b[label]
            yield {
                "plan": name,
                "choice": label,
                "common_harness": x.obs.harness,
                "other_harness": y.obs.harness,
                "common_p": x.obs.p,
                "other_p": y.obs.p,
                "delta_p": y.obs.p - x.obs.p,
                "common_api": x.obs.usd,
                "other_reported_api": y.obs.usd,
                "common_week_fraction": max(x.action.use.values()),
                "other_week_fraction": max(y.action.use.values()),
                "other_over_common_deliveries": (
                    y.obs.p
                    / x.obs.p
                    * max(x.action.use.values())
                    / max(y.action.use.values())
                )
                if x.obs.p
                else None,
            }


def _field(data: Path) -> Iterator[Result]:
    for r in rows(data / "field/cycles.csv"):
        n: int = int(r["attempted_valid"])
        s: int = int(r["resolved_valid"])
        days: int = int(r["period_days"])
        burn: float = float(r["burn_pp"])
        api: float = float(r["api_cost_usd"])
        common: bool = (
            r["pool"] == "gemini-weekly" and r["date"] == "2026-11-19" and n == 6
        )
        yield {
            "date": r["date"],
            "plan": r["plan"],
            "policy": r["model_id"] + " / " + r["effort"],
            "n": n,
            "accepted": s,
            "p": s / n,
            "period_days": days,
            "period_pp": burn,
            "meter_basis": r["meter_basis"],
            "api_usd_total": api,
            "weekly_from_observed_burn": s * 700 / days / burn,
            "implied_usd_per_period": api * 100 / burn,
            "same_day_105_proxy": 105 * s / api if common else None,
            "same_day_proxy_relative_error": 1.05 * burn / api - 1 if common else None,
        }


def _intersections(offers: Sequence[Offer]) -> Iterator[Result]:
    """Exact breakpoints in served demand from piecewise affine supply."""
    by_panel: dict[tuple[str, str], Curve] = {
        (r.panel, r.plan): r.curve for r in offers
    }
    for panel in ("terminal", "native", "vals", "automation", "science"):
        for i, left in enumerate(KEY_PLANS[:8]):
            for right in KEY_PLANS[i + 1 : 8]:
                if (panel, left) not in by_panel or (panel, right) not in by_panel:
                    continue
                a, b = by_panel[(panel, left)], by_panel[(panel, right)]
                breaks: list[float] = sorted(
                    {0.0} | {1 / r.cost for r in (*a.knots, *b.knots)}
                )

                def difference(t: float, x: Curve = a, y: Curve = b) -> float:
                    one, two = x.choose(demand=t), y.choose(demand=t)
                    assert one and two
                    return one.solved - two.solved

                for u, v in pairwise(breaks):
                    m, n = difference(u), difference(v)
                    if m * n < 0 and min(abs(m), abs(n)) > 1e-8:
                        yield {
                            "panel": panel,
                            "left": left,
                            "right": right,
                            "demand_switch": u + (v - u) * m / (m - n),
                            "before": left if m > 0 else right,
                            "after": right if m > 0 else left,
                        }


def _service_curves(realized: Sequence[Result]) -> Iterator[Result]:
    """Keep the entire distribution available, including both extreme targets."""
    for r in realized:
        if r["scenario"] != "base":
            continue
        curve: WeeklyOutput = WeeklyOutput(
            r["n_weeks"], tuple(json.loads(r["weeks_reaching_each_target"]))
        )
        for point in curve.targets():
            yield {"plan": r["plan"], "method": r["method"], **point}


def _service_cost(
    offers: Sequence[Offer], points: Iterable[Result]
) -> Iterator[Result]:
    """Compare bills for the same service level and currency, preserving all ties."""
    meta: dict[str, Result] = {
        o.plan: o.identity for o in offers if o.panel == "native"
    }
    grouped: defaultdict[tuple[str, str, int], list[tuple[str, float, float]]] = (
        defaultdict(list)
    )
    for r in points:
        info: Result = meta[r["plan"]]
        grouped[r["method"], info["currency"], r["target"]].append(
            (r["plan"], info["monthly_fee"], r["pr_reached"])
        )
    for (method, currency, k), available in sorted(grouped.items()):
        for minimum in (0.50, 0.80, 0.90, 0.95):
            eligible: dict[str, float] = {
                key: price for key, price, p in available if p >= minimum
            }
            bill: float | None = min(eligible.values(), default=None)
            yield {
                "method": method,
                "currency": currency,
                "target": k,
                "required_probability": minimum,
                "compared": len(available),
                "eligible": len(eligible),
                "lowest_monthly_fee": bill,
                "plans_at_lowest_fee": " | ".join(
                    sorted(key for key, price in eligible.items() if price == bill)
                ),
            }


def _scorecards(
    offers: Sequence[Offer], realized: Sequence[Result]
) -> Iterator[Result]:
    """Keep simulated operation, price and the same-policy no-retry baseline together."""
    meta: dict[str, Result] = {
        r.plan: r.identity for r in offers if r.panel == "native"
    }
    table: dict[tuple[str, str], Result] = {
        (r["plan"], r["method"]): r for r in realized if r["scenario"] == "base"
    }
    for (plan, method), r in sorted(table.items()):
        if method != "feedback_then_retry":
            continue
        fee: float = meta[plan]["monthly_fee"]
        monthly_deliveries: float = r["mean"] * WEEKS_PER_MONTH
        high: Result = table[plan, "maximum_pass_then_retry"]
        yield {
            "plan": plan,
            "currency": meta[plan]["currency"],
            "monthly_fee": fee,
            "policies_with_full_telemetry": r["actions"],
            "unique_tasks_per_week": replay.D,
            "expected_verified": r["mean"],
            "p10": r["p10"],
            "median": r["median"],
            "p90": r["p90"],
            "pr_at_least_12": r["pr_at_least_12"],
            "mean_shortfall_12": r["mean_shortfall_12"],
            "jobs_at_90pct": r["jobs_at_90pct"],
            "lower_of_two_weeks": r["lower_of_two_weeks"],
            "weekly_gini": r["weekly_gini"],
            "centroid_jobs": r["centroid_jobs"],
            "centroid_probability": r["centroid_probability"],
            "expected_per_month": monthly_deliveries,
            "subscription_fee_per_delivery": fee / monthly_deliveries
            if monthly_deliveries > 0
            else None,
            "mean_expert_hours_passed": r["expert_hours_passed"],
            "review_hours": r["review_hours"],
            "attempts_reviewed": r["checks"],
            "mean_before_retries": table[plan, "feedback"]["mean"],
            "mean_fixed_mix": table[plan, "mixed_for_week"]["mean"],
            "mean_rate_then_retry": table[plan, "rate_then_retry"]["mean"],
            "mean_rate_then_recover": table[plan, "rate_then_recover"]["mean"],
            "mean_feedback_then_recover": table[plan, "feedback_then_recover"]["mean"],
            "high_pass_unconstrained": high["unconstrained_fixed"],
            "high_pass_time_only": high["unmetered_fixed"],
            "high_pass_metered": high["mean"],
            "time_loss_at_fixed_policy": high["unconstrained_fixed"]
            - high["unmetered_fixed"],
            "meter_loss_at_fixed_policy": high["unmetered_fixed"] - high["mean"],
            "change_from_adaptation": r["mean"] - high["mean"],
            "first_shares": r["planned_first_shares"],
            "unreconciled_grade_share": r["raw_grade_unmatched_share"],
        }


@dataclass(frozen=True, slots=True)
class BaselineLayout:
    """Keep the original flat export for existing callers using a custom path."""

    root: Path
    grouped: bool = False

    def tables(self, topic: str) -> Path:
        return self.root / "baseline" / topic if self.grouped else self.root

    @property
    def paired(self) -> Path:
        return self.root / "baseline/paired" if self.grouped else self.root / "paired"


def _metadata(
    data: Path, layout: BaselineLayout, seed: int, *, saturated_only: bool = False
) -> None:
    inputs: dict[str, str] = {
        p.relative_to(data).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
        for p in sorted(data.rglob("*.csv"))
        if p.relative_to(data).parts[0]
        in {"benchmarks", "observations", "field", "quotas"}
    }
    meta: Result = {
        "snapshot": "2026-12-17",
        "seed": seed,
        "python": platform.python_version(),
        "numpy": np.__version__,
        "scipy": scipy.__version__,
        "saturation": {
            "demand": "unlimited",
            "production": "sustainable weekly average with continuation",
            "index": "sum(width * marginal_yield**2)",
            "assumed_loss_for_operating_point": 1,
            "task_market_holdouts": 48,
            "monthly_smoothing_weeks": WEEKS_PER_MONTH,
        },
        "workweek": {
            "active_windows": WORKWEEK.windows,
            "agent_hours": WORKWEEK.agent_hours,
            "review_hours": WORKWEEK.review_hours,
            "minutes_per_attempt": WORKWEEK.review_minutes,
            "minutes_extra_per_failure": WORKWEEK.failure_minutes,
            "arrivals": replay.D,
            "balanced_rounds": replay.SERVICE_ROUNDS,
            "queues_per_split": replay.SERVICE_COPIES,
            "distinct_job_sets": replay.N * replay.SERVICE_ROUNDS,
            "benchmark": "Terminal-Bench 4.1",
            "monthly_smoothing_weeks": WEEKS_PER_MONTH,
        },
        "data_sha256": inputs,
    }
    # A saturation-only refresh must not overwrite the seed of the separate
    # finite queue study that may also live in this directory.
    if not saturated_only:
        (layout.tables("workload") / "study.json").write_text(
            json.dumps(meta, indent=2) + "\n", encoding="utf-8", newline="\n"
        )
    meta.pop("workweek")
    (layout.tables("saturation") / "saturation.json").write_text(
        json.dumps(meta, indent=2) + "\n", encoding="utf-8", newline="\n"
    )


def _saturation_tables(
    catalog: Catalog, offers: Sequence[Offer], data: Path, out: Path, seed: int
) -> None:
    book: list[saturation_records.Product] = list(saturation_records.products(offers))
    models: list[saturation_records.Product] = list(
        saturation_records.products(offers, by_model=True)
    )
    save(out / "saturation.csv", (p.summary() for p in book))
    save(out / "saturation_models.csv", (p.summary() for p in models))
    save(out / "saturation_rows.csv", saturation_records.individual(offers))
    save(out / "saturation_bands.csv", (b for p in book for b in p.blocks()))
    save(out / "saturation_shortlist.csv", (s for p in book for s in p.shortlist()))
    save(out / "saturation_pairs.csv", saturation_records.pairs(book, KEY_PLANS))
    save(
        out / "saturation_compression.csv",
        (
            {"scope_unit": label, **row}
            for label, items in (("plan", book), ("model", models))
            for row in saturation_records.compression(items)
        ),
    )
    save(
        out / "saturation_stress.csv",
        (
            {"scenario": label, **p.summary()}
            for label, offer in _stress_offers(catalog, sustained=True)
            for p in saturation_records.products([offer])
        ),
    )
    save(out / "saturation_holdout.csv", saturation_holdout.run(catalog, data, seed))
    save(out / "saturation_transfer.csv", saturation_holdout.transfer(book))
    valuations, bootstrap = saturation_holdout.empirical(catalog, data, seed)
    save(out / "saturation_value.csv", valuations)
    save(out / "saturation_resampling.csv", bootstrap)
    save(out / "saturated_work.csv", saturated_work.run(data, seed))
    save(out / "saturated_clocks.csv", saturated_clocks.run(catalog, data, seed))


def saturated_study(
    data: Path, out: Path, *, seed: int = 117, grouped: bool = False
) -> None:
    layout: BaselineLayout = BaselineLayout(out, grouped)
    catalog: Catalog = Catalog.load(data)
    offers: list[Offer] = [
        o
        for panel in PANELS
        if panel not in PARTIAL_CREDIT
        for o in compare(catalog, panel, Scenario())
    ]
    _saturation_tables(catalog, offers, data, layout.tables("saturation"), seed)
    _metadata(data, layout, seed, saturated_only=True)
    print(f"{len(offers)} saturated panel/plan pairs; results: {out}")


def run(data: Path, out: Path, *, seed: int = 117, grouped: bool = False) -> None:
    layout: BaselineLayout = BaselineLayout(out, grouped)
    surfaces: Path = layout.tables("workload")
    runs: Path = layout.tables("replay")
    catalog: Catalog = Catalog.load(data)
    offers: list[Offer] = [
        x for panel in PANELS for x in compare(catalog, panel, Scenario())
    ]
    _saturation_tables(catalog, offers, data, layout.tables("saturation"), seed)
    save(surfaces / "plans.csv", (x.summary() for x in offers))
    save(surfaces / "knots.csv", _knots(offers))
    save(surfaces / "charges.csv", _charges(offers))
    save(surfaces / "ladders.csv", _ladders(offers))
    save(
        surfaces / "centroid_holdout.csv", centroid_study.evaluate(catalog, data, seed)
    )
    save(surfaces / "sensitivity.csv", _stress(catalog))
    save(surfaces / "week.csv", _office(catalog))
    save(surfaces / "routing.csv", _routing(catalog))
    save(surfaces / "transfer.csv", _slippage(catalog))
    save(surfaces / "breakpoints.csv", _intersections(offers))
    save(
        surfaces / "reliability.csv",
        recover_curves(catalog.observations["native"], seed),
    )
    save(surfaces / "meter_check.csv", _field(data))
    save(surfaces / "measured_example.csv", observed.example(data))
    save(surfaces / "implementation_risk.csv", transfer.implementations(catalog))
    save(surfaces / "upgrades.csv", transfer.menu_effect(catalog))
    save(
        surfaces / "vals_work_bounds.csv",
        transfer.hours_by_policy(catalog, data, WORKWEEK),
    )
    save(
        surfaces / "policies.csv",
        (
            offer.result(q)
            for offer in offers
            for q in (0, 0.30, 0.50, 0.55, 0.60, 0.65, 0.70, 0.75)
        ),
    )
    paired.run(data / "benchmarks/trials.csv", layout.paired, seed=seed)
    realized, choices, differences, calibration = replay.replay(
        catalog, data, WORKWEEK, seed
    )
    save(runs / "replay.csv", realized)
    save(runs / "replay_choices.csv", choices)
    save(runs / "replay_differences.csv", differences)
    save(runs / "calibration.csv", calibration)
    points: list[Result] = list(_service_curves(realized))
    save(runs / "service.csv", points)
    save(runs / "service_cost.csv", _service_cost(offers, points))
    save(runs / "scorecard.csv", _scorecards(offers, realized))
    save(runs / "volume.csv", replay.volume_study(catalog, data, WORKWEEK, seed))
    save(runs / "calendar.csv", replay_variants.calendar(catalog, data, WORKWEEK, seed))
    save(
        runs / "rescue_pairs.csv",
        replay_variants.rescue_pairs(catalog, data, WORKWEEK, seed),
    )
    save(
        runs / "recovery_stress.csv",
        replay_variants.recovery_stress(catalog, data, WORKWEEK, seed),
    )
    save(
        runs / "domain_shift.csv", replay_variants.shift(catalog, data, WORKWEEK, seed)
    )
    _metadata(data, layout, seed)
    print(f"{len(offers)} panel/plan pairs; results: {out}")
