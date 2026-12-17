"""Board-reading tables for the infinite-backlog model. All units are per seat."""

from __future__ import annotations

import json
from collections import defaultdict
from collections.abc import Iterable, Iterator, Sequence
from dataclasses import dataclass
from itertools import combinations
from math import sqrt
from typing import TYPE_CHECKING, Any

import numpy as np

from reprod_lab.catalog import PARTIAL_CREDIT, WEEKS_PER_MONTH
from reprod_lab.frontier import Point
from reprod_lab.metering import Quote
from reprod_lab.saturation import (
    Center,
    FixedMix,
    MarginalReturn,
    QuoteAtLoss,
    Shortcuts,
    Spectrum,
)
from reprod_lab.study.work import difficulty_credit, repeat_concentration

if TYPE_CHECKING:
    from reprod_lab.study.baseline import Offer

type Row = dict[str, Any]


def _encode(data: object) -> str:
    return json.dumps(
        data, ensure_ascii=False, allow_nan=False, sort_keys=True, separators=(",", ":")
    )


@dataclass(frozen=True, slots=True)
class Product:
    panel: str
    plan: str
    model: str
    currency: str
    monthly_fee: float | None
    spectrum: Spectrum

    @property
    def key(self) -> Row:
        return {
            "panel": self.panel,
            "plan": self.plan,
            "model": self.model,
            "currency": self.currency,
            "monthly_fee": self.monthly_fee,
        }

    def summary(self, loss: float = 1, hedge: float = 1, baseline: float = 0) -> Row:
        f: Spectrum = self.spectrum
        a: Shortcuts = f.shortcuts()
        v: QuoteAtLoss = f.at(loss)
        recipe: dict[str, dict[str, float]] = f.curve.recipes
        robust: FixedMix | None = f.fixed(hedge)
        center: Center | None = f.center()
        scale: float | None = (
            WEEKS_PER_MONTH / self.monthly_fee if self.monthly_fee else None
        )
        return {
            **self.key,
            "choices": len(f.curve.actions),
            "bands": len(f.bands),
            "raw_passes": f.raw,
            "raw_starts": f.at(0).started,
            "peak_p": f.curve.knots[-1].p,
            "index": f.index,
            "equivalent_quality": f.quality,
            "centroid_debit_gini": max(0.0, 1 - f.quality / f.curve.knots[-1].p)
            if f.quality is not None
            else None,
            "center_passes": center.mixture.solved if center else None,
            "center_recipe": _encode(center.mixture.shares) if center else "",
            "optimized_center_passes": center.frontier.solved if center else None,
            "optimized_center_recipe": _encode(center.frontier.shares)
            if center
            else "",
            "index_per_fee": scale * f.index if scale else None,
            "single_row": max(
                a.p**2 / max(a.use.values()) for a in f.curve.actions.values()
            ),
            "one_mode": a.one,
            "two_modes": a.two,
            "one_mode_gap": max(0.0, 1 - a.one / f.index) if f.index else None,
            "two_mode_gap": max(0.0, 1 - a.two / f.index) if f.index else None,
            "one_mode_upper_bound": a.upper,
            "single_recipe": _encode(recipe[a.best.label]),
            "pair_recipes": _encode([recipe[k.label] for k in a.pair]),
            "penalty": loss,
            "net": v.net,
            "starts_at_penalty": v.started,
            "successes_at_penalty": v.succeeded,
            "failures_at_penalty": v.failed,
            "net_recipe": _encode(v.shares),
            "net_at_half": f.at(0.5).net,
            "net_at_one": f.at(1).net,
            "reservation": baseline,
            "index_above_reservation": f.moment(baseline=baseline),
            "index_power_3": f.moment(3),
            "index_power_4": f.moment(4),
            "hedge_high": hedge,
            "fixed_retained": robust.preserved if robust else None,
            "pure_retained": robust.best_pure if robust else None,
            "fixed_p": robust.achieved.p if robust else None,
            "fixed_solved": robust.achieved.solved if robust else None,
            "fixed_recipe": _encode(robust.achieved.shares) if robust else "",
        }

    def blocks(self) -> Iterator[Row]:
        f: Spectrum = self.spectrum
        price: dict[str, MarginalReturn] = {r.endpoint.label: r for r in f.cost_view()}
        for j, b in enumerate(f.bands):
            v: Point = b.endpoint
            step: MarginalReturn = price[v.label]
            low, high = f.price_span(j)
            span: float = high - low
            yield {
                **self.key,
                "block": j + 1,
                "starts": 1 / v.cost,
                "passes": v.rate,
                "p": v.p,
                "recipe": _encode(f.curve.recipes[v.label]),
                "weekly_share_per_start": v.cost,
                "extra_share": step.increment,
                "extra_pass_probability": step.benefit,
                "marginal_return": step.slope,
                "cost_view_contribution": step.credit,
                "width": b.width,
                "marginal_yield": b.marginal,
                "index_contribution": b.credit,
                "admission_price_low": low,
                "admission_price_high": high,
                "center_time_share": span / f.curve.knots[-1].p,
                "center_job_share": span / (v.cost * f.raw),
                "vertex_volume_elasticity": span
                * (2 * v.p - high - low)
                / (v.cost * f.index),
                "vertex_rate_elasticity": 2 * v.rate * span / f.index,
                "penalty_from": f.bands[j + 1].switch if j + 1 < len(f.bands) else 0.0,
                "penalty_to": b.switch,
            }

    def shortlist(self) -> Iterator[Row]:
        f: Spectrum = self.spectrum
        for selection in f.shortlist():
            yield {
                **self.key,
                "modes": len(selection.points),
                "score": selection.score,
                "fraction": min(1.0, selection.score / f.index) if f.index else None,
                "choices": _encode(
                    [f.curve.recipes[k.label] for k in selection.points]
                ),
            }


