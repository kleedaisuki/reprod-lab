"""Replay held-out weeks on paired Terminal-Bench 4.1 trial summaries.

No task text or generated answer is used. A plan selects a configuration before
revealing that job's draw. The same issue, configuration and trial are coupled
across plan comparisons; a retry uses a different trial on the same issue.
"""

from __future__ import annotations

import json
from collections import Counter, defaultdict
from collections.abc import Iterator, Sequence
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Any

import numpy as np
from numpy.random import Generator, default_rng
from numpy.typing import NDArray
from scipy.optimize import OptimizeResult, linprog
from scipy.sparse import bsr_array, csr_array

from reprod_lab.catalog import WEEKS_PER_MONTH, Catalog, Observation, Row, Tokens, rows
from reprod_lab.metering import Quote, Scenario, meter_use, price_actions
from reprod_lab.simulation.service import WeeklyOutput

type A = NDArray[np.float64]
type I = NDArray[np.intp]
type Draws = NDArray[np.int8]
type Result = dict[str, Any]

# Each trial has one outcome and six normalized resource charges. Short
# windows and slot-hours have local limits as well as a weekly total.
WIN: int = 0
WEEK: int = 1
MONTH: int = 2
SUB: int = 3
WINDOW: int = 4
TIME: int = 5
REVIEW: int = 6
N: int = 66
K: int = 5
D: int = 20
SERVICE_ROUNDS: int = 32
SERVICE_COPIES: int = 4
FIXED_PLANS: tuple[str, ...] = (
    "ChatGPT Plus",
    "Claude Pro",
    "Google AI Pro",
    "OpenCode Go",
)


@dataclass(frozen=True)
class Samples:
    records: dict[str, list[Row]]
    hours: A
    ids: tuple[str, ...]
    status: dict[str, Row]

    @classmethod
    def load(cls, root: Path) -> Samples:
        audit: dict[str, Row] = {
            r["observation_id"]: r for r in rows(root / "native_audit.csv")
        }
        hours: dict[str, float] = {
            r["id"]: float(r["hours"]) for r in rows(root / "expert_hours.csv")
        }
        records: defaultdict[str, list[Row]] = defaultdict(list)
        for t in rows(root / "native_trials.csv"):
            records[t["observation_id"]].append(t)
        ids: tuple[str, ...] = tuple(sorted(hours))
        if len(ids) != N:
            raise ValueError(f"{root} — expected {N} unique expert estimates")
        for model, records_for_model in records.items():
            records_for_model.sort(key=lambda t: (t["id"], t["trial_id"]))
            if len({row["trial_id"] for row in records_for_model}) != N * K or Counter(
                t["id"] for t in records_for_model
            ) != {key: K for key in ids}:
                raise ValueError(f"{model}: expected {N} × {K} distinct trial IDs")
        return cls(dict(records), np.array([hours[key] for key in ids]), ids, audit)


@dataclass(frozen=True)
class Workload:
    # Each row contains an unseen 20-job set, the remaining 46 train the rule.
    train: I
    test: I
    order: I
    draws: Draws
    offsets: Draws
    uniforms: A
    index: dict[str, int]


def samples_for_weeks(
    samples: Samples,
    seed: int,
    rounds: int = SERVICE_ROUNDS,
    copies: int = SERVICE_COPIES,
    holdout: int = D,
    *,
    clustered: bool = False,
) -> Workload:
    """Balanced repeated splits; every issue appears in the test set equally often."""
    rng: Generator = default_rng(seed)
    splits: list[I] = []
    for _ in range(rounds):
        perm: I = rng.permutation(N)
        # A fresh pattern per round spreads task pairs across the test
        # sets. Contiguous windows share 19/20 tasks with their neighbors.
        positions: I = np.arange(N) if clustered else rng.permutation(N)
        splits.extend(perm[(positions - i) % N] for i in range(N))
    all_tasks: I = np.stack(splits)
    test: I = all_tasks[:, :holdout]
    train: I = all_tasks[:, holdout:]
    # Reuse the same schedule and trial draws for every plan and policy.
    order: I = np.repeat(test, copies, axis=0)
    order = np.take_along_axis(order, rng.random(order.shape).argsort(axis=1), axis=1)
    index: dict[str, int] = {k: j for j, k in enumerate(sorted(samples.records))}
    shape: tuple[int, int, int] = (len(index), len(order), holdout)
    return Workload(
        train,
        test,
        order,
        rng.integers(0, K, size=shape, dtype=np.int8),
        rng.integers(1, K, size=shape, dtype=np.int8),
        rng.random(order.shape),
        index,
    )


