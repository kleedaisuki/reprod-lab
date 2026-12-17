"""Reprice published Codex meter blocks and construct a tier evidence ledger.

Inputs are a transcribed numerical snapshot and two versioned pricing ledgers.
Refresh dates, counts and limitations together when updating an observation.
"""

from __future__ import annotations

import csv
from pathlib import Path
from statistics import mean

ROOT: Path = Path(__file__).resolve().parents[1]
AS_OF: str = "2026-12-17"
HELP: str = "https://help.openai.com/en/articles/"
PLANS: str = HELP + "9793128-about-chatgpt-pro-tiers"
PRICING: str = "https://learn.chatgpt.com/docs/pricing"
BUSINESS: str = HELP + "8792536-managing-billing-and-seats-in-chatgpt-business"
AGENTS: str = HELP + "20001275-agentic-tools-in-chatgpt"
BILLING: str = HELP + "12642688-chatgpt-rate-card-for-plus-pro-and-business"
API: str = HELP + "20001626-api-credits-benefit-for-eligible-chatgpt-subscriptions"
ISSUE: str = "https://github.com/openai/codex/issues/"
STAFF: str = "https://x.com/thsottiaux/status/2119296267545419987"
VAPOR: str = "https://vapor.town/blog/subscription-yield-measured-locally"
HN: str = "https://news.ycombinator.com/item?id=50876014"
PLUS: str = "ChatGPT Plus"
P100: str = "ChatGPT Pro 100"
P200: str = "ChatGPT Pro 200"
P500: str = "ChatGPT Pro 500"
STD: str = "ChatGPT Business Standard"
PREM: str = "ChatGPT Business Premium"
A63: str = "GPT-6.3 Astra"
A62: str = "GPT-6.2 Astra"
S62: str = "GPT-6.2 Sol"
S61: str = "GPT-6.1 Sol"
T61: str = "GPT-6.1 Terra"
LUNA: str = "GPT-6 Luna"
PRO: tuple[str, ...] = (P100, P200, P500)
MODELS: tuple[str, ...] = (A63, A62, S62, S61, T61)
HEADER: list[str] = [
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
]

type Row = dict[str, str]
type Amount = float | None


def read(path: str) -> list[Row]:
    with (ROOT / path).open(encoding="utf-8-sig", newline="") as src:
        return list(csv.DictReader(src))


def baseline() -> dict[tuple[str, str], float]:
    base: dict[tuple[str, str], float] = {}
    for r in read("data/quotas/weekly.csv"):
        key: tuple[str, str] = (r["plan"], r["model"])
        if r["model"] in MODELS and r["id"].endswith(
            "-ip" if r["plan"] == PLUS else "-md"
        ):
            base[key] = float(r["weekly_usd"])
    for row in read("data/market/subscriptions/plans.csv"):
        if row["group"] == "gpt61":
            for model in (S61, T61):
                base[row["plan"], model] = float(row["week"])
    assert len(base) == 20
    return base


def price(fresh: int, cached: int, output: int) -> float:
    """Astra 6.2 / 6.3 short Standard prices per million, including thinking once."""
    return (8 * fresh + 0.4 * cached + 40 * output) / 1e6


def number(value: Amount) -> str:
    return format(value, ".12g") if value is not None else ""


