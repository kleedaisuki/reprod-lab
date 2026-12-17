"""Translate a billing ledger into dispatch routes with real purchase prices."""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Iterable, Mapping, Sequence
from math import isfinite
from pathlib import Path

from reprod_lab.catalog import WEEKS_PER_MONTH
from reprod_lab.market.ledger import PARTIAL, Listing, Shelf
from reprod_lab.market.sources import market
from reprod_lab.market.tiers import cards
from reprod_lab.metering import Scenario
from reprod_lab.planning.portfolio import Identity, Route
from reprod_lab.pricing.benefits import GRANTS, Benefit


def eligible_seats(
    data: Path,
    book: Mapping[Shelf, Sequence[Listing]],
    *,
    include_teams: bool = False,
    include_cny: bool = False,
    plans: Iterable[str] | None = None,
    families: Iterable[str] | None = None,
) -> dict[str, tuple[str, ...]]:
    """Group current subscriptions, defaulting to the USD personal market.

    An organization and a personal tier of the same family are alternative
    contracts. A plan seen on several workloads is still purchased once.
    """
    selected: set[str] | None = None if plans is None else set(plans)
    brands: set[str] | None = None if families is None else set(families)
    groups: defaultdict[str, set[str]] = defaultdict(set)
    for _, tier, _ in cards(data, book):
        if (
            (tier.currency != "USD" and not (include_cny and tier.currency == "CNY"))
            or (not include_teams and tier.unit != "personal")
            or (selected is not None and tier.plan not in selected)
            or (brands is not None and tier.family not in brands)
        ):
            continue
        groups[tier.family.removesuffix(" Business")].add(tier.plan)
    return {family: tuple(sorted(group)) for family, group in sorted(groups.items())}


def from_book(
    book: Mapping[Shelf, Sequence[Listing]],
    *,
    channel: str = "api",
    usd_per_cny: float | None = None,
    include_archived: bool = False,
    api_methods: Iterable[str] | None = None,
    weights: Iterable[str] | None = None,
    grants: bool = False,
    evidence: dict[Identity, Listing] | None = None,
) -> list[Route]:
    """Fee is per indivisible seat; use is weekly. Cash routes pay per task."""
    if channel not in {"api", "board", "hosted", "api+hosted", "none"}:
        raise ValueError(f"{channel!r}: choose api, board, hosted, api+hosted or none")
    if usd_per_cny is not None and (not isfinite(usd_per_cny) or usd_per_cny <= 0):
        raise ValueError("usd_per_cny must be a positive USD value of one CNY")
    methods: set[str] = set(api_methods or ())
    kinds: set[str] = set(weights or ())
    result: list[Route] = []
    for (panel, lane, _), menu in book.items():
        if panel in PARTIAL:
            continue
        cash: bool = lane in channel.split("+") or (
            include_archived and channel == "api" and lane == "archive"
        )
        if not (
            cash or lane == "subscription" or (include_archived and lane == "retired")
        ):
            continue
        for item in menu:
            if kinds and item.api.weights not in kinds:
                continue
            if cash and methods and item.method not in methods:
                continue
            if item.currency == "CNY" and usd_per_cny is None:
                continue
            if item.currency not in {"CNY", "USD"}:
                raise ValueError(f"{item.plan}: need conversion from {item.currency}")
            fee: float = (
                item.fee
                if item.currency == "USD"
                else item.fee * float(usd_per_cny or 0)
            )
            result.append(
                Route(
                    panel,
                    "API" if cash else item.plan,
                    item.model,
                    item.obs.effort,
                    item.obs.p,
                    monthly_fee=0 if cash else fee,
                    use={} if cash else item.action.use,
                    api_usd=item.standalone if cash else 0,
                    seconds=item.obs.seconds,
                )
            )
            if evidence is not None:
                evidence[result[-1].key] = item
    if grants:
        # Provide a distinct purchase lane even if a model is available on
        # both channels. The seat fee and model activation are paid once.
        for (panel, lane, name), menu in book.items():
            benefit: Benefit | None = GRANTS.get(name)
            if lane != "subscription" or not benefit or panel in PARTIAL:
                continue
            for x in book.get((panel, "api", "API"), ()):
                if (
                    x.api.provider != benefit.provider
                    or (methods and x.method not in methods)
                    or (kinds and x.api.weights not in kinds)
                ):
                    continue
                result.append(
                    Route(
                        panel,
                        name,
                        x.model,
                        x.obs.effort,
                        x.obs.p,
                        monthly_fee=menu[0].fee,
                        seconds=x.obs.seconds,
                        lane="claimed-api",
                        use={
                            "claimed-api:month": x.standalone
                            * WEEKS_PER_MONTH
                            / benefit.usd
                        },
                    )
                )
                if evidence is not None:
                    evidence[result[-1].key] = x
    return result


def routes(
    data: Path,
    *,
    channel: str = "api",
    usd_per_cny: float | None = None,
    include_archived: bool = False,
    panels: Iterable[str] | None = None,
    scenario: Scenario | None = None,
    api_methods: Iterable[str] | None = None,
    weights: Iterable[str] | None = None,
    grants: bool = False,
) -> list[Route]:
    book: dict[Shelf, list[Listing]] = market(data, panels=panels, scenario=scenario)
    return from_book(
        book,
        channel=channel,
        usd_per_cny=usd_per_cny,
        include_archived=include_archived,
        api_methods=api_methods,
        weights=weights,
        grants=grants,
    )
