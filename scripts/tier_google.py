"""Reproduce the Antigravity tier audit from recorded account probes and fits.

The parent Google's source table specifies the existing base. A named scenario
changes only a supported weekly debit. Alternative lanes are never added here.
"""

from __future__ import annotations

import csv
import hashlib
from collections import defaultdict
from dataclasses import asdict, dataclass, fields
from math import isclose
from pathlib import Path
from statistics import median
from urllib.request import urlopen

ROOT: Path = Path(__file__).resolve().parents[1]
CACHE: Path = ROOT / ".temp/tier-google"
BASE: Path = ROOT / "data/quotas/google.csv"
RESULT: Path = ROOT / "data/tier/google.csv"
DAY: str = "2026-12-17"
PRO: str = "Google AI Pro"
U5: str = "Google AI Ultra 5x"
U20: str = "Google AI Ultra 20x"
PLUS: str = "Google AI Plus"
FREE: str = "Google Free"
NEON: str = "Gemini 4 Neon"
H2: str = "Gemini 4 Hydrogen"
CARBON: str = "Gemini 4 Carbon"
MODELS: tuple[str, ...] = (NEON, H2, CARBON)
GEMINI: str = "Antigravity"
CLAUDE: str = "Antigravity partners"
TRIALS: str = "https://antigravity.google/docs/plans/"
LEVELS: str = "https://antigravity.google/docs/models/"
CHANGES: str = "https://antigravity.google/blog/changes-to-antigravity-plans/"
STUDENT: str = (
    "https://blog.google/innovation-and-ai/products/gemini-app/student-offer-google-ai/"
)
CREDIT: str = (
    "https://aistudio.google.com/learn/claim-google-ai-plan-credits-in-ai-studio"
)
PILOT: str = "https://aistudio.google.com/docs/google-ai-plan-in-other-apps"
STUDIO: str = "https://aistudio.google.com/docs/google-ai-plans"
PILOT_MEASURE: str = "https://hub.baai.ac.cn/view/60586"
PILOT_SOLO: str = "https://www.reddit.com/r/AntigravityGoogle/comments/1yl9ysq/omg_gemini_ultra_quota_is_terrible_or_is_it_i/"
PLUS_LOG: str = "https://discuss.ai.google.dev/t/google-ai-plus-entire-weekly-antigravity-quota-exhausted-in-just-25-minutes/208923"
PRO_LOG: str = "https://discuss.ai.google.dev/t/google-ai-pro-quota-i-reproduced-1-20-per-weekly-percentage-point-on-neon-high-but-measured-0-40-on-carbon-is-this-expected/209009"
PRO_MIX: str = "https://www.reddit.com/r/AntigravityGoogle/comments/1yigwx3/i_bought_google_ai_pro_and_burned_a_5hour_window/"
WOKEY: str = "https://wokey.ai/antigravity-limits"
MD: str = "https://modeldial.com/subscriptions"
SUB: str = "https://www.subvalue.app/"
POST: str = "2026-12-01T13:30Z/2026-12-05T16:00Z"
PRIOR: str = "2026-11-23/2026-12-01T12:00Z"
NOV: str = "2026-11-19"
PROBES: dict[str, tuple[str, str]] = {
    PRO: (
        "google-ai-pro",
        "89e166453e7dc7140b2e788b91258d620ea3d6033bd4440f4f21c13b9604a3ca",
    ),
    U5: (
        "google-ai-ultra-5x",
        "afb6f77ffd26ea340d6507ec62ff2d173e35667f962cc95aa1700a182157a61a",
    ),
}
# Standard text per million at measurement time, not December Carbon rates.
PRICES: dict[str, tuple[str, float, float, float]] = {
    "gemini-4-neon": (NEON, 3, 0.15, 15),
    "gemini-4-hydrogen": (H2, 1.5, 0.075, 7.5),
    "gemini-4-carbon": (CARBON, 2, 0.10, 10),
    "gemini-4-argon": ("Gemini 4 Argon", 2, 0.10, 10),
    "gemini-3.8-flash": ("Gemini 3.8 Flash", 0.75, 0.075, 3.75),
}
type Source = dict[str, str]
type Numeric = float | None
type Key = tuple[str, str]