def build() -> list[Row]:
    data: list[Row] = []
    base: dict[tuple[str, str], float] = baseline()

    def add(
        key: str,
        plan: str,
        source: str,
        metric: str,
        value: Amount,
        unit: str,
        notes: str,
        *,
        model: str = "",
        effort: str = "",
        client: str = "Codex",
        period: str = AS_OF,
        evidence: str = "official",
        low: Amount = None,
        high: Amount = None,
        reference: str = "",
        scenario: str = "",
    ) -> None:
        scale: float | None = None
        if scenario:
            assert (
                metric == "weekly_equivalent"
                and unit == "USD/week"
                and value
                and value > 0
            )
            scale = value / base[plan, model]
        data.append(
            dict(
                zip(
                    HEADER,
                    [
                        "openai-" + key,
                        "OpenAI",
                        plan,
                        model,
                        effort,
                        client,
                        period,
                        evidence,
                        metric,
                        number(value),
                        number(low),
                        number(high),
                        unit,
                        reference,
                        scenario,
                        number(scale),
                        source,
                        notes,
                    ],
                    strict=True,
                )
            )
        )

    for code, plan, fee in (
        ("free", "ChatGPT Free", 0),
        ("go", "ChatGPT Go", 8),
        ("plus", PLUS, 20),
        ("p100", P100, 100),
        ("p200", P200, 200),
        ("p500", P500, 500),
        ("bs", STD, 25),
        ("bp", PREM, 125),
    ):
        business: bool = plan in (STD, PREM)
        add(
            code + "-fee",
            plan,
            BUSINESS if business else PLANS if plan in PRO else PRICING,
            "monthly_fee",
            fee,
            "USD/month",
            "US sticker price per paid seat billed monthly."
            if business
            else "US personal plan monthly fee.",
        )
        if plan in ("ChatGPT Free", "ChatGPT Go"):
            add(
                code + "-rollout",
                plan,
                PRICING,
                "weekly_equivalent",
                None,
                "USD/week",
                "Desktop Standard speed, subject to rollout. No matched recurring dollar meter.",
                model=LUNA,
                client="Codex desktop",
                evidence="unknown",
            )
            continue
        if business:
            add(
                code + "-annual",
                plan,
                BUSINESS,
                "annualized_fee",
                20 if plan == STD else 100,
                "USD/month",
                "Monthly equivalent per seat billed annually.",
            )
            add(
                code + "-unpriced",
                plan,
                BUSINESS,
                "weekly_equivalent",
                None,
                "USD/week",
                "The Standard and Premium weekly amounts are ordered, not priced in dollars.",
                evidence="unknown",
            )
            add(
                code + "-fast",
                plan,
                HELP + "12003714-chatgpt-business-models-and-limits",
                "fast_debit",
                1,
                "multiple",
                "Supported Fast models through 2026-12-31 only.",
                reference="Standard speed",
            )
        if business or plan in PRO:
            add(
                code + "-grant",
                plan,
                API,
                "optional_grant",
                fee if not business else (20 if plan == STD else 100),
                "USD/month",
                "Claimed API-only benefit after seven days. Monthly first period prorated; API organization, not Codex login. Business amounts pooled and capped.",
                client="OpenAI API",
            )
        if not business:
            add(
                code + "-reserve",
                plan,
                HELP + "20001499-luna-reserve-in-codex-and-chatgpt-work",
                "reserve",
                None,
                "USD/week",
                "Selected users only, fallback after regular exhaustion; unknown magnitude.",
                model="GPT-5.6 Luna",
                evidence="unknown",
            )
        add(
            code + "-clock",
            plan,
            BILLING,
            "short_window",
            5 if plan in (PLUS, STD) else None,
            "hours",
            "Weekly AND five-hour cap."
            if plan in (PLUS, STD)
            else "Weekly-only plan-level cap.",
        )
        add(
            code + "-astra-ratio",
            plan,
            AGENTS,
            "relative_capacity",
            3,
            "multiple",
            "Approximate included usage, same seat and Standard speed. Does not specify API dollars.",
            model=A63,
            reference=A62,
        )
        if plan in (P200, P500):
            for m in (S62, A62, S61, "GPT-6 Astra") if plan == P500 else (S62,):
                add(
                    code + "-ultra-" + m.lower().replace(" ", "-"),
                    plan,
                    AGENTS,
                    "ultrafast_debit",
                    6 if m in (S62, A62) else 8,
                    "multiple",
                    "Where available. Purchased credits follow a different tariff.",
                    model=m,
                    reference="Included usage at Standard speed",
                )
    add(
        "workspace-cap",
        "ChatGPT Business",
        API,
        "grant_cap",
        500,
        "USD/month",
        "Workspace cap across all seats; annual billing caps at USD 6,000 per year.",
        client="OpenAI API",
    )
    add(
        "legacy",
        "ChatGPT Business legacy Codex",
        BILLING,
        "included_usage",
        0,
        "USD/week",
        "Workspace credits fund the first billable request; distinct from Standard and Premium.",
    )
    for label in ("Enterprise", "Edu", "Healthcare"):
        add(
            "contract-" + label.lower(),
            "ChatGPT " + label,
            HELP + "11369540-using-codex-with-your-chatgpt-plan",
            "weekly_equivalent",
            None,
            "USD/week",
            "Eligible accounts subject to agreement, rollout and workspace settings.",
            evidence="unknown",
        )
    for model, lo, hi in (
        (A63, 18, 150),
        (A62, 6, 50),
        (S62, 17, 180),
        (S61, 15, 160),
        (T61, 35, 285),
        ("GPT-6 Astra", 5, 45),
        ("GPT-6 Sol", 15, 150),
        (LUNA, 350, 3000),
    ):
        for plan in (STD, PLUS):
            add(
                ("bs" if plan == STD else "plus")
                + "-local-"
                + model.lower().replace(" ", "-"),
                plan,
                PRICING,
                "local_messages",
                None,
                "messages/5h",
                "Task-dependent illustration, not a weekly calibration.",
                model=model,
                low=lo,
                high=hi,
            )

    for code, plan, ratio in (
        ("p100", P100, 10),
        ("p200", P200, 20),
        ("p500", P500, 50),
    ):
        add(
            code + "-announced",
            plan,
            STAFF,
            "relative_capacity",
            ratio,
            "multiple",
            "OpenAI Codex lead in public post, 05:09 UTC. Historical staff statement, not an absolute current USD allowance.",
            reference=PLUS,
            period="2026-11-08",
        )
        for model in MODELS:
            suffix: str = model.lower().replace(" ", "-")
            add(
                code + "-staff-" + suffix,
                plan,
                STAFF,
                "weekly_equivalent",
                ratio * base[PLUS, model],
                "USD/week",
                "Transfer Nov 8 staff plan ratio to Dec 12 Plus estimates at Standard speed, conditional on identical debit shape. Legacy availability varies.",
                model=model,
                reference=PLUS,
                period="2026-11-08/2026-12-12",
                evidence="projected",
                scenario="openai_staff_ratio",
            )

    for r in read("data/quotas/weekly.csv"):
        if r["model"] in MODELS and r["id"].endswith(("-md", "-ip")):
            add(
                "baseline-" + r["id"][7:],
                r["plan"],
                r["source_url"],
                "weekly_equivalent",
                float(r["weekly_usd"]),
                "USD/week",
                r["notes"],
                model=r["model"],
                period=r["period"],
                evidence="projected" if r["id"].endswith("-md") else "derived",
            )
    # Per-plan, per-model evidence, rather than projected ratios.
    report: str = ISSUE + "67551"
    burn: float = price(197875, 34421376, 56619)
    add(
        "plus-high-5h",
        PLUS,
        report,
        "five_hour_equivalent",
        burn,
        "USD/5h",
        "Complete five-hour allowance in one 36-minute session, 99.43% input cache hits. Speed unverified; Standard repricing.",
        period="2026-12-12",
        evidence="derived",
        model=A63,
        effort="high",
        client="Codex desktop",
    )
    add(
        "plus-high-16",
        PLUS,
        report,
        "trial_debit",
        16,
        "weekly_pp",
        "Approximate weekly meter increase during that same five-hour depletion.",
        period="2026-12-12",
        evidence="observed",
        model=A63,
        effort="high",
        client="Codex desktop",
    )
    add(
        "plus-heavy",
        PLUS,
        report,
        "weekly_equivalent",
        burn / 0.16,
        "USD/week",
        "Observed high effort; USD/0.16, transferable to other efforts only as a sensitivity. ~16 points and unknown speed.",
        period="2026-12-12",
        evidence="projected",
        model=A63,
        scenario="openai_cache",
    )
    for model, v in ((S61, 7.87), (S62, 11.38)):
        add(
            "plus-early-" + model[:7].lower(),
            PLUS,
            "https://linux.do/t/topic/3204066",
            "five_hour_equivalent",
            v,
            "USD/5h",
            "Four exhausted five-hour windows per model, before November 26 adjustment; historical.",
            period="2026-11-19",
            evidence="observed",
            model=model,
        )

    thread: str = ISSUE + "68526"
    blocks: list[float] = []
    for day, f, r_in, o, points in (
        (12, 142678, 7173760, 30824, 0.4655788411),
        (13, 104763, 1681152, 9104, 0.1664475290),
        (15, 26769, 329531, 1863, 0.0373327271),
    ):
        estimate: float = 100 * price(f, r_in, o) / points
        blocks.append(estimate)
        add(
            f"p100-thread-{day}",
            P100,
            thread,
            "weekly_equivalent",
            estimate,
            "USD/week",
            f"Standard, {f} fresh + {r_in} reads + {o} output over {points} weekly pp. Selected matching thread; additional samples diverged.",
            model=A63,
            period=f"2026-12-{day}",
            evidence="derived",
        )
    assert max(blocks) - min(blocks) < 0.001
    add(
        "p100-thread-transfer",
        P100,
        thread,
        "weekly_equivalent",
        mean(blocks),
        "USD/week",
        "Selected pre/post-migration Standard observations on one account. Other threads can diverge. Conditional transfer across efforts.",
        model=A63,
        period="2026-12-12/2026-12-15",
        evidence="projected",
        scenario="openai_cache",
    )
    followup: str = thread + "#issuecomment-7770949670"
    add(
        "p100-live",
        P100,
        followup,
        "weekly_equivalent",
        price(19366878, 1549707648, 3830754) / 0.82,
        "USD/week",
        "11,587 increments over 82 live weekly points, maximum input 246,723. Same account as thread samples.",
        model=A63,
        period="2026-12-12/2026-12-13",
        evidence="derived",
    )
    add(
        "p100-second",
        P100,
        followup,
        "weekly_equivalent",
        1133.88,
        "USD/week",
        "Second post-migration thread estimate after Luna separation. Same account.",
        model=A63,
        period="2026-12-16",
        evidence="derived",
    )
    add(
        "p100-open",
        P100,
        "https://isomoes.github.io/en/blog/tools/chatgpt-codex-plan-value/",
        "weekly_equivalent",
        price(736133, 24615733, 140379) / 0.02,
        "USD/week",
        "Five sessions after reset, 242 records over just two rounded points. Codex subscription via OpenCode.",
        model=A63,
        period="2026-12-15",
        client="OpenCode",
        evidence="derived",
    )
    ten: str = "https://10nx.app/blog/what-my-100-codex-plan-covered/"
    add(
        "p100-10nx-first",
        P100,
        ten,
        "weekly_equivalent",
        1278.72 / 0.92,
        "USD/week",
        "First 92 pp sample. Includes max effort; author pricing, no token-class reconstruction.",
        period="2026-12-13",
        model=A63,
        evidence="derived",
    )
    add(
        "p100-10nx-second",
        P100,
        ten,
        "weekly_equivalent",
        527.97 / 0.41,
        "USD/week",
        "Second 41 pp using 163 sessions, mostly medium. Author API estimate, different from short Standard repricing.",
        period="2026-12-13",
        model=A63,
        evidence="derived",
    )
    add(
        "p100-10nx-short",
        P100,
        ten,
        "weekly_equivalent",
        price(10740000, 738090000, 1620000) / 0.41,
        "USD/week",
        "Repricing the SAME second sample using rounded fresh/read/output classes at 8/0.4/40. Mostly medium.",
        period="2026-12-13",
        model=A63,
        evidence="derived",
    )
    for day, f, r_in, o in (
        (12, 2490181, 220337152, 373627),
        (15, 1169717, 107752296, 165886),
    ):
        add(
            f"p100-mixed-{day}",
            P100,
            ISSUE + "68137",
            "weekly_equivalent",
            price(f, r_in, o) / 0.12,
            "USD/week",
            "Prolite, mixed effort, 12 displayed points. Unverified speeds and shared spend; workload stress only.",
            model=A63,
            period=f"2026-12-{day}",
            evidence="derived",
        )
    add(
        "p100-vapor",
        P100,
        VAPOR,
        "weekly_equivalent",
        1118,
        "USD/week",
        "One complete weekly meter, Astra main model, 99.2% of inputs cached; API valuation includes long-request pricing where applicable.",
        period="2026-12-12",
        model=A63,
        evidence="observed",
    )
    for plan, lo, hi, date in (
        (P100, 1418, 1822, "2026-12-06/2026-12-11"),
        (P200, 1742, 2073, "2026-11-26/2026-12-13"),
    ):
        add(
            "vapor-" + plan[-3:],
            plan,
            VAPOR,
            "weekly_equivalent",
            None,
            "USD/week",
            "Complete meters dominated by 6.2 Astra; post-Nov 26. Pro 100: three individuals. Pro 200: three individual and one group average. Range endpoints, not matched work.",
            period=date,
            model=A62,
            low=lo,
            high=hi,
            evidence="observed",
        )

    for model, value in (
        (A63, price(692908, 20810000, 27744) * 100),
        (S62, (2 * 1.210935 + 0.1 * 40.62 + 10 * 0.048536) * 100),
        (S61, (2 * 1.04024 + 0.1 * 79.08 + 10 * 0.104865) * 100),
    ):
        add(
            "p200-hn-" + model.lower().replace(" ", "-"),
            P200,
            HN,
            "weekly_equivalent",
            value,
            "USD/week",
            "Joint bundle per weekly point on one proxied account. Posting date only; 6.3 sampled over hours, other dates unspecified. Conditional transfer.",
            model=model,
            period="2026-12-13",
            evidence="projected" if model == A63 else "derived",
            scenario="openai_cache" if model == A63 else "",
        )

    for plan, model, steps in (
        (P200, A63, (1.28, 1.42, 1.45, 1.33)),
        (P500, A63, (3.20, 3.17)),
        (P500, A62, (3.42, 3.30, 3.26)),
    ):
        key: str = "probe-" + plan[-3:] + "-" + model[:7].lower()
        note: str = (
            "Standard, ~35% cached input, negligible output. Per-point weighted Mtokens "
            + "/".join(str(x) for x in steps)
            + " times USD 800. Pro 500 had small concurrent usage."
        )
        add(
            key,
            plan,
            ISSUE + "67942",
            "weekly_equivalent",
            800 * mean(steps),
            "USD/week",
            note,
            model=model,
            effort="low",
            client="Codex CLI",
            period="2026-12-14",
            low=800 * min(steps),
            high=800 * max(steps),
            evidence="derived",
            scenario="openai_low_probe",
        )
        if model == A63:
            add(
                key + "-all",
                plan,
                ISSUE + "67942",
                "weekly_equivalent",
                800 * mean(steps),
                "USD/week",
                "Sensitivity only. Transfer low-effort input-heavy calibration to every effort. "
                + note,
                model=model,
                period="2026-12-14",
                evidence="projected",
                scenario="openai_probe_transfer",
            )

    assert len({r["id"] for r in data}) == len(data)
    return data


def main() -> None:
    output: Path = ROOT / "data/tier/openai.csv"
    records: list[Row] = build()
    output.parent.mkdir(exist_ok=True, parents=True)
    with output.open("w", encoding="utf-8", newline="") as stream:
        writer: csv.DictWriter = csv.DictWriter(
            stream, fieldnames=HEADER, lineterminator="\n"
        )
        writer.writeheader()
        writer.writerows(records)
    print(f"{len(records)} Codex observations and scenarios")


if __name__ == "__main__":
    main()