def _trace(
    c: Catalog, q: Quote, logs: list[Row], scenario: Scenario, *, fill: bool
) -> A | None:
    """Keep the per-trial covariance of price, time and outcome intact."""
    obs: Observation = q.obs
    if not scenario.windows or not scenario.agent_hours or not scenario.review_hours:
        raise ValueError("A replay needs positive time, reviewer and window budgets")
    reference: Tokens | None = c.reference.get(obs.model)
    trace: A = np.empty((N * K, REVIEW + 1), dtype=float)
    for i, t in enumerate(logs):
        outcome: int = int(t["reward"])
        trace[i, WIN] = outcome
        trace[i, REVIEW] = (
            scenario.review_minutes + scenario.failure_minutes * (1 - outcome)
        ) / (scenario.review_hours * 60)
        trace[i, TIME] = float(t["seconds"] or "nan") / (scenario.agent_hours * 3600)
        if (
            not t["input_tokens"]
            or not t["output_tokens"]
            or not t["cache_read_tokens"]
        ):
            trace[i, WEEK:TIME] = np.nan
            continue
        read: float = float(t["cache_read_tokens"]) / 1e6
        split: Tokens = Tokens(
            float(t["input_tokens"]) / 1e6 - read,
            0,
            read,
            float(t["output_tokens"]) / 1e6,
        )
        if split.fresh < -1e-10:
            raise ValueError(f"{obs.name}: impossible input split {split}")
        if obs.model == "Copilot Fusion" and not t["cost_usd"]:
            trace[i, WEEK:TIME] = np.nan
            continue
        billed: Observation = replace(
            obs, tokens=split, usd=float(t["cost_usd"] or 0) or obs.usd
        )
        price: tuple[dict[str, float], str] | None = meter_use(
            billed, q.meter, scenario, reference
        )
        if price is None:
            trace[i, WEEK:TIME] = np.nan
            continue
        terms: dict[str, float] = price[0]
        factor: float = scenario.multipliers.get(obs.model, 1) / scenario.available
        trace[i, WEEK] = terms.get("week", 0) * factor
        trace[i, MONTH] = terms.get("month", 0) * WEEKS_PER_MONTH * factor
        trace[i, SUB] = terms.get("fable", 0) * factor
        trace[i, WINDOW] = terms.get("window", 0) * factor / scenario.windows
    missing: NDArray[np.bool_] = np.isnan(trace)
    if missing.any() and (not fill or missing.all(axis=0).any()):
        return None
    return trace.reshape(N, K, -1)


@dataclass(frozen=True)
class Menu:
    labels: list[str]
    traces: A
    observations: list[str]
    exact: list[bool]
    means: A
    sd: A

    def draw(self, action: I, tasks: I, trials: Draws) -> A:
        """In the fill sensitivity, impute resource charges from the train split."""
        values: A = self.traces[action, tasks, trials]
        if np.isnan(values).any():
            groups: I = np.arange(len(action)) // (len(action) // len(self.means))
            if action.ndim == 2:
                groups = groups[:, None]
            values = np.where(np.isnan(values), self.means[groups, action], values)
        values[action < 0] = 0
        return values


def _menu(
    catalog: Catalog,
    samples: Samples,
    quotes: Sequence[Quote],
    s: Scenario,
    variant: str,
    schedule: Workload,
) -> Menu | None:
    selected: list[str] = []
    ids: list[str] = []
    exact: list[bool] = []
    traces: list[A] = []
    for q in quotes:
        key: str = q.obs.source_id
        audit: Row = samples.status[key]
        match: bool = audit["matched"] == "1"
        if variant == "exact" and not match:
            continue
        if variant != "fill" and (
            audit["missing_usage"] != "0" or audit["linked_durations"] != str(N * K)
        ):
            continue
        matrix: A | None = _trace(
            catalog, q, samples.records[key], s, fill=variant == "fill"
        )
        if matrix is None:
            continue
        selected.append(q.action.label)
        ids.append(key)
        exact.append(match)
        traces.append(matrix)
    if not traces:
        return None
    table: A = np.stack(traces)
    if variant == "fill":
        train: A = table[:, schedule.train, :, :]
        means: A = np.nanmean(train, axis=(2, 3)).transpose(1, 0, 2)
        second: A = np.nanmean(train**2, axis=(2, 3)).transpose(1, 0, 2)
        if not np.isfinite(means).all():
            raise ValueError(
                f"{selected}: insufficient training observations for imputation"
            )
    else:
        means = table.mean(axis=2)[:, schedule.train, :].mean(axis=2).transpose(1, 0, 2)
        second = (
            (table**2)
            .mean(axis=2)[:, schedule.train, :]
            .mean(axis=2)
            .transpose(1, 0, 2)
        )
    sd: A = np.sqrt(np.maximum(0, second[:, :, 1:] - means[:, :, 1:] ** 2))
    return Menu(selected, table, ids, exact, means, sd)