@dataclass(frozen=True)
class Datum:
    id: str
    vendor: str
    plan: str
    model: str
    effort: str
    client: str
    period: str
    evidence: str
    metric: str
    value: Numeric
    low: Numeric
    high: Numeric
    unit: str
    reference: str
    scenario: str
    base_multiplier: Numeric
    source_url: str
    notes: str


class Sheet:
    def __init__(self) -> None:
        self.rows: list[Datum] = []
        with BASE.open(encoding="utf-8-sig", newline="") as stream:
            self.base: dict[Key, Source] = {
                (r["plan"], r["model"]): r
                for r in csv.DictReader(stream)
                if r["pool"] == "agy-gemini"
            }

    def add(
        self,
        key: str,
        plan: str,
        metric: str,
        value: Numeric,
        unit: str,
        evidence: str,
        url: str,
        notes: str,
        *,
        model: str = "",
        effort: str = "",
        client: str = GEMINI,
        period: str = DAY,
        reference: str = "",
        low: Numeric = None,
        high: Numeric = None,
        scenario: str = "",
    ) -> None:
        factor: Numeric = None
        if scenario:
            assert (
                metric == "weekly_equivalent"
                and value
                and not effort
                and client == GEMINI
            )
            factor = value / float(self.base[plan, model]["weekly_usd"])
        self.rows.append(
            Datum(
                "google-" + key,
                "Google",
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
                factor,
                url,
                notes,
            )
        )

    def publish(self) -> None:
        assert len(self.rows) == len({r.id for r in self.rows})
        variants: list[tuple[str, str, str, str]] = [
            (r.plan, r.model, r.effort, r.scenario) for r in self.rows if r.scenario
        ]
        assert len(variants) == len(set(variants))
        RESULT.parent.mkdir(parents=True, exist_ok=True)
        with RESULT.open("w", encoding="utf-8", newline="") as stream:
            writer: csv.DictWriter[str] = csv.DictWriter(
                stream, [f.name for f in fields(Datum)], lineterminator="\n"
            )
            writer.writeheader()
            for row in self.rows:
                writer.writerow(asdict(row))
        print(len(self.rows), "tier records;", len(variants), "scenario overrides")


def access(s: Sheet) -> None:
    for code, plan, price in (
        ("free", FREE, 0),
        ("plus", PLUS, 4.99),
        ("pro", PRO, 19.99),
        ("u5", U5, 99.99),
        ("u20", U20, 199.99),
    ):
        assert float(s.base[plan, H2]["monthly_fee_usd"]) == price
        s.add(
            code + "-fee",
            plan,
            "monthly_fee",
            price,
            "USD/month",
            "observed",
            WOKEY,
            "US personal monthly price; excludes taxes and temporary discounts.",
        )
        for model in (H2,) if plan in (FREE, PLUS) else MODELS:
            levels: str = "low, medium, high" + (", xhigh" if model != CARBON else "")
            s.add(
                code + "-" + model.split()[-1].lower() + "-access",
                plan,
                "access",
                1,
                "eligible",
                "official",
                LEVELS,
                "Selectable in the personal app and CLI: " + levels + ".",
                model=model,
            )
        if plan in (FREE, PLUS):
            s.add(
                code + "-weekly",
                plan,
                "weekly_equivalent",
                None,
                "USD/week",
                "unknown",
                TRIALS,
                "Baseline weekly tier. The provider publishes access and cadence, not API-equivalent dollars.",
                model=H2,
            )
    s.add(
        "plus-exhaustion",
        PLUS,
        "reported_exhaustion",
        25,
        "minutes",
        "observed",
        PLUS_LOG,
        "One unfinished coding task on a EUR 4.99 seat. No spend or token split from which to infer weekly dollars.",
        period="2026-12-03",
        model=H2,
    )
    s.add(
        "plus-baseline",
        PLUS,
        "quota_class",
        None,
        "shared tier",
        "official",
        PLUS_LOG,
        "Google forum response groups Free and AI Plus in the weekly-refresh tier, independently of other Gemini app benefits.",
        period="2026-12-03",
        reference=FREE,
        model=H2,
    )
    for code, plan, factor in (("u5", U5, 5), ("u20", U20, 20)):
        s.add(
            code + "-pack",
            plan,
            "relative_capacity",
            factor,
            "x",
            "official",
            CHANGES,
            "Announced token rate-limit ratio; not a separate observation of weekly API dollars.",
            period="2026-05-19",
            reference=PRO,
        )
        s.add(
            code + "-offer",
            plan,
            "expired_bonus",
            100,
            "USD once",
            "official",
            CHANGES,
            "One-time Antigravity overage offer expired May 25. Excluded from December capacity.",
            period="2026-05-19/2026-05-25",
        )
    s.add(
        "trial",
        "Google AI Pro standard trial",
        "weekly_equivalent",
        None,
        "USD/week",
        "unknown",
        TRIALS,
        "Standard and promotional trials have lower capacity-dependent entitlements. Default model is Hydrogen.",
        model=H2,
    )
    s.add(
        "device",
        "Google AI Pro eligible device trial",
        "access",
        1,
        "eligible",
        "official",
        TRIALS,
        "Eligible premium-device trials share paid Pro Gemini access; separate AI Studio eligibility rules apply.",
        reference=PRO,
    )
    s.add(
        "student",
        "Google AI Pro US student offer",
        "offer_months",
        12,
        "months",
        "official",
        STUDENT,
        "Eligible US students can redeem through December 31. Trial then renews at USD 19.99. Classify by actual Antigravity entitlement.",
        period="2026-08-19/2026-12-31",
    )


