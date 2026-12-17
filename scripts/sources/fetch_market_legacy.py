# /// script
# requires-python = ">=3.14"
# dependencies = ["pyarrow==26.0.1", "pyyaml==6.0.5", "harbor-framework-client==0.11.0"]
# ///
"""Rebuild historical work/cost pairs; save only aggregate measurements.

Run with uv run scripts/sources/fetch_market_legacy.py. See docs/sources/market-legacy.md
for task units, historical vs reconstructed prices and CC BY attribution.
"""

from __future__ import annotations

import csv
import hashlib
import json
import re
import tomllib
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict, dataclass, fields
from math import isclose, isfinite
from pathlib import Path
from statistics import fmean
from typing import Any
from urllib.request import urlopen

import pyarrow.parquet as pq
import yaml
from fetch_benchmarks import CACHE as SPRING_CACHE
from fetch_benchmarks import DATASET, RELEASE, SUITE, shards
from fetch_leaderboards import Record
from harbor_client import HarborAPIClient

ROOT: Path = Path(__file__).resolve().parents[2]
CACHE: Path = ROOT / ".temp/market-legacy"
OUTPUT: Path = ROOT / "data/market/legacy"
AIDER: str = "https://raw.githubusercontent.com/Aider-AI/aider/cb6a152e5ee27fbc77ac499d5e628ccd74a5fa2a/aider/website/_data/"
BENCH: str = "https://raw.githubusercontent.com/SWE-bench/swe-bench.github.io/193160a463a435d05cf44a1fa9dc5eac832113c3/data/leaderboards.json"
CARDS: str = "https://raw.githubusercontent.com/sst/models.dev/2e25bad01c845ead97c6a3404e19a0c2403a940e/providers/"
NEBIUS: str = f"https://huggingface.co/{DATASET}/tree/{RELEASE}/data/"
JULY: str = "multilingual_2026_07"
type Raw = dict[str, Any]
type Trial = dict[str, Any]
type Groups = dict[str, list[Trial]]

# Normalize only matched releases; preview labels and proprietary route
# suffixes survive unless the submission tags identify the exact snapshot.
ALIASES: dict[str, str] = {
    "Claude Opus 3": "Claude 3 Opus",
    "Claude Haiku 3": "Claude 3 Haiku",
    "Claude Haiku 3.5": "Claude 3.5 Haiku",
    "Claude Sonnet 3.5 20240620": "Claude 3.5 Sonnet (June '24)",
    "Claude Sonnet 3.5 20241022": "Claude 3.5 Sonnet (Oct '24)",
    "Claude Sonnet 3.7": "Claude 3.7 Sonnet",
    "Claude Opus 4": "Claude 4 Opus",
    "Claude Sonnet 4": "Claude 4 Sonnet",
    "GPT-4o 2024-08-06": "GPT-4o (Aug '24)",
    "GPT-4o 2024-11-20": "GPT-4o (Nov '24)",
    "GPT-4o Mini 2024-07-18": "GPT-4o Mini",
    "ChatGPT-4o Latest (2025-02-15)": "GPT-4o (ChatGPT)",
    "o1-mini 2024-09-12": "o1-mini",
    "Gemini 2.5 Pro Preview 05-06": "Gemini 2.5 Pro Preview (May' 25)",
    "Gemini 2.5 Flash Preview 04-17": "Gemini 2.5 Flash Preview",
    "DeepSeek R1": "DeepSeek R1 (Jan '25)",
    "DeepSeek R1 0528": "DeepSeek R1 0528 (May '25)",
    "DeepSeek V3 1226": "DeepSeek V3 (Dec '24)",
    "Qwen3-Coder 480B/A35B Instruct": "Qwen3 Coder 480B A35B Instruct",
    "Qwen3.5 35B-A3B": "Qwen3.5 35B A3B",
    "Llama 4 Maverick Instruct": "Llama 4 Maverick",
    "Llama 4 Scout Instruct": "Llama 4 Scout",
    "Mistral Large (2411)": "Mistral Large 2 (Nov '24)",
    "MiniMax M2.5": "MiniMax-M2.5",
    "MiniMax M2": "MiniMax-M2",
}


@dataclass(frozen=True)
class Coverage:
    panel: str
    raw_model: str
    source_id: str
    state: str
    note: str
    source_url: str


@dataclass(frozen=True)
class Source:
    file: str
    url: str
    sha256: str


@dataclass(frozen=True)
class Panel:
    panel: str
    label: str
    tasks: int
    repeats: int
    metric: str
    source_url: str
    notes: str