def products(offers: Iterable[Offer], *, by_model: bool = False) -> Iterator[Product]:
    for offer in offers:
        if offer.panel in PARTIAL_CREDIT:
            continue
        if offer.burst:
            raise ValueError("A sustained score needs replenishable quotas")
        currency, fee = offer.quotes[0].meter.price
        if not by_model:
            yield Product(
                offer.panel,
                offer.plan,
                "",
                currency,
                fee,
                Spectrum.from_curve(offer.curve),
            )
            continue
        groups: defaultdict[str, list[Quote]] = defaultdict(list)
        for q in offer.quotes:
            groups[q.obs.model].append(q)
        for model, variants in sorted(groups.items()):
            yield Product(
                offer.panel,
                offer.plan,
                model,
                currency,
                fee,
                Spectrum.of(q.action for q in variants),
            )


def individual(offers: Iterable[Offer]) -> Iterator[Row]:
    """The three-number calculator, plus an optional pair-based difficulty estimator."""
    for offer in offers:
        if offer.panel in PARTIAL_CREDIT:
            continue
        for q in offer.quotes:
            count: float = 1 / max(q.action.use.values())
            p: float = q.action.p
            p2: float | None = (
                q.obs.repeats[0] if q.obs.repeats and q.attempts_limit == 1 else None
            )
            variance: float | None = (
                repeat_concentration(p, p2) if p2 is not None else None
            )
            d: float | None = sqrt(variance) if variance is not None else None
            yield {
                "panel": offer.panel,
                "plan": offer.plan,
                "model": q.obs.model,
                "effort": q.obs.effort,
                "harness": q.obs.harness,
                "meter": q.meter.key,
                "charge_basis": q.method,
                "benchmark_usd_per_attempt": q.obs.usd,
                "weekly_share_per_start": 1 / count,
                "p": p,
                "starts": count,
                "passes": p * count,
                "failures": (1 - p) * count,
                "index": p * p * count,
                "net_at_one": max(0.0, (2 * p - 1) * count),
                "pass_at_2": p2,
                "rank_separation_proxy": d,
                "rank_weighted_proxy": count * difficulty_credit(p, d)
                if d is not None
                else None,
                "benchmark_url": q.obs.source,
                "meter_url": q.meter.row["source_url"],
            }