def observations(s: Sheet) -> None:
    rates: dict[tuple[str, str, str, str], float] = {}
    for plan, (slug, sha) in PROBES.items():
        name: str = slug + "-quota-2026-11-19.csv"
        url: str = SUB + "data/" + name
        file: Path = CACHE / name
        if not file.exists():
            previous: Path = ROOT / ".temp/google" / name
            if previous.exists():
                body: bytes = previous.read_bytes()
            else:
                with urlopen(url, timeout=40) as response:
                    body = response.read()
            file.write_bytes(body)
        if hashlib.sha256(file.read_bytes()).hexdigest() != sha:
            raise ValueError(f"{name}: source changed")
        groups: defaultdict[tuple[str, str, str], list[float]] = defaultdict(list)
        count: int = 0
        with file.open(encoding="utf-8-sig", newline="") as stream:
            for row in csv.DictReader(stream):
                if row["model"] not in PRICES or not float(row["apiUsd"] or 0):
                    continue
                model, base, read, out = PRICES[row["model"]]
                if not row["startedUtc"].startswith(NOV):
                    raise ValueError(f"Unexpected probe epoch: {name}")
                api: float = float(row["apiUsd"])
                # Output includes thinking. Add it once and check that all
                # three classes reproduce the quoted six-decimal charge.
                cost: float = (
                    float(row["freshInputTokens"]) * base
                    + float(row["cachedInputTokens"]) * read
                    + float(row["outputTokens"]) * out
                ) / 1e6
                if not isclose(cost, api, abs_tol=5.01e-7):
                    raise ValueError(f"{name}: {row['run']} charge mismatch")
                count += 1
                for field in ("week", "fiveHour"):
                    a, b = row[field + "LeftBefore"], row[field + "LeftAfter"]
                    if a and b and float(a) > float(b):
                        groups[model, row["thinkingLevel"], field].append(
                            api / (float(a) - float(b))
                        )
        print(plan, count, "Gemini calls priced and checked")
        code: str = "pro" if plan == PRO else "u5"
        for (model, effort, field), v in sorted(groups.items()):
            mid: float = median(v)
            rates[plan, model, effort, field] = mid
            metric, unit = (
                ("weekly_equivalent", "USD/week")
                if field == "week"
                else ("five_hour_equivalent", "USD/5h")
            )
            note: str = f"CLI 1.5.12. Median, min and max of {len(v)} positive paired per-call deltas; single account, November price basis."
            if model in (CARBON, "Gemini 4 Argon"):
                note += " Introductory USD 2/0.10/10 per million."
            if model in ("Gemini 4 Argon", "Gemini 3.8 Flash"):
                note += " Historical model; removed from personal plans."
            s.add(
                f"{code}-{model.split()[-1].lower()}-{effort}-{field.lower()}-nov",
                plan,
                metric,
                mid,
                unit,
                "observed",
                url,
                note,
                model=model,
                effort=effort,
                period=NOV,
                low=min(v),
                high=max(v),
            )
    for model in (NEON, H2):
        for effort in ("low", "high"):
            for field in ("week", "fiveHour"):
                ratio: float = (
                    rates[U5, model, effort, field] / rates[PRO, model, effort, field]
                )
                tag: str = (
                    model.split()[-1].lower() + "-" + effort + "-" + field.lower()
                )
                s.add(
                    "u5-ratio-" + tag,
                    U5,
                    "relative_capacity",
                    ratio,
                    "x",
                    "derived",
                    SUB + "plans/google-ai-ultra-5x/",
                    "Same-day ratio of independent single-account medians. Reference meter: "
                    + field
                    + ".",
                    model=model,
                    effort=effort,
                    period=NOV,
                    reference=PRO,
                )
    for plan, model in ((PRO, NEON), (PRO, H2), (U5, NEON), (U5, H2), (U5, CARBON)):
        q: float = (
            rates[plan, model, "high", "week"] / rates[plan, model, "low", "week"]
        )
        print("High/Low", plan, model, round(q, 7))
        assert abs(q - 1) < 0.0005


