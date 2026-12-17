"""Build the frozen Claude tier evidence ledger. See docs/tiers/tier-claude.md for scope."""

from __future__ import annotations

import csv
from collections.abc import Iterator
from datetime import datetime, timedelta
from pathlib import Path
from typing import Literal, NamedTuple

ROOT: Path = Path(__file__).resolve().parents[2]
OUT: Path = ROOT / "data/tier/claude.csv"
FIELDS: tuple[str, ...] = (
    "id",
    "vendor",
    "plan",
    "model",
    "effort",
    "client",
    "period",
    "evidence",
    "metric",
    "value",
    "low",
    "high",
    "unit",
    "reference",
    "scenario",
    "base_multiplier",
    "source_url",
    "notes",
)
type Evidence = Literal[
    "official", "observed", "fitted", "projected", "derived", "unknown"
]
type Row = dict[str, str | int | float | None]
type Tokens = tuple[int, int, int, int]
PRO: str = "Claude Pro"
MAX: str = "Claude Max"
ULTRA: str = "Claude Ultra"
OLD5: str = "Claude Max 5x"
OLD20: str = "Claude Max 20x"
OPUS: str = "Claude Opus 5.5"
SONNET: str = "Claude Sonnet 5.5"
FABLE: str = "Claude Fable 5.2"
HAIKU: str = "Claude Haiku 5.5"
RATIO: dict[str, int] = {PRO: 1, MAX: 5, ULTRA: 10}
FEES: dict[str, int] = {PRO: 20, MAX: 100, ULTRA: 200}
AS_OF: str = "2026-12-17"
HELP: str = "https://support.claude.com/en/articles/"
MASTER: dict[str, str] = {
    PRO: HELP + "8325606-what-is-the-pro-plan",
    MAX: HELP + "11049741-what-is-the-max-plan",
    ULTRA: HELP + "17728952-what-is-the-ultra-plan",
}
WOKEY: str = "https://wokey.ai/claude-usage-limits"
PHOEBIS: str = "https://raw.githubusercontent.com/phoebis-project/phoebis/0fe5b177d475bb25feb1298495fbde89df1d3b4d/crates/ledger/subscription_costs.yaml"
PRICING: str = "https://claude.com/pricing"
METHOD: str = "https://atlas-ade.dev/docs/how-we-measured-the-meter/"
ISSUE: str = "https://github.com/Fei-Craft/real-api-pricing/issues/"
FC: str = "https://raw.githubusercontent.com/Fei-Craft/real-api-pricing/69a351b8c4306fe5fcf09c78330d2e1abfd5959a/data/research/"
ANTH: str = "https://github.com/anthropics/claude-code/issues/"
PHURYN: str = "https://raw.githubusercontent.com/phuryn/experiments/d4fe93ddc80281a0ed843269ed5f496935f4e9b7/subscription-multipliers/"
VAPOR: str = "https://vapor.town/examples/subscription-usage.json"
TOKENUSAGE: str = "https://tokenusage.dev/publications/oct-26-claude-vs-codex-tokens"


def row(
    key: str,
    plan: str,
    period: str,
    evidence: Evidence,
    metric: str,
    value: float | None,
    unit: str,
    url: str,
    notes: str,
    *,
    model: str = "",
    effort: str = "",
    client: str = "Claude Code",
    low: float | None = None,
    high: float | None = None,
    reference: str = "",
    scenario: str = "",
    base_multiplier: float | None = None,
) -> Row:
    if bool(scenario) != (base_multiplier is not None):
        raise ValueError(
            f"{key}: supply both a scenario and a positive capacity factor"
        )
    if base_multiplier is not None and base_multiplier <= 0:
        raise ValueError(f"{key}: invalid capacity factor")
    return dict(
        zip(
            FIELDS,
            (
                "claude-" + key,
                "Anthropic",
                plan,
                model,
                effort,
                client,
                period,
                evidence,
                metric,
                value,
                low,
                high,
                unit,
                reference,
                scenario,
                base_multiplier,
                url,
                notes,
            ),
            strict=True,
        )
    )


class Gateway(NamedTuple):
    accounts: int
    usd: float
    q1: float
    q3: float
    opus_share: float
    fable_share: float