def _best_mixes(estimates: A) -> A:
    """Select solely from the training means; do not observe next-job spend."""
    folds, actions, rows_per_fold = estimates.shape
    weights: A = np.empty((folds, actions))
    # Each fold has seven constraints and its own variables. A block
    # diagonal matrix amortizes HiGHS setup while keeping budgets disjoint.
    batch: int = 256
    for j in range(0, folds, batch):
        mean: A = estimates[j : j + batch]
        k: int = len(mean)
        blocks: A = np.empty((k, rows_per_fold, actions))
        blocks[:, :-1, :] = mean[:, :, 1:].transpose(0, 2, 1)
        blocks[:, -1, :] = 1 / D
        indices: NDArray[np.int32] = np.arange(k + 1, dtype=np.int32)
        constraint: csr_array = bsr_array(
            (blocks, indices[:-1], indices), shape=(k * rows_per_fold, k * actions)
        ).tocsr()
        constraint.eliminate_zeros()
        # Equal measured rates are common. Prefer the less resource-intensive
        # action at a scale far below one observed success; scale the objective
        # so this preference is visible above the LP's dual tolerance.
        score: A = mean[:, :, WIN] - 1e-9 * mean[:, :, 1:].max(axis=-1)
        model: OptimizeResult = linprog(
            -1e5 * score.ravel(),
            A_ub=constraint,
            b_ub=np.ones(k * rows_per_fold),
            method="highs",
        )
        if not model.success:
            raise RuntimeError(f"Training splits {j}:{j + k}: {model.message}")
        x: A = model.x.reshape(k, actions)
        total: A = x.sum(axis=1, keepdims=True)
        weights[j : j + k] = np.divide(
            x, total, out=np.full_like(x, 1 / actions), where=total > 0
        )
    return weights


def _assignments(menu: Menu, schedule: Workload, full: bool) -> Iterator[tuple[str, I]]:
    # empirical means per task, then keep a task's five trials in one partition
    est: A = menu.means
    copies: int = len(schedule.order) // len(est)
    p: A = est[:, :, WIN]
    price: A = est[:, :, WEEK:TIME].max(axis=2)
    if (price <= 0).any():
        raise ValueError(f"Missing positive metered cost for {menu.labels}")
    resource: A = np.maximum(est[:, :, 1:].max(axis=2), 1 / D)

    def choose(idx: I) -> I:
        return np.broadcast_to(np.repeat(idx, copies)[:, None], schedule.order.shape)

    if full:
        yield "maximum_starts", choose(price.argmin(axis=1))
        yield "maximum_pass_rate", choose(p.argmax(axis=1))
        yield "passes_per_quota", choose((p / price).argmax(axis=1))
        yield "single_for_week", choose((p / resource).argmax(axis=1))
    probabilities: A = _best_mixes(est)
    cum: A = probabilities.cumsum(axis=1)
    actions: I = np.zeros_like(schedule.order)
    for j in range(len(menu.labels) - 1):
        actions += schedule.uniforms >= np.repeat(cum[:, j], copies)[:, None]
    yield "mixed_for_week", actions


class Week:
    """One clock per replay; wall time and short-period quota reset together."""

    def __init__(self, count: int, windows: int, resume: bool) -> None:
        self.windows: int = windows
        self.resume: bool = resume
        self.cumulative: A = np.zeros((count, 4))
        self.local: A = np.zeros((count, 2))
        self.period: I = np.zeros(count, dtype=np.intp)

    def remaining(self) -> A:
        self._advance_full()
        balances: A = np.empty((len(self.period), REVIEW))
        balances[:, :3] = 1 - self.cumulative[:, :3]
        balances[:, 3:5] = 1 - (self.period[:, None] + self.local) / self.windows
        balances[:, 5] = 1 - self.cumulative[:, 3]
        balances[self.period >= self.windows] = 0
        return np.maximum(balances, 0)

    def _advance_full(self) -> None:
        full: NDArray[np.bool_] = np.any(self.local >= 1 - 1e-12, axis=1)
        self.period[full] += 1
        self.local[full] = 0

    def serve(self, trial: A) -> NDArray[np.bool_]:
        """Run the next job in FIFO order. Only completed, reviewed jobs count."""
        self._advance_full()
        active: NDArray[np.bool_] = (self.period < self.windows) & (trial[:, TIME] > 0)
        if not active.any():
            return active
        rates: A = trial[:, WINDOW : TIME + 1] * self.windows
        # A local quota reset can resume work; exhausting a weekly quota
        # cannot. The Fable subcap affects only Fable, not other models.
        charge: A = trial[:, WEEK:WINDOW]
        room: A = np.divide(
            1 - self.cumulative[:, :3],
            charge,
            out=np.ones_like(charge),
            where=charge > 0,
        )
        funded: A = active * np.clip(room.min(axis=1), 0, 1)
        left: A = funded.copy()
        for _ in range(self.windows + 1):
            # In-progress consumption is proportional to progress. A reset
            # triggered by either local resource forfeits the other's slack.
            slack: A = np.divide(
                1 - self.local,
                rates,
                out=np.full_like(self.local, np.inf),
                where=rates > 0,
            )
            portion: A = np.minimum(
                left, np.maximum(0, np.minimum(slack[:, 0], slack[:, 1]))
            )
            portion[self.period >= self.windows] = 0
            self.local += rates * portion[:, None]
            left -= portion
            spill: NDArray[np.bool_] = (left > 1e-10) & (self.period < self.windows)
            if not spill.any():
                break
            self.period[spill] += 1
            self.local[spill] = 0
            if not self.resume:
                break
        share: A = funded - left
        completed: NDArray[np.bool_] = (
            active & (self.period < self.windows) & (share >= 1 - 1e-10)
        )
        self.cumulative[:, :3] += charge * share[:, None]
        self.cumulative[:, 3] += trial[:, REVIEW] * completed
        closed: NDArray[np.bool_] = (self.cumulative[:, :2] >= 1 - 1e-12).any(axis=1)
        self.period[closed | (self.cumulative[:, 3] >= 1 - 1e-12)] = self.windows
        return completed & (self.cumulative[:, 3] <= 1 + 1e-9)