def fetch(url: str, file: Path, digest: str = "") -> Path:
    def valid() -> bool:
        if not file.exists():
            return False
        with file.open("rb") as stream:
            return (
                not digest
                or hashlib.file_digest(stream, "sha256").hexdigest() == digest
            )

    if not valid():
        with urlopen(url, timeout=120) as conn:
            body: bytes = conn.read()
        if digest and hashlib.sha256(body).hexdigest() != digest:
            raise ValueError(f"{url}: changed LFS digest")
        file.write_bytes(body)
    return file


class Ledger:
    def __init__(self) -> None:
        self.observations: list[Record] = []
        self.unpriced: list[Record] = []
        self.panels: dict[str, Panel] = {}
        self.audit: list[Coverage] = []
        self.sources: dict[str, Source] = {}
        self.keys: set[tuple[str, str, str]] = set()

    def remember(self, file: Path, url: str) -> Path:
        if url not in self.sources:
            with file.open("rb") as stream:
                digest: str = hashlib.file_digest(stream, "sha256").hexdigest()
            self.sources[url] = Source(file.name, url, digest)
        return file

    def register(
        self, key: str, label: str, count: int, repeats: int, url: str, notes: str
    ) -> None:
        self.panels[key] = Panel(key, label, count, repeats, "pass_at_1", url, notes)

    def add(self, r: Record, raw: str, note: str, kind: str = "observed") -> None:
        key: tuple[str, str, str] = (r.panel, r.model, r.effort)
        # A published zero with complete token evidence can support a new
        # rate-card transfer, never an infinite historical capacity claim.
        unpriced: bool = r.api_usd == 0 and r.read_m is not None
        if key in self.keys or not (
            0 <= r.reward <= 1 and isfinite(r.api_usd) and (r.api_usd > 0 or unpriced)
        ):
            raise ValueError(f"Bad or repeated market row: {r}")
        self.keys.add(key)
        if unpriced:
            self.unpriced.append(r)
            kind = "tokens_only"
        else:
            self.observations.append(r)
        self.audit.append(
            Coverage(
                r.panel, raw, r.observation_id, kind, note, r.detail_url or r.source_url
            )
        )

    def publish(self) -> None:
        OUTPUT.mkdir(parents=True, exist_ok=True)
        for label, rows in [
            (
                "legacy",
                sorted(self.observations, key=lambda r: (r.panel, r.model, r.effort)),
            ),
            (
                "legacy_unpriced",
                sorted(self.unpriced, key=lambda r: (r.panel, r.model, r.effort)),
            ),
            (
                "legacy_coverage",
                sorted(self.audit, key=lambda r: (r.panel, r.raw_model, r.source_id)),
            ),
            ("legacy_panels", sorted(self.panels.values(), key=lambda p: p.panel)),
            (
                "legacy_sources",
                sorted(self.sources.values(), key=lambda item: item.file),
            ),
        ]:
            path: Path = OUTPUT / (label + ".csv")
            with path.open("w", encoding="utf-8", newline="") as stream:
                writer: csv.DictWriter = csv.DictWriter(
                    stream, [f.name for f in fields(rows[0])], lineterminator="\n"
                )
                writer.writeheader()
                for row in rows:
                    values: Raw = asdict(row)
                    if label == "legacy_unpriced":
                        values["api_usd"] = None
                    writer.writerow(values)
        print(len(self.observations), Counter(r.panel for r in self.observations))
        print(len(self.audit), Counter(r.state for r in self.audit))