# Wokey history[].apiUsd and quartiles at the exact shared UTC end time.
# Model shares in the notes are for composition diagnostics, not inversion.
WEEKS: dict[str, dict[str, Gateway]] = {
    "2026-11-23T22:45:18.884Z": {
        PRO: Gateway(134, 163.158904, 157.364828, 170.806209, 0.54433, 0),
        MAX: Gateway(14, 843.992991, 792.729148, 861.765186, 0.72622, 0.09993),
        ULTRA: Gateway(56, 1569.534011, 1447.772058, 1666.654457, 0.72298, 0.08888),
    },
    "2026-11-30T04:27:27.318Z": {
        PRO: Gateway(147, 163.511641, 158.573154, 172.119258, 0.68202, 0),
        MAX: Gateway(8, 842.066377, 765.802101, 858.795232, 0.76714, 0.08216),
        ULTRA: Gateway(58, 1598.567504, 1360.674810, 1717.446743, 0.74007, 0.08148),
    },
    "2026-12-07T04:36:02.568Z": {
        PRO: Gateway(138, 170.190453, 156.679280, 176.475632, 0.72144, 0),
        MAX: Gateway(10, 784.541871, 741.117311, 825.602235, 0.69291, 0.14851),
        ULTRA: Gateway(115, 1590.359685, 1428.474350, 1720.882445, 0.67268, 0.12645),
    },
    "2026-12-14T04:18:08.513Z": {
        PRO: Gateway(49, 204.985788, 192.503651, 213.278058, 0.85730, 0),
        ULTRA: Gateway(25, 1973.965650, 1779.495708, 2098.432248, 0.50437, 0.39488),
    },
}


def _terms() -> Iterator[Row]:
    yield row(
        "official-free-fee",
        "Claude Free",
        AS_OF,
        "official",
        "monthly_fee",
        0,
        "USD/month",
        PRICING,
        "Free includes chat and code execution in chat; Claude Code as a subscription entitlement starts at Pro.",
        client="web",
    )
    yield row(
        "official-free-code",
        "Claude Free",
        AS_OF,
        "official",
        "access",
        0,
        "eligible",
        PRICING,
        "Claude Code access is separate from code execution in chat.",
    )
    yield row(
        "official-pro-annual",
        PRO,
        AS_OF,
        "official",
        "annual_fee",
        200,
        "USD/year",
        PRICING,
        "Prepaid annual option. Use 200/12 for price-normalized figures on this term.",
        client="web",
    )
    for plan, price in FEES.items():
        slug: str = plan.split()[-1].lower()
        yield row(
            f"official-{slug}-fee",
            plan,
            AS_OF,
            "official",
            "monthly_fee",
            price,
            "USD/month",
            MASTER[plan],
            "US consumer web monthly price; local prices and taxes can differ.",
            client="web",
        )
        yield row(
            f"official-{slug}-week",
            plan,
            AS_OF,
            "official",
            "relative_capacity",
            RATIO[plan],
            "x",
            MASTER[plan],
            "Weekly plan allowance ratio. Pro is the reference unit; no API-dollar value promised.",
            reference="Claude Pro weekly",
        )
        yield row(
            f"official-{slug}-fable",
            plan,
            AS_OF,
            "official",
            "cap_share",
            0 if plan == PRO else 0.5,
            "fraction",
            HELP + "15424964-claude-fable-models-on-your-plan",
            "All Fable versions together. Pro uses paid credits outside temporary launch offers; subcap is nested in weekly allowance.",
            model=FABLE,
            reference="shared_weekly",
        )
        yield row(
            f"official-{slug}-api",
            plan,
            AS_OF,
            "official",
            "credit",
            0 if plan == PRO else price,
            "USD/month",
            HELP + "17154008-monthly-api-credits-for-max-ultra-and-team-plans",
            "Separate claimable API balance for eligible linked accounts after seven days. Does not refill Claude Code's subscription meter.",
            client="Claude Platform API",
        )
    yield row(
        "official-max-window",
        MAX,
        AS_OF,
        "official",
        "relative_capacity",
        5,
        "x",
        MASTER[MAX],
        "Current Max includes five times Pro per session.",
        reference="Claude Pro five-hour",
    )
    yield row(
        "official-ultra-window",
        ULTRA,
        AS_OF,
        "official",
        "verified_window_limit",
        None,
        "uncapped",
        MASTER[ULTRA],
        "Verified Ultra accounts have only the weekly clock plus Fable subcap. Other accounts may have a temporary five-hour limit.",
    )
    yield row(
        "official-week-lift",
        OLD5,
        "2026-09-14",
        "official",
        "relative_capacity",
        1.25,
        "x",
        HELP + "15910845-claude-code-may-august-2026-weekly-limits-promotion",
        "Applies across Claude Code paid tiers; replaces temporary 1.5x May 13 through September 13. Only the weekly clock changed.",
        reference="before 2026-05-13",
    )
    yield row(
        "official-pro-launch",
        PRO,
        "2026-11-09/2026-11-16",
        "official",
        "cap_share",
        0.5,
        "fraction",
        HELP + "17506494-claude-fable-5-2-launch-offers",
        "One launch week PT; excluded from recurring productivity. Separate limited resets expire March 8, 2027.",
        model=FABLE,
        reference="shared_weekly",
    )