def _run(queue: A, hours: A, windows: int, *, resume: bool = True) -> tuple[A, A, A, A]:
    """FIFO, no clairvoyant admission. A new task has one original position."""
    n: int = len(queue)
    state: Week = Week(n, windows, resume)
    output: A = np.zeros(n)
    expert: A = np.zeros(n)
    attempts: A = np.zeros(n)
    review: A = np.zeros(n)
    for j in range(queue.shape[1]):
        trial: A = queue[:, j]
        accepted: NDArray[np.bool_] = state.serve(trial)
        output += trial[:, WIN] * accepted
        expert += trial[:, WIN] * accepted * hours[:, j]
        attempts += accepted
        review += trial[:, REVIEW] * accepted
    return output, expert, attempts, review


def _choose(estimates: A, sd: A, balance: A, jobs: float | I, z: float) -> I:
    """Solve the same remaining-capacity decision for fresh and conditional work."""
    shape: tuple[int, ...] = np.broadcast_shapes(
        estimates.shape[:-1], balance.shape[:-1]
    )
    capacity: A = np.broadcast_to(np.asarray(jobs, dtype=float), shape).copy()
    for r in range(REVIEW):
        mean: A = estimates[..., r + 1]
        if not mean.any():
            continue
        b: A = balance[..., r]
        if z:
            s: A = z * sd[..., r]
            root: A = s + np.sqrt(s**2 + 4 * mean * b)
            # With zero rate, the resource imposes no capacity constraint.
            residual: A = (
                np.divide(
                    2 * b, root, out=np.full_like(capacity, np.inf), where=root > 0
                )
                ** 2
            )
            residual[(b == 0) & (mean > 0)] = 0
        else:
            residual = np.divide(
                b, mean, out=np.full_like(capacity, np.inf), where=mean > 0
            )
        np.minimum(capacity, residual, out=capacity)
    score: A = capacity * estimates[..., WIN]
    tie_break: A = estimates[..., 1:].max(axis=-1)
    return (score - 1e-10 * tie_break).argmax(axis=-1).reshape(-1)


def _feedback(
    menu: Menu, schedule: Workload, windows: int, z: float, *, resume: bool = True
) -> I:
    """Allocate by remaining demand, not the pre-week mix.

    For each resource solve n*mean + z*sqrt(n)*sd <= balance. This is a
    dispersion heuristic, not a simultaneous chance guarantee. For ties
    prefer smaller pressure on the most constrained resource. Stochastic
    effects are assessed on the held-out queue, never fitted test rewards.
    """
    estimates: A = menu.means
    stdev: A = menu.sd
    n, demand = schedule.order.shape
    copies: int = n // len(estimates)
    state: Week = Week(n, windows, resume)
    ids: I = np.array([schedule.index[k] for k in menu.observations])
    indices: I = np.arange(n)
    decisions: I = np.zeros_like(schedule.order)
    for j in range(demand):
        balance: A = state.remaining().reshape(len(estimates), copies, 1, REVIEW)
        chosen: I = _choose(
            estimates[:, None], stdev[:, None], balance, float(demand - j), z
        )
        # Exclude unstarted positions after the stop from dynamic policy shares.
        decisions[:, j] = np.where(state.period < windows, chosen, -1)
        draw: Draws = schedule.draws[ids[chosen], indices, j]
        state.serve(menu.draw(chosen, schedule.order[:, j], draw))
    return decisions