def pairs(
    book: Sequence[Product], plans: Sequence[str], high: float = 1.0
) -> Iterator[Row]:
    by_panel: defaultdict[str, dict[str, Product]] = defaultdict(dict)
    for product in book:
        by_panel[product.panel][product.plan] = product
    for panel, entries in by_panel.items():
        for left, right in combinations((entries[k] for k in plans if k in entries), 2):
            a: Spectrum = left.spectrum
            b: Spectrum = right.spectrum
            floor: tuple[float, float] | None = a.ratio_floor(b, high)
            inverse: tuple[float, float] | None = b.ratio_floor(a, high)
            fee_switch: tuple[float, ...] | None = None
            if (
                left.currency == right.currency
                and left.monthly_fee
                and right.monthly_fee
            ):
                fee_switch = a.crossings(
                    b,
                    left_scale=1 / left.monthly_fee,
                    right_scale=1 / right.monthly_fee,
                )
            yield {
                "panel": panel,
                "left": left.plan,
                "right": right.plan,
                "index_ratio": a.index / b.index if b.index else None,
                "penalty_high": high,
                "worst_ratio": floor[0] if floor else None,
                "worst_at": floor[1] if floor else None,
                "max_ratio": 1 / inverse[0] if inverse and inverse[0] else None,
                "best_at": inverse[1] if inverse else None,
                "volume_crossings": _encode(a.crossings(b)),
                "per_fee_crossings": _encode(fee_switch)
                if fee_switch is not None
                else "",
            }


def compression(book: Sequence[Product]) -> Iterator[Row]:
    """Approximation to the index is a separate question from empirical validity."""
    for panel in [*dict.fromkeys(q.panel for q in book), "all"]:
        for scope in ("all", "multi_band", "unique_shape"):
            data: list[tuple[str, float, Shortcuts]] = []
            shapes: set[tuple[object, ...]] = set()
            for item in book:
                if panel != "all" and item.panel != panel:
                    continue
                f: Spectrum = item.spectrum
                if f.index <= 0 or (scope == "multi_band" and len(f.bands) < 2):
                    continue
                if scope == "unique_shape":
                    shape: tuple[object, ...] = (
                        item.panel,
                        *(
                            (round(b.width / f.raw, 9), round(b.marginal, 9))
                            for b in f.bands
                        ),
                    )
                    if shape in shapes:
                        continue
                    shapes.add(shape)
                data.append((item.panel, f.index, f.shortcuts()))
            if not data:
                continue
            for field in ("one", "two"):
                gaps: list[float] = [
                    max(0.0, 1 - getattr(a, field) / full) for _, full, a in data
                ]
                median, p90, p95 = np.percentile(gaps, [50, 90, 95])
                eligible: int = 0
                reversed_order: int = 0
                for (p, x, a), (q, y, b) in combinations(data, 2):
                    # Only compare orders that clear a 10% margin within the same unit.
                    if p != q or max(x, y) < 1.1 * min(x, y):
                        continue
                    eligible += 1
                    reversed_order += int(
                        (x - y) * (getattr(a, field) - getattr(b, field)) <= 0
                    )
                yield {
                    "panel": panel,
                    "scope": scope,
                    "modes": field,
                    "products": len(data),
                    "median_gap": median,
                    "p90_gap": p90,
                    "p95_gap": p95,
                    "worst_gap": max(gaps),
                    "within_five_pct": sum(g <= 0.05 + 1e-12 for g in gaps),
                    "within_ten_pct": sum(g <= 0.1 + 1e-12 for g in gaps),
                    "order_pairs_at_ten_pct": eligible
                    if scope != "unique_shape"
                    else None,
                    "reversals_or_ties": reversed_order
                    if scope != "unique_shape"
                    else None,
                }
