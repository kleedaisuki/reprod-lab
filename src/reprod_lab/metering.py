"""Convert a benchmark start into fractions of the plan's actual shared pools."""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Iterable
from dataclasses import dataclass, field
from math import fsum, isclose, isfinite
from typing import Literal

from reprod_lab.capacity import Action
from reprod_lab.catalog import (
    PARTIAL_CREDIT,
    WEEKS_PER_MONTH,
    Catalog,
    Meter,
    Observation,
    Row,
    Tokens,
)


@dataclass(frozen=True, slots=True)
class Scenario:
    """Explicit assumptions, not facts about a person's week."""

    windows: int | None = None  # well-separated, equally usable five-hour windows
    agent_hours: float | None = None  # aggregate slot-hours, incl parallel slots
    review_hours: float | None = None
    review_minutes: float = 3.0
    failure_minutes: float = 8.0
    max_tries: int = 1  # offer all policies from 1 to max_tries
    peak_share: float = 0.0  # share of priced tokens sent during peak rates
    claude_mode: Literal["headless", "interactive"] = "headless"
    openai_source: Literal["base", "md", "hn", "sa"] = "base"
    google_source: Literal["median", "p25", "p75"] = "median"
    # Token repricing wherever the relevant unit prices and a token split
    # are available. 'reference' retains the first-party USD proxy.
    reference: bool = False
    burst: bool = False
    extras: bool = False
    starter: bool = False
    github_base: bool = False
    fusion_discount: bool = False
    omit: frozenset[str] = frozenset()
    available: float = 1.0  # remaining/nominal capacity for plan meters
    # Model-specific changes to quota or task load, units = times nominal use.
    multipliers: dict[str, float] = field(default_factory=dict)
    # The original fixed-effort comparison predates the separate policy.
    persistent: bool = False

    def __post_init__(self) -> None:
        for value in (
            self.windows,
            self.agent_hours,
            self.review_hours,
            self.available,
            *self.multipliers.values(),
        ):
            if value is not None and not 0 < value < float("inf"):
                raise ValueError(
                    f"Expect a positive finite capacity or factor, got {value}"
                )
        if not 0 <= self.peak_share <= 1 or not 1 <= self.max_tries <= 5:
            raise ValueError("Expected peak share in [0,1] and retry limit in [1,5]")
        if any(
            not isfinite(x) or x < 0
            for x in (self.failure_minutes, self.review_minutes)
        ):
            raise ValueError("Review times must be finite and nonnegative")


@dataclass(frozen=True, slots=True)
class Quote:
    obs: Observation
    meter: Meter
    action: Action
    method: str
    starts: float  # model attempts per admitted new job
    attempts_limit: int


def _selected(meter: Meter, s: Scenario) -> bool:
    k: str = meter.key
    if k.startswith("openai-"):
        # Don't mix observations from two owners as if they were extra pools.
        if k.startswith("openai-plus-") and s.openai_source != "md":
            return k.endswith("-ip") and k.split("-")[2] in {
                "63a",
                "62s",
                "62a",
                "61t",
                "6l",
                "6a",
            }
        if k.startswith("openai-pro200-") and s.openai_source in ("sa", "hn"):
            return k.endswith("-" + s.openai_source)
        return k.endswith("-md")
    if k.startswith("claude-"):
        return k.endswith("-" + s.claude_mode)
    if k.startswith("google-"):
        return (meter.pool == "agy-gemini" and bool(meter.row["weekly_usd"])) or (
            s.extras and meter.pool in ("agy-partner", "outside-apps")
        )
    return True


def _ratio(base: Tokens, price: Tokens) -> float | None:
    # Without a token breakdown, an exact multiplier requires proportional
    # prices on every class (including cache writes).
    factors: list[float] = []
    for name in ("fresh", "read", "write", "out"):
        a: float = getattr(base, name)
        b: float = getattr(price, name)
        if a:
            factors.append(b / a)
        elif b:
            return None
    return (
        factors[0]
        if factors and all(isclose(t, factors[0], rel_tol=1e-6) for t in factors)
        else None
    )


