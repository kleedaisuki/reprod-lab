"""Reprice fixed trajectories and separate availability changes from improved accuracy."""

from __future__ import annotations

from collections.abc import Iterator, Sequence
from dataclasses import dataclass
from pathlib import Path

from reprod_lab.capacity import Action, Allocation
from reprod_lab.catalog import WEEKS_PER_MONTH, Catalog, Tokens
from reprod_lab.market.economics import Ledger, ratio
from reprod_lab.market.ledger import (
    BUDGET,
    PARTIAL,
    Listing,
    Record,
    by_model,
    encode,
    spectrum,
    write,
)
from reprod_lab.market.sources import market
from reprod_lab.metering import Quote, Scenario
from reprod_lab.pricing import subscriptions as subscription_extra
from reprod_lab.pricing.api_rates import Rate, RateBook
from reprod_lab.saturation import Spectrum, board_row


@dataclass(frozen=True, slots=True)
class CachePrice:
    label: str
    model: str
    p: float
    base: float
    lost: float
    rewrite: float
    read_ratio: float

    @classmethod
    def from_quote(cls, x: Listing, rates: RateBook) -> CachePrice | None:
        split: Tokens | None = x.obs.tokens
        terms: Rate | None = rates.rates.get(x.model)
        if x.method != "list_price" or not terms or not terms.prices or not split:
            return None
        card: Tokens = terms.prices
        total: float = split.read + split.write + split.fresh
        normal: float = split.dot(card)
        if normal <= 0 or total <= 0:
            return None
        # A peak/off-peak factor, when present, applies to all token classes.
        scale: float = x.standalone / normal
        return cls(
            x.obs.name,
            x.model,
            x.obs.p,
            x.standalone,
            split.read * (card.fresh - card.read) * scale,
            split.read * (card.write - card.read) * scale,
            split.read / total,
        )

    def at(self, x: float, as_write: bool = False) -> Action:
        return board_row(
            self.label,
            self.p,
            self.base + x * (self.rewrite if as_write else self.lost),
            BUDGET / WEEKS_PER_MONTH,
        )


def winners(entries: Sequence[CachePrice]) -> Iterator[tuple[CachePrice, float, float]]:
    """Every interval where a single tier wins for a shared cache shock.

    Minimizing (c + x * delta)/p² gives a lower envelope of affine lines.
    Once x enters the interval, no sampling or proxy winner is needed.
    """
    lines: dict[tuple[float, float], CachePrice] = {}
    for v in entries:
        if v.p > 0:
            lines.setdefault((v.base / v.p**2, v.lost / v.p**2), v)
    found: list[tuple[float, float, CachePrice]] = []
    for (a, b), v in lines.items():
        lo: float = 0.0
        hi: float = 1.0
        for c, d in lines:
            if b == d:
                if a > c:
                    hi = -1.0
                    break
            elif b > d:
                hi = min(hi, (c - a) / (b - d))
            else:
                lo = max(lo, (c - a) / (b - d))
            if hi <= lo:
                break
        if hi > lo:
            found.append((lo, hi, v))
    for lo, hi, v in sorted(found, key=lambda k: k[0]):
        yield v, lo, hi


def cache_study(data: Path, book: Ledger, out: Path) -> None:
    rates: RateBook = RateBook.load(data)
    segments: list[Record] = []
    changes: list[Record] = []
    samples: tuple[float, ...] = (0.0, 0.01, 0.05, 0.1, 0.25, 0.5, 1.0)
    for (panel, lane, _), menu in book.items():
        if lane != "api" or panel in PARTIAL:
            continue
        prices: list[CachePrice] = [
            v for x in menu if (v := CachePrice.from_quote(x, rates))
        ]
        if not prices:
            continue
        for lead, lo, hi in winners(prices):
            segments.append(
                {
                    "panel": panel,
                    "choices": len(prices),
                    "label": lead.label,
                    "p": lead.p,
                    "cached_share_of_input": lead.read_ratio,
                    "break_from": lo,
                    "break_to": hi,
                    "base_usd": lead.base,
                    "lost_reads_usd": lead.lost,
                    "score_at_start": BUDGET
                    * lead.p**2
                    / ((lead.base + lo * lead.lost) * WEEKS_PER_MONTH),
                }
            )
        groups: dict[str, list[CachePrice]] = {"": prices}
        for v in prices:
            groups.setdefault(v.model, []).append(v)
        for label, subset in groups.items():
            curves: list[Spectrum] = [
                Spectrum.of(z.at(x) for z in subset) for x in samples
            ]
            base: Spectrum = curves[0]
            rewrite: Spectrum = Spectrum.of(t.at(1, True) for t in subset)
            changes.append(
                {
                    "panel": panel,
                    "model": label,
                    "choices": len(subset),
                    "best_base": base.shortcuts().best.label,
                    "best_cold": curves[-1].shortcuts().best.label,
                    **{
                        f"spi20_miss_{round(100 * x)}pct": f.index
                        for x, f in zip(samples, curves, strict=True)
                    },
                    "spi20_rewrite_all": rewrite.index,
                    "ten_pct_retained": ratio(curves[3].index, base.index),
                    "cold_retained": ratio(curves[-1].index, base.index),
                }
            )
    write(out / "cache.csv", changes)
    write(out / "cache_switches.csv", segments)