def _recovery_estimates(traces: A, train: I) -> tuple[A, A]:
    """Condition the resource *and* reward law on failure at the first setting.

    All K x K cross-configuration pairs on one job are valid. For the
    same-setting diagonal, a retry cannot re-use the initial recorded trial.
    """
    count, tasks, k, _ = traces.shape
    failed: A = 1 - traces[..., WIN]
    mass: A = failed.sum(axis=2)
    membership: A = np.zeros((len(train), tasks))
    membership[np.arange(len(train))[:, None], train] = 1
    den: A = (membership @ mass.T)[:, :, None, None]
    ix: I = np.arange(count)

    def conditional(values: A) -> A:
        paired: A = mass[:, None, :, None] * values.mean(axis=2)[None, :, :, :]
        paired[ix, ix] = (
            paired[ix, ix] * k - (failed[..., None] * values).sum(axis=2)
        ) / (k - 1)
        total: A = np.einsum("ft,ijtr->fijr", membership, paired, optimize=True)
        # A first action with no training failures has no estimated recovery
        # law. Use the same fold's unconditional action means in that case.
        marginal: A = (
            np.einsum("ft,jtr->fjr", membership, values.mean(axis=2), optimize=True)
            / train.shape[1]
        )
        return np.divide(
            total,
            den,
            out=np.broadcast_to(marginal[:, None], total.shape).copy(),
            where=den > 0,
        )

    estimates: A = conditional(traces)
    second: A = conditional(traces[..., 1:] ** 2)
    return estimates, np.sqrt(np.maximum(0, second - estimates[..., 1:] ** 2))


def _recover(
    menu: Menu,
    work: Workload,
    windows: int,
    assigned: I,
    initial: A,
    estimates: A,
    sd: A,
    *,
    recall: float = 1.0,
) -> tuple[A, dict[str, float]]:
    """Schedule each verified failure once, using only training pairs and current balances."""
    n, demand = assigned.shape
    state: Week = Week(n, windows, True)
    failed: NDArray[np.bool_] = np.zeros_like(assigned, dtype=bool)
    for j in range(demand):
        failed[:, j] = state.serve(initial[:, j]) & (initial[:, j, WIN] == 0)
    if recall < 1:
        # Uniforms are independent of the trial draws and unused by the
        # deterministic first-pass policies in the recall sensitivity.
        failed &= work.uniforms < recall
    outstanding: I = np.cumsum(failed[:, ::-1], axis=1)[:, ::-1]
    again: A = np.zeros_like(initial)
    ids: I = np.array([work.index[k] for k in menu.observations])
    counts: I = np.zeros(len(ids), dtype=np.intp)
    for j in range(demand):
        balance: A = state.remaining()
        active: I = np.flatnonzero(failed[:, j] & (state.period < windows))
        if not len(active):
            continue
        first: I = assigned[active, j]
        fold: I = active // (n // len(estimates))
        chosen: I = _choose(
            estimates[fold, first],
            sd[fold, first],
            balance[active, None],
            outstanding[active, j, None],
            1,
        )
        models: I = ids[chosen]
        offset: Draws = work.offsets[models, active, j] * (first == chosen)
        trial: Draws = (work.draws[models, active, j] + offset) % K
        again[active, j] = menu.traces[chosen, work.order[active, j], trial]
        state.serve(again[:, j])
        counts += np.bincount(chosen, minlength=len(ids))
    return again, {
        key: round(float(c / counts.sum()), 6)
        for key, c in zip(menu.labels, counts, strict=True)
        if c
    }


def _summary(
    plan: str,
    menu: Menu,
    s: Scenario,
    variant: str,
    method: str,
    work: Workload,
    selected: I,
    queue: A,
    h: A,
    baseline: A | None,
    resume: bool,
) -> tuple[Result, A]:
    assert s.windows and s.review_hours
    y, value, n, checks = _run(queue, h, s.windows, resume=resume)
    service: WeeklyOutput = WeeklyOutput.from_counts(y, demand=D)
    mean: float = float(y.mean())
    valid: I = selected[selected >= 0]
    hist: A = np.bincount(valid, minlength=len(menu.labels)) / len(valid)
    shares: dict[str, float] = {
        k: round(float(x), 6) for k, x in zip(menu.labels, hist, strict=True) if x > 0
    }
    p10, p50, p90 = np.quantile(y, [0.1, 0.5, 0.9])
    se: float = float(y.reshape(len(work.test), -1).std(axis=1, ddof=1).mean())
    return {
        "plan": plan,
        "scenario": variant,
        "method": method,
        "actions": len(menu.labels),
        "n_weeks": len(y),
        **service.metrics(),
        "p10": p10,
        "median": p50,
        "p90": p90,
        "pr_at_least_12": service.probability(12),
        "mean_shortfall_12": service.shortfall(12),
        "weeks_reaching_each_target": json.dumps(
            service.reaches, separators=(",", ":")
        ),
        "expert_hours_passed": value.mean(),
        "review_hours": checks.mean() * s.review_hours,
        "checks": n.mean(),
        "mean_minus_mixed": mean - baseline.mean() if baseline is not None else None,
        "win_vs_mixed": float(np.mean(y > baseline)) if baseline is not None else None,
        "within_split_sd": se,
        "planned_first_shares": json.dumps(shares, sort_keys=True),
        "conditional_retry_shares": "",
        "raw_grade_unmatched_share": float(hist[~np.array(menu.exact)].sum()),
        "unconstrained_fixed": None,
        "unmetered_fixed": None,
    }, y


