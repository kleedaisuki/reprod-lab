"""Change the deployment population or credit clock, holding other choices fixed."""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import replace
from pathlib import Path
from typing import Any

import numpy as np
from numpy.random import Generator, default_rng

from reprod_lab.catalog import WEEKS_PER_MONTH, Catalog, rows
from reprod_lab.metering import Quote, Scenario, price_actions
from reprod_lab.simulation.replay import (
    FIXED_PLANS,
    MONTH,
    TIME,
    WEEK,
    WIN,
    A,
    D,
    Draws,
    I,
    K,
    Menu,
    N,
    Samples,
    Week,
    Workload,
    _feedback,
    _menu,
    _recover,
    _recovery_estimates,
    _run,
    samples_for_weeks,
)
from reprod_lab.simulation.service import WeeklyOutput

type Result = dict[str, Any]


def _queue(menu: Menu, schedule: Workload, chosen: I) -> A:
    models: I = np.array([schedule.index[k] for k in menu.observations])[chosen]
    ix: I = np.arange(len(chosen))[:, None]
    pos: I = np.arange(chosen.shape[1])[None, :]
    first_draw: Draws = schedule.draws[models, ix, pos]
    retry_draw: Draws = (first_draw + schedule.offsets[models, ix, pos]) % K
    initial: A = menu.draw(chosen, schedule.order, first_draw)
    retry: A = menu.draw(chosen, schedule.order, retry_draw) * (1 - initial[:, :, :1])
    return np.concatenate((initial, retry), axis=1)


def rescue_pairs(
    catalog: Catalog, data: Path, s: Scenario, seed: int
) -> Iterator[Result]:
    """Descriptive full-panel second attempts, with same-task resource charges."""
    examples: Samples = Samples.load(data / "observations")
    work: Workload = samples_for_weeks(examples, seed, rounds=1, copies=1)
    quotes: dict[str, list[Quote]] = price_actions(catalog, "native", s)
    for plan in FIXED_PLANS:
        menu: Menu | None = _menu(catalog, examples, quotes[plan], s, "base", work)
        assert menu
        means: A = menu.traces.mean(axis=(1, 2))
        conditional: A = _recovery_estimates(menu.traces, np.arange(N)[None, :])[0][0]
        for i, first in enumerate(menu.labels):
            misses: int = int(np.sum(menu.traces[i, ..., WIN] == 0))
            if not misses:
                continue
            for j, second in enumerate(menu.labels):
                pairs: int = misses * (K - (i == j))
                successes: int = round(float(pairs * conditional[i, j, WIN]))
                combined: A = means[i] + (1 - means[i, WIN]) * conditional[i, j]
                yield {
                    "plan": plan,
                    "first": first,
                    "second": second,
                    "first_p": means[i, WIN],
                    "unconditional_second_p": means[j, WIN],
                    "first_misses": misses,
                    "legal_pairs": pairs,
                    "successful_retry_pairs": successes,
                    "rescue_rate": successes / pairs,
                    "two_pass_coverage": combined[WIN],
                    "quota_ratio_per_job": max(combined[WEEK:TIME]),
                    "agent_seconds_per_job": combined[TIME]
                    * float(s.agent_hours or 0)
                    * 3600,
                    "review_minutes_per_job": combined[-1]
                    * float(s.review_hours or 0)
                    * 60,
                }


