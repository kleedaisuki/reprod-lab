"""Replay distinct SWE-rebench issues, preserving within-issue dependence."""

import csv
import json
from collections.abc import Iterator, Sequence
from dataclasses import dataclass
from pathlib import Path

import numpy as np
from numpy.random import Generator, default_rng
from numpy.typing import NDArray

from reprod_lab.frontier import Mix, Point, best_mix

type Matrix = NDArray[np.float64]
type Row = dict[str, int | str | float]


# The source uses different numbers of repeats and different harnesses.
# Analyze them separately; neither panel is a contemporaneous plan ranking.
@dataclass(frozen=True)
class Panel:
    model: str
    efforts: tuple[str, ...]
    repositories: tuple[str, ...]
    # effort, issue, run, (resolved, dollars, seconds)
    trials: Matrix
    # Post-attempt signal visible to a client, unlike the hidden grading suite.
    abnormal_exit: NDArray[np.bool_]
    source_retry: NDArray[np.bool_]

    @classmethod
    def read(
        cls, path: Path, model: str, scaffold: str, efforts: tuple[str, ...]
    ) -> Panel:
        rows: list[dict[str, str]]
        with path.open(encoding="utf-8", newline="") as stream:
            rows = [
                row
                for row in csv.DictReader(stream)
                if row["suite"] == "python_spring2026"
                and row["scaffold"] == scaffold
                and row["model"] == model
                and row["complete_cost_panel"] == "1"
            ]
        tasks: dict[str, str] = dict(sorted((r["task_id"], r["repo"]) for r in rows))
        runs: list[int] = sorted({int(r["trial"]) for r in rows})
        table: dict[tuple[str, str, int], tuple[int, float, float]] = {
            (r["effort"], r["task_id"], int(r["trial"])): (
                int(r["success"]),
                float(r["cost_usd"]),
                float(r["duration_s"]),
            )
            for r in rows
        }
        if not tasks or len(runs) < 2 or len(table) != len(rows):
            raise ValueError(
                f"{path}: expected unique repeated observations of {model}"
            )
        values: Matrix = np.array(
            [
                [[table[e, issue, trial] for trial in runs] for issue in tasks]
                for e in efforts
            ]
        )
        exits: dict[tuple[str, int], str] = {
            (r["task_id"], int(r["trial"])): r["exit_status"]
            for r in rows
            if r["effort"] == efforts[0]
        }
        retried: set[str] = {
            r["task_id"] for r in rows if r["source_retry_number"] not in ("", "0")
        }
        return cls(
            model,
            efforts,
            tuple(tasks.values()),
            values,
            np.array(
                [
                    [exits[key, run] not in ("submit", "completed") for run in runs]
                    for key in tasks
                ]
            ),
            np.array([key in retried for key in tasks]),
        )


def _per_issue(first: Matrix, second: Matrix, *, same: bool) -> Matrix:
    """Average over legal ordered pairs of independent recorded attempts."""
    i: NDArray[np.intp]
    j: NDArray[np.intp]
    i, j = np.indices((first.shape[1], second.shape[1]))
    if same:
        i, j = i[i != j], j[i != j]
    a: Matrix = first[:, i.ravel()]
    b: Matrix = second[:, j.ravel()]
    return (a + (1 - a[:, :, :1]) * b).mean(axis=1)


def _policies(panel: Panel) -> dict[str, Matrix]:
    # Each row keeps the same issue identity across every single or cascade.
    policies: dict[str, Matrix] = {
        e: panel.trials[i].mean(axis=1) for i, e in enumerate(panel.efforts)
    }
    for i, a in enumerate(panel.efforts):
        for j, b in enumerate(panel.efforts):
            if j >= i:
                policies[f"{a}>{b}"] = _per_issue(
                    panel.trials[i], panel.trials[j], same=i == j
                )
    return policies


def _cluster_weights(panel: Panel, rng: Generator) -> Matrix:
    # Sample repositories, not rollouts. Keep their entire issue cohorts and
    # renormalize so the estimand still weights issues rather than repos.
    repos: NDArray[np.str_]
    cluster: NDArray[np.intp]
    repos, cluster = np.unique(panel.repositories, return_inverse=True)
    n: int = len(repos)
    counts: Matrix = rng.multinomial(n, np.full(n, 1 / n), 4096)[:, cluster].astype(
        float
    )
    return counts / counts.sum(axis=1, keepdims=True)


