# /// script
# requires-python = ">=3.14"
# dependencies = ["matplotlib==3.10.8", "numpy==2.5.5"]
# ///
"""Reproduce the two held-out field studies and the account/decision figure.

uv run paper/analysis/field.py
uv run paper/analysis/field.py --refresh-probes  # rebuild the compact account input

Subvalue: numerical summaries of dated probe and graded runs, 2026-11-19.
SubscriptionBench: measured cycles at 7cc2a1f9fd3433da6d94926f54d15f457ec61fc0.
Nebius CC BY 4.0: Python Spring 2026 at ed7fa382d5a6bbdd1524a0fde184f76fc88982e8,
filtered to the 11 common-scaffold configurations in the paired release extract.
Only the recorded cost of each canonical run is counted. See
docs/sources/benchmark-evidence.md for extraction, attribution and provenance.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import io
import json
from collections import Counter, defaultdict
from dataclasses import dataclass
from itertools import combinations
from math import fsum
from pathlib import Path
from urllib.request import urlopen

import matplotlib as mpl
import numpy as np
from matplotlib.axes import Axes
from matplotlib.figure import Figure
from numpy.typing import NDArray

ROOT: Path = Path(__file__).resolve().parents[2]
DATA: Path = ROOT / "paper" / "data"
FIGURES: Path = ROOT / "paper" / "figures"
CALLS: Path = DATA / "field-calls.csv"
SEED: int = 117
DRAWS: int = 4096
DATES: tuple[str, str, str] = ("2026-03", "2026-04", "2026-05")
LOG_HASHES: dict[str, str] = {
    "pro": "89e166453e7dc7140b2e788b91258d620ea3d6033bd4440f4f21c13b9604a3ca",
    "ultra-5x": "afb6f77ffd26ea340d6507ec62ff2d173e35667f962cc95aa1700a182157a61a",
}

type Row = dict[str, str]
type Record = dict[str, str | int | float]
type Array = NDArray[np.float64]
type Mask = NDArray[np.bool_]


def read(path: Path) -> list[Row]:
    with path.open(encoding="utf-8-sig", newline="") as stream:
        return list(csv.DictReader(stream))


def write(name: str, rows: list[Record]) -> None:
    with (DATA / f"field-{name}.csv").open("w", encoding="utf-8", newline="") as stream:
        writer: csv.DictWriter[str] = csv.DictWriter(
            stream, fieldnames=list(rows[0]), lineterminator="\n"
        )
        writer.writeheader()
        writer.writerows(rows)


def drop(row: Row) -> float:
    return float(row["weekLeftBefore"]) - float(row["weekLeftAfter"])


def extract(raw: bytes, plan: str) -> list[Record]:
    """Summarize calls before any modeling; keep both clocks for chronology."""
    if hashlib.sha256(raw).hexdigest() != LOG_HASHES[plan]:
        raise ValueError(f"{plan}: data differs from the dated measurement release")
    source: list[Row] = list(csv.DictReader(io.StringIO(raw.decode("utf-8-sig"))))
    result: list[Record] = []
    for model in sorted({r["model"] for r in source if r["solved"]}):
        rows: list[Row] = sorted(
            (r for r in source if r["model"] == model and "smoke" not in r["round"]),
            key=lambda r: r["startedUtc"],
        )
        tasks: list[Row] = [r for r in rows if r["solved"]]
        # An Ultra make-up probe followed the coding runs. Predict strictly
        # forward, including a zero-cost request that failed before execution.
        probes: list[Row] = [
            r for r in rows if r["startedUtc"] < tasks[0]["startedUtc"]
        ]
        if len(tasks) not in (6, 9) or not probes:
            raise ValueError((plan, model, "unexpected call schedule"))
        if any(r["thinkingLevel"] != "high" for r in tasks):
            raise ValueError((plan, model, "task effort"))
        phase: str
        calls: list[Row]
        for phase, calls in (
            ("probe", probes),
            ("fit", tasks[:6]),
            ("final", tasks[6:]),
        ):
            if not calls:
                continue
            if phase != "probe":
                kinds: Counter[str] = Counter(r["kind"] for r in calls)
                if kinds != {
                    k: len(calls) // 3 for k in ("csv", "intervals", "wordcount")
                }:
                    raise ValueError((plan, model, kinds))
            (pool,) = {r["quotaGroup"] for r in calls}
            result.append(
                {
                    "plan": plan,
                    "pool": pool,
                    "model": model,
                    "phase": phase,
                    "first_start_utc": calls[0]["startedUtc"],
                    "last_start_utc": calls[-1]["startedUtc"],
                    "requests": len(calls),
                    "charged": sum(drop(r) > 0 for r in calls),
                    "graded": sum(bool(r["solved"]) for r in calls),
                    "passed": sum(r["solved"] == "true" for r in calls),
                    "api_usd": fsum(float(r["apiUsd"]) for r in calls),
                    "weekly_share": fsum(map(drop, calls)),
                }
            )
    return result


def refresh() -> None:
    rows: list[Record] = []
    for plan in LOG_HASHES:
        url: str = (
            f"https://www.subvalue.app/data/google-ai-{plan}-quota-2026-11-19.csv"
        )
        with urlopen(url, timeout=60) as response:
            rows.extend(extract(response.read(), plan))
    write("calls", rows)


@dataclass(frozen=True)
class Meter:
    name: str
    observed: float
    dollars: float
    graded: int
    pooled: float
    separate: float
    direct: float = 0.0


def account_study() -> list[Meter]:
    """Estimate a debit per dollar on earlier probes and lock it for later calls."""
    pools: defaultdict[tuple[str, str], list[Row]] = defaultdict(list)
    for row in read(CALLS):
        pools[row["plan"], row["pool"]].append(row)
    members: list[Record] = []
    totals: list[Record] = []
    ultra: list[Meter] = []

    for (plan, pool), block in sorted(pools.items()):
        probes: list[Row] = [r for r in block if r["phase"] == "probe"]
        graded: list[Row] = [r for r in block if r["phase"] != "probe"]
        if max(r["last_start_utc"] for r in probes) >= min(
            r["first_start_utc"] for r in graded
        ):
            raise ValueError(f"{plan}: probe and code blocks overlap")
        pooled: float = fsum(float(r["weekly_share"]) for r in probes) / fsum(
            float(r["api_usd"]) for r in probes
        )
        for stage in ("conversion", "forecast"):
            # Argon on Pro is a separate pool with only two rounds.
            if stage == "forecast" and not any(r["phase"] == "final" for r in graded):
                continue
            if stage == "forecast" and max(
                r["last_start_utc"] for r in graded if r["phase"] == "fit"
            ) >= min(r["first_start_utc"] for r in graded if r["phase"] == "final"):
                raise ValueError(f"{plan}: overlapping forecast blocks")
            values: list[Meter] = []
            for probe in probes:
                model: str = probe["model"]
                tasks: list[Row] = [r for r in graded if r["model"] == model]
                fit: Row = next(r for r in tasks if r["phase"] == "fit")
                if stage == "forecast":
                    tasks = [r for r in tasks if r["phase"] == "final"]
                n: int = sum(int(r["graded"]) for r in tasks)
                cost: float = fsum(float(r["api_usd"]) for r in tasks)
                bill: float = (
                    cost
                    if stage == "conversion"
                    else float(fit["api_usd"]) * n / int(fit["graded"])
                )
                debit: float = fsum(float(r["weekly_share"]) for r in tasks)
                rate: float = float(probe["weekly_share"]) / float(probe["api_usd"])
                est: Meter = Meter(
                    model,
                    debit,
                    cost,
                    n,
                    pooled * bill,
                    rate * bill,
                    float(fit["weekly_share"]) * n / int(fit["graded"]),
                )
                values.append(est)
                members.append(
                    {
                        "plan": plan,
                        "pool": pool,
                        "stage": stage,
                        "model": model,
                        "graded": n,
                        "passed": sum(int(r["passed"]) for r in tasks),
                        "probe_pool_usd": 1 / pooled,
                        "probe_model_usd": 1 / rate,
                        "observed_usd": cost,
                        "pricing_usd": bill,
                        "observed_pp": 100 * debit,
                        "pooled_pp": 100 * est.pooled,
                        "per_model_pp": 100 * est.separate,
                        "direct_meter_pp": 100 * est.direct
                        if stage == "forecast"
                        else "",
                    }
                )
            measured: float = fsum(v.observed for v in values)
            single: float = fsum(v.pooled for v in values)
            fitted: float = fsum(v.separate for v in values)
            # Absolute error is piecewise linear in the common debit;
            # its minimum is attained at a realized meter / price ratio.
            best: float = min(
                fsum(
                    abs(v.dollars * w.observed / w.dollars - v.observed) for v in values
                )
                for w in values
            )
            pairs: list[tuple[Meter, Meter]] = list(combinations(values, 2))
            totals.append(
                {
                    "plan": plan,
                    "pool": pool,
                    "stage": stage,
                    "graded": sum(v.graded for v in values),
                    "observed_pp": 100 * measured,
                    "pooled_pp": 100 * single,
                    "per_model_pp": 100 * fitted,
                    "pooled_net_error": abs(single - measured) / measured,
                    "pooled_abs_error": fsum(abs(v.pooled - v.observed) for v in values)
                    / measured,
                    "per_model_abs_error": fsum(
                        abs(v.separate - v.observed) for v in values
                    )
                    / measured,
                    "best_posthoc_scalar_abs_error": best / measured
                    if stage == "conversion"
                    else "",
                    "direct_abs_error": fsum(abs(v.direct - v.observed) for v in values)
                    / measured
                    if stage == "forecast"
                    else "",
                    "pairs": len(pairs),
                    "correct_pool": sum(
                        (a.pooled - b.pooled) * (a.observed - b.observed) > 0
                        for a, b in pairs
                    ),
                    "correct_per_model": sum(
                        (a.separate - b.separate) * (a.observed - b.observed) > 0
                        for a, b in pairs
                    ),
                }
            )
            if plan == "ultra-5x" and stage == "conversion":
                ultra = values
    write("meter", members)
    write("pools", totals)
    return ultra


def issue_cycles() -> None:
    """Compare a common dollar rate with measured depletion on the same six issues."""
    results: list[Record] = []
    for r in read(ROOT / "data/field/cycles.csv"):
        if r["cycle_id"] not in ("9", "10", "12"):
            continue
        n: int = int(r["attempted_valid"])
        y: int = int(r["resolved_valid"])
        dollars: float = float(r["api_cost_usd"])
        share: float = float(r["burn_pp"]) / 100
        results.append(
            {
                "plan": r["plan"],
                "model": r["model_id"],
                "valid": n,
                "passed": y,
                "total_api_usd": dollars,
                "reported_pool_pp": 100 * share,
                "implied_usd_per_pool": dollars / share,
                "starts_per_pool": n / share,
                "passes_per_pool": y / share,
                "H_per_pool": y * y / n / share,
                "passes_per_105_usd": y * 105 / dollars,
                "H_per_105_usd": y * y * 105 / n / dollars,
            }
        )
    write("cycles", results)


@dataclass(frozen=True)
class Replay:
    labels: list[str]
    month: NDArray[np.str_]
    repositories: NDArray[np.str_]
    by_task: Array  # issue x effective route x (acceptance, USD per launch)
    single_count: int
    runs: Array


def issue_data() -> Replay:
    rows: list[Row] = [
        r
        for r in read(ROOT / "data/benchmarks/trials.csv")
        if r["scaffold"] == "swelike-py"
    ]
    routes: list[str] = sorted({r["agent_config_id"] for r in rows})
    dates: dict[str, str] = {r["task_id"]: r["task_month"] for r in rows}
    repos: dict[str, str] = {r["task_id"]: r["repo"] for r in rows}
    tasks: list[str] = sorted(dates)
    idx: dict[str, int] = {s: i for i, s in enumerate(tasks)}
    m: int = len(routes)
    repeats: int = 5
    raw: Array = np.full((len(tasks), m, repeats, 2), np.nan)
    for row in rows:
        at: tuple[int, int, int] = (
            idx[row["task_id"]],
            routes.index(row["agent_config_id"]),
            int(row["trial"]),
        )
        if np.isfinite(raw[at][0]):
            raise ValueError(f"duplicate trial {at}")
        raw[at] = [float(row["success"]), float(row["cost_usd"])]
    if not np.isfinite(raw).all() or m != 11 or len(tasks) != 110:
        raise ValueError("the common-scaffold cost/grade panel changed")
    return paired_table(
        raw,
        [s.removeprefix("swelike-py/") for s in routes],
        np.array([dates[s] for s in tasks]),
        np.array([repos[s] for s in tasks]),
    )


def paired_table(
    raw: Array,
    labels: list[str],
    month: NDArray[np.str_],
    repositories: NDArray[np.str_],
) -> Replay:
    n, m, repeats, _ = raw.shape
    by_task: Array = np.empty((n, m + m * m, 2))
    by_task[:, :m] = raw.mean(axis=2)
    labels = labels.copy()
    for i in range(m):
        passed: Array = raw[:, i, :, 0]
        failed: Array = 1 - passed
        for j in range(m):
            # Cross configurations: all 25 products within each issue.
            # Same configuration: subtract the original run on the diagonal.
            second: Array = raw[:, j].sum(axis=1, keepdims=True)
            if i == j:
                second = second - raw[:, i]
            extra: Array = (failed[:, :, None] * second).mean(axis=1) / (
                repeats - int(i == j)
            )
            by_task[:, m + i * m + j] = by_task[:, i] + extra
            labels.append(f"{labels[i]} -> {labels[j]}")
    # Reversing the execution order changes the bill, not the accepted set.
    accept: Array = by_task[:, m:, 0].reshape(n, m, m)
    if not np.allclose(accept, accept.swapaxes(1, 2), rtol=0.0, atol=1e-14):
        raise ArithmeticError("inconsistent acceptance under order reversal")
    return Replay(labels, month, repositories, by_task, m, raw)


def independent(table: Array, m: int) -> Array:
    base: Array = table[:m]
    second: Array = (1 - base[:, None, 0:1]) * base[None, :, :]
    return np.vstack([base, (base[:, None, :] + second).reshape(-1, 2)])


def moments(table: Array, m: int) -> tuple[Array, Array]:
    # The diagonal uses distinct repeats from the same configuration. All
    # off-diagonal entries are excluded from this information set.
    p: Array = table[:m, 0]
    any_two: Array = table[m:, 0].reshape(m, m).diagonal()
    variance: Array = np.clip(2 * p - any_two - p * p, 0, p * (1 - p))
    return p, np.sqrt(variance)


def pass_two(table: Array, m: int) -> Array:
    p, sigma = moments(table, m)
    guess: Array = independent(table, m)
    mixed: Array = guess[m:, 0].reshape(m, m)
    mixed[:] = np.maximum(np.maximum.outer(p, p), mixed - np.outer(sigma, sigma))
    return guess


def aligned_support(table: Array, m: int) -> float:
    p, sigma = moments(table, m)
    active: Mask = sigma > 0
    return float(
        (p[active] / sigma[active]).min() * ((1 - p[active]) / sigma[active]).min()
    )


@dataclass(frozen=True, slots=True)
class Band:
    i: int
    lo: float
    hi: float


type Policy = list[Band]


def learn(table: Array) -> Policy:
    """Upper concave hull in (cost, acceptance); invert slopes for switching t."""
    p: list[float] = table[:, 0].tolist()
    c: list[float] = table[:, 1].tolist()
    order: list[int] = sorted(range(len(p)), key=lambda i: (c[i], -p[i]))
    p.append(0.0)
    c.append(0.0)
    hull: list[int] = [-1]
    for i in order:
        if p[i] <= p[hull[-1]] + 1e-13:
            continue
        while len(hull) >= 2:
            a, b = hull[-2], hull[-1]
            if (p[b] - p[a]) * (c[i] - c[b]) > (p[i] - p[b]) * (c[b] - c[a]) + 1e-14:
                break
            hull.pop()
        hull.append(i)
    hull = hull[1:]
    result: Policy = []
    lo: float = 0.0
    for i, j in zip(hull, hull[1:] + [-1], strict=True):
        hi: float = p[i] if j == -1 else (p[i] * c[j] - p[j] * c[i]) / (c[j] - c[i])
        if hi > lo + 1e-13:
            result.append(Band(i, lo, hi))
            lo = hi
    return result


def value(policy: Policy, table: Array, upto: float = 1.0) -> float:
    """Signed evaluation: use the frozen cutoffs, including loss after a shift."""
    total: float = 0.0
    for s in policy:
        if s.lo >= upto:
            break
        end: float = min(upto, s.hi)
        p: float = float(table[s.i, 0])
        c: float = float(table[s.i, 1])
        total += (end - s.lo) * (2 * p - s.lo - end) / c
    return total


def net(policy: Policy, table: Array, loss: float) -> float:
    t: float = loss / (1 + loss)
    for s in policy:
        if s.lo <= t < s.hi:
            p, c = table[s.i]
            return float((p - loss * (1 - p)) / c)
    return 0.0


def rules(train: Array, m: int) -> dict[str, tuple[Policy, Array]]:
    ind: Array = independent(train, m)
    result: dict[str, tuple[Policy, Array]] = {}
    for name, est in (
        ("joint", train),
        ("independent", ind),
        ("pass_at_two", pass_two(train, m)),
        ("joint_grades", np.column_stack([train[:, 0], ind[:, 1]])),
        ("joint_costs", np.column_stack([ind[:, 0], train[:, 1]])),
        ("singles", train[:m]),
    ):
        result[name] = (learn(est), est)
    p, c = train.T
    for name, signal in (
        ("cheapest", 1 / c),
        ("highest_pass", p),
        ("throughput", p / c),
        ("best_fixed", p * p / c),
    ):
        i: int = int(np.argmax(signal))
        result[name] = ([Band(i, 0.0, float(p[i]))], train)
    return result


def region(a: float, d: float) -> str:
    if d < a:
        return "R_and_H"
    return "H_only" if d < a * a else "neither"


def route_table(data: Replay, train: Array, test: Array) -> None:
    output: list[Record] = []
    m: int = data.single_count
    pred: Array = independent(train, m)
    lower: Array = pass_two(train, m)
    for i, label in enumerate(data.labels):
        p, c = train[i]
        q, cost = test[i]
        j: int = (i - m) // m if i >= m else i
        output.append(
            {
                "route": label,
                "train_p": float(p),
                "train_cost": float(c),
                "independent_p": float(pred[i, 0]),
                "independent_cost": float(pred[i, 1]),
                "from_pass_at_two": float(lower[i, 0]),
                "test_p": float(q),
                "test_cost": float(cost),
                "train_region": region(p / train[j, 0], c / train[j, 1])
                if i >= m
                else "",
                "test_region": region(q / test[j, 0], cost / test[j, 1])
                if i >= m
                else "",
                "test_R_ratio": float(q * test[j, 1] / (cost * test[j, 0])),
                "test_H_ratio": float(q * q * test[j, 1] / (cost * test[j, 0] ** 2)),
            }
        )
    write("routes", output)


def evaluate(data: Replay, train: Array, test: Array, name: str) -> list[Record]:
    m: int = data.single_count
    oracle: Policy = learn(test)
    optimum: float = value(oracle, test)
    output: list[Record] = []
    methods: dict[str, tuple[Policy, Array]] = rules(train, m)
    methods["test_oracle"] = (oracle, test)
    for key, (policy, table) in methods.items():
        rank: float = value(policy, test)
        output.append(
            {
                "split": name,
                "rule": key,
                "forecast": value(policy, table),
                "realized": rank,
                "relative_to_oracle": rank / optimum,
                "passes_per_usd": net(policy, test, 0.0),
                "net_loss_one_per_usd": net(policy, test, 1.0),
                "mae_retry_grade": float(np.abs(table[m:, 0] - test[m:, 0]).mean())
                if len(table) > m
                and key
                in (
                    "joint",
                    "independent",
                    "pass_at_two",
                    "joint_grades",
                    "joint_costs",
                )
                else "",
                "mae_retry_cost": float(np.abs(table[m:, 1] - test[m:, 1]).mean())
                if len(table) > m
                and key
                in (
                    "joint",
                    "independent",
                    "pass_at_two",
                    "joint_grades",
                    "joint_costs",
                )
                else "",
                "support_product": aligned_support(train, m)
                if key == "pass_at_two"
                else "",
                "policy": json.dumps(
                    [[data.labels[b.i], b.lo, b.hi] for b in policy],
                    separators=(",", ":"),
                ),
            }
        )
    return output


def forward(data: Replay) -> tuple[Array, Array]:
    march: Mask = data.month == DATES[0]
    april: Mask = data.month == DATES[1]
    may: Mask = data.month == DATES[2]
    novel: Mask = ~np.isin(data.repositories, data.repositories[march])
    results: list[Record] = []
    counts: list[Record] = []
    for name, fit, hold in (
        ("March_to_AprilMay", march, april | may),
        ("March_to_April", march, april),
        ("March_to_May", march, may),
        ("MarchApril_to_May", march | april, may),
        ("March_to_unseen_repos", march, novel),
    ):
        if np.any(fit & hold):
            raise ValueError(name)
        for block, mask in (("train", fit), ("test", hold)):
            runs: Array = data.runs[mask]
            counts.append(
                {
                    "split": name,
                    "block": block,
                    "issues": int(mask.sum()),
                    "repositories": len(set(data.repositories[mask])),
                    "trials": int(runs[..., 0].size),
                    "passed": int(runs[..., 0].sum()),
                    "reported_usd": float(runs[..., 1].sum()),
                }
            )
        results.extend(
            evaluate(
                data,
                data.by_task[fit].mean(axis=0),
                data.by_task[hold].mean(axis=0),
                name,
            )
        )
    write("blocks", counts)
    write("policies", results)
    return data.by_task[march].mean(axis=0), data.by_task[~march].mean(axis=0)


def stability(data: Replay) -> None:
    """Draw repositories once per replicate, retaining both sides of the time cut."""
    repos, ip = np.unique(data.repositories, return_inverse=True)
    rng: np.random.Generator = np.random.default_rng(SEED)
    multiplicities: Array = rng.multinomial(
        len(repos), np.full(len(repos), 1 / len(repos)), DRAWS
    ).astype(float)
    counts: Array = multiplicities[:, ip]

    def means(mask: Mask) -> Array:
        w: Array = counts[:, mask]
        w = w / w.sum(axis=1, keepdims=True)
        return (w @ data.by_task[mask].reshape(int(mask.sum()), -1)).reshape(
            DRAWS, -1, 2
        )

    march: Mask = data.month == DATES[0]
    train: Array = means(march)
    test: Array = means(~march)
    stats: Array = np.empty((DRAWS, 6))
    for k in range(DRAWS):
        joint: Policy = learn(train[k])
        ind: Policy = learn(independent(train[k], data.single_count))
        oracle: float = value(learn(test[k]), test[k])
        stats[k, 0] = value(joint, test[k]) / oracle
        stats[k, 1] = value(ind, test[k]) / oracle
        stats[k, 2] = stats[k, 0] - stats[k, 1]
        compressed: Policy = learn(pass_two(train[k], data.single_count))
        stats[k, 3] = value(compressed, test[k]) / oracle
        stats[k, 4] = stats[k, 3] - stats[k, 1]
        stats[k, 5] = stats[k, 0] - stats[k, 3]
    rows: list[Record] = []
    for j, key in enumerate(
        (
            "joint",
            "independent",
            "paired_difference",
            "pass_at_two",
            "pass_at_two_minus_independent",
            "joint_minus_pass_at_two",
        )
    ):
        v: Array = stats[:, j]
        low, mid, high = np.quantile(v, [0.025, 0.5, 0.975])
        rows.append(
            {
                "metric": key,
                "replicates": DRAWS,
                "seed": SEED,
                "q025": float(low),
                "median": float(mid),
                "q975": float(high),
                "positive": int(np.sum(v > 0)),
            }
        )
    write("stability", rows)


def terminal_check() -> None:
    """Whole-task folds on an independent board with five repeats per route."""
    location: Path = ROOT / "data/observations"
    tests: defaultdict[str, dict[str, list[Row]]] = defaultdict(dict)
    for row in read(location / "native_trials.csv"):
        tests[row["observation_id"]].setdefault(row["id"], []).append(row)
    board: dict[str, Row] = {
        r["observation_id"]: r
        for r in read(location / "leaderboards.csv")
        if r["panel"] == "native"
    }
    tasks: list[str] = sorted(
        {task for records in tests.values() for task in records},
        key=lambda x: hashlib.sha256(x.encode("utf-8")).digest(),
    )
    fold: NDArray[np.int64] = np.arange(len(tasks)) % 5
    labels: list[str] = []
    matrices: list[Array] = []
    aligned: list[bool] = []
    audit: list[Record] = []
    for r in read(location / "native_audit.csv"):
        key: str = r["observation_id"]
        rows: dict[str, list[Row]] = tests[key]
        if r["matched"] != "1" or not all(len(rows[t]) == 5 for t in tasks):
            continue
        mat: Array = np.array(
            [
                [[float(v["reward"]), float(v["cost_usd"] or 0.0)] for v in rows[t]]
                for t in tasks
            ]
        )
        if mat[..., 1].min() <= 0:
            continue
        p: float = float(mat[..., 0].mean())
        bill: float = float(mat[..., 1].mean())
        aggregate: Row = board[key]
        if abs(p - float(aggregate["reward"])) > 1e-8:
            raise ValueError(key)
        name: str = r["model"] + " / " + r["effort"]
        matches: bool = abs(bill / float(aggregate["api_usd"]) - 1) <= 0.001
        labels.append(name)
        matrices.append(mat)
        aligned.append(matches)
        audit.append(
            {
                "model_effort": name,
                "id": key,
                "acceptance": p,
                "recorded_cost": bill,
                "board_cost": float(aggregate["api_usd"]),
                "within_one_per_mille": int(matches),
            }
        )
    if len(labels) != 24 or sum(aligned) != 21 or len(tasks) != 66:
        raise ValueError("the complete terminal panel changed")
    write("terminal-cohort", audit)
    estimates: list[Record] = []
    summary: list[Record] = []
    for panel, selection in (
        ("positive", np.ones(len(labels), dtype=bool)),
        ("reconciled", np.array(aligned)),
    ):
        raw: Array = np.stack(matrices, axis=1)[:, selection]
        selected: list[str] = [
            s for s, keep in zip(labels, selection, strict=True) if keep
        ]
        data: Replay = paired_table(raw, selected, fold.astype(str), np.array(tasks))
        groups: defaultdict[str, list[tuple[int, float, float, float]]] = defaultdict(
            list
        )
        for k in range(5):
            held: Mask = fold == k
            test: Array = data.by_task[held].mean(axis=0)
            train: Array = data.by_task[~held].mean(axis=0)
            optimum: float = value(learn(test), test)
            rows_out: list[Record] = evaluate(data, train, test, f"{panel}-{k}")
            estimates.extend(rows_out)
            for entry in rows_out:
                groups[str(entry["rule"])].append(
                    (
                        int(held.sum()),
                        float(entry["realized"]),
                        optimum,
                        float(entry["mae_retry_grade"] or 0),
                    )
                )
        for method, scores in groups.items():
            obs: Array = np.array(scores)
            n, v, best, mae = obs.T
            summary.append(
                {
                    "cohort": panel,
                    "routes": len(selected),
                    "rule": method,
                    "trials": int(raw[..., 0].size),
                    "passed": int(raw[..., 0].sum()),
                    "realized": float(n @ v / n.sum()),
                    "oracle": float(n @ best / n.sum()),
                    "relative_to_oracle": float(n @ v / (n @ best)),
                    "mae_retry_grade": float(n @ mae / n.sum()) if mae.sum() else "",
                }
            )
    write("terminal-folds", estimates)
    write("terminal", summary)


TEAL: str = "#00796F"
INDIGO: str = "#344F89"
ORANGE: str = "#C45D22"
CHARCOAL: str = "#162F38"
GRAY: str = "#60737C"
LINE: str = "#D8E0E2"


def axis(fig: Figure, left: float, width: float) -> Axes:
    dst: Axes = fig.add_axes((left / 7.0, 0.46 / 2.18, width / 7.0, 1.43 / 2.18))
    dst.tick_params(length=2.2, width=0.6, color=GRAY, pad=2.3)
    dst.spines[["top", "right"]].set_visible(False)
    dst.spines[["left", "bottom"]].set_color(GRAY)
    dst.spines[["left", "bottom"]].set_linewidth(0.65)
    dst.set_axisbelow(True)
    return dst


def meter_plot(ax: Axes, ultra: list[Meter]) -> None:
    vals: list[Meter] = sorted(ultra, key=lambda v: v.pooled - v.observed, reverse=True)
    names: list[str] = [v.name.split("-")[-1].title() for v in vals] + ["Pool total"]
    residual: list[float] = [100 * (v.pooled - v.observed) for v in vals]
    detail: list[float] = [100 * (v.separate - v.observed) for v in vals]
    residual.append(fsum(residual))
    detail.append(fsum(detail))
    ax.set_title("(a)  Held-out Ultra meter errors", loc="left", pad=6)
    ax.set_xlim(-0.65, 0.45)
    ax.set_ylim(-0.58, len(names) - 0.38)
    ax.set_xticks([-0.4, -0.2, 0, 0.2, 0.4], ["−0.4", "−0.2", "0", "+0.2", "+0.4"])
    ax.grid(axis="x", color=LINE, linewidth=0.55)
    ax.axhline(0.5, color=GRAY, lw=0.65)
    ax.axvline(0, color=GRAY, lw=0.75)
    for idx, err in enumerate(residual):
        y: int = len(residual) - 1 - idx
        ax.barh(y, err, height=0.53, color=INDIGO if idx == len(vals) else ORANGE)
        ax.plot(detail[idx], y, marker="o", ms=4.2, mec="white", mew=0.45, color=TEAL)
        amount: str = f"{err:+.4f}" if y == 0 else f"{err:+.3f}"
        ax.text(
            err + (0.024 if err > 0 else -0.024),
            y,
            amount.replace("-", "−"),
            va="center",
            ha="left" if err > 0 else "right",
            color=CHARCOAL,
            fontsize=7.1,
        )
    ax.set_yticks(range(len(names)), names[::-1])
    ax.tick_params(axis="y", length=0, pad=4)
    ax.set_xlabel("Predicted − measured (weekly percentage points)", labelpad=4)


def decision_plot(ax: Axes, train: Array, test: Array, m: int) -> None:
    ax.set_title("(b)  Frozen dispatch on 64 later issues", loc="left", pad=6)
    oracle: Policy = learn(test)
    optimum: float = value(oracle, test)
    prices: Array = np.linspace(0, 1, 1001)
    ax.set_xlim(0, 1.0)
    ax.set_ylim(-0.5, 32.5)
    ax.set_xticks(
        [0.0, 0.2, 0.4, 0.6, 0.8, 1.0], ["0", "0.2", "0.4", "0.6", "0.8", "1"]
    )
    ax.set_yticks([0.0, 10.0, 20.0, 30.0], ["0", "10%", "20%", "30%"])
    ax.grid(axis="y", color=LINE, linewidth=0.65)
    ax.set_xlabel("Admission price, " + r"$t$", labelpad=4)
    ax.set_ylabel("Cumulative loss vs. oracle", labelpad=3.5)
    for label, table, color, style in (
        ("Independent", independent(train, m), ORANGE, "--"),
        ("Paired", train, TEAL, "-"),
        ("pass@2", pass_two(train, m), INDIGO, ":"),
    ):
        policy: Policy = learn(table)
        loss: Array = np.array(
            [
                100 * (value(oracle, test, t) - value(policy, test, t)) / optimum
                for t in prices
            ]
        )
        if np.any(np.diff(loss) < -1e-8):
            raise ArithmeticError("test oracle must dominate every frozen decision")
        ax.plot(prices, loss, color=color, lw=1.6, linestyle=style)
        if label == "Independent":
            ax.text(
                0.15,
                21.4,
                f"{label}  {loss[-1]:.1f}%",
                ha="left",
                va="center",
                color=color,
                fontsize=8.0,
            )
        else:
            y: float = 11.6 if label == "pass@2" else 6.8
            ax.plot([0.27, 0.36], [y, y], color=color, lw=1.6, ls=style)
            ax.text(
                0.38,
                y,
                f"{label}  {loss[-1]:.1f}%",
                ha="left",
                va="center",
                color=color,
                fontsize=7.8,
            )


def figure(ultra: list[Meter], train: Array, test: Array, m: int) -> None:
    mpl.rcParams.update(
        {
            "pdf.fonttype": 42,
            "ps.fonttype": 42,
            "font.family": "DejaVu Sans",
            "font.size": 8.0,
            "text.color": CHARCOAL,
            "axes.labelcolor": CHARCOAL,
            "axes.titlesize": 9.0,
            "axes.titleweight": "bold",
            "axes.labelsize": 8.2,
            "xtick.labelsize": 7.5,
            "ytick.labelsize": 7.5,
            "xtick.color": CHARCOAL,
            "ytick.color": CHARCOAL,
        }
    )
    fig: Figure = Figure(figsize=(7.0, 2.18))
    meter_plot(axis(fig, 0.72, 2.52), ultra)
    decision_plot(axis(fig, 4.14, 2.78), train, test, m)
    fig.savefig(FIGURES / "field.pdf", metadata={"CreationDate": None, "ModDate": None})


def main() -> None:
    parser: argparse.ArgumentParser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--refresh-probes",
        action="store_true",
        help="Re-extract the numerical account input from the dated public logs.",
    )
    args: argparse.Namespace = parser.parse_args()
    DATA.mkdir(parents=True, exist_ok=True)
    FIGURES.mkdir(parents=True, exist_ok=True)
    if args.refresh_probes:
        refresh()
    ultra: list[Meter] = account_study()
    issue_cycles()
    data: Replay = issue_data()
    train, test = forward(data)
    route_table(data, train, test)
    stability(data)
    terminal_check()
    figure(ultra, train, test, data.single_count)


if __name__ == "__main__":
    main()