OBS5: str = "https://linux.do/t/topic/3286790"
OBS20: str = "https://linux.do/t/topic/3286379"
NOV20: str = "https://tokenusage.dev/antigravity-limits"
CLAUDE20: str = "https://linux.do/t/topic/3125380"


def carbon_cost(fresh: int, read: int, out: int) -> float:
    return (4 * fresh + 0.2 * read + 20 * out) / 1e6


def december(s: Sheet) -> None:
    for code, plan, count, low_w, high_w, charge_5 in (
        ("pro", PRO, "23 accounts / 7 owners", 112, 127, 30),
        ("u20", U20, "33 accounts / 4 owners weekly; 38 short", 1990, 2430, 600),
    ):
        for model in MODELS:
            baseline: Source = s.base[plan, model]
            usd: float = float(baseline["weekly_usd"])
            low: float = float(baseline["weekly_p25_usd"])
            high: float = float(baseline["weekly_p75_usd"])
            stem: str = code + "-" + model.split()[-1].lower()
            if model != CARBON:
                assert low == low_w and high == high_w
            fac: float = 3 if model == CARBON else 1
            text: str = f"Weighted Gemini pool; {count}. Accounts fitted after weighting Carbon 3x per list dollar. Middle half of fitted accounts, not a population confidence interval."
            s.add(
                stem + "-fit",
                plan,
                "weekly_equivalent",
                usd,
                "USD/week",
                "fitted",
                WOKEY,
                text,
                model=model,
                period=POST,
                low=low,
                high=high,
            )
            s.add(
                stem + "-5h-fit",
                plan,
                "five_hour_equivalent",
                charge_5 / fac,
                "USD/5h",
                "fitted",
                WOKEY,
                "Same shared core pool as week; distinct clock. " + count + ".",
                model=model,
                period=POST,
            )
            for tag, amount in [("p25", low), ("p75", high)]:
                s.add(
                    stem + "-" + tag,
                    plan,
                    "weekly_equivalent",
                    amount,
                    "USD/week",
                    "fitted",
                    WOKEY,
                    "Use each measured tier's fitted "
                    + tag
                    + " simultaneously. Ultra 5x has no post-change fit in this study.",
                    period=POST,
                    model=model,
                    scenario="google_" + tag,
                )
    s.add(
        "pro-h2-specific",
        PRO,
        "weekly_equivalent",
        109,
        "USD/week",
        "fitted",
        WOKEY,
        "Hydrogen-only regression rather than common Neon/Hydrogen pooled scale.",
        period=POST,
        model=H2,
        scenario="google_hydrogen",
    )
    s.add(
        "pro-h2-short",
        PRO,
        "five_hour_equivalent",
        None,
        "USD/5h",
        "fitted",
        WOKEY,
        "Separate Hydrogen fit.",
        period=POST,
        model=H2,
        low=26,
        high=29,
    )
    for code, plan, meter, ratio in [
        ("pro-week", PRO, "weekly", 2.91),
        ("pro-short", PRO, "5h", 2.80),
        ("u20-short", U20, "5h", 2.87),
    ]:
        s.add(
            code + "-carbon-ratio",
            plan,
            "relative_debit",
            ratio,
            "x",
            "fitted",
            WOKEY,
            "Unrounded fitted "
            + meter
            + " Carbon/Neon draw per equal standard-price API dollar.",
            period=POST,
            model=CARBON,
            reference=NEON,
        )
    s.add(
        "u5-before-short",
        U5,
        "five_hour_equivalent",
        151,
        "USD/5h",
        "fitted",
        WOKEY,
        "Four fittable accounts before December. Zero post-cutover Gemini accounts met the gateway study's point floor.",
        period=PRIOR,
    )
    s.add(
        "u20-clean",
        U20,
        "weekly_equivalent",
        2120,
        "USD/week",
        "fitted",
        WOKEY,
        "Median of 13 accounts with small off-gateway use.",
        period=POST,
        model=NEON,
    )
    for model, amount in ((NEON, 2390), (CARBON, 795)):
        s.add(
            "u20-single-" + model.split()[-1].lower(),
            U20,
            "weekly_equivalent",
            amount,
            "USD/week",
            "fitted",
            WOKEY,
            "Highest-quality single fit, R-squared 0.98. Subset of gateway study.",
            period=POST,
            model=model,
        )
    for model, amount in ((NEON, 2400), (H2, 2400), (CARBON, 800)):
        short: str = model.split()[-1].lower()
        s.add(
            "u20-" + short + "-nov",
            U20,
            "weekly_equivalent",
            amount,
            "USD/week",
            "observed",
            NOV20,
            "November 25 measurement in contemporaneous prices. The publisher's Pro and Ultra 5x figures are projections.",
            period="2026-11-25",
            model=model,
        )
        s.add(
            "u20-" + short + "-5h-nov",
            U20,
            "five_hour_equivalent",
            amount / 4,
            "USD/5h",
            "derived",
            NOV20,
            "Five-hour cap consumed one quarter of a week, measured on Ultra 20x.",
            period="2026-11-25",
            model=model,
        )
    for model, effort, price, lo, hi in (
        (NEON, "high", 1.2059, 4.02, 4.02),
        (CARBON, "low", 1.2540, 11.55, 12.54),
        (CARBON, "high", 0.8977, 8.50, 8.98),
    ):
        token: str = model.split()[-1].lower() + "-" + effort
        s.add(
            "pro-dec-" + token,
            PRO,
            "five_hour_equivalent",
            price * 100 / lo if hi == lo else None,
            "USD/5h",
            "derived",
            PRO_LOG,
            f"CLI 1.5.23; USD {price} and {lo} to {hi} percentage points. Six shared prompts; Carbon High only the first three.",
            period="2026-12-03",
            model=model,
            effort=effort,
            low=price * 100 / hi,
            high=price * 100 / lo,
        )
    for model, effort, amount in ((NEON, "high", 120), (CARBON, "low", 40)):
        s.add(
            "pro-dec-" + effort + "-week",
            PRO,
            "weekly_equivalent",
            amount,
            "USD/week",
            "observed",
            PRO_LOG,
            "Per-weekly-point reproduction on one personal paid Pro account. Weekly reads fluctuate.",
            period="2026-12-03",
            model=model,
            effort=effort,
        )
    # First and last snapshots: meter percentages are rounded to 0.01 points.
    # Gross tokens from screenshot 1 and screenshot 2 are cumulative.
    costs: tuple[float, float] = (
        carbon_cost(14581, 977504, 43154),
        carbon_cost(57531, 1114096, 86735),
    )
    assert isclose(sum(costs), carbon_cost(72112, 2091600, 129889))
    for label, metric, unit, drops in (
        ("5h", "five_hour_equivalent", "USD/5h", (2.21, 4.38)),
        ("wk", "weekly_equivalent", "USD/week", (0.55, 1.10)),
    ):
        values: list[float] = [
            100 * price / burn for price, burn in zip(costs, drops, strict=True)
        ]
        s.add(
            "u5-dec-carbon-" + label,
            U5,
            metric,
            100 * sum(costs) / sum(drops),
            unit,
            "derived",
            OBS5,
            "Two consecutive intervals, USD 3.304548 in total. Ratio of sums, low/high from individual intervals. Single 5x account; screenshot readouts.",
            period="2026-12-02",
            model=CARBON,
            effort="high",
            low=min(values),
            high=max(values),
        )
    for model in MODELS:
        s.add(
            "u5-base-" + model.split()[-1].lower(),
            U5,
            "weekly_equivalent",
            200 if model == CARBON else 600,
            "USD/week",
            "derived" if model == CARBON else "projected",
            OBS5,
            "December 5x Carbon High observed near USD 200. Whole-pool scale assumes 3x Carbon weighting; Neon and Hydrogen also match November logs.",
            period="2026-12-02",
            model=model,
        )
    for short, metric, unit, pool in (
        ("wk", "weekly_equivalent", "USD/week", 1735809),
        ("5h", "five_hour_equivalent", "USD/5h", 434000),
    ):
        by_class: list[float] = [
            pool * rate / m
            for rate, m in ((4, 8500.184), (0.2, 422.499), (20, 42347.932))
        ]
        s.add(
            "u20-carbon-single-" + short,
            U20,
            metric,
            median(by_class),
            unit,
            "derived",
            OBS20,
            "One 20x account. Three token-class equivalents from reported fitted coefficients across 81 post-change intervals. Spread across classes, not a confidence interval.",
            period="2026-12-02",
            model=CARBON,
            low=min(by_class),
            high=max(by_class),
        )
    # One cumulative mixed workload can validate the charge formula but
    # cannot identify the per-model dollar scale by itself.
    s.add(
        "pro-mix",
        PRO,
        "weighted_spend",
        9.74 + 7.41 + 4.61 * 3,
        "USD/window",
        "derived",
        PRO_MIX,
        "Receipt attributed to 25% of a week. Weight priced Hydrogen and Neon 1x, Carbon 3x; unpriced Hydrogen variant omitted. December snapshot date.",
        period=DAY,
        client="Antigravity mixed",
    )


