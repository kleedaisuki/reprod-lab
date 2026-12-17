# /// script
# requires-python = ">=3.14"
# dependencies = ["harbor-framework-client==0.11.0"]
# ///
"""Read public result summaries only. Deliberately omit trajectories and task text."""

import csv
import json
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from math import comb
from pathlib import Path
from typing import Any
from urllib.request import urlopen

from harbor_client import HarborAPIClient
from harbor_client.errors import NotFoundError

ROOT: Path = Path(__file__).resolve().parents[2]
CACHE: Path = ROOT / ".temp/hours"
SUBS: Path = CACHE / "subs"
OBS: Path = ROOT / "data/observations"
REV: str = "71788847648a05b97493c29a954574376b6a968c"
type Row = dict[str, Any]


def manifests() -> list[Row]:
    SUBS.mkdir(exist_ok=True, parents=True)
    if len(list(SUBS.glob("*.json"))) != 81:
        url: str = f"https://api.github.com/repos/harbor-framework/terminal-bench/contents/leaderboard/submissions?ref={REV}"
        with urlopen(url, timeout=30) as resp:
            files: list[Row] = json.load(resp)
        for item in files:
            if item["name"].endswith(".json"):
                with urlopen(item["download_url"], timeout=30) as resp:
                    obj: Row = json.load(resp)
                obj.pop("source_filter", None)
                (SUBS / item["name"]).write_text(json.dumps(obj), encoding="utf-8")
    return [
        json.loads(p.read_text(encoding="utf-8")) for p in sorted(SUBS.glob("*.json"))
    ]


def fetch(key: str, selected: set[str] | None = None) -> Row:
    path: Path = CACHE / f"{key}.json"
    if path.exists():
        return json.loads(path.read_text(encoding="utf-8"))
    client: HarborAPIClient = HarborAPIClient(token=lambda: None)
    seen: Row = {}
    jobs: set[str] = set()
    try:
        if selected is None:
            selected = {
                str(x.trial_id)
                for x in client.leaderboards.list_trials(
                    key.removeprefix("original-"), page_size="500"
                )
            }
        if len(selected) != 330:
            raise ValueError(f"{key}: {len(selected)} linked trials")
        while selected - seen.keys():
            trial: str = min(selected - seen.keys())
            job: str = str(client.trials.get(trial).trial.job_id)
            if job in jobs:
                raise ValueError(f"{key}: missing trial {trial}")
            jobs.add(job)
            for entry in client.trials.list(
                job_id=job, page_size="500", attempts="all"
            ):
                if str(entry.id) not in selected:
                    continue
                a: Row = entry.model_dump()
                duration: float | None = None
                if a["finished_at"] and a["started_at"]:
                    duration = (
                        datetime.fromisoformat(a["finished_at"])
                        - datetime.fromisoformat(a["started_at"])
                    ).total_seconds()
                seen[str(entry.id)] = {
                    "id": a["task"]["name"].split("/")[-1],
                    "reward": (a["rewards"] or {}).get("reward"),
                    "error": a.get("error_type"),
                    "seconds": duration,
                    "usage": a.get("usage"),
                    "job_id": job,
                }
    finally:
        client.close()
    path.write_text(json.dumps(seen), encoding="utf-8")
    return seen


def historical() -> list[Row]:
    path: Path = CACHE / "board40.json"
    if not path.exists():
        client: HarborAPIClient = HarborAPIClient(token=lambda: None)
        try:
            data: list[Row] = [
                x.model_dump()
                for x in client.leaderboards.list_rows(
                    leaderboard_id="9f966760-00f1-424e-90f5-c964fb6f6091",
                    page_size="500",
                )
            ]
            path.write_text(json.dumps(data), encoding="utf-8")
        finally:
            client.close()
    return json.loads(path.read_text(encoding="utf-8"))


def old(sub: Row) -> Row:
    try:
        return fetch("original-" + sub["id"])
    except NotFoundError:
        print("Original unavailable:", sub["metadata"]["model_display"]["label"])
        return {}


def current(row: Row) -> Row:
    return fetch(row["observation_id"])


def signature(r: Row) -> tuple[Any, ...]:
    usage: Row = r.get("usage") or {}
    return (
        r["id"],
        usage.get("n_input_tokens"),
        usage.get("n_output_tokens"),
        usage.get("n_cache_read_input_tokens"),
    )