def official(ledger: Ledger) -> None:
    with (ROOT / "data/observations/leaderboards.csv").open(
        encoding="utf-8-sig", newline=""
    ) as stream:
        retained: set[str] = {
            r["observation_id"]
            for r in csv.DictReader(stream)
            if r["panel"] == "native"
        }
    for label, package, release, version, tasks, k in [
        ("native20", "terminal-bench/terminal-bench-2", "2-0", "2.0", 89, 5),
        ("native21", "terminal-bench/terminal-bench-2-1", "main", "2.1", 89, 5),
        ("native30", "terminal-bench/terminal-bench", "3-0-0", "3.0", 74, 5),
        ("native40", "terminal-bench/terminal-bench", "4-0-0", "4.0", 66, 5),
        ("native", "terminal-bench/terminal-bench", "4-1-0", "4.1", 66, 5),
        (
            "native_science",
            "terminal-bench-science/terminal-bench-science",
            "v0-1-eval",
            "Science 0.1",
            70,
            3,
        ),
    ]:
        file: Path = CACHE / f"harbor-{package.split('/')[-1]}-{release}.json"
        url: str = (
            f"https://www.tbench.ai/?version={version}&efforts=all"
            if label != "native_science"
            else "https://hub.harborframework.com/orgs/terminal-bench-science/datasets/terminal-bench-science/10/leaderboard"
        )
        if not file.exists():
            client: HarborAPIClient = HarborAPIClient(token=lambda: None)
            body: list[Raw] = [
                r.model_dump(mode="json")
                for r in client.leaderboards.list_rows(
                    package=package, name=release, page_size="200"
                )
            ]
            file.write_text(json.dumps(body, ensure_ascii=False), encoding="utf-8")
        if label != "native20":
            desc: str = "Official historical board; one run, per-submission harness. Same-named tasks in different releases can have different verifiers."
            ledger.register(label, "Terminal-Bench " + version, tasks, k, url, desc)
        if label == "native21":
            ledger.register(
                "native21_terminus",
                "Terminal-Bench 2.1 · Terminus 2",
                tasks,
                k,
                url,
                "Only the common Terminus 2 harness.",
            )
        ledger.remember(file, url)
        for raw in json.loads(file.read_bytes()):
            meta: Raw = raw["metadata"]
            m: Raw = raw["metrics"]
            name: str = (
                meta["model_display"]
                if isinstance(meta["model_display"], str)
                else meta["model_display"]["label"]
            )
            if raw["id"] in retained:
                ledger.audit.append(
                    Coverage(
                        label,
                        name,
                        raw["id"],
                        "existing",
                        "Already in the base catalog.",
                        url,
                    )
                )
                continue
            if not m.get("total_cost_usd") and m.get("cached_input_tokens") is None:
                ledger.audit.append(
                    Coverage(
                        label,
                        name,
                        raw["id"],
                        "missing_cost",
                        "Positive total cost unavailable on this board.",
                        url,
                    )
                )
                continue
            # TB 2.1 / Opus 4.7 has 447 metric trials and 445 linked
            # trajectories. Costs and success rates both use the former.
            n: int = m.get("n_trials") or m.get("tasks") or raw["n_trials"]
            if n != tasks * k and raw["id"] != "fdb8393b-5b29-4645-b784-84f52cf31722":
                raise ValueError(f"{label} changed trial count: {raw['id']}")
            probability: float = m["accuracy"] / 100
            successes: int | None = m.get("successes", m.get("passes"))
            if successes is not None:
                if not isclose(successes / n, probability, abs_tol=0.000051):
                    raise ValueError(f"{label}: inconsistent success count")
                probability = successes / n
            model: str = (
                "Claude " + name
                if name.startswith(("Opus ", "Fable ", "Sonnet ", "Haiku "))
                else name
            )
            model = model.replace("GLM ", "GLM-")
            agent: str = meta["agent_display"]["label"]
            target: str = (
                "native21_terminus"
                if label == "native21" and agent == "Terminus 2"
                else label
            )
            kwargs: Raw = {}
            if (
                m.get("output_tokens") is not None
                and m.get("cached_input_tokens") is not None
            ):
                total: int = m["total_tokens"] - m["output_tokens"]
                read: int = m["cached_input_tokens"]
                if not 0 <= read <= total or m["uncached_input_tokens"] not in (
                    total,
                    total - read,
                ):
                    raise ValueError(raw["id"])
                kwargs.update(
                    fresh_m=(total - read) / n / 1e6,
                    read_m=read / n / 1e6,
                    output_m=m["output_tokens"] / n / 1e6,
                )
            for i in range(2, k + 1):
                key: str = f"pass_at_{i}"
                if key in m:
                    kwargs[key] = m[key]
            if m.get("accuracy_ci95_half_width") is not None:
                kwargs["reported_ci95_half"] = m["accuracy_ci95_half_width"] / 100
            result: Record = Record(
                target,
                model,
                meta.get("reasoning_effort") or "unspecified",
                agent,
                "pass_at_1",
                probability,
                m["total_cost_usd"] / n,
                tasks,
                k,
                url,
                raw["id"],
                agent_seconds=m.get("avg_trial_duration_sec"),
                **kwargs,
            )
            comment: str = (
                f"{raw['leaderboard_id']} / {meta.get('date', 'undated')}; {n} trials"
            )
            if m.get("reward_hacks"):
                comment += f"; upstream reward_hacks={m['reward_hacks']}"
            if not raw["n_trials"]:
                comment += (
                    "; denominator from published tasks, source trial links absent"
                )
            ledger.add(result, name, comment)