def _summary(
    panel: Panel, policies: dict[str, Matrix], rng: Generator
) -> Iterator[Row]:
    weights: Matrix = _cluster_weights(panel, rng)
    estimates: dict[str, Matrix] = {k: weights @ v for k, v in policies.items()}
    top: Matrix = estimates[panel.efforts[-1]]
    for name, result in policies.items():
        p, cost, seconds = result.mean(axis=0)
        first, _, second = name.partition(">")
        pa, ca, _ = policies[first].mean(axis=0)
        draws: Matrix = estimates[name]
        clean: Matrix = result[~panel.source_retry]
        row: Row = {
            "model": panel.model,
            "policy": name,
            "issues": len(result),
            "pass_rate": p,
            "usd": cost,
            "agent_minutes": seconds / 60,
            "checks": 2 - pa if second else 1,
            "passed_per_usd": p / cost,
            "source_clean_issues": len(clean),
            "source_clean_pass": clean[:, 0].mean(),
            "source_clean_usd": clean[:, 1].mean(),
            "naive_pass": "",
            "naive_usd": "",
            "rescue": "",
            "retries_to_match_xhigh": "",
            "naive_gap_lo": "",
            "naive_gap_hi": "",
        }
        intervals: dict[str, Matrix] = {
            "pass": draws[:, 0],
            "pass_minus_xhigh": draws[:, 0] - top[:, 0],
            "usd_minus_xhigh": draws[:, 1] - top[:, 1],
            "rate_vs_xhigh": (draws[:, 0] / draws[:, 1]) / (top[:, 0] / top[:, 1]),
        }
        if second:
            pb, cb, _ = policies[second].mean(axis=0)
            a: Matrix = estimates[first][:, 0]
            b: Matrix = estimates[second][:, 0]
            target: float = float(policies[panel.efforts[-1]][:, 0].mean())
            row.update(
                naive_pass=pa + (1 - pa) * pb,
                naive_usd=ca + (1 - pa) * cb,
                rescue=(p - pa) / (1 - pa),
                retries_to_match_xhigh=max(0, target - pa) / (p - pa) if p > pa else "",
            )
            intervals["naive_gap"] = a + (1 - a) * b - draws[:, 0]
        for key, dist in intervals.items():
            row[key + "_lo"], row[key + "_hi"] = np.quantile(dist, [0.025, 0.975])
        yield row


def _points(policies: dict[str, Matrix], sample: NDArray[np.bool_]) -> list[Point]:
    return [
        Point(label, float(p), float(c))
        for label, obs in policies.items()
        for p, c, _ in [obs[sample].mean(axis=0)]
    ]


def _gates(panel: Panel, policies: dict[str, Matrix]) -> Iterator[Row]:
    """Substitute the second output whenever the gate fires, including false alarms."""
    a, b = panel.efforts[0], panel.efforts[-1]
    first: Matrix = panel.trials[0]
    second: Matrix = policies[b][:, None, :]
    pa, ca, _ = policies[a].mean(axis=0)
    ph, _, th = policies[b].mean(axis=0)
    pe, _, te = policies[f"{a}>{b}"].mean(axis=0)
    # Serial agent + review time break-even, independent of the money constraint.
    breakpoint: float = (pe * th - ph * te) / (ph * (2 - pa) - pe) / 60
    gates: dict[str, Matrix] = {
        "status_only": panel.abnormal_exit.astype(float),
        "detect_50_false_10": np.where(first[:, :, 0] == 0, 0.50, 0.10),
        "detect_80_false_10": np.where(first[:, :, 0] == 0, 0.80, 0.10),
        "perfect": 1 - first[:, :, 0],
    }
    for label, trigger in gates.items():
        recovery: float = float(trigger[first[:, :, 0] == 0].mean())
        false: float = float(trigger[first[:, :, 0] == 1].mean())
        yield {
            "model": panel.model,
            "gate": label,
            "detect_failure": recovery,
            "retry_valid": false,
            "pass_rate": (
                (1 - trigger) * first[:, :, 0] + trigger * second[:, :, 0]
            ).mean(),
            "usd": ca + (trigger * second[:, :, 1]).mean(),
            "checks": 1 + trigger.mean(),
            "min_detect_at_uniform_errors": (ph - pa + false * (pe - ph)) / (pe - pa),
            "serial_review_break_even_min": breakpoint if label == "perfect" else "",
        }


def _families(
    panel: Panel, policies: dict[str, Matrix]
) -> Iterator[tuple[str, dict[str, Matrix]]]:
    yield "one_attempt", {e: policies[e] for e in panel.efforts}
    yield "allow_retry", policies