def publish(
    models: list[Row],
    observed: list[Row],
    original: list[Row],
    earlier: list[Row],
    submissions: list[Row],
) -> None:
    history: dict[int, tuple[Row, Row]] = {
        s["metrics"]["total_tokens"]: (s, t)
        for s, t in zip(original, earlier, strict=True)
    }
    disqualified: set[str] = {
        d["trial_id"] for s in submissions for d in s.get("disqualified_trials", [])
    }
    out: list[Row] = []
    audit: list[Row] = []
    with (OBS / "expert_hours.csv").open(encoding="utf-8") as file:
        universe: set[str] = {x["id"] for x in csv.DictReader(file)}
    for row, trials in zip(models, observed, strict=True):
        k: str = row["observation_id"]
        total: int = round(
            330e6 * sum(float(row[key]) for key in ("fresh_m", "read_m", "output_m"))
        )
        prior, old_data = history.get(total, ({}, {}))
        # This regrade's published 4.0 token total uses a different convention.
        # Its 330 per-trial fingerprints, however, match exactly.
        if row["model"] == "Gemini 3.1 Pro":
            prior, old_data = history[6780369084]
            if Counter(map(signature, trials.values())) != Counter(
                map(signature, old_data.values())
            ):
                raise ValueError(f"{k}: check 4.0 linkage")
        if prior and prior["metadata"]["model_display"]["label"] != row[
            "model"
        ].removeprefix("Claude "):
            raise ValueError(f"{k}: check model identity")
        # A regrade retains the exact (task, input, output, cached input) tuple.
        # Only recover a duration if this signature maps one to one.
        counts: Counter = Counter(signature(t) for t in trials.values())
        original_by_key: defaultdict[tuple[Any, ...], list[tuple[str, Row]]] = (
            defaultdict(list)
        )
        for tid, t in old_data.items():
            original_by_key[signature(t)].append((tid, t))
        block: list[Row] = []
        scores: Counter[str] = Counter()
        for tid, t in sorted(trials.items()):
            u: Row = t["usage"] or {}
            key: tuple[Any, ...] = signature(t)
            matches: list[tuple[str, Row]] = original_by_key[key]
            old_id: str = ""
            seconds: float | None = None
            kind: str = "regrade-unlinked"
            if not prior:
                seconds, kind = t["seconds"], "direct"
            elif key[1] and counts[key] == 1 and len(matches) == 1:
                old_id, orig = matches[0]
                seconds, kind = orig["seconds"], "original-token-match"
            score: int = int(
                (t["reward"] or 0) > 0
                and tid not in disqualified
                and old_id not in disqualified
            )
            scores[t["id"]] += score
            block.append(
                {
                    "observation_id": k,
                    "id": t["id"],
                    "trial_id": tid,
                    "reward": score,
                    "seconds": seconds,
                    "cost_usd": u.get("cost_usd"),
                    "input_tokens": u.get("n_input_tokens"),
                    "cache_read_tokens": u.get("n_cache_read_input_tokens"),
                    "cache_write_tokens": u.get("n_cache_write_input_tokens"),
                    "output_tokens": u.get("n_output_tokens"),
                    "reward_raw": t["reward"],
                    "error": t["error"],
                    "seconds_kind": kind,
                    "original_trial_id": old_id,
                }
            )
        if Counter(t["id"] for t in block) != Counter({task: 5 for task in universe}):
            raise ValueError(f"{k}: task IDs differ")
        passed: int = round(float(row["reward"]) * 330)
        matched: bool = passed == sum(scores.values()) and all(
            abs(
                1
                - sum(comb(5 - v, j) for v in scores.values()) / (66 * comb(5, j))
                - float(row[f"pass_at_{j}"])
            )
            < 0.000051
            for j in range(2, 6)
        )
        for t in block:
            t["matched"] = int(matched)
        out.extend(block)
        audit.append(
            {
                "observation_id": k,
                "model": row["model"],
                "effort": row["effort"],
                "matched": int(matched),
                "board_successes": passed,
                "trial_successes": sum(scores.values()),
                "original_seconds": prior["metrics"]["avg_trial_duration_sec"]
                if prior
                else row["agent_seconds"],
                "reported_seconds": row["agent_seconds"],
                "original_row_id": prior.get("id", ""),
                "linked_durations": sum(t["seconds"] is not None for t in block),
                "missing_usage": sum(t["input_tokens"] is None for t in block),
                "missing_rewards": sum(t["reward_raw"] is None for t in block),
            }
        )
    for name, records in (("native_audit", audit), ("native_trials", out)):
        with (OBS / f"{name}.csv").open("w", encoding="utf-8", newline="") as file:
            writer: csv.DictWriter = csv.DictWriter(
                file, fieldnames=list(records[0]), lineterminator="\n"
            )
            writer.writeheader()
            writer.writerows(records)
    print(len(out), "trials;", sum(r["matched"] for r in audit), "matched rows")


def main() -> None:
    submissions: list[Row] = manifests()
    original: list[Row] = historical()
    with (OBS / "leaderboards.csv").open(encoding="utf-8") as file:
        models: list[Row] = [r for r in csv.DictReader(file) if r["panel"] == "native"]
    with ThreadPoolExecutor(max_workers=5) as pool:
        observed: list[Row] = list(pool.map(current, models))
        earlier: list[Row] = list(pool.map(old, original))
    publish(models, observed, original, earlier, submissions)


if __name__ == "__main__":
    main()