def _gateway() -> Iterator[Row]:
    for timestamp, group in WEEKS.items():
        end: datetime = datetime.fromisoformat(timestamp)
        period: str = f"{(end - timedelta(days=7)).date()}/{end.date()}"
        tag: str = end.strftime("%m%d")
        for plan, point in group.items():
            slug: str = plan.split()[-1].lower()
            yield row(
                f"wokey-{tag}-{slug}",
                plan,
                period,
                "fitted",
                "weekly_equivalent",
                point.usd,
                "USD/week",
                WOKEY,
                f"{point.accounts} accounts; IQR of account estimates, window ends {timestamp}. Reported mix includes {point.opus_share:.1%} Opus 5.5 and {point.fable_share:.1%} listed Fable. Weekly token mix standardized; model composition still varies.",
                client="Wokey gateway",
                low=point.q1,
                high=point.q3,
                reference="Wokey 2026-11-02 traffic mix",
            )
            if group.keys() == RATIO.keys():
                factor: float = point.usd / group[ULTRA].usd
                yield row(
                    f"relative-{tag}-{slug}",
                    plan,
                    period,
                    "derived",
                    "relative_capacity",
                    factor,
                    "x",
                    WOKEY,
                    "Same UTC window; preserve Ultra's absolute token meter, change only tier scale. A mixed-account sensitivity, not a pure model tariff.",
                    client="Wokey gateway",
                    reference="same-window Claude Ultra weekly",
                    scenario=f"claude_wokey_{tag}",
                    base_multiplier=factor * RATIO[ULTRA] / RATIO[plan],
                )
    for plan, tag, window, notes in (
        (PRO, "2026-12-07/2026-12-14", 27, "Latest Pro cohort."),
        (
            MAX,
            "2026-11-30/2026-12-07",
            63,
            "Latest Max cohort predates Pro and Ultra cohorts.",
        ),
        (
            ULTRA,
            "2026-12-07/2026-12-14",
            514,
            "Temporary short-window population only; verified Ultra is exempt.",
        ),
    ):
        yield row(
            f"wokey-window-{plan.split()[-1].lower()}",
            plan,
            tag,
            "fitted",
            "five_hour_equivalent",
            window,
            "USD/5h",
            WOKEY,
            notes,
            client="Wokey gateway",
            reference="Wokey 2026-11-02 traffic mix",
        )


def _rates() -> dict[tuple[str, str, str], dict[str, str]]:
    with (ROOT / "data/quotas/claude_rates.csv").open(encoding="utf-8-sig") as f:
        return {(r["plan"], r["model"], r["mode"]): r for r in csv.DictReader(f)}