def recovery_stress(
    catalog: Catalog, data: Path, s: Scenario, seed: int
) -> Iterator[Result]:
    """Re-draw whole balanced panels around the 90% threshold and perturb deployment."""
    examples: Samples = Samples.load(data / "observations")
    offers: dict[str, list[Quote]] = price_actions(catalog, "native", s)
    work: Workload = samples_for_weeks(examples, seed)

    def evaluate(
        plan: str,
        variant: str,
        case: Scenario,
        draw: Workload,
        run_seed: int,
        *,
        recall: float = 1.0,
    ) -> Result:
        assert case.windows
        quotes: list[Quote] = (
            offers if case is s else price_actions(catalog, "native", case)
        )[plan]
        menu: Menu | None = _menu(catalog, examples, quotes, case, "base", draw)
        assert menu
        if plan == "ChatGPT Pro 100":
            chosen: I = _feedback(menu, draw, case.windows, 1)
            method: str = "feedback_then_recover"
        else:
            pressure: A = menu.means[:, :, WEEK:TIME].max(axis=2)
            choice: I = (menu.means[:, :, WIN] / pressure).argmax(axis=1)
            copies: int = len(draw.order) // len(draw.train)
            chosen = np.broadcast_to(
                np.repeat(choice, copies)[:, None], draw.order.shape
            )
            method = "rate_then_recover"
        models: I = np.array([draw.index[k] for k in menu.observations])[chosen]
        ix: I = np.arange(len(chosen))[:, None]
        pos: I = np.arange(draw.order.shape[1])[None, :]
        initial: A = menu.draw(chosen, draw.order, draw.draws[models, ix, pos])
        extra, _ = _recover(
            menu,
            draw,
            case.windows,
            chosen,
            initial,
            *_recovery_estimates(menu.traces, draw.train),
            recall=recall,
        )
        result: A = _run(
            np.concatenate((initial, extra), axis=1),
            np.tile(examples.hours[draw.order], (1, 2)),
            case.windows,
        )[0]
        service: WeeklyOutput = WeeklyOutput.from_counts(result, demand=D)
        return {
            "plan": plan,
            "scenario": variant,
            "method": method,
            "seed": run_seed,
            "weeks": service.n,
            "detection_recall": recall,
            **service.metrics(),
            "pr_at_least_12": service.probability(12),
            "mean_shortfall_12": service.shortfall(12),
        }

    for i in range(16):
        trial: Workload = work if i == 0 else samples_for_weeks(examples, seed + i)
        old: Workload = samples_for_weeks(
            examples, seed + i, rounds=2, copies=64, clustered=True
        )
        for plan in ("ChatGPT Plus", "ChatGPT Pro 100"):
            yield evaluate(plan, "redraw", s, trial, seed + i)
            yield evaluate(plan, "clustered", s, old, seed + i)
    for plan in ("ChatGPT Plus", "ChatGPT Pro 100", "OpenCode Go", "Google AI Pro"):
        for label, case in (
            ("available_90pct", replace(s, available=0.90)),
            ("available_75pct", replace(s, available=0.75)),
            ("available_50pct", replace(s, available=0.50)),
            ("slow_review", replace(s, review_minutes=6, failure_minutes=16)),
            ("extra_session", replace(s, windows=6)),
        ):
            yield evaluate(plan, label, case, work, seed)
        for detection in (0.0, 0.5, 0.8, 0.95, 1.0):
            yield evaluate(plan, "detection", s, work, seed, recall=detection)
    yield evaluate(
        "ChatGPT Plus", "modeldial", replace(s, openai_source="md"), work, seed
    )
    yield evaluate(
        "OpenCode Go",
        "without_global",
        replace(s, omit=frozenset({"DeepSeek V4.1 Flash 1214", "Muse Ember 1.1"})),
        work,
        seed,
    )


def shift(catalog: Catalog, data: Path, s: Scenario, seed: int) -> Iterator[Result]:
    """Deploy outside the training domain. Hold out the entire target domain."""
    assert s.windows
    examples: Samples = Samples.load(data / "observations")
    categories: dict[str, str] = {
        x["id"]: x["category"] for x in rows(data / "observations/expert_hours.csv")
    }
    compute: I = np.array(
        [i for i, k in enumerate(examples.ids) if categories[k] in ("Software", "ML")]
    )
    other: I = np.setdiff1d(np.arange(N), compute)
    prices: dict[str, list[Quote]] = price_actions(catalog, "native", s)
    # Both task-label sets are disjoint, with no transfer of labels or resource observations.
    for j, (label, train, test) in enumerate(
        (("software_and_ml", other, compute), ("other_domains", compute, other))
    ):
        work: Workload = samples_for_weeks(examples, seed + j, rounds=1, copies=64)
        rng: Generator = default_rng([seed, 3, j])
        order: I = test[rng.random((len(work.order), len(test))).argsort(axis=1)[:, :D]]
        work = replace(work, train=train[None, :], test=test[None, :], order=order)
        for plan in FIXED_PLANS:
            menu: Menu | None = _menu(catalog, examples, prices[plan], s, "base", work)
            assert menu
            chosen: I = _feedback(menu, work, s.windows, 1)
            queue: A = _queue(menu, work, chosen)
            passed, hours, checks, _ = _run(
                queue, np.tile(examples.hours[order], (1, 2)), s.windows
            )
            yield {
                "plan": plan,
                "target": label,
                "train_tasks": len(train),
                "deployment_tasks": len(test),
                "weeks": len(passed),
                "mean": passed.mean(),
                "p10": np.quantile(passed, 0.10),
                "p90": np.quantile(passed, 0.90),
                "pr_at_least_12": (passed >= 12).mean(),
                "expert_hours_passed": hours.mean(),
                "checks": checks.mean(),
            }


