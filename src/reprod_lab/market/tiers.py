"""Price each actual SKU separately, then analyse changes between comparable tiers.

The cost of a physical seat is never divided among hypothetical subscriptions.
A subsidy is a customer's ratio to an external tariff, not the seller's margin.
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Iterator, Mapping, Sequence
from dataclasses import dataclass
from itertools import groupby
from pathlib import Path
from statistics import median
from typing import Self

from reprod_lab.catalog import WEEKS_PER_MONTH, Row, number, rows
from reprod_lab.market.economics import Ledger, ratio
from reprod_lab.market.ledger import (
    BUDGET,
    REFERENCE_USD_PER_CNY,
    Listing,
    Record,
    by_model,
    spectrum,
    write,
)
from reprod_lab.pricing.benefits import GRANTS, Benefit
from reprod_lab.saturation import Spectrum

type Scope = tuple[str, str, str]
type Menu = Sequence[Listing]


@dataclass(frozen=True, slots=True)
class Card:
    plan: str
    family: str
    currency: str
    fee: float
    unit: str
    annual: float | None
    first: float | None

    @property
    def in_usd(self) -> float:
        return self.fee * (REFERENCE_USD_PER_CNY if self.currency == "CNY" else 1.0)

    @classmethod
    def of(cls, quote: Listing, extra: Row | None) -> Self:
        plan: str = quote.plan
        unit: str = "personal"
        family: str
        if plan.startswith("ChatGPT"):
            family = "ChatGPT"
        elif plan.startswith("Claude "):
            family = "Claude"
        elif plan.startswith("Google AI "):
            family = "Google AI"
        elif plan.startswith("OpenCode Go"):
            family = "OpenCode Go"
            if plan.endswith("Teams"):
                unit = "seat"
        elif plan.startswith(
            ("Command Code", "GLM Coding", "Kilo Pass", "GitHub Copilot", "Kimi ")
        ):
            family = next(
                x
                for x in (
                    "Command Code",
                    "GLM Coding",
                    "Kilo Pass",
                    "GitHub Copilot",
                    "Kimi",
                )
                if plan.startswith(x)
            )
            if quote.currency == "CNY":
                family += " CN"
        elif extra:
            family = extra["family"]
        else:
            family = plan
        return cls(
            plan,
            family,
            quote.currency,
            quote.fee,
            extra["fee_basis"] if extra else unit,
            number(extra, "annual_fee")
            if extra
            else {
                "OpenCode Go": 108.0,
                "OpenCode Go Plus": 432.0,
                "Claude Pro": 200.0,
            }.get(plan),
            number(extra, "intro_fee") if extra else None,
        )


def _basis(item: Listing) -> str:
    basis: str = item.calibration.replace("_", "-")
    if item.plan in ("Claude Max", "Claude Pro") and basis == "token-model":
        # The directly fitted reference was Ultra. Rate multipliers used to
        # transport it to other paid tiers are assumptions, not experiments.
        return "projected"
    if (
        "conditional" in basis
        or "sleeve" in basis
        or "transfer" in basis
        or "router" in basis
    ):
        return "conditional"
    if basis.startswith("official"):
        return "official"
    if any(w in basis for w in ("project", "derived", "extrapol")):
        return "projected"
    if "fit" in basis or basis == "token-model":
        return "fitted"
    return "observed"


def _scopes(menu: Menu) -> Iterator[tuple[Scope, Menu]]:
    yield ("plan", "", ""), menu
    for model, entries in by_model(menu).items():
        yield ("model", model, ""), entries
        for item in entries:
            yield ("effort", model, item.obs.effort), (item,)


@dataclass(frozen=True, slots=True)
class Featured:
    """A single menu under the same evidence population."""

    menu: Menu
    spi: float
    passes: float
    peak: float
    best: Listing

    @classmethod
    def of(cls, menu: Menu) -> Self:
        if len(menu) == 1:
            v: Listing = menu[0]
            return cls(menu, v.obs.p**2 / v.debit, v.obs.p / v.debit, v.obs.p, v)
        f: Spectrum = spectrum(menu)
        return cls(
            menu,
            f.index,
            f.raw,
            f.curve.knots[-1].p,
            max(menu, key=lambda r: r.obs.p**2 / r.debit),
        )

    def restricted(self, other: Mapping[str, Listing]) -> tuple[float, float, int]:
        common: list[Listing] = [r for r in self.menu if r.obs.name in other]
        if not common:
            return 0.0, 0.0, 0
        amount: float = (
            self.spi if len(common) == len(self.menu) else Featured.of(common).spi
        )
        alt: float = Featured.of([other[r.obs.name] for r in common]).spi
        return amount, alt, len(common)


@dataclass(frozen=True, slots=True)
class Direct:
    """Current first-party tariffs only. Grants cannot cross providers."""

    rows: dict[str, Listing]
    spi: float
    provider: dict[str, float]

    @classmethod
    def of(cls, menu: Menu) -> Self:
        groups: defaultdict[str, list[Listing]] = defaultdict(list)
        for v in menu:
            groups[v.api.provider].append(v)
        return cls(
            {v.obs.name: v for v in menu},
            Featured.of(menu).spi if menu else 0.0,
            {k: Featured.of(g).spi for k, g in groups.items()},
        )

    def grant_value(self, scope: Scope, menu: Menu, benefit: Benefit | None) -> float:
        if benefit is None:
            return 0.0
        if scope[0] == "plan":
            grant_index: float = self.provider.get(benefit.provider, 0.0)
        else:
            compatible: list[Listing] = [
                self.rows[x.obs.name]
                for x in menu
                if x.obs.name in self.rows
                and self.rows[x.obs.name].api.provider == benefit.provider
            ]
            grant_index = Featured.of(compatible).spi if compatible else 0.0
        # With independent pools and no common gate, the support functions
        # add pointwise. The integrated value therefore adds as well.
        return grant_index * benefit.usd / BUDGET


def _level(tier: Card, scope: Scope, s: Featured, api: Direct) -> Record:
    kind, model, effort = scope
    first: Listing = s.best
    grant: Benefit | None = GRANTS.get(tier.plan)
    raw: float = tier.in_usd
    sub, direct, count = s.restricted(api.rows)
    comparison: float | None = ratio(BUDGET * sub, direct)
    other: Listing | None = api.rows.get(first.obs.name) if kind == "effort" else None
    if other:
        # Even a row with measured p=0 has a priced start; the integrated
        # ratio on that row is undefined, the per-attempt price ratio is not.
        comparison = other.standalone * WEEKS_PER_MONTH / first.debit
    market_cost: float | None = ratio(BUDGET * s.spi, api.spi)
    methods: set[str] = {_basis(v) for v in s.menu}
    return {
        "panel": first.obs.panel,
        "family": tier.family,
        "plan": tier.plan,
        "scope": kind,
        "model": model,
        "effort": effort,
        "currency": tier.currency,
        "fee": tier.fee,
        "fee_usd": raw,
        "fee_basis": tier.unit,
        "spi": s.spi,
        "spi20": s.spi * BUDGET / raw,
        "raw_passes": s.passes,
        "peak_p": s.peak,
        "choices": len(s.menu),
        "compared_choices": count,
        "api_same_gain": comparison / raw if comparison is not None else None,
        "api_all_gain": market_cost / raw if market_cost is not None else None,
        "api_equivalent_monthly": comparison,
        "api_market_equivalent_monthly": market_cost,
        "effort_cost": first.standalone if kind == "effort" else None,
        "direct_cost": other.standalone if other else None,
        "api_method": other.method if other else "",
        "basis": next(iter(methods)) if len(methods) == 1 else "mixed",
        "calibrations": "|".join(sorted({x.calibration for x in s.menu})),
        "meter_url": first.source,
        "best_single": first.obs.name,
        "grant_usd": grant.usd if grant else 0.0,
        "grant_url": grant.source if grant else "",
        "spi_with_grant": s.spi + api.grant_value(scope, s.menu, grant),
        "price_if_intro": tier.first,
        "price_if_annual": tier.annual / 12 if tier.annual else None,
    }


def _upgrade(
    high: Card, low: Card, scope: Scope, new: Featured, old: Featured, api: Direct
) -> Record:
    kind, model, effort = scope
    delta: float = high.in_usd - low.in_usd
    if delta <= 0 or high.currency != low.currency:
        raise ValueError(
            f"{low.plan} → {high.plan}: upgrades require positive cost in one market"
        )
    old_items: dict[str, Listing] = {x.obs.name: x for x in old.menu}
    common_hi, common_lo, matched = new.restricted(old_items)
    fees: float = high.in_usd / low.in_usd
    gain: float = new.spi - old.spi
    common_ratio: float | None = ratio(common_hi, common_lo)
    total: float | None = ratio(new.spi, old.spi)
    # Workload-constant scale factors do not require equal whole menus.
    ratios: list[float] = [
        old_items[v.obs.name].debit / v.debit / fees
        for v in new.menu
        if v.obs.name in old_items
    ]
    access: float | None = (
        ratio(total, common_ratio) if total is not None and common_ratio else None
    )
    api_increment: float = delta * api.spi / BUDGET
    return {
        "panel": new.best.obs.panel,
        "family": high.family,
        "plan": high.plan,
        "scope": kind,
        "model": model,
        "effort": effort,
        "prev_plan": low.plan,
        "fee_ratio": fees,
        "capacity_ratio": total,
        "unit_ratio": total / fees if total is not None else None,
        "delta_spi": gain,
        "incremental_vs_api": ratio(gain, api_increment),
        "common_unit_ratio": common_ratio / fees if common_ratio is not None else None,
        "access_factor": access,
        "winning_vs_topup": int(gain > api_increment + 1e-10)
        if api_increment > 0
        else None,
        "same_meter_delta_spi": common_hi - common_lo if matched else None,
        "extra_access_spi": new.spi - common_hi,
        "lost_access_spi": old.spi - common_lo,
        "matched": matched,
        "fee_increment_usd": delta,
        "topup_spi": old.spi + api_increment if api_increment > 0 else None,
        "marginal_spi_per_usd": gain * WEEKS_PER_MONTH / delta,
        "min_effort_unit_ratio": min(ratios) if ratios else None,
        "median_effort_unit_ratio": median(ratios) if ratios else None,
        "max_effort_unit_ratio": max(ratios) if ratios else None,
        "same_billing_unit": int(high.unit == low.unit),
    }


def cards(data: Path, book: Ledger) -> Iterator[tuple[str, Card, Menu]]:
    """Resolve the same billing family and unit for pricing and procurement."""
    terms: dict[str, Row] = {
        r["plan"]: r
        for r in rows(data / "market/subscriptions/plans.csv")
        if r["tag"] == "active"
    }
    for (panel, lane, plan), menu in book.items():
        if lane == "subscription":
            yield panel, Card.of(menu[0], terms.get(plan)), menu


def plan_levels(data: Path, book: Ledger) -> Iterator[Record]:
    """Project whole seats without materializing model and effort comparisons."""
    direct: dict[str, Direct] = {}
    for panel, tier, menu in cards(data, book):
        if panel not in direct:
            direct[panel] = Direct.of(book.get((panel, "api", "API"), ()))
        yield _level(tier, ("plan", "", ""), Featured.of(menu), direct[panel])


def main_tables(data: Path, book: Ledger, out: Path) -> None:
    tables: defaultdict[tuple[str, str], list[Card]] = defaultdict(list)
    for panel, card, _ in cards(data, book):
        tables[(panel, card.family)].append(card)
    levels: list[Record] = []
    upgrades: list[Record] = []
    for panel, entries in groupby(sorted(tables), key=lambda pair: pair[0]):
        api: Direct = Direct.of(book.get((panel, "api", "API"), ()))
        for _, family in entries:
            # Compare personal renewals to personal renewals even when a
            # team price falls in between. A different billing unit is shown
            # only as an explicit side-by-side comparison.
            prior_by_unit: dict[str, tuple[Card, dict[Scope, Featured]]] = {}
            fallback: tuple[Card, dict[Scope, Featured]] | None = None
            for tier in sorted(tables[(panel, family)], key=lambda x: x.fee):
                last: tuple[Card, dict[Scope, Featured]] | None = prior_by_unit.get(
                    tier.unit, fallback
                )
                features: dict[Scope, Featured] = {}
                for scope, group in _scopes(book[(panel, "subscription", tier.plan)]):
                    v: Featured = Featured.of(group)
                    features[scope] = v
                    levels.append(_level(tier, scope, v, api))
                    if last and scope in last[1] and tier.in_usd > last[0].in_usd:
                        upgrades.append(
                            _upgrade(tier, last[0], scope, v, last[1][scope], api)
                        )
                fallback = (tier, features)
                prior_by_unit[tier.unit] = fallback
    write(out / "levels.csv", levels)
    write(out / "upgrades.csv", upgrades)


def scenarios(data: Path, book: Ledger) -> Iterator[Record]:
    from reprod_lab.pricing.calibration import lookup, reprice, rule_sets

    offers: tuple[tuple[str, Card, Menu], ...] = tuple(cards(data, book))
    for scenario, rules in rule_sets(data).items():
        plans: set[str] = {plan for plan, _, _ in rules}
        for panel, tier, menu in offers:
            if tier.plan not in plans:
                continue
            candidates: list[tuple[Listing, Row | None]] = [
                (x, lookup(rules, x)) for x in menu
            ]
            matched: list[Row] = [r for _, r in candidates if r]
            if not matched:
                continue
            base: Featured = Featured.of(menu)
            adjusted: Featured = Featured.of([reprice(x, r) for x, r in candidates])
            distinct: dict[str, Row] = {r["id"]: r for r in matched}
            yield {
                "panel": panel,
                "family": tier.family,
                "plan": tier.plan,
                "scenario": scenario,
                "base_spi": base.spi,
                "spi": adjusted.spi,
                "spi20": adjusted.spi * BUDGET / tier.in_usd,
                "ratio": ratio(adjusted.spi, base.spi),
                "source_url": matched[0]["source_url"],
                "notes": " | ".join(
                    dict.fromkeys(r["notes"] for r in distinct.values())
                ),
                "changed_rows": len(matched),
                "ids": "|".join(sorted(distinct)),
                "peak_p": adjusted.peak,
                "best_single": adjusted.best.obs.name,
            }


def run(data: Path, book: Ledger, out: Path) -> None:
    from reprod_lab.pricing.calibration import evidence

    main_tables(data, book, out)
    write(out / "scenarios.csv", scenarios(data, book))
    write(out / "evidence.csv", evidence(data))
