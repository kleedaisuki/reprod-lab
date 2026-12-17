"""Extract only published workload weights, not benchmark task content."""

import csv
import json
import tomllib
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from time import sleep
from typing import Any
from urllib.request import urlopen

REPO: str = "harbor-framework/terminal-bench"
COMMIT: str = "4070d6cef56a7d20cb5dc98d5e10ada88a6b9440"  # v4.1.0
OUT: Path = Path(__file__).resolve().parents[2] / "data/observations/expert_hours.csv"


def fetch(url: str) -> bytes:
    for i in range(4):
        try:
            with urlopen(url, timeout=30) as response:
                return response.read()
        except OSError:
            if i == 3:
                raise
            sleep(2**i)
    raise AssertionError


def workload(task: str) -> tuple[str, str, float, str]:
    url: str = (
        f"https://raw.githubusercontent.com/{REPO}/{COMMIT}/tasks/{task}/task.toml"
    )
    info: dict[str, Any] = tomllib.loads(fetch(url).decode("utf-8-sig"))["metadata"]
    hours: float = float(info["expert_time_estimate_hours"])
    if hours <= 0:
        raise ValueError(f"{task}: {hours} hours")
    return task, info["category"], hours, url


def main() -> None:
    root: str = f"https://api.github.com/repos/{REPO}/contents/tasks?ref={COMMIT}"
    listing: list[dict[str, str]] = json.loads(fetch(root))
    ids: list[str] = sorted(d["name"] for d in listing if d["type"] == "dir")
    if len(set(ids)) != 66 or len(ids) != 66:
        raise ValueError("Check Terminal-Bench 4.1 release membership")
    with ThreadPoolExecutor(max_workers=8) as pool:
        entries: list[tuple[str, str, float, str]] = list(pool.map(workload, ids))
    OUT.parent.mkdir(exist_ok=True, parents=True)
    with OUT.open("w", encoding="utf-8", newline="") as stream:
        writer: Any = csv.writer(stream, lineterminator="\n")
        writer.writerow(["id", "category", "hours", "source"])
        writer.writerows(entries)
    print(f"{len(entries)} task estimates: {sum(item[2] for item in entries)} hours")


if __name__ == "__main__":
    main()