def _calendar_batch(
    queue: A,
    windows: int,
    length: int,
    pacing: str,
) -> tuple[A, A]:
    """One block of full weeks. The first axis indexes independent synthetic months."""
    n: int = len(queue)
    cash: A = np.ones(n)
    out: A = np.zeros((n, length))
    used: A = np.zeros((n, length))
    for j in range(length):
        match pacing:
            case "as_available":
                allowance: A = cash
            case "even_with_carry":
                allowance = np.maximum(0, (j + 1) / length - (1 - cash))
            case "even_no_carry":
                allowance = np.full(n, 1 / length)
            case _:
                raise ValueError(pacing)
        session: Week = Week(n, windows, True)
        # MONTH is denominated in long-run weekly shares. A balance above
        # one such share is valid in a front-loaded or catch-up week.
        session.cumulative[:, 1] = 1 - allowance * WEEKS_PER_MONTH
        before: A = session.cumulative[:, 1].copy()
        for k in range(queue.shape[2]):
            trial: A = queue[:, j, k]
            out[:, j] += session.serve(trial) * trial[:, WIN]
        used[:, j] = (session.cumulative[:, 1] - before) / WEEKS_PER_MONTH
        cash = np.maximum(0, cash - used[:, j])
    return out, used


def calendar(catalog: Catalog, data: Path, s: Scenario, seed: int) -> Iterator[Result]:
    """A four-/five-week renewal experiment, not guessed individual billing dates."""
    assert s.windows
    prices: dict[str, list[Quote]] = price_actions(catalog, "native", s)
    examples: Samples = Samples.load(data / "observations")
    work: Workload = samples_for_weeks(examples, seed, rounds=16, copies=2)
    n: int = len(work.order)
    rng: Generator = default_rng([seed, 4])
    weeks: I = np.stack([rng.permutation(n) for _ in range(5)], axis=1)
    for plan in (
        "OpenCode Go",
        "OpenCode Go Plus",
        "GitHub Copilot Pro",
        "GitHub Copilot Pro+",
        "Kilo Pass Starter",
        "Kilo Pass Pro",
        "Command Code Pro",
        "Kimi Pro CN",
    ):
        menu: Menu | None = _menu(catalog, examples, prices[plan], s, "base", work)
        assert menu and (menu.means[:, :, MONTH] > 0).all()
        # Fix the rate policy across billing variants to isolate pacing.
        pressure: A = menu.means[:, :, WEEK:TIME].max(axis=2)
        choice: I = (menu.means[:, :, WIN] / pressure).argmax(axis=1)
        chosen: I = np.broadcast_to(
            np.repeat(choice, n // len(choice))[:, None], work.order.shape
        )
        tickets: A = _queue(menu, work, chosen)
        paired: A = tickets[weeks]
        for pacing in ("even_no_carry", "even_with_carry", "as_available"):
            month_total: float = 0.0
            active: float = 0.0
            empty: float = 0.0
            hit: float = 0.0
            tails: A = np.zeros(D)
            first: A = np.zeros(D)
            last: A = np.zeros(D)
            within: float = 0.0
            for length, mass in ((4, 5 - WEEKS_PER_MONTH), (5, WEEKS_PER_MONTH - 4)):
                accepted, usage = _calendar_batch(paired, s.windows, length, pacing)
                month_total += mass * accepted.sum(axis=1).mean()
                active += mass * usage.sum(axis=1).mean()
                empty += mass * (accepted == 0).sum(axis=1).mean()
                hit += mass * (accepted >= 12).sum(axis=1).mean()
                # Sample the week uniformly in time, not the month uniformly
                # and then a week. Each month contributes exactly one boundary.
                tails += (
                    mass
                    * np.array(WeeklyOutput.from_counts(accepted, demand=D).reaches)
                    / n
                )
                first += (
                    mass
                    * np.array(
                        WeeklyOutput.from_counts(accepted[:, 0], demand=D).reaches
                    )
                    / n
                )
                last += (
                    mass
                    * np.array(
                        WeeklyOutput.from_counts(accepted[:, -1], demand=D).reaches
                    )
                    / n
                )
                within += mass * float(
                    np.minimum(accepted[:, :-1], accepted[:, 1:]).sum(axis=1).mean()
                )
            tails /= WEEKS_PER_MONTH
            yield {
                "plan": plan,
                "pacing": pacing,
                "months_per_length": n,
                "mean_deliveries_per_week": month_total / WEEKS_PER_MONTH,
                "mean_deliveries_per_month": month_total,
                "month_used": active,
                "pr_week_zero": empty / WEEKS_PER_MONTH,
                "pr_at_least_12": hit / WEEKS_PER_MONTH,
                "lower_of_two_weeks": float(tails @ tails),
                "lower_of_adjacent_weeks": (within + float(last @ first))
                / WEEKS_PER_MONTH,
            }