def swe(ledger: Ledger) -> None:
    source: Path = ledger.remember(fetch(BENCH, CACHE / "official-swe.json"), BENCH)
    data: Raw = json.loads(source.read_bytes())
    for board in data["leaderboards"]:
        title: str = board["name"]
        if title not in ("Verified", "Multilingual"):
            continue
        tasks: int = 500 if title == "Verified" else 300
        url: str = "https://www.swebench.com/" + title.lower() + ".html"
        for row in board["results"]:
            if row["agent"] != "mini-SWE-agent":
                continue
            agent: str = row["mini-swe-agent_version"]
            base: str = (
                "swe_verified_v" + agent.split(".")[0]
                if title == "Verified"
                else "swe_multilingual"
            )
            if not row.get("cost"):
                ledger.audit.append(
                    Coverage(
                        base,
                        row["name"],
                        row["folder"],
                        "missing_cost",
                        "No positive charge.",
                        BENCH,
                    )
                )
                continue
            ledger.register(
                base,
                "SWE-bench " + title + " · mini-SWE-agent v" + agent.split(".")[0],
                tasks,
                1,
                url,
                "Official bash-only scoreboard. The exact mini-SWE-agent build is retained per row.",
            )
            name: str = row["model_display"]
            model: str = re.sub(r"Claude ([0-9.]+) (\w+)", r"Claude \2 \1", name)
            model = (
                re.sub(r"^(GPT|GLM) ", r"\1-", model)
                .replace(" mini", " Mini")
                .replace(" nano", " Nano")
            )
            if model == "Gemini 2.5 Pro" and "2025-05-06" in row["name"]:
                model = "Gemini 2.5 Pro Preview 05-06"
            if model == "Gemini 2.5 Flash" and "2025-04-17" in row["name"]:
                model = "Gemini 2.5 Flash Preview 04-17"
            if model == "GPT-4o" and "2024-11-20" in row["name"]:
                model = "GPT-4o 2024-11-20"
            details: Raw = row.get("per_instance_details") or {}
            probability: float = row["resolved"] / 100
            priced_tasks: int = len(details) or tasks
            if not isclose(
                row["cost"] / priced_tasks, row["instance_cost"], abs_tol=1e-8
            ):
                raise ValueError(row["folder"])
            note: str = f"{row['date']}; aggregate published rate and instance cost"
            if details:
                detail_pass: int = sum(int(x["resolved"]) for x in details.values())
                if len(details) != tasks or not isclose(
                    detail_pass / tasks, probability, abs_tol=0.00051
                ):
                    note += f"; inconsistent detail fields ({detail_pass}/{len(details)}); follow official aggregate"
            else:
                note += "; aggregate only"
            if "Model: gemini-3-flash-preview" in row["tags"]:
                model = "Gemini 3 Flash Preview"
            if "Model: gemini-3-pro-preview" in row["tags"]:
                model = "Gemini 3 Pro Preview"
            ledger.add(
                Record(
                    base,
                    ALIASES.get(model, model),
                    row["reasoning_effort"] or "unspecified",
                    "mini-SWE-agent " + agent,
                    "pass_at_1",
                    probability,
                    row["instance_cost"],
                    priced_tasks,
                    1,
                    url,
                    row["folder"],
                    detail_url=BENCH,
                ),
                row["name"],
                note,
            )