def _mixes(panel: Panel, policies: dict[str, Matrix], rng: Generator) -> Iterator[Row]:
    # Grouped holdout: all observations of a repository stay on one side.
    repos: NDArray[np.str_] = np.unique(panel.repositories)
    splits: list[NDArray[np.bool_]] = [
        np.isin(panel.repositories, fold)
        for _ in range(20)
        for fold in np.array_split(rng.permutation(repos), 5)
    ]
    for name, candidates in _families(panel, policies):
        full: list[Point] = _points(candidates, np.ones(len(panel.repositories), bool))
        for q in (0.55, 0.60, 0.65):
            fitted: Mix | None = best_mix(full, q)
            heldout: Matrix = np.zeros(3)
            fallback: int = 0
            for test in splits:
                train: list[Point] = _points(candidates, ~test)
                mix: Mix | None = best_mix(train, q)
                if mix is None:
                    fallback += 1
                    # Preserve every test issue, even if training misses target.
                    mix = best_mix(train, max(t.p for t in train))
                    assert mix is not None
                for policy, share in mix.shares.items():
                    heldout += share * candidates[policy][test].sum(axis=0)
            heldout /= 20 * len(panel.repositories)
            yield {
                "model": panel.model,
                "candidates": name,
                "floor": q,
                "task_mix": json.dumps(
                    {k: round(v, 8) for k, v in fitted.shares.items()}, sort_keys=True
                )
                if fitted
                else "",
                "pass_rate": fitted.p if fitted else "",
                "usd": fitted.cost if fitted else "",
                "passed_per_usd": fitted.p / fitted.cost if fitted else "",
                "fallback_fraction": fallback / len(splits),
                "heldout_pass": heldout[0],
                "heldout_usd": heldout[1],
                "heldout_passed_per_usd": heldout[0] / heldout[1],
            }


def _queue(first: Matrix, retry: Matrix, order: str) -> Matrix:
    """Attempts in execution order; a zero row means a retry was unnecessary."""
    followup: Matrix = (1 - first[:, :, :1]) * retry
    if order == "immediate":
        return np.stack((first, followup), axis=2).reshape(len(first), -1, 2)
    if order == "cheap_first":
        priority: NDArray[np.intp] = np.argsort(first[:, :, 1], axis=1, stable=True)
        followup = np.take_along_axis(followup, priority[:, :, None], axis=1)
    elif order != "fifo":
        raise ValueError(order)
    return np.concatenate((first, followup), axis=1)


def _delivered(
    queue: Matrix, budget: float, demand: int
) -> Iterator[tuple[int, Matrix]]:
    """No credit for the first interrupted run; no clairvoyant skipping."""
    spend: Matrix = queue[:, :, 1]
    paid: NDArray[np.bool_] = np.cumsum(spend, axis=1) <= budget
    wins: Matrix = queue[:, :, 0] * paid
    if demand > 10:
        reviewed: NDArray[np.bool_] = np.cumsum(spend > 0, axis=1) <= 20
        yield 20, (wins * reviewed).sum(axis=1)
    yield 2 * demand, wins.sum(axis=1)


def _draw_mix(
    mix: Mix, draws: dict[str, Matrix], repeats: dict[str, Matrix], rank: Matrix
) -> Matrix:
    """Blind ticket-level assignment followed by immediate gated retry, if allowed."""
    first: Matrix = np.empty((*rank.shape, 2))
    retry: Matrix = np.zeros_like(first)
    upper: float = 0
    for i, (policy, share) in enumerate(mix.shares.items()):
        lower: float = upper
        upper = upper + share if i + 1 < len(mix.shares) else 1.0
        assigned: NDArray[np.bool_] = (rank >= lower) & (rank < upper)
        a, _, b = policy.partition(">")
        first[assigned] = draws[a][assigned]
        if b:
            retry[assigned] = (repeats if a == b else draws)[b][assigned]
    return _queue(first, retry, "immediate")


def _schedules(
    base: str,
    top: str,
    first: Matrix,
    high: Matrix,
    again: Matrix,
    mixtures: dict[str, Matrix],
    demand: int,
) -> Iterator[tuple[str, Matrix]]:
    one: Matrix = first[:, :demand]
    yield base, one
    yield top, high[:, :demand]
    for name, tickets in mixtures.items():
        yield name, tickets[:, : 2 * demand]
    for second, other in [(base, again), (top, high)]:
        for order in ("immediate", "fifo", "cheap_first"):
            yield f"{base}>{second}:{order}", _queue(one, other[:, :demand], order)