def _calibration(
    plan: str,
    menu: Menu,
    schedule: Workload,
    weeks: int,
    selected: I,
    actual: A,
    simulated_order: I,
    draws: I,
) -> Iterator[Result]:
    """Keep the same ex ante assignments when comparing five estimators.

    The baseline is the assigned policy, not the best-looking single model
    in hindsight. The bootstrap queue uses only the other 46 tasks.
    """
    count: int = len(schedule.train)
    heldout: A = actual.reshape(count, -1).mean(axis=1)
    point: A = menu.means
    assignments: I = selected.reshape(count, -1)
    assumed: A = point[np.arange(count)[:, None], assignments].mean(axis=1)
    p: A = assumed[:, WIN]
    started: A = np.minimum(D, 1 / assumed[:, WEEK:TIME].max(axis=1))
    expected: A = p * np.minimum(D, 1 / assumed[:, 1:].max(axis=1))
    train_queue: A = menu.traces[selected, simulated_order, draws]
    replayed: A = _run(train_queue, np.zeros_like(simulated_order, dtype=float), weeks)[
        0
    ]
    for mode, prediction in (
        ("starts_as_output", started),
        ("pass_rate_only", D * p),
        ("quota_times_success", started * p),
        ("all_mean_resources", expected),
        ("training_queue_replay", replayed.reshape(count, -1).mean(axis=1)),
    ):
        errors: A = prediction - heldout
        yield {
            "plan": plan,
            "predictor": mode,
            "splits": count,
            "heldout_deliveries": heldout.mean(),
            "prediction": prediction.mean(),
            "bias": errors.mean(),
            "fold_mae": np.abs(errors).mean(),
            "fold_rmse": np.sqrt(np.mean(errors**2)),
        }


def _forecast_study(
    catalog: Catalog, evidence: Samples, s: Scenario, seed: int
) -> Iterator[Result]:
    """Spend more trials on each fixed test set when its *mean* is the target."""
    assert s.windows
    copies: int = 64
    work: Workload = samples_for_weeks(
        evidence, seed, rounds=2, copies=copies, clustered=True
    )
    rng: Generator = default_rng([seed, 2])
    in_fold: I = np.repeat(work.train, copies, axis=0)
    simulated_order: I = np.take_along_axis(
        in_fold, rng.random(in_fold.shape).argsort(axis=1)[:, :D], axis=1
    )
    train_draws: I = rng.integers(0, K, size=work.order.shape)
    ix: I = np.arange(len(work.order))[:, None]
    pos: I = np.arange(D)[None, :]
    for plan, quotes in sorted(price_actions(catalog, "native", s).items()):
        menu: Menu | None = _menu(catalog, evidence, quotes, s, "base", work)
        if menu is None:
            continue
        assigned: I = next(_assignments(menu, work, False))[1]
        models: I = np.array([work.index[k] for k in menu.observations])[assigned]
        q: A = menu.draw(assigned, work.order, work.draws[models, ix, pos])
        deliveries: A = _run(q, evidence.hours[work.order], s.windows)[0]
        yield from _calibration(
            plan,
            menu,
            work,
            s.windows,
            assigned,
            deliveries,
            simulated_order,
            train_draws,
        )


