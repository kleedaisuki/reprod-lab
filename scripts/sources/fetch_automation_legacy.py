"""Reproduce the separate AutomationBench 1.0.6 archive and 6.2 usage reports."""

from __future__ import annotations

import csv
import hashlib
import json
import re
from pathlib import Path
from typing import Any
from urllib.request import urlopen

from fetch_automation import ROOT, SHA256, SOURCE

BASE: str = SOURCE.rsplit("/", 1)[0]
HOME: str = "https://zapier.com/benchmarks"
TASKS: int = 657
PANEL: str = "automation_legacy"
REPORTS: dict[str, tuple[str, str, float]] = {
    "GPT-6.2 Sol": (
        "iyGs0UD-P3YLGWFx9knlLmCSctGOV9qRivPvsCP3z0E.BWpO98CX.mjs",
        "766e230df9292a88220352eeb594d922004dd1355ccb4b0c53a5186ada1429cd",
        2,
    ),
    "GPT-6.2 Astra": (
        "hVD8_zNk7uPvcq3fSqcNeKmek1ymTZnR1QpMK7VSC80.pjWGOV1F.mjs",
        "ced8494a3a3fe087d2d726a6b8ebcddf42663becf3304713093932d84fa325ba",
        8,
    ),
}
NAMES: dict[str, str] = {
    "Gemini 3.1 Pro (preview)": "Gemini 3.1 Pro Preview",
    "Gemini 3.5 Flash Lite": "Gemini 3.5 Flash-Lite",
    "GLM 5.2": "GLM-5.2",
    "GLM 5.1": "GLM-5.1",
    "Claude Fable 5.0": "Claude Fable 5",
    "Minimax M3": "MiniMax M3",
    "Minimax M2.7": "MiniMax M2.7",
    "Qwen 3.6+": "Qwen3.6 Plus",
    "Qwen 3.7+": "Qwen3.7 Plus",
    "GPT-OSS 120B": "gpt-oss-120b",
    "DeepSeek V4 Flash": "DeepSeek V4 Flash [Fireworks]",
    "Gemma 4 31B": "Gemma 4 31B [dedicated]",
}
type Record = dict[str, Any]


def _asset(url: str, digest: str) -> str:
    with urlopen(url, timeout=45) as stream:
        raw: bytes = stream.read()
    if hashlib.sha256(raw).hexdigest() != digest:
        raise ValueError(f"{url}: asset version changed")
    return raw.decode("utf-8")


def _name(raw: str) -> tuple[str, str]:
    label: str = raw.removesuffix("§")
    if " (" not in label:
        return NAMES.get(label, label), "unspecified"
    model, _, setting = label.rpartition(" (")
    if setting.startswith("default fallbacks, "):
        model += " [default fallbacks]"
        setting = setting.removeprefix("default fallbacks, ")
    return NAMES.get(model, model), setting.removesuffix(")").lower().replace(" ", "_")


def _report(model: str) -> dict[str, Record]:
    name, digest, base = REPORTS[model]
    text: str = _asset(f"{BASE}/{name}", digest)
    passed: dict[str, int] = {
        k: int(n)
        for k, n in re.findall(r"effort:`(\w+)`,passed:(\d+),total:657,", text)
    }
    costs: dict[str, float] = {
        k: float(n)
        for k, n in re.findall(r"effort:`(\w+)`,perTask:([0-9.]+),perPassedTask:", text)
    }
    tokens: list[tuple[str, str, str, str, str]] = re.findall(
        r"effort:`(\w+)`,input:(\d+),cachedInput:(\d+),cacheWrites:(\d+),output:(\d+),",
        text,
    )
    records: dict[str, Record] = {}
    for effort, x, r, w, o in tokens:
        fresh: int = int(x) - int(r) - int(w)
        # Input includes both read and write traffic. Output includes reasoning.
        total: float = (fresh + 1.25 * int(w) + 0.05 * int(r) + 5 * int(o)) * base / 1e6
        if fresh < 0 or abs(total - costs[effort]) > 0.00005:
            raise ValueError(f"{model} {effort}: inconsistent cost {total}")
        records[effort] = {
            "fresh_m": fresh / 1e6,
            "write_m": int(w) / 1e6,
            "read_m": int(r) / 1e6,
            "output_m": int(o) / 1e6,
            "price_in": base,
            "price_read": base * 0.05,
            "price_out": 5 * base,
            "api_usd": costs[effort],
            "reward": passed[effort] / TASKS,
            "source_url": f"{HOME}/gpt6_2-{model.split()[-1].lower()}-report",
            "detail_url": f"{BASE}/{name}",
        }
    if len(records) != 5:
        raise ValueError(f"{model}: expected five detailed settings")
    return records