def _aba() -> Iterator[Row]:
    url: str = FC + "claude-pro-sonnet55-maintainer-2026-12-08.json"
    rates: dict[tuple[str, str, str], dict[str, str]] = _rates()

    def pp(model: str, counts: Tokens) -> float:
        rates_for_model: dict[str, str] = rates[PRO, model, "interactive"]
        return sum(
            float(rates_for_model["weekly_" + key]) * n / 10000
            for key, n in zip(
                ("input", "cache_write", "cache_read", "output"), counts, strict=True
            )
        )

    a1: Tokens = (566, 853056, 77949438, 233264)
    a2: Tokens = (356, 373610, 46189416, 161224)
    b: Tokens = (1908, 3315176, 202249114, 1038366)
    b_opus: Tokens = (2, 25730, 37548, 99)
    opus_pp: float = pp(OPUS, a1) + pp(OPUS, a2)
    sonnet_pp: float = pp(SONNET, b) + pp(OPUS, b_opus)
    for name, model, points, usd, pred, delta, note in (
        (
            "opus",
            OPUS,
            14,
            26.971155 + 15.452691,
            opus_pp,
            1.5,
            "A1+A2: 272+168 calls, 0 to 9 and 31 to 36 weekly points. One Sonnet in A1; model split unavailable, priced as Opus for meter prediction.",
        ),
        (
            "sonnet",
            SONNET,
            22,
            44.088429,
            sonnet_pp,
            1,
            "B: 930 calls, 9 to 31 weekly points. One Opus call split before applying Atlas per-class rates.",
        ),
    ):
        week: str = "2026-12-06/2026-12-08"
        yield row(
            f"pro-aba-{name}",
            PRO,
            week,
            "derived",
            "weekly_equivalent",
            usd * 100 / points,
            "USD/week",
            url,
            note
            + " List prices include 1h writes; low/high vary only rounded readings.",
            client="Claude Desktop Code",
            model=model,
            low=usd * 100 / (points + delta),
            high=usd * 100 / (points - delta),
        )
        yield row(
            f"pro-aba-{name}-scale",
            PRO,
            week,
            "derived",
            "relative_capacity",
            pred / points,
            "x",
            url,
            f"Predicted {pred:.5f}pp vs {points}pp observed. Transfer the interactive residual to the common factor before applying any mode multiplier.",
            client="Claude Desktop Code",
            model=model,
            low=pred / (points + delta),
            high=pred / (points - delta),
            reference="Atlas a5v5 Pro interactive token burn",
            scenario="claude_pro_aba",
            base_multiplier=pred / points,
        )
    yield row(
        "pro-aba-sonnet-window",
        PRO,
        "2026-12-07/2026-12-08",
        "derived",
        "five_hour_equivalent",
        24.75908,
        "USD/5h",
        url,
        "55 Sonnet calls, 10pp of a session; subset of B. Half-point endpoint sensitivity.",
        client="Claude Desktop Code",
        model=SONNET,
        low=2.475908 / 0.105,
        high=2.475908 / 0.095,
    )