def replay(
    catalog: Catalog,
    data: Path,
    s: Scenario,
    seed: int,
    *,
    rounds: int = SERVICE_ROUNDS,
    copies: int = SERVICE_COPIES,
) -> tuple[list[Result], list[Result], list[Result], list[Result]]:
    """One sustainable workweek. Monthly meters get a smoothed weekly share."""
    evidence: Samples = Samples.load(data / "observations")
    work: Workload = samples_for_weeks(evidence, seed, rounds, copies)
    outcomes: list[Result] = []
    audit: list[Result] = []
    differences: list[Result] = []
    calibration: list[Result] = list(_forecast_study(catalog, evidence, s, seed))
    plans: defaultdict[str, dict[str, A]] = defaultdict(dict)
    ix: I = np.arange(len(work.order))[:, None]
    pos: I = np.arange(D)[None, :]
    hours: A = evidence.hours[work.order]
    for variant, case in (
        ("base", s),
        ("exact", s),
        ("fill", s),
        ("interactive", replace(s, claude_mode="interactive")),
        ("limited_account", replace(s, available=0.5)),
        ("peak", replace(s, peak_share=1.0)),
        (
            "without_global",
            replace(s, omit=frozenset({"DeepSeek V4.1 Flash 1214", "Muse Ember 1.1"})),
        ),
        ("slower_review", replace(s, review_minutes=6, failure_minutes=16)),
        ("modeldial", replace(s, openai_source="md")),
    ):
        for plan, quotes in sorted(price_actions(catalog, "native", case).items()):
            if variant != "base" and plan not in FIXED_PLANS:
                continue
            if variant == "interactive" and not plan.startswith("Claude"):
                continue
            if variant in ("peak", "without_global") and not plan.startswith(
                "OpenCode"
            ):
                continue
            if variant == "modeldial" and plan != "ChatGPT Plus":
                continue
            menu: Menu | None = _menu(catalog, evidence, quotes, case, variant, work)
            if menu is None:
                continue
            if variant == "base":
                for i, label in enumerate(menu.labels):
                    matrix: A = menu.traces[i]
                    mean: A = matrix.mean(axis=(0, 1))
                    audit.append(
                        {
                            "plan": plan,
                            "action": label,
                            "observation_id": menu.observations[i],
                            "matches_board": int(menu.exact[i]),
                            "raw_pass_rate": mean[WIN],
                            "failure_count": sum(
                                t["reward"] == "0"
                                for t in evidence.records[menu.observations[i]]
                            ),
                            "failures_with_error": sum(
                                t["reward"] == "0" and bool(t["error"])
                                for t in evidence.records[menu.observations[i]]
                            ),
                            "hours_if_passed_per_start": np.mean(
                                evidence.hours * matrix[:, :, WIN].mean(axis=1)
                            ),
                            "p50_seconds": np.median(matrix[:, :, TIME])
                            * float(s.agent_hours or 0)
                            * 3600,
                            "p95_seconds": np.quantile(matrix[:, :, TIME], 0.95)
                            * float(s.agent_hours or 0)
                            * 3600,
                            "avg_week": mean[WEEK],
                            "avg_month_flow": mean[MONTH],
                            "avg_subcap": mean[SUB],
                            "avg_single_window": mean[WINDOW] * float(s.windows or 0),
                            "avg_time": mean[TIME],
                            "avg_review": mean[REVIEW],
                        }
                    )
            keys: I = np.array([work.index[k] for k in menu.observations])
            policies: dict[str, I] = dict(_assignments(menu, work, variant == "base"))
            assert case.windows
            policies["feedback"] = _feedback(menu, work, case.windows, 1)
            if variant == "base" and plan in FIXED_PLANS:
                policies["feedback_no_reserve"] = _feedback(menu, work, case.windows, 0)
            recovery: tuple[A, A] | None = (
                _recovery_estimates(menu.traces, work.train)
                if variant == "base"
                else None
            )
            reference_y: A | None = None
            for method in [
                "mixed_for_week",
                *(k for k in policies if k != "mixed_for_week"),
            ]:
                assigned: I = policies[method]
                gids: I = keys[assigned]
                runs: Draws = work.draws[gids, ix, pos]
                q: A = menu.draw(assigned, work.order, runs)
                stats, deliveries = _summary(
                    plan,
                    menu,
                    case,
                    variant,
                    method,
                    work,
                    assigned,
                    q,
                    hours,
                    reference_y,
                    True,
                )
                outcomes.append(stats)
                if variant == "base" and plan in FIXED_PLANS:
                    plans[method][plan] = deliveries
                if method == "mixed_for_week":
                    reference_y = deliveries
                if method not in (
                    "mixed_for_week",
                    "passes_per_quota",
                    "feedback",
                    "maximum_pass_rate",
                ):
                    continue
                if plan in FIXED_PLANS and variant == "base":
                    interrupted: I = assigned
                    no_resume: A = q
                    if method == "feedback":
                        interrupted = _feedback(
                            menu, work, case.windows, 1, resume=False
                        )
                        idx: Draws = work.draws[keys[interrupted], ix, pos]
                        no_resume = menu.draw(interrupted, work.order, idx)
                    aborted, _ = _summary(
                        plan,
                        menu,
                        case,
                        "interrupt",
                        method,
                        work,
                        interrupted,
                        no_resume,
                        hours,
                        reference_y,
                        False,
                    )
                    outcomes.append(aborted)
                if variant != "base" and method != "feedback":
                    continue
                # Same setting, independent pre-recorded trial of that task.
                # Attempts on successful issues are masked out before charging.
                again: Draws = (runs + work.offsets[gids, ix, pos]) % K
                retry: A = menu.draw(assigned, work.order, again) * (1 - q[:, :, :1])
                combined: A = np.concatenate((q, retry), axis=1)
                doubled: A = np.concatenate((hours, hours), axis=1)
                repeat_label: str = {
                    "mixed_for_week": "fresh_then_retry",
                    "passes_per_quota": "rate_then_retry",
                    "feedback": "feedback_then_retry",
                    "maximum_pass_rate": "maximum_pass_then_retry",
                }[method]
                more, repeated = _summary(
                    plan,
                    menu,
                    case,
                    variant,
                    repeat_label,
                    work,
                    assigned,
                    combined,
                    doubled,
                    reference_y,
                    True,
                )
                outcomes.append(more)
                if method == "maximum_pass_rate":
                    # The exact same high-accuracy attempts isolate the loss to
                    # labor and then to plan limits. Decisions never use test labels.
                    unmetered: A = combined.copy()
                    unmetered[:, :, WEEK:TIME] = 0
                    timed: A = _run(unmetered, doubled, case.windows)[0]
                    unconstrained: A = combined[:, :, WIN].sum(axis=1)
                    if np.any((timed < repeated) | (unconstrained < timed)):
                        raise RuntimeError(
                            f"{plan}: nested fixed-policy capacities diverged"
                        )
                    more["unconstrained_fixed"] = float(unconstrained.mean())
                    more["unmetered_fixed"] = float(timed.mean())
                if variant == "base" and plan in FIXED_PLANS:
                    plans[repeat_label][plan] = repeated
                if recovery is not None and method in ("feedback", "passes_per_quota"):
                    adaptive: str = (
                        "feedback_then_recover"
                        if method == "feedback"
                        else "rate_then_recover"
                    )
                    rescues, retry_shares = _recover(
                        menu, work, case.windows, assigned, q, *recovery
                    )
                    adapted, rescued = _summary(
                        plan,
                        menu,
                        case,
                        variant,
                        adaptive,
                        work,
                        assigned,
                        np.concatenate((q, rescues), axis=1),
                        doubled,
                        reference_y,
                        True,
                    )
                    adapted["conditional_retry_shares"] = json.dumps(
                        retry_shares, sort_keys=True
                    )
                    outcomes.append(adapted)
                    if plan in FIXED_PLANS:
                        plans[adaptive][plan] = rescued
    for method, observed in plans.items():
        for i, a in enumerate(FIXED_PLANS):
            for b in FIXED_PLANS[i + 1 :]:
                delta: A = observed[a] - observed[b]
                lo, hi = np.quantile(delta, [0.1, 0.9])
                differences.append(
                    {
                        "method": method,
                        "left": a,
                        "right": b,
                        "mean_left_minus_right": delta.mean(),
                        "p10": lo,
                        "p90": hi,
                        "p_left_wins": (delta > 0).mean(),
                        "p_tie": (delta == 0).mean(),
                        "p_right_wins": (delta < 0).mean(),
                    }
                )
    return outcomes, audit, differences, calibration


