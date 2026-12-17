# /// script
# requires-python = ">=3.14"
# dependencies = ["pyarrow==26.0.1"]
# ///
"""Extract matched outcome/usage panels from the pinned CC BY 4.0 Nebius release.

Run with `uv run scripts/sources/fetch_benchmarks.py`. See docs/sources/benchmark-evidence.md
for attribution, configuration selection and the scope of reported costs.
"""

import csv
import hashlib
import json
import math
import shutil
import time
from collections import defaultdict
from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from dataclasses import astuple, dataclass, fields
from pathlib import Path
from typing import Any
from urllib.request import urlopen

import pyarrow.parquet as pq

ROOT: Path = Path(__file__).resolve().parents[2]
CACHE: Path = ROOT / ".temp" / "benchmarks"
OUTPUT: Path = ROOT / "data" / "benchmarks" / "trials.csv"
RELEASE: str = "ed7fa382d5a6bbdd1524a0fde184f76fc88982e8"
DATASET: str = "datasets/nebius/SWE-rebench-leaderboard-trajectories"
SUITE: str = "python_spring2026"
EFFORTS: tuple[str, ...] = ("low", "medium", "high", "xhigh")

# One public agent sweep, plus common-scaffold comparators on the same issues.
# Keep the two Opus configurations with null reasoning_effort distinct by ID.
CONFIGS: tuple[str, ...] = (
    *(f"claude-code-cli/claude-opus-4-8/effort-{effort}" for effort in EFFORTS),
    "swelike-py/gpt-55-2026-04-23-medium-tools-2026",
    "swelike-py/gpt-55-2026-04-23-xhigh-tools-2026",
    "swelike-py/gpt-54-2026-03-05-medium-tools-2026",
    "swelike-py/claude-opus-4-8-tools-2026",
    "swelike-py/claude-opus-4-8-xhigh-tools-2026",
    "swelike-py/claude-sonnet-4-6-tools-2026",
    "swelike-py/gemini-3-5-flash-tools",
    "swelike-py/gemini-31-pro-preview-tools",
    "swelike-py/glm-51-tools-no-demo",
    "swelike-py/kimi-k26-tools-no-demo",
    "swelike-py/minimax-m3-tools-2026",
)


@dataclass(frozen=True, slots=True)
class Trial:
    benchmark: str
    model: str
    effort: str
    task_id: str
    trial: int
    success: int
    cost_usd: float | None
    suite: str
    duration_s: float | None
    scaffold: str
    repo: str
    task_month: str
    agent_config_id: str
    reported_input_tokens: int | None
    cached_input_tokens: int | None
    output_tokens: int | None
    exit_status: str
    source_retry_number: int | None
    cli_version: str | None


def fetch(entry: dict[str, Any]) -> Path:
    remote: str = entry["path"]
    path: Path = CACHE / Path(remote).name
    digest: str = entry["lfs"]["oid"]

    def verified(file: Path) -> bool:
        with file.open("rb") as stream:
            return hashlib.file_digest(stream, "sha256").hexdigest() == digest

    if path.exists() and verified(path):
        return path
    url: str = f"https://huggingface.co/{DATASET}/resolve/{RELEASE}/{remote}"
    temp: Path = path.with_suffix(".part")
    for attempt in range(3):
        try:
            with urlopen(url, timeout=120) as response, temp.open("wb") as file:
                shutil.copyfileobj(response, file, length=1 << 20)
            if not verified(temp):
                raise OSError("SHA-256 disagrees with the pinned LFS object")
            return temp.replace(path)
        except OSError as error:
            if attempt == 2:
                raise RuntimeError(f"Unable to fetch {url}") from error
            time.sleep(2**attempt)
    raise AssertionError("unreachable")