AIDER_NAMES: dict[str, str] = {
    "claude-3-opus-20240229": "Claude Opus 3",
    "claude-3-haiku-20240307": "Claude Haiku 3",
    "claude-3.5-sonnet-20240620": "Claude Sonnet 3.5 20240620",
    "claude-3-5-sonnet-20241022": "Claude Sonnet 3.5 20241022",
    "claude-3-5-haiku-20241022": "Claude Haiku 3.5",
    "claude-3-7-sonnet-20250219": "Claude Sonnet 3.7",
    "claude-sonnet-4-20250514": "Claude Sonnet 4",
    "claude-opus-4-20250514": "Claude Opus 4",
    "claude-3.5-sonnet": "Claude Sonnet 3.5",
    "claude-3-5-sonnet": "Claude Sonnet 3.5",
    "DeepSeek Coder V2 0724 (deprecated)": "DeepSeek Coder V2 0724",
    "DeepSeek V2.5": "DeepSeek Chat V2.5",
    "DeepSeek-V2.5-1210": "DeepSeek V2.5 1210",
    "DeepSeek-V3.2-Exp": "DeepSeek V3.2 Exp",
    "DeepSeek Chat V3 (prev)": "DeepSeek V3 1226",
    "DeepSeek V3 (0324)": "DeepSeek V3 0324",
    "DeepSeek R1 (0528)": "DeepSeek R1 0528",
    "gemini-2.5-flash-preview-04-17": "Gemini 2.5 Flash Preview 04-17",
    "gemini-2.5-flash-preview-05-20": "Gemini 2.5 Flash Preview 05-20",
    "gemini-2.5-pro-preview-06-05": "Gemini 2.5 Pro Preview 06-05",
    "gemini-1.5-pro-002": "Gemini 1.5 Pro 002",
    "gemini-1.5-flash-002 (0924)": "Gemini 1.5 Flash 002",
    "openrouter/qwen/qwen-2.5-coder-32b-instruct": "Qwen2.5-Coder 32B Instruct",
    "openai/chatgpt-4o-latest": "ChatGPT-4o Latest 2024-10",
    "llama3-70b-8192": "Llama 3 70B 8192",
    "grok-4": "Grok 4",
    "o1-2024-12-17": "o1 2024-12-17",
    "o1-mini-2024-09-12": "o1-mini 2024-09-12",
    "gpt-4.1": "GPT-4.1",
    "gpt-4.1-mini": "GPT-4.1 Mini",
    "gpt-4.1-nano": "GPT-4.1 Nano",
    "gpt-4.5-preview": "GPT-4.5 Preview",
    "gpt-4-turbo-2024-04-09": "GPT-4 Turbo 2024-04-09",
    "gpt-4o-mini-2024-07-18": "GPT-4o Mini 2024-07-18",
    "gpt-4o-mini": "GPT-4o Mini",
    "gpt-4o": "GPT-4o",
    "gpt-5": "GPT-5",
    "command-r-plus": "Command R+",
    "deepseek": "DeepSeek Chat 2024-09",
}


def aider_name(name: str) -> str:
    if name in AIDER_NAMES:
        return AIDER_NAMES[name]
    if name.startswith("gpt-4o-20"):
        return "GPT-4o " + name[len("gpt-4o-") :]
    if name.startswith("gpt-3.5-turbo-"):
        return "GPT-3.5 Turbo " + name[len("gpt-3.5-turbo-") :]
    return name.replace("gpt-4-", "GPT-4 ").replace(
        "chatgpt-4o-latest", "ChatGPT-4o Latest"
    )


def parse_aider(row: Raw) -> tuple[str, str]:
    name: str = row["model"]
    split: re.Match[str] | None = re.search(
        r" \((low|medium|high|no think\w*|\d+k think[^)]*|default\w*|default think|Reasoner|Chat)\)$",
        name,
    )
    effort: str = "unspecified"
    if split:
        name = name[: split.start()]
        effort = split[1].lower().split()[0]
        if effort == "no":
            effort = "none"
    if name.startswith("Qwen3 235B A22B"):
        effort = "none" if "no_think" in name else "thinking"
        name = "Qwen3 235B A22B"
    if name.endswith((" (whole)", " (diff)", " (udiff)")):
        name = name.rsplit(" (", 1)[0]
    if row["edit_format"] == "architect":
        if " + " in name:
            name = name.split(" + ")[0]
        return aider_name(name.removesuffix(" (high)")) + " + " + aider_name(
            row["editor_model"]
        ), row.get("editor_edit_format", "editor")
    return aider_name(name), effort


