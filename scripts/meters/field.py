"""Reproduce the numeric field extracts; pinned sources, no account access.

Run from the repository root. First run downloads ~333 MB to .temp/field,
including two scrubbed release archives, read as data without extraction.
"""

import csv
import hashlib
import json
import re
import tarfile
from collections import defaultdict
from collections.abc import Iterator
from math import isclose
from pathlib import Path
from statistics import median
from typing import Any, BinaryIO
from urllib.request import urlopen

OUT: Path = Path(__file__).resolve().parents[2] / "data/field"
CACHE: Path = OUT.parents[1] / ".temp" / "field"
SB: str = "7cc2a1f9fd3433da6d94926f54d15f457ec61fc0"
SP: str = "caeb74c060f5c9523d101abc926b5a309f85d693"
type Row = dict[str, Any]


def fetch(name: str, url: str, digest: str = "") -> Path:
    path: Path = CACHE / name
    if not path.exists():
        with urlopen(url, timeout=120) as source:
            path.write_bytes(source.read())
    if digest:
        with path.open("rb") as stream:
            if hashlib.file_digest(stream, "sha256").hexdigest() != digest:
                raise ValueError(f"{name}: source changed at {url}")
    return path


def write(name: str, rows: list[Row]) -> None:
    with (OUT / name).open("w", newline="", encoding="utf-8") as file:
        writer: csv.DictWriter = csv.DictWriter(
            file, fieldnames=list(rows[0]), lineterminator="\n"
        )
        writer.writeheader()
        writer.writerows(rows)


def cycles() -> None:
    path: Path = fetch(
        "benchmark_data.json",
        f"https://raw.githubusercontent.com/data-john/SubscriptionBench/{SB}/site/data/benchmark_data.json",
        "90fec3683bdd1d0c4a227bb10b9f8a80f832eacaaf31217bd6ab142d16e29da0",
    )
    data: Row = json.loads(path.read_bytes())
    output: list[Row] = []
    for r in data["measured_cycles"]:
        pool: str = r["weekly_bucket"]
        days: int = 30 if pool == "codex-30d" else 7
        factor: float | None = {"3p-weekly": 2, "gemini-weekly": 3.5}.get(pool)
        burn: float = r["weekly_burn_pp"]
        n: int = r["attempted_valid"]
        s: int = r["resolved_valid"]
        cost: float = (
            r["uncached_input_tokens"] * r["aa_price_1m_in"]
            + r["output_tokens"] * r["aa_price_1m_out"]
            + r["cache_read_tokens"] * r["aa_price_1m_cache"]
        ) / 1e6
        assert r["cache_write_tokens"] == 0 and isclose(cost, r["api_cost_usd"])
        output.append(
            {
                "cycle_id": r["cycle_id"],
                "date": r["date"],
                "agent": r["agent"],
                "plan": data["pools"][pool]["subscription"].split(" (")[0],
                "pool": pool,
                "model_id": r["model_id"],
                "effort": r["effort"] or r["model_id"].rsplit("-", 1)[1],
                "attempted_valid": n,
                "resolved_valid": s,
                "burn_pp": burn,
                "period_days": days,
                "meter_basis": "5h_scaled_default"
                if factor
                else "period_meter_aggregate",
                "assumed_5h_per_pool": factor,
                "proxy_5h_pp": burn * factor if factor else None,
                "api_cost_usd": cost,
                "aa_index_cost_usd": r["aa_ii_cost_per_task"],
                "solves_per_pool": 100 * s / burn,
                "solves_per_7d_quota": 700 * s / (days * burn),
                "pp_per_valid": burn / n,
                "pp_per_solve": burn / s,
            }
        )
    write("cycles.csv", output)


def javascript() -> None:
    output: list[Row] = []
    for key, plan, digest in (
        (
            "sv",
            "pro",
            "89e166453e7dc7140b2e788b91258d620ea3d6033bd4440f4f21c13b9604a3ca",
        ),
        (
            "ultra",
            "ultra-5x",
            "afb6f77ffd26ea340d6507ec62ff2d173e35667f962cc95aa1700a182157a61a",
        ),
    ):
        url: str = (
            f"https://www.subvalue.app/data/google-ai-{plan}-quota-2026-11-19.csv"
        )
        with fetch(key + ".csv", url, digest).open(
            encoding="utf-8-sig", newline=""
        ) as file:
            rows: list[dict[str, str]] = list(csv.DictReader(file))

        def drop(r: dict[str, str]) -> float:
            return float(r["weekLeftBefore"]) - float(r["weekLeftAfter"])

        for model in sorted({r["model"] for r in rows if r["solved"]}):
            tasks: list[dict[str, str]] = [
                r for r in rows if r["solved"] and r["model"] == model
            ]
            assert all(r["thinkingLevel"] == "high" for r in tasks)
            burn: float = sum(map(drop, tasks))
            successes: int = sum(r["solved"] == "true" for r in tasks)
            sec: float = sum(float(r["seconds"]) for r in tasks)
            usd: float = sum(float(r["apiUsd"]) for r in tasks)
            implied: list[float] = [
                float(r["apiUsd"]) / drop(r)
                for r in rows
                if r["model"] == model and drop(r) > 0 and float(r["apiUsd"]) > 0
            ]
            output.append(
                {
                    "plan": plan,
                    "date": "2026-11-19",
                    "period_days": 7,
                    "meter_basis": "raw_week_deltas",
                    "model": model,
                    "effort": "high",
                    "starts": len(tasks),
                    "task_types": len({r["kind"] for r in tasks}),
                    "passes": successes,
                    "seconds": sec,
                    "api_cost_usd": usd,
                    "burn_pp": burn * 100,
                    "passes_per_quota": successes / burn,
                    "passes_per_40h": successes * 40 * 3600 / sec,
                    "median_week_usd_all_calls": median(implied),
                    "calls": len(implied),
                    "source": url,
                }
            )
    write("js.csv", output)