def _quote_market(
    obs: Observation, m: Meter, s: Scenario, reference: Tokens | None
) -> tuple[dict[str, float], str] | None:
    r: Row = m.row
    usage: dict[str, float] = {}
    method: str
    debit: float
    if r.get("weekly_credits"):
        if obs.tokens is None:
            return None
        fresh: float = float(r["input_credits_per_m"])
        tariff: Tokens = Tokens(
            fresh,
            fresh,
            float(r["read_credits_per_m"]),
            float(r["output_credits_per_m"]),
        )
        debit = obs.tokens.dot(tariff) * (1 + s.peak_share) / 2
        usage["week"] = debit / float(r["weekly_credits"])
        usage["window"] = debit / float(r["five_hour_credits"])
        return usage, "token-credits"
    if r.get("monthly_max_windows"):
        if obs.tokens is None:
            return None
        cost: float = float(r["input_max_windows_per_m"])
        debit = obs.tokens.dot(
            Tokens(cost, cost, 0, float(r["output_max_windows_per_m"]))
        )
        usage["month"] = debit / float(r["monthly_max_windows"])
        usage["window"] = debit / float(r["five_hour_max_windows"])
        return usage, "token-windows-fit"
    if obs.model == "Copilot Fusion":
        price: float = m.price[1] if s.github_base else float(r["monthly_usd"])
        return {
            "month": obs.usd * (0.7 if s.fusion_discount else 1) / price
        }, "router-reported-price"
    if not m.rates or not r.get("monthly_usd"):
        return None
    if obs.panel in ("automation", "automation_legacy"):
        # Zapier quotes cached list cost, with no explicit write add-on.
        # Keep only overlapping models with the same base list card.
        if reference is None or any(
            not isclose(getattr(reference, k), getattr(m.rates, k), rel_tol=1e-6)
            for k in ("fresh", "read", "out")
        ):
            return None
        debit, method = obs.usd, "cached-list-proxy"
    elif obs.tokens and (
        obs.panel.startswith(("native", "rebench")) or obs.panel == "vals"
    ):
        # Native fields separate cache reads but not write TTL. Use standard
        # short-context writes, except on the verified three-class rebench traces.
        split: Tokens = (
            obs.tokens.as_writes if obs.panel.startswith("native") else obs.tokens
        )
        debit, method = split.dot(m.rates), "gateway-tokens-base"
    elif reference and not obs.token_only:
        ratio: float | None = _ratio(reference, m.rates)
        if ratio:
            debit, method = obs.usd * ratio, "proportional-card"
        elif obs.tokens:
            debit, method = obs.tokens.dot(m.rates), "gateway-tokens-base"
        else:
            return None
    elif obs.tokens:
        debit, method = obs.tokens.dot(m.rates), "gateway-tokens-base"
    else:
        return None
    if debit <= 0:
        return None
    debit *= 1 + (float(r.get("peak_multiplier") or 1) - 1) * s.peak_share
    monthly: float = float(r["monthly_usd"])
    if s.starter and m.plan.startswith("Kilo Pass"):
        monthly = m.price[1] * 1.1
    if s.github_base and m.plan.startswith("GitHub Copilot"):
        monthly = m.price[1]
    usage["month"] = debit / monthly
    for name, key in (("week", "weekly_usd"), ("window", "five_hour_usd")):
        if r.get(key):
            usage[name] = debit / float(r[key])
    return usage, method


def _api_lane_cost(
    obs: Observation, reference: Tokens | None, scenario: Scenario
) -> float:
    """Claimed credits use the current API price, not a launch discount."""
    if (
        not scenario.reference
        and obs.tokens
        and reference
        and obs.panel in ("native", "vals")
    ):
        split: Tokens = obs.tokens.as_writes if obs.panel == "native" else obs.tokens
        return split.dot(reference)
    return obs.usd


