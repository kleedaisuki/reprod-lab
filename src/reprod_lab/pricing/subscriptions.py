"""Separate current subscriptions, measured archives and uncertainty scenarios.

Plan and tariff units match within an offer group. A scalar multiplier can
change the unit (e.g. Chinese list CNY to credits); a cache-sensitive meter
requires a real token split unless every published price is proportional.
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Iterator
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Literal

from reprod_lab.catalog import (
    WEEKS_PER_MONTH,
    Catalog,
    Meter,
    Observation,
    Row,
    Tokens,
    canonical,
    number,
    rows,
)
from reprod_lab.metering import Quote, Scenario, _ratio, priced_policies
from reprod_lab.pricing.api_rates import ApiQuote, RateBook

type Cohort = Literal["active", "retired", "sensitivity"]


@dataclass(frozen=True, slots=True)
class _Overflow:
    """Exact projection of coding-first spend onto total dispatch counts.

    The support prices are the distinct ratios of coding to fallback cost.
    At any other price both sides interpolate linearly. This lets two
    funding routes share a single model identity in the planner.
    """

    coding_week: float
    coding_month: float
    top_month: float
    ratios: tuple[float, ...]

    def fractions(
        self, charge: float, ratio: float | None, burst: bool
    ) -> dict[str, float]:
        weeks: float = 1 if burst else WEEKS_PER_MONTH
        coding: float = min(self.coding_week, self.coding_month / weeks)
        top: float = self.top_month / weeks
        # A Top-only SKU has no coding option. The limiting infinite
        # price accounts for it even when the coding pool is underspent.
        use: dict[str, float] = {"top": charge / top} if ratio is None else {}
        for t in self.ratios:
            use[f"combined-{t:g}"] = (
                charge * (t if ratio is None else min(t, ratio)) / (coding + t * top)
            )
        return use


@dataclass(frozen=True, slots=True)
class _Allowance:
    meter: Meter
    week: float | None
    month: float | None
    window: float | None
    method: str
    factor: float
    peak: float
    efforts: tuple[str, ...]
    days30: bool = False
    overflow: _Overflow | None = None
    top_only: bool = False

    def eligible(self, obs: Observation) -> bool:
        if not self.efforts:
            return True
        if self.efforts == ("headline",):
            if obs.headline is not None:
                return obs.headline
            # Before the AA expansion only the headline had usage data.
            return obs.tokens is not None and obs.panel not in (
                "automation",
                "automation_legacy",
            )
        return obs.effort in self.efforts

    def usage(self, charge: float, scenario: Scenario) -> dict[str, float]:
        if self.overflow:
            return self.overflow.fractions(
                charge, None if self.top_only else self.factor, scenario.burst
            )
        debit: float = (
            charge * self.factor * (1 + (self.peak - 1) * scenario.peak_share)
        )
        use: dict[str, float] = {}
        if self.week:
            use["week"] = debit / self.week
            if self.method == "fable-half":
                use["fable"] = 2 * use["week"]
        if self.month:
            # A rolling 30-day quota can coexist with a 7-day one.
            if self.days30:
                use["rolling30"] = debit * 30 / (self.month * 7)
            else:
                use["month"] = debit / self.month
        if self.window:
            use["window"] = debit / self.window
        return use


def _prices(r: Row) -> Tokens:
    return Tokens(*(float(r[k]) for k in ("fresh", "write", "read", "out")))


def _offer(plan: Row, card: Row, overflow: _Overflow | None) -> _Allowance:
    name: str = plan["plan"]
    group: str = plan["group"]
    model: str = canonical(card["model"])
    slug: str = name.lower().replace(" ", "-")
    method: str = card["method"]
    pool: str = plan["pool"] or slug
    week: float | None = number(plan, "week")
    month: float | None = number(plan, "month")
    window: float | None = number(plan, "window")
    if group == "mini-cn" and method == "mini-m4":
        window = None
    if method == "mini-flash" and window:
        window /= 10 if group == "mini-cn" else 12.25
    if method == "argon":
        # The November Pro allocation was independent of the Gemini pool.
        pool += "-argon"
        window = None
    row: Row = {
        "id": f"extra-{slug}-{model.lower().replace(' ', '-')}",
        "plan": name,
        "pool": pool,
        "model": model,
        "monthly_fee_" + plan["currency"].lower(): plan["fee"],
        "source_url": plan["source_url"],
        "pricing_url": card["pricing_url"],
        "period": plan["period"],
        "basis": plan["basis"],
        "notes": (plan["notes"] + " " + card["notes"]).strip(),
    }
    rates: Tokens | None = None if method == "api" else _prices(card)
    return _Allowance(
        Meter(row, rates),
        week,
        month,
        window,
        method,
        float(card["offpeak_factor"]),
        float(card["peak_factor"]),
        tuple(card["efforts"].split()),
        plan["days30"] == "1",
        overflow,
        card["group"] in ("top", "premium"),
    )


@lru_cache(maxsize=8)
def _load(data: Path) -> tuple[RateBook, dict[str, list[_Allowance]], list[Row]]:
    """One immutable market snapshot serves all panels and meter scenarios."""
    base: Path = data / "market/subscriptions"
    if not base.is_dir():
        # A pre-market snapshot has only the original plan ledger. A present
        # supplemental directory, on the other hand, is one complete unit.
        return RateBook({}), {}, []
    offers: defaultdict[str, list[_Allowance]] = defaultdict(list)
    by_group: defaultdict[str, list[Row]] = defaultdict(list)
    for card in rows(base / "cards.csv"):
        by_group[card["group"]].append(card)
    for plan in rows(base / "plans.csv"):
        tariffs: list[Row] = by_group[plan["group"]]
        overflow: _Overflow | None = None
        if plan["group"] in ("combo", "combo-plus"):
            coding: list[Row] = by_group["odesign"]
            tariffs = coding + by_group["top"]
            if plan["group"] == "combo":
                tariffs += by_group["premium"]
            overflow = _Overflow(
                float(plan["week"]),
                float(plan["month"]),
                float(plan["top_month"]),
                tuple(sorted({float(t["offpeak_factor"]) for t in coding})),
            )
        for tariff in tariffs:
            offers[plan["tag"]].append(_offer(plan, tariff, overflow))
    return RateBook.load(data), dict(offers), list(rows(base / "calibrations.csv"))


def _calibrated(
    catalog: Catalog, records: list[Row], tag: Cohort
) -> Iterator[_Allowance]:
    """Reuse the original meter values, pairing each with its own price epoch."""
    for r in records:
        live: bool = r["date"] == "active"
        if tag != ("active" if live else "retired"):
            continue
        original: Meter | None = catalog.meters.get(r["meter"])
        if original is None:
            continue
        row: Row = original.row.copy()
        if live:
            row["basis"] = "conditional-legacy-" + row["basis"]
            row["notes"] += " Conditional on legacy model access in Codex."
        else:
            row["plan"] += " · " + r["date"]
        yield _Allowance(
            Meter(row, _prices(r)),
            number(row, "weekly_usd"),
            None,
            number(row, "five_hour_usd"),
            "proxy",
            1,
            1,
            (),
        )


def _debit(
    obs: Observation, offer: _Allowance, reference: Tokens | None, api: ApiQuote
) -> tuple[float, str] | None:
    rates: Tokens | None = offer.meter.rates
    if rates is None:
        if api.status in ("current", "legacy") and api.usd is not None:
            return api.usd, "plan-" + api.method
        return None
    if obs.tokens is not None:
        t: Tokens = obs.tokens
        if obs.panel.startswith("native") and rates.write > rates.fresh:
            t = t.as_writes
        cost: float = t.dot(rates)
        if cost > 0:
            return (
                cost,
                "plan-tokens"
                if offer.method == "token"
                else "plan-token-" + offer.method,
            )
    # A zero monetary field on a token-only observation is a missing price.
    # Historical evaluator costs and composite agents have their own channels.
    if obs.token_only or obs.panel.startswith(
        ("aider", "swe_verified", "swe_multilingual")
    ):
        return None
    if reference is not None:
        if obs.panel in ("automation", "automation_legacy"):
            # The automation board uses three classes and bills cache writes as input.
            reference = Tokens(
                reference.fresh, reference.fresh, reference.read, reference.out
            )
            rates = Tokens(rates.fresh, rates.fresh, rates.read, rates.out)
        ratio: float | None = _ratio(reference, rates)
        if ratio:
            return obs.usd * ratio, "plan-proportional-card"
    if offer.method == "proxy":
        # This proxy is specific to the measured one-model price calibration.
        # The temporary GPT-5.6 Sol 20% discount changed price ratios.
        if obs.model == "GPT-5.6 Sol" and rates.fresh == 4:
            return None
        return obs.usd, "measured-allowance-board-proxy"
    return None


def _quotes(
    catalog: Catalog, panel: str, scenario: Scenario, data: Path | None, tag: Cohort
) -> dict[str, list[Quote]]:
    if panel in ("agents", "aider_duo", "aider_edit_duo"):
        return {}
    if data is None:
        here: Path = Path(__file__).resolve().parents[1]
        data = here / "data" if (here / "data").is_dir() else here.parents[1] / "data"
    book, offers, calibration = _load(data.resolve())
    by_model: defaultdict[str, list[_Allowance]] = defaultdict(list)
    for entry in (*offers.get(tag, ()), *_calibrated(catalog, calibration, tag)):
        if tag == "active" and entry.meter.pool == "chatgpt-shared":
            # A user-requested meter study replaces rather than augments
            # the default estimates for the selected plan.
            if entry.meter.plan == "ChatGPT Plus" and scenario.openai_source == "md":
                continue
            if entry.meter.plan == "ChatGPT Pro 200" and scenario.openai_source in (
                "sa",
                "hn",
            ):
                continue
        by_model[entry.meter.model].append(entry)
    result: defaultdict[str, list[Quote]] = defaultdict(list)
    for obs in catalog.observations[panel]:
        if (
            obs.effort == "persistent"
            or obs.model in scenario.omit
            or obs.model not in by_model
        ):
            continue
        api: ApiQuote = book.quote(obs, peak_share=scenario.peak_share)
        for offer in by_model[obs.model]:
            if not offer.eligible(obs):
                continue
            priced: tuple[float, str] | None = _debit(
                obs, offer, catalog.reference.get(obs.model), api
            )
            if priced is None:
                continue
            charge, method = priced
            use: dict[str, float] = offer.usage(charge, scenario)
            result[offer.meter.plan].extend(
                priced_policies(obs, offer.meter, use, method, scenario)
            )
    return {name: items for name, items in result.items() if items}


def quotes(
    catalog: Catalog, panel: str, scenario: Scenario, *, data: Path | None = None
) -> dict[str, list[Quote]]:
    """Incremental active offers. Extend each current plan's list, never replace it."""
    return _quotes(catalog, panel, scenario, data, "active")


def archived_quotes(
    catalog: Catalog, panel: str, scenario: Scenario, *, data: Path | None = None
) -> dict[str, list[Quote]]:
    """Historical subscriptions, each scoped to a specific observation period."""
    return _quotes(catalog, panel, scenario, data, "retired")


def sensitivity_quotes(
    catalog: Catalog, panel: str, scenario: Scenario, *, data: Path | None = None
) -> dict[str, list[Quote]]:
    """Alternative endpoints with no defensible single-point live quote."""
    return _quotes(catalog, panel, scenario, data, "sensitivity")