def alternatives(s: Sheet) -> None:
    for code, plan, month, month_c in (
        ("pro", PRO, 455.56, 151.67),
        ("u5", U5, 2372.50, 790.83),
        ("u20", U20, 9490, 3163.33),
    ):
        for model in MODELS:
            stem: str = code + "-" + model.split()[-1].lower()
            usd: float = (month_c if model == CARBON else month) * 12 / 52
            s.add(
                stem + "-monthly-derive",
                plan,
                "weekly_equivalent",
                usd,
                "USD/week",
                "projected",
                MD,
                "Published monthly estimate x12/52. Ultra 5x is consistent with one quarter of the Wokey 20x estimate. Overlaps measurement inputs; use as sensitivity, not replication.",
                model=model,
                scenario="google_modeldial",
            )
    # Use the site-specific 3x debit and the measured round-number Pro
    # scale. An explicit nominal policy makes the subsidy contrast visible.
    for code, plan, multiplier in (("pro", PRO, 1), ("u5", U5, 5), ("u20", U20, 20)):
        for model in MODELS:
            stem = code + "-" + model.split()[-1].lower()
            s.add(
                stem + "-nominal",
                plan,
                "weekly_equivalent",
                multiplier * (40 if model == CARBON else 120),
                "USD/week",
                "projected",
                CHANGES,
                "Nominal tier ratio applied to measured Pro USD 120 base and a Carbon weight of three. Illustrative contractual multiplier scenario, not promised dollars.",
                model=model,
                scenario="google_nominal",
                reference="google-pro-dec-high-week; google-pro-dec-low-week",
            )