def _quote_first_party(
    obs: Observation, m: Meter, s: Scenario, reference: Tokens | None
) -> tuple[dict[str, float], str]:
    r: Row = m.row
    usage: dict[str, float] = {}
    if m.pool in ("outside-apps", "api-grant"):
        return {"month": _api_lane_cost(obs, reference, s) / float(r["monthly_usd"])}, (
            "pilot-projection" if m.pool == "outside-apps" else "conditional-api-grant"
        )
    if m.pool == "claude-shared" and obs.tokens and m.rates and not s.reference:
        # Atlas rates apply directly to the token split. Treat native non-read
        # input as writes in the absence of a separate fresh-vs-write field.
        split: Tokens = (
            obs.tokens.as_writes if obs.panel.startswith("native") else obs.tokens
        )
        usage["week"] = split.dot(m.rates)
        if m.five_hour_rates:
            usage["window"] = split.dot(m.five_hour_rates)
        method: str = "claude-token-fit"
    else:
        cost: float = obs.usd
        method = "api-equivalent"
        three_class: bool = (
            m.pool in ("agy-gemini", "chatgpt-shared")
            and (obs.panel.startswith("native") or obs.panel == "vals")
        ) or m.key.endswith("-hn")
        if three_class and obs.tokens and reference and not s.reference:
            # Revalue older leaderboard runs at the meter study's current
            # three-class prices (e.g. Carbon's introduction discount ended).
            combined: Tokens = Tokens(
                obs.tokens.fresh + obs.tokens.write, 0, obs.tokens.read, obs.tokens.out
            )
            cost, method = combined.dot(reference), "three-class-proxy"
        elif m.key.endswith("-hn") and obs.tokens is None:
            method = "api-proxy-missing-write-split"
        key: str = "weekly_usd"
        if m.pool == "agy-gemini" and s.google_source != "median":
            alt: str = f"weekly_{s.google_source}_usd"
            if r.get(alt):
                key = alt
        # For Fable the quoted USD/week already includes its separate half-cap.
        cap: float = float(r.get("shared_cap_fraction") or 1)
        usage["week"] = cost * cap / float(r[key])
        if r.get("five_hour_usd"):
            usage["window"] = cost / float(r["five_hour_usd"])
        elif m.plan == "ChatGPT Plus" and s.windows is not None:
            usage["window"] = 6 * usage["week"]
            method += "-window-inferred"
    if float(r.get("shared_cap_fraction") or 1) < 1:
        usage["fable"] = usage["week"] / float(r["shared_cap_fraction"])
    return usage, method


def _pools(catalog: Catalog, s: Scenario) -> Iterable[Meter]:
    emitted: set[tuple[str, str, str]] = set()
    for meter in catalog.meters.values():
        if not _selected(meter, s):
            continue
        yield meter
        if (
            meter.plan in ("GitHub Copilot Pro+", "GitHub Copilot Max")
            and meter.model == "GPT-6.3 Astra"
        ):
            # The subscription's router shares its existing credit pool. Its
            # cost is the board's priced combination, not a single tariff.
            yield Meter(
                {
                    **meter.row,
                    "id": meter.pool + "-fusion-max",
                    "model": "Copilot Fusion",
                    "configurable_reasoning": "1",
                    "basis": "router-cost-projection",
                    "source_url": "https://docs.github.com/en/copilot/concepts/models/copilot-fusion",
                },
                None,
            )
        if not s.extras or meter.pool not in ("agy-gemini", "claude-shared"):
            continue
        # Optional separate API grants, conditional on claiming them and using
        # a compatible key, not extra headroom for the same logged-in session.
        fee: float
        reference_url: str
        if meter.pool == "agy-gemini":
            grant: Meter = catalog.meters[meter.key.rsplit("-", 1)[0] + "-api"]
            fee, reference_url = (
                float(grant.row["monthly_usd"]),
                grant.row["source_url"],
            )
        else:
            fee = catalog.grants[meter.plan]
            reference_url = "https://support.claude.com/en/articles/17154008-monthly-api-credits-for-max-ultra-and-team-plans"
        item: tuple[str, str, str] = (meter.plan, meter.model, "api-grant")
        if not fee or item in emitted:
            continue
        emitted.add(item)
        yield Meter(
            {
                **meter.row,
                "id": meter.key + "-grant",
                "pool": "api-grant",
                "monthly_usd": str(fee),
                "source_url": reference_url,
                "basis": "conditional-api-grant",
            },
            None,
        )