def aider(ledger: Ledger) -> None:
    files: dict[str, str] = {
        "polyglot_leaderboard": "aider",
        "edit_leaderboard": "aider_edit",
        "refactor_leaderboard": "aider_refactor",
        "qwen3_leaderboard": "aider",
        "o1_results": "aider_edit",
        "o1_polyglot_leaderboard": "aider",
        "architect": "aider_edit",
        "r1_architect": "aider",
    }
    urls: dict[str, str] = {
        "aider": "https://aider.chat/docs/leaderboards/",
        "aider_edit": "https://aider.chat/docs/leaderboards/edit.html",
        "aider_refactor": "https://aider.chat/docs/leaderboards/refactor.html",
    }
    for panel, label, size in (
        ("aider", "Polyglot", 225),
        ("aider_edit", "Python Edit", 133),
        ("aider_refactor", "Refactor", 89),
    ):
        protocol: str = (
            "Single refactoring task."
            if size == 89
            else "One complete exercise, including corrective feedback and a second attempt when applicable."
        )
        ledger.register(
            panel,
            "Aider " + label,
            size,
            1,
            urls[panel],
            protocol + " Use the cases in each report for the cost denominator.",
        )
        if size != 89:
            ledger.register(
                panel + "_duo",
                "Aider " + label + " · Architect",
                size,
                1,
                urls[panel],
                protocol + " Joint charge for architect and editor.",
            )
    seen: set[str] = set()
    for file, base in files.items():
        url: str = AIDER + file + ".yml"
        source: Path = ledger.remember(
            fetch(url, CACHE / ("aider-" + file + ".yml")), url
        )
        raw_rows: list[Raw] = yaml.safe_load(source.read_bytes())
        for row in raw_rows:
            name: str = row["model"]
            key: str = row["dirname"]
            if key in seen:
                continue
            seen.add(key)
            target: str = base + ("_duo" if row["edit_format"] == "architect" else "")
            count: int = row["test_cases"]
            expected: int = ledger.panels[target].tasks
            if (not row.get("total_cost")) or count > expected or count < expected - 2:
                reason: str = (
                    "missing_cost" if not row.get("total_cost") else "different_grid"
                )
                ledger.audit.append(
                    Coverage(
                        target,
                        name,
                        key,
                        reason,
                        f"Published {count} of {expected} cases; cost={row.get('total_cost')}",
                        url,
                    )
                )
                continue
            model, effort = parse_aider(row)
            model = ALIASES.get(model, model)
            # Alternate article examples sometimes repeat a configuration or
            # change the editing protocol. Keep distinct protocols identifiable.
            if (target, model, effort) in ledger.keys:
                if file == "o1_polyglot_leaderboard":
                    ledger.audit.append(
                        Coverage(
                            target,
                            name,
                            key,
                            "superseded",
                            "Same protocol already on the main leaderboard.",
                            url,
                        )
                    )
                    continue
                effort = "format-" + row["edit_format"]
            if (target, model, effort) in ledger.keys:
                effort = effort + "-" + str(row["date"])
            step: int = 1 if base == "aider_refactor" else 2
            score: float = row[f"pass_rate_{step}"] / 100
            passes: int = row.get(f"pass_num_{step}", round(score * count))
            observed: float = passes / count if passes <= count else score
            if abs(observed - score) > 0.011:
                raise ValueError(f"{name} has inconsistent rate and count")
            rec: Record = Record(
                target,
                model,
                effort,
                "Aider " + row["edit_format"],
                "pass_at_1",
                observed,
                row["total_cost"] / count,
                count,
                1,
                urls[base],
                key,
                agent_seconds=row["seconds_per_case"],
                detail_url=url,
            )
            ledger.add(
                rec,
                name,
                f"Cases {count}/{expected}; after try {step}; reported rate={score:.5g}; {passes} passed; total USD={row['total_cost']}; {row['command']}",
            )


MODEL_NAMES: dict[str, str] = {
    "claude-opus-4.6": "Claude Opus 4.6",
    "claude-opus-4.7": "Claude Opus 4.7",
    "claude-opus-4.8": "Claude Opus 4.8",
    "claude-opus-5": "Claude Opus 5",
    "claude-sonnet-4.6": "Claude Sonnet 4.6",
    "claude-fable-5": "Claude Fable 5",
    "claude-sonnet-5": "Claude Sonnet 5",
    "glm-4.7": "GLM-4.7",
    "glm-5.2": "GLM-5.2",
    "mimo-v2.5-pro": "MiMo V2.5 Pro",
    "minimax-m3": "MiniMax M3",
    "grok-4.5": "Grok 4.5",
    "gpt-5.5": "GPT-5.5",
    "gpt-5.6-sol": "GPT-5.6 Sol",
    "gpt-5.6-luna": "GPT-5.6 Luna",
    "deepseek-v3.2": "DeepSeek V3.2",
    "deepseek-v4-pro": "DeepSeek V4 Pro",
    "deepseek-v4-flash": "DeepSeek V4 Flash",
    "gemma-4-31b-it": "Gemma 4 31B IT",
    "qwen3.5-397b-a17b": "Qwen3.5 397B-A17B",
    "qwen3.6-27b": "Qwen3.6 27B",
    "qwen3.6-35b-a3b": "Qwen3.6 35B-A3B",
    "qwen3.5-35b-a3b": "Qwen3.5 35B-A3B",
    "laguna-m.1": "Laguna M.1",
}
PROVIDERS: dict[str, str] = {
    "gpt": "openai",
    "glm": "zai",
    "minimax": "minimax",
    "mimo": "xiaomi",
    "claude": "anthropic",
    "grok": "xai",
    "deepseek": "deepseek",
    "laguna": "openrouter",
    "qwen": "alibaba",
}