def main() -> None:
    script: str = _asset(SOURCE, SHA256)
    content: str = script.split("Ge=`1.0.6`,Ke=657,qe=", 1)[1]
    archive: list[list[Any]] = json.JSONDecoder().raw_decode(content.replace("`", '"'))[
        0
    ]
    detail: dict[str, dict[str, Record]] = {model: _report(model) for model in REPORTS}
    ledger: list[Record] = []
    audit: list[Record] = []
    for rank, label, percent, price in archive:
        model, effort = _name(label)
        rate: str = percent.removesuffix("%")
        wins: int = round(float(rate) * TASKS / 100)
        places: int = len(rate.split(".")[1])
        if abs(100 * wins / TASKS - float(rate)) > 0.5 * 10 ** (-places):
            raise ValueError(f"{label}: score contradicts {TASKS} tasks")
        dollars: float = float(price.strip("$*†‡"))
        key: str = f"zapier-1.0.6-{rank:03d}"
        mixed: bool = "with Opus 5 Fallback" in label
        audit.append(
            {
                "observation_id": key,
                "published_label": label,
                "passed": wins,
                "published_cost": price,
                "source_url": SOURCE,
                "status": "missing fallback charges"
                if mixed
                else "report"
                if model in detail
                else "archive",
            }
        )
        # The explicit fallback row charges Fable alone but credits the rescued
        # tasks to both. Preserve it in the audit instead of assigning free usage.
        if mixed:
            continue
        row: Record = {
            "panel": PANEL,
            "model": model,
            "effort": effort,
            "harness": "Zapier",
            "metric": "pass_at_1",
            "reward": wins / TASKS,
            "tasks": TASKS,
            "repeats": 1,
            "api_usd": dollars,
            "observation_id": key,
            "source_url": HOME,
            "detail_url": SOURCE,
        }
        if model in detail:
            full: Record = detail[model][effort]
            if (
                full["reward"] != row["reward"]
                or abs(full["api_usd"] - dollars) > 0.005
            ):
                raise ValueError(f"{model} {effort}: report and archive differ")
            row.update(full)
        ledger.append(row)
    if (
        len(archive) != 151
        or len({(r["model"], r["effort"]) for r in ledger}) != 150
        or len(ledger) != 150
    ):
        raise ValueError("Unexpected archive grid")
    with (ROOT / "data/observations/leaderboards.csv").open(
        encoding="utf-8-sig"
    ) as src:
        header: list[str] = next(csv.reader(src))
    for filename, columns, data in (
        ("automation_legacy", header, ledger),
        ("automation_legacy_audit", list(audit[0]), audit),
    ):
        dest: Path = ROOT / f"data/market/automation/{filename}.csv"
        dest.parent.mkdir(parents=True, exist_ok=True)
        with dest.open("w", encoding="utf-8", newline="") as out:
            writer: csv.DictWriter[str] = csv.DictWriter(
                out, columns, lineterminator="\n"
            )
            writer.writeheader()
            writer.writerows(data)


if __name__ == "__main__":
    main()