def volume_study(
    catalog: Catalog,
    data: Path,
    s: Scenario,
    seed: int,
    *,
    plans: Sequence[str] = (),
    copies: int = 2,
) -> Iterator[Result]:
    """Same 26 training tasks, nested 5/20/40-job queues, two work calendars."""
    evidence: Samples = Samples.load(data / "observations")
    schedule: Workload = samples_for_weeks(evidence, seed, copies=copies, holdout=40)
    observed: tuple[str, ...] = (
        *FIXED_PLANS,
        "OpenCode Go Plus",
        "GitHub Copilot Pro+",
        "Kilo Pass Starter",
        "ChatGPT Pro 100",
        "ChatGPT Pro 200",
        "Claude Max",
        "Claude Ultra",
        "Google AI Ultra 5x",
        "Google AI Ultra 20x",
    )
    weeks, _ = schedule.order.shape
    ix: I = np.arange(weeks)[:, None]
    for calendar, case in (
        ("individual", s),
        ("extended", replace(s, windows=10, agent_hours=40, review_hours=6)),
    ):
        assert case.windows
        prices: dict[str, list[Quote]] = price_actions(catalog, "native", case)
        for plan in plans or observed:
            menu: Menu | None = _menu(
                catalog, evidence, prices[plan], case, "base", schedule
            )
            if menu is None:
                continue
            keys: I = np.array([schedule.index[k] for k in menu.observations])
            for demand in (5, 20, 40):
                order: I = schedule.order[:, :demand]
                hold: Workload = replace(schedule, order=order)
                chosen: I = _feedback(menu, hold, case.windows, 1)
                pos: I = np.arange(demand)[None, :]
                gids: I = keys[chosen]
                runs: Draws = schedule.draws[gids, ix, pos]
                retry_indices: Draws = (runs + schedule.offsets[gids, ix, pos]) % K
                first: A = menu.draw(chosen, order, runs)
                retry: A = menu.draw(chosen, order, retry_indices) * (
                    1 - first[:, :, :1]
                )
                queue: A = np.concatenate((first, retry), axis=1)
                hours: A = np.tile(evidence.hours[order], (1, 2))
                successes, expert, checks, review = _run(queue, hours, case.windows)
                yield {
                    "plan": plan,
                    "calendar": calendar,
                    "windows": case.windows,
                    "slot_hours": case.agent_hours,
                    "review_hours": case.review_hours,
                    "incoming": demand,
                    "weeks": weeks,
                    "mean": successes.mean(),
                    "p10": np.quantile(successes, 0.10),
                    "p90": np.quantile(successes, 0.90),
                    "pr_resolve_60pct_incoming": (successes >= 0.6 * demand).mean(),
                    "expert_hours_passed": expert.mean(),
                    "checks": checks.mean(),
                    "review_hours_used": review.mean() * float(case.review_hours or 0),
                    "fee_per_pass": prices[plan][0].meter.price[1]
                    / (WEEKS_PER_MONTH * successes.mean())
                    if successes.mean()
                    else None,
                    "currency": prices[plan][0].meter.price[0],
                }