def price_source(model: str, ledger: Ledger) -> tuple[str, float, float, float]:
    prefix: str = next(p for p in PROVIDERS if model.startswith(p))
    alias: str = {"minimax-m3": "MiniMax-M3", "laguna-m.1": "poolside/laguna-m.1"}.get(
        model, model
    )
    url: str = CARDS + PROVIDERS[prefix] + "/models/" + alias + ".toml"
    local: Path = CACHE / (PROVIDERS[prefix] + "_" + alias.replace("/", "_") + ".toml")
    prices: Raw = tomllib.loads(
        ledger.remember(fetch(url, local), url).read_text(encoding="utf-8")
    )["cost"]
    return (
        url,
        prices["input"],
        prices.get("cache_read", prices["input"]),
        prices["output"],
    )


def load_nebius(suite: str) -> Groups:
    if suite == SUITE:
        paths: list[Path] = shards()
    else:

        def pull(entry: Raw) -> Path:
            url: str = (
                f"https://huggingface.co/{DATASET}/resolve/{RELEASE}/" + entry["path"]
            )
            return fetch(url, CACHE / Path(entry["path"]).name, entry["lfs"]["oid"])

        manifest: str = (
            f"https://huggingface.co/api/{DATASET}/tree/{RELEASE}/data/{suite}"
        )
        table: list[Raw] = json.loads(fetch(manifest, CACHE / "swe.json").read_bytes())
        with ThreadPoolExecutor(max_workers=4) as pool:
            paths = list(pool.map(pull, table))
    groups: Groups = defaultdict(list)
    columns: list[str] = [
        "agent_config_id",
        "canonical_model",
        "scaffold",
        "reasoning_effort",
        "instance_id",
        "run_index",
        "resolved",
        "trajectory",
    ]
    for path in paths:
        parquet: pq.ParquetFile = pq.ParquetFile(path)
        for batch in parquet.iter_batches(columns=columns, batch_size=64):
            for row in batch.to_pylist():
                trajectory: Raw = json.loads(row.pop("trajectory"))
                result: Raw = trajectory["evaluation"]
                if (
                    row["resolved"] not in (0, 1)
                    or result["resolved"] != row["resolved"]
                    or not result["evaluation_matches_selected"]
                ):
                    raise ValueError(f"{row['agent_config_id']}: ambiguous outcome")
                row.update(trajectory["usage"])
                groups[row["agent_config_id"]].append(row)
    return groups


def complete_issues(trials: list[Trial], k: int) -> set[str]:
    return {
        key
        for key, n in Counter(t["instance_id"] for t in trials if t["cost_usd"]).items()
        if n == k
    }


def summarize(trials: list[Trial], field: str) -> float:
    # Average within each issue before averaging issues: several spring
    # configurations lack up to four repeats, yet cover all 110 issues.
    by_issue: defaultdict[str, list[float]] = defaultdict(list)
    for t in trials:
        by_issue[t["instance_id"]].append(t[field])
    return fmean(fmean(v) for v in by_issue.values())