def members(path: Path, suffix: str) -> Iterator[tuple[str, bytes]]:
    with tarfile.open(path, "r|gz") as archive:
        for entry in archive:
            if entry.isfile() and entry.name.endswith(suffix):
                stream: BinaryIO | None = archive.extractfile(entry)
                assert stream is not None
                yield entry.name, stream.read()


def skill_placebo() -> None:
    source: Path = fetch(
        "source.tar.gz",
        f"https://codeload.github.com/simonether/skill-placebo/tar.gz/{SP}",
    )
    output: list[Row] = []
    for cohort, folder, suffix, digest in (
        (
            "codex-pilot",
            "pilot/codex",
            ".jsonl",
            "1fd55e264728cf603a711a64f913aa04e442b66dbef35538d955bbcb2b753300",
        ),
        (
            "claude-code-main",
            "main/claude-code",
            "claude-code.txt",
            "306ff51dff39426ec88ab0e2197ac7b6834769b2bb25ca952683cdf1b793443b",
        ),
    ):
        filename: str = f"skill-placebo-v1-{cohort}-agent-logs.tar.gz"
        log: Path = fetch(
            filename,
            f"https://github.com/simonether/skill-placebo/releases/download/v0.1.0/{filename}",
            digest,
        )
        usage: dict[str, list[float]] = defaultdict(list)
        windows: dict[int, list[float]] = defaultdict(list)
        resets: set[int] = set()
        for key, body in members(log, suffix):
            job: str = key.split("/agent/")[0].split("/", 1)[1]
            if cohort == "codex-pilot":
                for line in body.splitlines():
                    if b'"used_percent"' in line:
                        meter: Row = json.loads(line)["payload"]["rate_limits"]
                        usage[job].append(meter["secondary"]["used_percent"])
                        resets.add(meter["secondary"]["resets_at"])
                        windows[round(meter["primary"]["resets_at"] / 60)].append(
                            meter["primary"]["used_percent"]
                        )
            else:
                for tick, reset in re.findall(
                    rb'"seven_day":\{"utilization":([0-9.]+),"resetsAt":(\d+)', body
                ):
                    usage[job].append(round(100 * float(tick), 8))
                    resets.add(int(reset))
        print(
            cohort,
            len(usage),
            "reset epochs:",
            len(resets),
            "5h utilization ranges:",
            [(min(v), max(v)) for _, v in sorted(windows.items())],
        )
        for path, raw in members(source, "/result.json"):
            part: str = f"/results/{folder}/"
            if part not in path:
                continue
            job = path.split(part)[1].removesuffix("/result.json")
            r: Row = json.loads(raw)
            if not usage.get(job):
                continue
            group: str = job.split("/")[0]
            grade: bool = (
                bool((r["verifier_result"] or {}).get("rewards", {}).get("reward"))
                and not r["exception_info"]
            )
            output.append(
                {
                    "cohort": cohort,
                    "period_days": 7,
                    "meter_basis": "raw_account_levels_overlap",
                    "group": group,
                    "task": r["task_name"],
                    "started": r["started_at"],
                    "passed": int(grade) if group == "trials" else None,
                    "usd": (r["agent_result"] or {}).get("cost_usd"),
                    "weekly_min_pp": min(usage[job]),
                    "weekly_max_pp": max(usage[job]),
                    "ticks": len(usage[job]),
                }
            )
        sample: list[Row] = [
            r for r in output if r["cohort"] == cohort and r["group"] == "trials"
        ]
        print(
            cohort,
            len(sample),
            sum(r["passed"] for r in sample),
            sum(r["usd"] for r in sample),
        )
        assert len(sample) == (50 if cohort == "codex-pilot" else 450)
    write("overlapping_meters.csv", sorted(output, key=lambda r: r["started"]))


if __name__ == "__main__":
    CACHE.mkdir(exist_ok=True, parents=True)
    cycles()
    javascript()
    skill_placebo()