def _historical() -> Iterator[Row]:
    for effort, tokens, points, read, write, out in (
        ("high", 1010.28, 128, 988.76, 17.04, 4.47),
        ("xhigh", 148.73, 21, 145.61, 2.01, 1.11),
    ):
        fresh: float = max(0.0, tokens - read - write - out)
        cost: float = fresh * 4 + read * 0.2 + out * 20
        yield row(
            "pro-opus-" + effort,
            PRO,
            "2026-09-22/2026-09-27",
            "derived",
            "weekly_equivalent",
            None,
            "USD/week",
            ISSUE + "52",
            f"Two accounts; {tokens}M tokens over {points} weekly points. Values bracket 5m vs 1h writes; per-effort TTL counts unavailable.",
            model=OPUS,
            effort=effort,
            low=(cost + 5 * write) * 100 / points,
            high=(cost + 8 * write) * 100 / points,
        )
    for tag, amount, low, high, burst, blo, bhi in (
        ("peak", 200, 199, 201, 11.65, 11.4, 11.9),
        ("offpeak", 189, 185, 193, 15.9, 15.8, 16),
    ):
        for period, value, a, b, unit in (
            ("weekly", amount, low, high, "USD/week"),
            ("five_hour", burst, blo, bhi, "USD/5h"),
        ):
            yield row(
                f"pro-headless-{tag}-{period}",
                PRO,
                "2026-10-02",
                "derived",
                period + "_equivalent",
                value,
                unit,
                PHURYN + "05-claude-pro/README.md",
                f"Same task, {tag}, including subagents. Midpoints of reported full-step brackets.",
                model=OPUS,
                effort="high",
                client="Claude Code -p",
                low=a,
                high=b,
            )
    yield row(
        "old20-headless",
        OLD20,
        "2026-10-01",
        "derived",
        "weekly_equivalent",
        2085,
        "USD/week",
        PHURYN + "02-claude-max/README.md",
        "1403 billed calls; 1329 Opus 5.5 with Sonnet 5 subagents. Four complete weekly steps, lower and upper spend brackets.",
        client="Claude Code -p",
        low=2041,
        high=2129,
    )
    yield row(
        "pro-full",
        PRO,
        "2026-10-09/2026-10-13",
        "observed",
        "weekly_equivalent",
        1266.15,
        "USD/week",
        ISSUE + "124",
        "Outlier: 0 to 100pp at 98.96% cache reads by token. Independently checked meter timing in the public gist; token totals are self-reported.",
        model=OPUS,
    )
    for plan, period, amount, n in (
        (PRO, "2026-10-12/2026-10-26", 71.05, 2),
        (OLD20, "2026-10-29", 655, 1),
    ):
        yield row(
            "oct-tokens-" + ("pro" if plan == PRO else "max20"),
            plan,
            period,
            "derived",
            "weekly_tokens",
            amount,
            "M tokens/week",
            TOKENUSAGE,
            f"{n} measured ten-turn runs; tokenusage.dev, CC BY 4.0, converted to millions. Max 5x in this source is projected.",
            model=OPUS,
        )
    for date, share, low, high, note in (
        (
            "2026-09-21/2026-09-28",
            0.94,
            2423.48,
            2745.03,
            "86% of API dollars on Opus 5.5, 66.3% on its xhigh.",
        ),
        (
            "2026-09-28/2026-10-02",
            0.39,
            968.60,
            1102.31,
            "77% of API dollars on Opus 5.5, 60.7% on its xhigh.",
        ),
    ):
        yield row(
            "old20-mixed-" + date[:10],
            OLD20,
            date,
            "derived",
            "weekly_equivalent",
            high / share,
            "USD/week",
            ISSUE + "96",
            f"Single account on two machines; {share:.0%} of the week. {note} Low prices all writes at 5m; high uses recorded TTL.",
            low=low / share,
            high=high / share,
        )
    yield row(
        "old20-window",
        OLD20,
        "2026-09-23/2026-10-02",
        "fitted",
        "five_hour_equivalent",
        754,
        "USD/5h",
        ISSUE + "96",
        "36 non-capped session windows. Low treats writes as 5m; high uses actual TTL.",
        low=662,
        high=754,
    )
    yield row(
        "old20-mode",
        OLD20,
        "2026-09-14/2026-10-04",
        "fitted",
        "headless_window_per_week_point",
        1.53,
        "x",
        "https://github.com/jonathanavis96/claude-usage-tracker/blob/main/docs/findings/2026-10-05-headless-repro/PROOF.md",
        "Three accounts, 306 weekly steps. 95% model interval; this factor applies per weekly point, not directly per token.",
        low=1.41,
        high=1.67,
        reference="interactive five-hour burn per weekly point",
    )
    yield row(
        "old5-opus-cold",
        OLD5,
        "2026-10-03",
        "derived",
        "weekly_equivalent",
        None,
        "USD/week",
        ISSUE + "98",
        "CLI 2.1.280 natural and controlled segments over 6 weekly points, including interactive activity. Author's cold-input range.",
        model=OPUS,
        client="Claude Code -p",
        low=750,
        high=830,
    )
    yield row(
        "old5-opus-medium",
        OLD5,
        "2026-10-03",
        "fitted",
        "five_hour_equivalent",
        63.2,
        "USD/5h",
        ISSUE + "98",
        "68 to 95% segment, images, caching off. Fit interval; author estimates $68–76 including concurrent interactive usage.",
        model=OPUS,
        client="Claude Code -p",
        effort="medium",
        low=62.8,
        high=63.6,
    )
    for tag, amount, note in (
        ("text", 67.7, "Uncached, text-dominant"),
        ("output", 68, "Uncached, output-dominant"),
        ("image", 65.3, "Uncached, image-dominant"),
        ("cached", 124.7, "Cached, 1h write"),
    ):
        yield row(
            "old5-opus-low-" + tag,
            OLD5,
            "2026-10-03",
            "derived",
            "five_hour_equivalent",
            amount,
            "USD/5h",
            ISSUE + "98",
            note
            + "; extrapolated from complete short-window transitions, not weekly capacity.",
            model=OPUS,
            client="Claude Code -p",
            effort="low",
        )


