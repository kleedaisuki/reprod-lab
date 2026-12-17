"""Versioned union of benchmark panels without changing the original study."""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Iterable
from dataclasses import replace
from functools import partial
from math import isclose
from pathlib import Path

from reprod_lab.catalog import (
    Catalog,
    Meter,
    Observation,
    Row,
    Tokens,
    benchmark,
    canonical,
    market_table,
    rows,
    usd_rates,
)
from reprod_lab.market.ledger import Listing, Shelf, collect, group
from reprod_lab.metering import Scenario
from reprod_lab.pricing import calibration as tier_scenarios
from reprod_lab.pricing import subscriptions as subscription_extra
from reprod_lab.pricing.api_rates import RateBook

type Key = tuple[str, str, str]
TARIFF_NAMES: dict[str, str] = {
    "GPT-5.3-Codex": "GPT-5.3 Codex",
    "Gemini 3.1 Flash Lite": "Gemini 3.1 Flash-Lite",
    "Gemini 3.5 Flash Lite": "Gemini 3.5 Flash-Lite",
    "MiniMax M2.5": "MiniMax-M2.5",
}


def _expand_meters(data: Path, catalog: Catalog) -> None:
    """Keep the original reader's alias and product snapshot unchanged."""
    for key, meter in catalog.meters.items():
        if meter.model in TARIFF_NAMES:
            catalog.meters[key] = replace(
                meter, row={**meter.row, "model": TARIFF_NAMES[meter.model]}
            )
    extra: Path = data / "tier/aggregator_routes.csv"
    if extra.is_file():
        for r in rows(extra):
            if r["id"] in catalog.meters:
                raise ValueError(f"{extra}: duplicate meter id {r['id']}")
            catalog.meters[r["id"]] = Meter(r, usd_rates(r))


def _id(obs: Observation) -> Key:
    return obs.panel, obs.model, obs.effort


def snapshot(data: Path) -> Catalog:
    """Attach the expanded observations by exact version, task and effort."""
    catalog: Catalog = Catalog.load(data)
    _expand_meters(data, catalog)
    observations: dict[Key, Observation] = {
        _id(x): x for panel in catalog.observations.values() for x in panel
    }
    coverage: Path = market_table(data, "aa_coverage")
    headline: set[tuple[str, str]] = set()
    if coverage.is_file():
        headline = {
            (r["panel"], r["observation_id"])
            for r in rows(coverage)
            if r.get("headline") == "1"
        }
    terms: Path = market_table(data, "aa_models")
    # Preserve the measured card for the old panel vintages. An AA model's
    # published rate is the reference for proportional gateway transfers.
    if terms.is_file():
        for row in rows(terms):
            fields: tuple[str, ...] = (
                "price_in",
                "price_write",
                "price_read",
                "price_out",
            )
            if all(row[k] for k in fields):
                catalog.reference.setdefault(
                    canonical(row["model"]), Tokens(*(float(row[k]) for k in fields))
                )
    for name in (
        "aa_tokens",
        "aa",
        "aa_unpriced",
        "legacy",
        "legacy_unpriced",
        "automation_legacy",
    ):
        path: Path = market_table(data, name)
        if not path.is_file():
            continue
        r: Row
        for line, r in enumerate(rows(path), 2):
            new: Observation = benchmark(r)
            if new.token_only != name.endswith("_unpriced"):
                raise ValueError(
                    f"{path}:{line} — mismatched cost basis for {new.name}"
                )
            key: Key = _id(new)
            prior: Observation | None = observations.get(key)
            if name == "aa_tokens":
                if (
                    prior is None
                    or prior.source_id != new.source_id
                    or prior.harness != new.harness
                    or not (
                        isclose(prior.p, new.p, abs_tol=1e-10)
                        and isclose(prior.usd, new.usd, rel_tol=1e-7)
                    )
                ):
                    raise ValueError(
                        f"{path}:{line} — token join changes the original outcome for {key}"
                    )
                new = replace(prior, tokens=new.tokens or prior.tokens)
            elif prior is not None:
                raise ValueError(f"{path}:{line} — duplicate model effort on {key}")
            if name.startswith("aa") and headline:
                new = replace(new, headline=(new.panel, new.source_id) in headline)
            observations[key] = new
    by_panel: defaultdict[str, list[Observation]] = defaultdict(list)
    for entry in observations.values():
        by_panel[entry.panel].append(entry)
    return replace(catalog, observations=dict(by_panel))


def market(
    data: Path,
    *,
    panels: Iterable[str] | None = None,
    scenario: Scenario | None = None,
    calibration: str | None = None,
    catalog: Catalog | None = None,
) -> dict[Shelf, list[Listing]]:
    if catalog is None:
        catalog = snapshot(data)
    rates: RateBook = RateBook.load(data)
    conditions: Scenario = scenario or Scenario(persistent=True, peak_share=0)
    if conditions.extras or conditions.max_tries != 1:
        raise ValueError(
            "The single-attempt market uses the main model pool. Use saturate for grants or restarts."
        )
    selected: tuple[str, ...] = tuple(
        dict.fromkeys(panels if panels is not None else catalog.observations)
    )
    unknown: set[str] = set(selected) - set(catalog.observations)
    if unknown:
        raise ValueError(
            f"Unknown panel(s): {sorted(unknown)}; available: {sorted(catalog.observations)}"
        )
    listings: Iterable[Listing] = collect(
        catalog,
        partial(rates.quote, peak_share=conditions.peak_share),
        conditions,
        panels=selected,
        extra=partial(subscription_extra.quotes, data=data),
        retired=partial(subscription_extra.archived_quotes, data=data),
    )
    eligibility: dict[tuple[str, str], set[str]] = defaultdict(set)
    for r in tier_scenarios.evidence(data):
        if r["metric"] == "effort_available" and r["value"] in ("1", "1.0"):
            eligibility[(r["plan"], r["model"])].add(r["effort"].lower())
    # Some product catalogs explicitly enumerate API reasoning levels.
    # A binary 'thinking' toggle reveals no mapping to numeric effort.
    named: set[str] = {"minimal", "low", "medium", "high", "xhigh", "max"}

    def available(x: Listing) -> bool:
        key: tuple[str, str] = (x.plan, x.model)
        declared: set[str] = eligibility.get(key, set())
        return (
            x.obs.effort not in named
            or not declared.intersection(named)
            or x.obs.effort in declared
        )

    book: dict[Shelf, list[Listing]] = group(x for x in listings if available(x))
    if calibration:
        if conditions.openai_source != "base" and calibration.startswith("openai_"):
            raise ValueError(
                "An OpenAI measured calibration replaces the base quote; choose one source"
            )
        if conditions.google_source != "median" and calibration.startswith("google_"):
            raise ValueError(
                "A Google measured calibration replaces the median quote; choose one source"
            )
        return tier_scenarios.apply(book, data, calibration)
    return book