def _weeks(panel: Panel, policies: dict[str, Matrix], rng: Generator) -> Iterator[Row]:
    n: int = 16_384
    base: str = panel.efforts[0]
    top: str = panel.efforts[-1]
    budget: float = float(20 * policies[base][:, 1].mean())
    issues: int = len(panel.repositories)
    reps: int = panel.trials.shape[2]
    # Common workload/order for all policies; distinct issues within a week.
    ids: NDArray[np.intp] = rng.permuted(
        np.broadcast_to(np.arange(issues), (n, issues)), axis=1
    )[:, :40]
    a: NDArray[np.intp] = rng.integers(reps, size=ids.shape)
    b: NDArray[np.intp] = (a + rng.integers(1, reps, size=ids.shape)) % reps
    h: NDArray[np.intp] = rng.integers(reps, size=ids.shape)
    first: Matrix = panel.trials[0, ids, a, :2]
    again: Matrix = panel.trials[0, ids, b, :2]
    high: Matrix = panel.trials[-1, ids, h, :2]
    draws: dict[str, Matrix] = {base: first, top: high}
    run_ids: dict[str, NDArray[np.intp]] = {base: a, top: h}
    repeats: dict[str, Matrix] = {base: again}
    rank: Matrix = rng.random(ids.shape)
    mixtures: dict[str, Matrix] = {}
    for name, candidates in _families(panel, policies):
        mix: Mix | None = best_mix(_points(candidates, np.ones(issues, bool)), 0.6)
        if mix is None:
            continue
        for label in mix.shares:
            left, _, right = label.partition(">")
            for effort in (left, right):
                if effort and effort not in draws:
                    pos: int = panel.efforts.index(effort)
                    run_ids[effort] = rng.integers(reps, size=ids.shape)
                    draws[effort] = panel.trials[pos, ids, run_ids[effort], :2]
            if left == right and left not in repeats:
                fresh: NDArray[np.intp] = (
                    run_ids[left] + rng.integers(1, reps, size=ids.shape)
                ) % reps
                repeats[left] = panel.trials[panel.efforts.index(left), ids, fresh, :2]
        mixtures[f"mix_60:{name}"] = _draw_mix(mix, draws, repeats, rank)
    for demand in (10, 15, 20, 40):
        for name, queue in _schedules(base, top, first, high, again, mixtures, demand):
            for limit, wins in _delivered(queue, budget, demand):
                p10, p50, p90 = np.quantile(
                    wins, [0.1, 0.5, 0.9], method="inverted_cdf"
                )
                yield {
                    "model": panel.model,
                    "budget_usd": budget,
                    "demand": demand,
                    "checks": limit,
                    "policy": name,
                    "weeks": n,
                    "delivered": wins.mean(),
                    "p10": p10,
                    "p50": p50,
                    "p90": p90,
                    "mc_se": wins.std(ddof=1) / np.sqrt(n),
                    "fraction_filled": wins.mean() / demand,
                    "p_fill_60": (wins >= 0.6 * demand).mean(),
                }


def _write(path: Path, records: Sequence[Row]) -> None:
    with path.open("w", encoding="utf-8", newline="") as stream:
        writer: csv.DictWriter[str] = csv.DictWriter(
            stream, list(records[0]), lineterminator="\n"
        )
        writer.writeheader()
        for row in records:
            writer.writerow(
                {k: round(v, 8) if isinstance(v, float) else v for k, v in row.items()}
            )


def run(data_path: Path, output_dir: Path, *, seed: int = 117) -> None:
    """Export paired historical baselines and finite-week replays from trials.csv."""
    panels: tuple[Panel, Panel] = (
        Panel.read(data_path, "gpt-5.5", "swelike-py", ("medium", "xhigh")),
        Panel.read(
            data_path,
            "claude-opus-4.8",
            "claude-code",
            ("low", "medium", "high", "xhigh"),
        ),
    )
    output_dir.mkdir(parents=True, exist_ok=True)
    rng: Generator = default_rng(seed)
    for name, experiment in [
        ("policies", _summary),
        ("mixtures", _mixes),
        ("weeks", _weeks),
    ]:
        rows: list[Row] = []
        for panel in panels:
            rows.extend(experiment(panel, _policies(panel), rng.spawn(1)[0]))
        _write(output_dir / f"{name}.csv", rows)
    _write(
        output_dir / "gates.csv",
        [row for panel in panels for row in _gates(panel, _policies(panel))],
    )