def nebius(ledger: Ledger, suite: str) -> None:
    rows: Groups = load_nebius(suite)
    spring: bool = suite == SUITE
    # Each manifest binds every Parquet shard by its LFS SHA-256. The
    # refresh path verifies all 46 shards before opening their records.
    manifest: Path = (
        SPRING_CACHE / f"{RELEASE}-{SUITE}.json" if spring else CACHE / "swe.json"
    )
    ledger.remember(
        manifest, f"https://huggingface.co/api/{DATASET}/tree/{RELEASE}/data/{suite}"
    )
    base: str = "rebench" if spring else "rebench_july"
    url: str = NEBIUS + suite
    coverage: int = 110 if spring else 111
    if sum(map(len, rows.values())) != (18468 if spring else 8880):
        raise ValueError("Unexpected trajectory count")
    keep48: set[str] = (
        set.intersection(
            *(
                complete_issues(rr, 2)
                for key, rr in rows.items()
                if key.startswith("claude-code-cli/claude-opus-4-8/")
            )
        )
        if spring
        else set()
    )
    for key, all_trials in rows.items():
        first: Trial = all_trials[0]
        agent: str = first["scaffold"]
        raw_model: str = first["canonical_model"]
        effort: str = first["reasoning_effort"] or "unspecified"
        if agent == "cursor":
            ledger.audit.append(
                Coverage(
                    base,
                    raw_model,
                    key,
                    "missing_cost",
                    "Null USD; unsupported cache accounting.",
                    url,
                )
            )
            continue
        if agent == "swelike-py" and raw_model in (
            "gpt-5.4",
            "gpt-5.5",
            "gemini-3.1-pro-preview",
            "gemini-3.5-flash",
            "glm-5.1",
            "kimi-k2.6",
            "minimax-m3",
        ):
            ledger.audit.append(
                Coverage(
                    base,
                    raw_model,
                    key,
                    "existing",
                    "Already in the base catalog.",
                    url,
                )
            )
            continue
        panel: str = base
        if not agent.startswith("swelike"):
            panel += "_" + agent.replace("-code", "")
            if raw_model == "claude-opus-4.7":
                panel += "47"
        model: str = ALIASES.get(MODEL_NAMES[raw_model], MODEL_NAMES[raw_model])
        k: int = 2 if key.startswith("claude-code-cli/claude-opus-4-8/") else 5
        trials: list[Trial] = all_trials
        if (
            len({(x["instance_id"], x["run_index"]) for x in trials}) != len(trials)
            or len({x["instance_id"] for x in trials}) != coverage
        ):
            raise ValueError(key)
        # Exact configuration IDs disambiguate null effort metadata. A name
        # component is a protocol tag, not proof of the vendor's setting.
        if key == "swelike-py/claude-opus-4-8-xhigh-tools-2026":
            effort = "config-xhigh"
        if key == "swelike-py/ds-v4-pro-or":
            effort = "config-or"
        if key == "swelike-py/glm-52":
            effort = "config-glm52"
        if agent == "claude-code" or raw_model == "glm-4.7":
            usable: set[str] = keep48 if k == 2 else complete_issues(trials, k)
            trials = [x for x in trials if x["instance_id"] in usable]
            if raw_model == "glm-4.7":
                panel += "_glm47"
        n: int = len({t["instance_id"] for t in trials})
        if not n:
            raise ValueError(key)
        label: str = (
            (
                "SWE-rebench Python Spring 2026"
                if spring
                else "SWE-rebench Multilingual July 2026"
            )
            + " · "
            + agent
        )
        ledger.register(
            panel,
            label,
            n,
            k,
            url,
            "Official issue-level mean over available canonical runs; token-based reconstructions carry the repriced: prefix.",
        )
        kwargs: Raw = {}
        if agent in ("swelike", "swelike-py", "codex"):
            for t in trials:
                v: Raw = t["tokens"]
                if (
                    v["input"] < v["cached_input"]
                    or v["input"] + v["output"] != v["total"]
                ):
                    raise ValueError(f"{key}: token classes")
                t.update(
                    fresh_m=(v["input"] - v["cached_input"]) / 1e6,
                    read_m=v["cached_input"] / 1e6,
                    output_m=v["output"] / 1e6,
                )
            kwargs.update(
                {
                    name: summarize(trials, name)
                    for name in ("fresh_m", "read_m", "output_m")
                }
            )
        note: str = (
            f"{suite}; {len(trials)} of {k * coverage} planned records; {n} issues"
        )
        sid: str = suite + "/" + key
        kind: str = "observed"
        if any(t["cost_usd"] for t in trials):
            if not all(t["cost_usd"] for t in trials):
                raise ValueError(f"{key}: partially observed price")
            cost: float = summarize(trials, "cost_usd")
        else:
            tariff, fresh, read, out = price_source(raw_model, ledger)
            kwargs.update(
                price_in=fresh, price_read=read, price_out=out, detail_url=tariff
            )
            cost = (
                kwargs["fresh_m"] * fresh
                + kwargs["read_m"] * read
                + kwargs["output_m"] * out
            )
            note += "; standard 2026-07-25 price proxy from published token totals"
            if fresh == read:
                note += "; no cache discount in this tariff"
            kind = "reconstructed"
            sid = "repriced:" + sid
        rec: Record = Record(
            panel,
            model,
            effort,
            agent,
            "pass_at_1",
            summarize(trials, "resolved"),
            cost,
            n,
            k,
            url,
            sid,
            agent_seconds=summarize(trials, "wall_time_seconds")
            if all(t["wall_time_seconds"] for t in trials)
            else None,
            **kwargs,
        )
        ledger.add(rec, raw_model, note, kind)


def main() -> None:
    CACHE.mkdir(parents=True, exist_ok=True)
    ledger: Ledger = Ledger()
    official(ledger)
    swe(ledger)
    aider(ledger)
    for suite in (SUITE, JULY):
        nebius(ledger, suite)
    ledger.publish()


if __name__ == "__main__":
    main()