def _describe(
    panel: str, plan: str, trial: str, menu: Sequence[Listing], base: float
) -> Record:
    f: Spectrum = spectrum(menu)
    c: Allocation | None = f.curve.choose(0.6)
    return {
        "panel": panel,
        "plan": plan,
        "scenario": trial,
        "currency": menu[0].currency,
        "monthly_fee": menu[0].fee,
        "choices": len(menu),
        "models": len(by_model(menu)),
        "spi": f.index,
        "spi20": f.index * BUDGET / menu[0].fee if menu[0].currency == "USD" else None,
        "relative_to_base": ratio(f.index, base),
        "raw_passes": f.raw,
        "net_one": f.at(1).net,
        "peak": f.curve.knots[-1].p,
        "best_row": max(menu, key=lambda r: r.obs.p**2 / r.debit).obs.name,
        "frontier": encode([f.curve.recipes[k.label] for k in f.curve.knots]),
        "q60_passes": c.solved if c else None,
        "q60_recipe": encode(c.shares) if c else "",
    }


def shocks(data: Path, catalog: Catalog, book: Ledger) -> Iterator[Record]:
    """Counterfactuals change one feature at a time; compare like populations."""
    focus: tuple[str, ...] = (
        "terminal",
        "science",
        "documents",
        "native",
        "vals",
        "automation",
        "automation_legacy",
    )
    cache: dict[tuple[str, str], float] = {}
    for (panel, lane, plan), menu in book.items():
        if lane not in ("api", "subscription") or panel not in focus:
            continue
        base: float = spectrum(menu).index
        cache[(panel, plan)] = base
        yield _describe(panel, plan, "baseline", menu, base)
        views: dict[str, Sequence[Listing]] = {
            "without_muse": [x for x in menu if not x.model.startswith("Muse ")],
            "open_weights": [x for x in menu if x.api.weights == "open"],
            "no_legacy": [x for x in menu if x.api.status == "current"],
        }
        if lane == "api":
            views["tokens_only_card"] = [x for x in menu if x.method == "list_price"]
        for name, subset in views.items():
            if subset:
                yield _describe(panel, plan, name, subset, base)
    for name, case in (
        ("all_peak", Scenario(persistent=True, peak_share=1.0)),
        ("interactive_claude", Scenario(persistent=True, claude_mode="interactive")),
        ("plus_modeldial", Scenario(persistent=True, openai_source="md")),
        ("limited_to_five_windows", Scenario(persistent=True, windows=5)),
    ):
        for (panel, lane, plan), menu in market(
            data, panels=focus, scenario=case, catalog=catalog
        ).items():
            if lane not in ("api", "subscription") or (panel, plan) not in cache:
                continue
            if (name == "interactive_claude" and not plan.startswith("Claude ")) or (
                name == "plus_modeldial" and plan != "ChatGPT Plus"
            ):
                continue
            yield _describe(panel, plan, name, menu, cache[panel, plan])


def conditional(data: Path, catalog: Catalog) -> Iterator[Record]:
    """Explicit transfers and alternative quotes, kept out of the purchasing menu."""
    conditions: Scenario = Scenario(persistent=True)
    for panel in catalog.observations:
        if panel in PARTIAL:
            continue
        roster: dict[str, list[Quote]] = subscription_extra.sensitivity_quotes(
            catalog, panel, conditions, data=data
        )
        for plan, block in roster.items():
            if not block:
                continue
            f: Spectrum = Spectrum.of(q.action for q in block)
            unit, fee = block[0].meter.price
            r = block[0].meter.row
            yield {
                "panel": panel,
                "plan": plan,
                "basis": r["basis"],
                "currency": unit,
                "fee": fee,
                "choices": len(block),
                "index": f.index,
                "raw_passes": f.raw,
                "peak_p": f.curve.knots[-1].p,
                "net_at_one": f.at(1).net,
                "spi20": f.index * BUDGET / fee if unit == "USD" else None,
                "best_single": max(
                    block, key=lambda q: q.obs.p**2 / max(q.action.use.values())
                ).obs.name,
                "frontier": encode([f.curve.recipes[p.label] for p in f.curve.knots]),
                "source_url": r["source_url"],
                "notes": r["notes"],
            }


def run(data: Path, catalog: Catalog, book: Ledger, out: Path) -> None:
    cache_study(data, book, out)
    write(out / "shocks.csv", shocks(data, catalog, book))
    write(out / "conditional.csv", conditional(data, catalog))