def _model_checks() -> Iterator[Row]:
    for model, amount in ((OPUS, 1), (SONNET, 0.69), (FABLE, 3.5)):
        yield row(
            "atlas-relative-" + model.split()[1].lower(),
            ULTRA,
            "2026-12-05",
            "fitted",
            "relative_burn",
            amount,
            "x",
            METHOD,
            "Atlas a5v5 single-account cache-heavy token probe; Fable cap applies after this conversion.",
            model=model,
            client="Claude Code interactive",
            reference="Opus 5.5 common token load",
        )
    yield row(
        "atlas-mode",
        ULTRA,
        "2026-12-05",
        "fitted",
        "relative_burn",
        1.25,
        "x",
        METHOD,
        "Matched alternating blocks on Mac and cloud; headless paid from the subscription.",
        client="Claude Code -p",
        reference="interactive weekly burn for the same tokens",
    )
    yield row(
        "ultra-vapor-fable",
        ULTRA,
        "2026-12-07/2026-12-10",
        "observed",
        "weekly_equivalent",
        514,
        "USD/week",
        VAPOR,
        "Full Fable submeter on one account, 51% of the shared meter used and 97.4% cached input.",
        model=FABLE,
        reference="Fable capped weekly allowance",
    )
    yield row(
        "ultra-vapor-mixed",
        ULTRA,
        "2026-12-07/2026-12-10",
        "observed",
        "weekly_equivalent",
        2076,
        "USD/week",
        VAPOR,
        "Separate full shared week; approximately 15% Fable by API dollars, 96.7% cached input. The $5,309 group includes this account.",
    )
    yield row(
        "max-fable-window",
        MAX,
        "2026-12-07",
        "observed",
        "five_hour_equivalent",
        81.86,
        "USD/5h",
        ANTH + "114796",
        "Self-reported failed session: 98% Fable, 2% Haiku, 97 searches; shared meter 15%, Fable meter 28%. Token excerpt cannot reconcile total dollars.",
        model=FABLE,
    )
    for label, model, usd in (("opus", "", 14), ("fable", FABLE, 5.60)):
        yield row(
            "max-model-" + label,
            MAX,
            "2026-11-25/2026-12-12",
            "observed",
            "equivalent_per_point",
            usd,
            "USD/pp",
            ANTH + "116642",
            "Self-reported Max after upgrade; Opus-heavy versus Fable. Assumes quoted points refer to the regular weekly bar.",
            model=model,
            client="Claude Code automated",
            reference="shared weekly point",
        )
    baseline: dict[str, float] = {}
    with (ROOT / "data/quotas/claude.csv").open(encoding="utf-8-sig") as f:
        for record in csv.DictReader(f):
            if record["plan"] == MAX and record["id"].endswith("-headless"):
                baseline[record["model"]] = float(record["weekly_usd"])
    relative: float = 0.5 * 5.60 / 14
    yield row(
        "max-fable-scale",
        MAX,
        "2026-11-25/2026-12-12",
        "projected",
        "relative_capacity",
        relative,
        "x",
        ANTH + "116642",
        "Assuming shared points, Fable-only week is 0.5 × $5.60/$14 of an Opus week. Preserve base Opus; workload and mode held fixed by assumption.",
        model=FABLE,
        client="Claude Code automated",
        reference="Max Opus 5.5 week",
        scenario="claude_max_fable",
        base_multiplier=relative * baseline[OPUS] / baseline[FABLE],
    )
    with (ROOT / "data/observations/leaderboards.csv").open(encoding="utf-8-sig") as f:
        trial: dict[str, str] = next(
            r
            for r in csv.DictReader(f)
            if r["panel"] == "native" and r["model"] == HAIKU
        )
    for plan in FEES:
        units: float = 90 * RATIO[plan]
        extra: float = 0.025 * float(trial["read_m"]) + 5 * float(trial["output_m"])
        low: float = 0.1 * (float(trial["fresh_m"]) + extra) / units
        high: float = 0.1 * (1.25 * float(trial["fresh_m"]) + extra) / units
        yield row(
            "phoebis-haiku-" + plan.split()[-1].lower(),
            plan,
            AS_OF,
            "projected",
            "trial_debit",
            high,
            "fraction/week",
            PHOEBIS,
            "External coefficient 0.1; native TB4.1 mean trace. Low/high assign residual inputs as fresh/writes. Haiku debit unconfirmed; kept outside standard model menu.",
            model=HAIKU,
            effort="max",
            client="Claude Code -p",
            low=low,
            high=high,
            reference="native Terminal-Bench 4.1",
        )


def main() -> None:
    entries: list[Row] = [
        *_terms(),
        *_gateway(),
        *_aba(),
        *_historical(),
        *_model_checks(),
    ]
    if len({r["id"] for r in entries}) != len(entries):
        raise ValueError("Duplicate tier evidence identifier")
    OUT.parent.mkdir(exist_ok=True, parents=True)
    with OUT.open("w", encoding="utf-8", newline="") as f:
        writer: csv.DictWriter = csv.DictWriter(
            f, fieldnames=FIELDS, lineterminator="\n"
        )
        writer.writeheader()
        writer.writerows(entries)


if __name__ == "__main__":
    main()