def independent_pools(s: Sheet) -> None:
    for code, plan, amount in [
        ("plus", PLUS, 0),
        ("pro", PRO, 10),
        ("u5", U5, 40),
        ("u20", U20, 100),
    ]:
        s.add(
            code + "-grant",
            plan,
            "credit",
            amount,
            "USD/month",
            "official",
            CREDIT,
            "Claimable Google Cloud grant for eligible personal primary subscribers, paid key and billing, 12 months per grant. Excludes Gemini consumer credits.",
            client="Gemini API",
        )
        if plan != PLUS:
            s.add(
                code + "-studio",
                plan,
                "daily_equivalent",
                None,
                "USD/day",
                "unknown",
                STUDIO,
                "Separate daily AI Studio web limits; model access and quotas depend on paid vs trial status.",
                client="AI Studio web",
            )
    for code, plan, amount in (("u5", U5, 100), ("u20", U20, 200)):
        s.add(
            code + "-pilot",
            plan,
            "pilot_duration",
            30,
            "days",
            "official",
            PILOT,
            "Fixed pilot through January 9, 2027 for eligible personal Ultra owners. One allowance across participating apps including OpenCode. Separate from Antigravity.",
            period="2026-12-09/2027-01-09",
            client="Eligible external apps",
        )
        s.add(
            code + "-outside",
            plan,
            "pilot_allowance",
            amount,
            "USD/pilot",
            "observed",
            PILOT_MEASURE,
            "SemiAnalysis depletion report via BAAI transcription. Primarily Neon; no recurring Antigravity capacity implied.",
            period="2026-12-11",
            client="Eligible external apps",
            model=NEON,
        )
    s.add(
        "u5-pilot-confirm",
        U5,
        "pilot_allowance",
        99.89,
        "USD/pilot",
        "observed",
        PILOT_SOLO,
        "924 steps, mostly Neon XHigh and High; seven Hydrogen High steps. Closed out the Google AI plan allowance. December snapshot date.",
        client="OpenCode Google AI Ultra pilot",
    )
    for code, plan, w, h in [("pro", PRO, 5, 2.50), ("u5", U5, 25, 12.50)]:
        src: str = SUB + "plans/" + PROBES[plan][0] + "/"
        for model in ("Claude Opus 5.5", "Claude Sonnet 5.5"):
            stem: str = code + "-" + model.split()[1].lower()
            for field, value, unit in (
                ("weekly_equivalent", w, "USD/week"),
                ("five_hour_equivalent", h, "USD/5h"),
            ):
                s.add(
                    stem + "-" + field,
                    plan,
                    field,
                    value,
                    unit,
                    "derived",
                    src,
                    "Paired probe estimate with unreported write costs inferred. Shared partner quota, independent of Gemini.",
                    period=NOV,
                    model=model,
                    client=CLAUDE,
                )
    for field, amount, unit, low, high in (
        ("five_hour_equivalent", None, "USD/5h", 11.93, 12.80),
        ("weekly_equivalent", None, "USD/week", 23.86, 25.60),
    ):
        s.add(
            "u5-partner-dec-" + field,
            U5,
            field,
            amount,
            unit,
            "derived",
            WOKEY,
            "One account, 205 usable calls; drained one partner short window and half a week. Range values uncached tokens as plain or cache writes.",
            period="2026-12-05",
            model="Claude Opus 5.5",
            client=CLAUDE,
            effort="high",
            low=low,
            high=high,
        )
    spend: float = 8.03 + 9.24
    for field, unit, used, width in (
        ("weekly_equivalent", "USD/week", 0.18, 0.01),
        ("five_hour_equivalent", "USD/5h", 0.35, 0.02),
    ):
        s.add(
            "u20-partner-" + field,
            U20,
            field,
            spend / used,
            unit,
            "derived",
            CLAUDE20,
            "Turkish account. Only Nov 5 usage; excludes Nov 4 on another plan. Assumes fresh meters, two separate short windows, complete logs and plain uncached input. Range permits one point per displayed window.",
            period="2026-11-05",
            client=CLAUDE,
            model="Claude Opus 5.5",
            low=spend / (used + width),
            high=spend / (used - width),
        )


def main() -> None:
    CACHE.mkdir(parents=True, exist_ok=True)
    s: Sheet = Sheet()
    access(s)
    observations(s)
    december(s)
    alternatives(s)
    independent_pools(s)
    s.publish()


if __name__ == "__main__":
    main()