def _members(obs: Observation, m: Meter, s: Scenario) -> bool:
    if obs.model in s.omit:
        return False
    if obs.effort == "persistent":
        return (
            s.persistent and m.pool == "chatgpt-shared" and obs.model == "GPT-6.3 Astra"
        )
    # A model with no selectable effort in Copilot is represented by its
    # single published headline variant, not by an optimized API menu.
    if (
        m.plan.startswith("GitHub Copilot")
        and m.row.get("configurable_reasoning") == "0"
    ):
        if obs.panel in ("automation", "automation_legacy"):
            return False
        if obs.headline is not None:
            return obs.headline
        return obs.tokens is not None or obs.panel == "agents"
    return True


def meter_use(
    obs: Observation, m: Meter, s: Scenario, reference: Tokens | None
) -> tuple[dict[str, float], str] | None:
    """Fractions of each *actual* period before amortizing a month or pooling windows."""
    if m.pool in (
        "chatgpt-shared",
        "agy-gemini",
        "agy-partner",
        "claude-shared",
        "outside-apps",
        "api-grant",
    ):
        if obs.token_only and (m.pool != "claude-shared" or not m.rates or s.reference):
            return None
        return _quote_first_party(obs, m, s, reference)
    return _quote_market(obs, m, s, reference)


def price_actions(
    catalog: Catalog, panel: str, scenario: Scenario
) -> dict[str, list[Quote]]:
    """One leaf per available, costable policy; omit unmatched (never zero-fill)."""
    if scenario.agent_hours is not None and panel not in (
        "native",
        "vals",
        "agents",
        "rebench",
    ):
        raise ValueError(
            f"{panel}: use native, vals, agents or rebench for measured runtimes"
        )
    if scenario.max_tries > 1 and panel != "native":
        raise ValueError(
            "A full empirical pass@k curve is available only in the native panel"
        )
    if (
        scenario.review_hours is not None
        and panel in PARTIAL_CREDIT
        and scenario.failure_minutes
    ):
        raise ValueError(
            f"{panel}: partial credit is not a failure rate; set failure_minutes=0"
        )
    selected: defaultdict[str, list[Meter]] = defaultdict(list)
    for meter in _pools(catalog, scenario):
        selected[meter.model].append(meter)
    result: defaultdict[str, list[Quote]] = defaultdict(list)
    for obs in catalog.observations[panel]:
        for m in selected[obs.model]:
            if not _members(obs, m, scenario):
                continue
            reference: Tokens | None = catalog.reference.get(obs.model)
            priced: tuple[dict[str, float], str] | None = meter_use(
                obs, m, scenario, reference
            )
            if priced is None:
                continue
            usage, method = priced
            result[m.plan].extend(priced_policies(obs, m, usage, method, scenario))
    return dict(result)


def priced_policies(
    obs: Observation,
    m: Meter,
    usage: dict[str, float],
    method: str,
    scenario: Scenario,
) -> Iterable[Quote]:
    """Normalize native-period debits and attach the common execution constraints."""
    pool: str = m.pool
    usage = usage.copy()
    if scenario.windows is None:
        usage.pop("window", None)
    elif "window" in usage:
        usage["window"] /= scenario.windows
    if "month" in usage and not scenario.burst:
        usage["month"] *= WEEKS_PER_MONTH
    factor: float = scenario.multipliers.get(obs.model, 1.0) / scenario.available
    coverage: tuple[float, ...] = (obs.p, *obs.repeats)
    for j, p in enumerate(coverage[: scenario.max_tries]):
        # At most k restarts, stop at the first verified solution.
        # P(start r+1)=1-pass@r. Per-start spend is assumed constant
        # for this scenario only; the paired study measures selection.
        starts: float = 1 + fsum(1 - v for v in coverage[:j])
        use: dict[str, float] = {
            f"{pool}:{key}": debit * factor * starts for key, debit in usage.items()
        }
        if scenario.agent_hours is not None:
            if not obs.seconds:
                continue
            use["agent-hours"] = obs.seconds * starts / (scenario.agent_hours * 3600)
        if scenario.review_hours is not None:
            use["review-hours"] = (
                scenario.review_minutes * starts
                + scenario.failure_minutes * (starts - p)
            ) / (scenario.review_hours * 60)
        name: str = obs.name
        if pool in ("api-grant", "outside-apps", "agy-partner"):
            name += " / " + pool
        if j:
            name += f" / ≤{j + 1}"
        yield Quote(obs, m, Action(name, p, use), method, starts, j + 1)