def shards() -> list[Path]:
    CACHE.mkdir(parents=True, exist_ok=True)
    manifest: Path = CACHE / f"{RELEASE}-{SUITE}.json"
    if not manifest.exists():
        url: str = f"https://huggingface.co/api/{DATASET}/tree/{RELEASE}/data/{SUITE}"
        with urlopen(url, timeout=60) as response:
            manifest.write_bytes(response.read())
    entries: list[dict[str, Any]] = json.loads(manifest.read_bytes())
    if len(entries) != 37:
        raise ValueError(f"Expected 37 shards at {RELEASE}, got {len(entries)}")
    with ThreadPoolExecutor(max_workers=4) as pool:
        return list(pool.map(fetch, entries))


def trials(path: Path) -> Iterator[Trial]:
    parquet: pq.ParquetFile = pq.ParquetFile(path)
    columns: list[str] = [c for c in parquet.schema.names if c != "model_patch"]
    for batch in parquet.iter_batches(columns=columns, batch_size=32):
        for index, config in enumerate(batch.column("agent_config_id").to_pylist()):
            if config not in CONFIGS:
                continue
            row: dict[str, Any] = batch.slice(index, 1).to_pylist()[0]
            trajectory: dict[str, Any] = json.loads(row["trajectory"])
            evaluation: dict[str, Any] = trajectory["evaluation"]
            if (
                not evaluation["evaluation_matches_selected"]
                or evaluation["resolved"] != row["resolved"]
                or row["resolved"] not in (0, 1)
            ):
                raise ValueError(f"Ambiguous outcome: {row['trajectory_id']}")
            usage: dict[str, Any] = trajectory["usage"]
            tokens: dict[str, Any] = usage["tokens"]
            invocation: dict[str, Any] = trajectory["events"][0]["invocation"]
            cost: float | None = usage["cost_usd"]
            if cost is not None and (not math.isfinite(cost) or cost <= 0):
                raise ValueError(f"Unexpected cost {cost}: {row['trajectory_id']}")
            yield Trial(
                "SWE-rebench",
                row["canonical_model"],
                row["reasoning_effort"] or "unspecified",
                row["instance_id"],
                row["run_index"],
                row["resolved"],
                cost,
                SUITE,
                usage["wall_time_seconds"],
                row["scaffold"],
                row["repo"],
                row["task_month"],
                config,
                tokens["input"],
                tokens["cached_input"],
                tokens["output"],
                row["exit_status"],
                trajectory["run"]["retry_number"],
                invocation.get("version"),
            )


def main() -> None:
    by_config: dict[str, list[Trial]] = defaultdict(list)
    missing: set[tuple[str, str, str]] = set()
    for path in shards():
        for row in trials(path):
            by_config[row.agent_config_id].append(row)
            if row.cost_usd is None:
                missing.add((row.scaffold, row.model, row.task_id))
    tasks: set[str] = {r.task_id for r in by_config[CONFIGS[0]]}
    if len(tasks) != 110:
        raise ValueError(f"Expected 110 shared issues, got {len(tasks)}")
    for config in CONFIGS:
        panel: list[Trial] = by_config[config]
        repeats: int = 2 if config.startswith("claude-code-cli/") else 5
        expected: set[tuple[str, int]] = {
            (task, i) for task in tasks for i in range(repeats)
        }
        if (
            len(panel) != len(expected)
            or {(r.task_id, r.trial) for r in panel} != expected
        ):
            raise ValueError(f"Incomplete or duplicated issue panel: {config}")
        print(
            f"{config}: {sum(r.success for r in panel)}/{len(panel)} resolved, "
            f"{sum(r.cost_usd is None for r in panel)} missing costs"
        )
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    with OUTPUT.open("w", newline="", encoding="utf-8") as file:
        writer: Any = csv.writer(file, lineterminator="\n")
        writer.writerow(
            [*(field.name for field in fields(Trial)), "complete_cost_panel"]
        )
        for config in CONFIGS:
            for row in sorted(by_config[config], key=lambda r: (r.task_id, r.trial)):
                complete: bool = (row.scaffold, row.model, row.task_id) not in missing
                writer.writerow((*astuple(row), int(complete)))


if __name__ == "__main__":
    main()
