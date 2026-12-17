"""Rebuild the tabular observations from public result pages, not task content.

Examples (from the checkout):
    uv run scripts/sources/fetch_leaderboards.py --cache .temp/downloads
    uv run scripts/sources/fetch_leaderboards.py --cache .temp/downloads --offline
Live pages change. The tracked CSV files, rather than a re-download, define
the 2026-12-17 experiment. This script stores scratch pages only in the cache.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import html
import json
import re
from collections import Counter
from collections.abc import Iterable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict, dataclass, fields
from math import isclose
from pathlib import Path
from typing import Any
from urllib.parse import urljoin
from urllib.request import urlopen

AA: str = "https://artificialanalysis.ai/"
TB: str = "https://www.tbench.ai/?efforts=all"
AGENTS: str = AA + "agents/coding-agents"
VALS: str = "https://www.vals.ai/benchmarks/terminal-bench-4-1"
VALS_LABELS: dict[str, str] = {
    "openai/gpt-6.3-astra": "GPT-6.3 Astra",
    "openai/gpt-6.2-astra": "GPT-6.2 Astra",
    "openai/gpt-6.2-sol": "GPT-6.2 Sol",
    "openai/gpt-6.1-sol": "GPT-6.1 Sol",
    "openai/gpt-6.1-terra": "GPT-6.1 Terra",
    "anthropic/claude-fable-5-2": "Claude Fable 5.2",
    "anthropic/claude-opus-5-5": "Claude Opus 5.5",
    "anthropic/claude-sonnet-5-5": "Claude Sonnet 5.5",
    "anthropic/claude-haiku-5-5": "Claude Haiku 5.5",
    "google/gemini-4-neon": "Gemini 4 Neon",
    "google/gemini-4-carbon": "Gemini 4 Carbon",
    "google/gemini-4-hydrogen": "Gemini 4 Hydrogen",
    "zai/glm-5.4": "GLM-5.4",
    "zai/glm-5.3-flash": "GLM-5.3-Flash",
    "kimi/kimi-k3.1-pro": "Kimi K3.1 Pro",
    "kimi/kimi-k3": "Kimi K3",
    "tencent/hy4": "Hy4",
    "tencent/hy4-flash": "Hy4 Flash",
    "minimax/MiniMax-M4": "MiniMax M4",
    "minimax/MiniMax-M3.1-flash": "MiniMax M3.1 Flash",
    "meta/muse-ember-1-1": "Muse Ember 1.1",
    "alibaba/qwen4-max": "Qwen4 Max",
    "deepseek/deepseek-v4.1-flash-1214": "DeepSeek V4.1 Flash 1214",
}
RELEASES: list[str] = [
    "gpt-6-3-astra",
    "gpt-6-2-sol",
    "gpt-6-2-astra",
    "gpt-6-1-sol",
    "gpt-6-1-terra",
    "gpt-6-astra",
    "gpt-6-sol",
    "gpt-6-luna",
    "claude-opus-5-5",
    "claude-sonnet-5-5",
    "claude-haiku-5-5",
    "claude-fable-5-2",
    "gemini-4-neon",
    "gemini-4-carbon",
    "gemini-4-hydrogen",
    "gemini-4-argon",
    "deepseek-v4-1-flash",
    "glm-5-4",
    "glm-5-3",
    "kimi-k3-1-pro",
    "minimax-m4",
    "muse-ember-1-1",
    "qwen4-max",
]
# Slug, score field, II cost weight, task count, repeats, source, harness.
# https://artificialanalysis.ai/methodology/intelligence-benchmarking (v5.0.2)
PANELS: dict[str, tuple[str, str, float, int, int, str, str]] = {
    "terminal": (
        "terminalbench-4-1",
        "terminalBench41",
        0.10,
        66,
        3,
        "aa",
        "mini-swe-agent",
    ),
    "science": (
        "terminal-bench-science",
        "terminalBenchScience",
        0.15,
        70,
        3,
        "aa_s",
        "mini-swe-agent",
    ),
    "documents": ("gdp-pdf", "gdpPdfAllPass", 0.05, 100, 5, "aa_pdf", "AA GDP.pdf"),
    "frontier": ("frontiercode-2-0", "frontierCode20", 0.15, 132, 3, "aaf", "Stirrup"),
}
URLS: dict[str, str] = {
    "tb": TB,
    "aa_agent": AGENTS,
    **{p[5]: AA + "evaluations/" + p[0] for p in PANELS.values()},
    **{s: AA + "models/" + s for s in RELEASES},
}
type Obj = dict[str, Any]


@dataclass(frozen=True)
class Record:
    panel: str
    model: str
    effort: str
    harness: str
    metric: str
    reward: float
    api_usd: float
    tasks: int
    repeats: int
    source_url: str
    observation_id: str
    agent_seconds: float | None = None
    fresh_m: float | None = None
    write_m: float | None = None
    read_m: float | None = None
    output_m: float | None = None
    price_in: float | None = None
    price_read: float | None = None
    price_out: float | None = None
    pass_at_2: float | None = None
    pass_at_3: float | None = None
    pass_at_4: float | None = None
    pass_at_5: float | None = None
    reported_ci95_half: float | None = None
    detail_url: str = ""


def get_page(key: str, cache: Path, offline: bool) -> tuple[str, str]:
    path: Path = cache / f"{key}.html"
    if not path.exists() and not offline:
        with urlopen(URLS[key], timeout=60) as response:
            path.write_bytes(response.read())
    raw: bytes = path.read_bytes()
    chunks: list[str] = re.findall(
        r'<script[^>]*>self\.__next_f\.push\(\[1,(".*?")\]\)</script>',
        raw.decode("utf-8"),
        flags=re.DOTALL,
    )
    if not chunks:
        raise ValueError(f"{URLS[key]}: missing public application data")
    return "".join(json.loads(x) for x in chunks), hashlib.sha256(raw).hexdigest()


def records(page: str, key: str) -> list[Obj | str]:
    tag: str = f'"{key}":'
    rows: list[Obj | str] = json.JSONDecoder().raw_decode(
        page, page.index(tag) + len(tag)
    )[0]
    return rows


def aa_observations(pages: dict[str, str]) -> Iterable[Record]:
    for panel, (slug, attribute, weight, n, k, source, harness) in PANELS.items():
        defaults: dict[str, Obj] = {
            r["slug"]: r
            for r in records(pages[source], "initialModels")
            if isinstance(r, dict)
        }
        checked: int = 0
        for release in RELEASES:
            for model in records(pages[release], "initialModels"):
                if not isinstance(model, dict) or model["release"]["slug"] != release:
                    continue
                decomposition: Obj | None = model.get("intelligenceIndexCostPerTask")
                if not decomposition or model.get(attribute) is None:
                    continue
                component: dict[str, float] = {
                    r["slug"]: r["weightedCostPerTask"]
                    for r in decomposition["evaluations"]
                }
                if slug not in component or not component[slug]:
                    continue
                cost: float = component[slug] / weight
                reward: float = model[attribute]
                observed: Obj | None = defaults.get(model["slug"])
                toks: dict[str, float] = {}
                if observed and isinstance(observed["evalCost"], dict):
                    # AA's totals refer to one average run of the task set.
                    # Test the denominator instead of multiplying by repeats.
                    comparison: float = observed["evalCost"]["total"] / n
                    if not isclose(cost, comparison, rel_tol=0.005) or not isclose(
                        reward, observed["score"], abs_tol=0.00001
                    ):
                        raise ValueError(
                            (
                                slug,
                                model["slug"],
                                cost,
                                comparison,
                                reward,
                                observed["score"],
                            )
                        )
                    checked += 1
                    amounts: Obj = observed["evalCacheTokens"]
                    toks = {
                        "fresh_m": amounts["nonCacheInput"] / n / 1e6,
                        "write_m": amounts["cacheWrite"] / n / 1e6,
                        "read_m": amounts["cacheRead"] / n / 1e6,
                        "output_m": observed["tokenCounts"]["outputTokens"] / n / 1e6,
                    }
                yield Record(
                    panel,
                    model["release"]["name"],
                    (model.get("effort") or {}).get("slug", "none"),
                    harness,
                    "partial_credit" if panel == "frontier" else "pass_at_1",
                    reward,
                    cost,
                    n,
                    k,
                    URLS[release],
                    model["slug"],
                    price_in=model["price1mInputTokens"],
                    price_read=model["cacheHitPrice"],
                    price_out=model["price1mOutputTokens"],
                    detail_url=URLS[source],
                    **toks,
                )
        if checked < 8:
            raise ValueError(
                f"{slug}: only {checked} default costs can be checked; inspect scope"
            )
        print(
            f"{panel}: checked {checked} score and cost pairs against the evaluation page"
        )


def terminal_bench(page: str) -> Iterable[Record]:
    for row in records(page, "rows"):
        if isinstance(row, str):
            raise TypeError(row)
        meta: Obj = row["metadata"]
        m: Obj = row["metrics"]
        n: int = m["n_trials"]
        if n != 330 or not isclose(
            m["successes"] / n, m["accuracy"] / 100, abs_tol=0.000051
        ):
            raise ValueError(f"Expected 66 tasks × 5 trials: {row['id']}")
        total_in: int = m["total_tokens"] - m["output_tokens"]
        cached: int = m["cached_input_tokens"]
        # Some harnesses count reads inside "uncached_input_tokens" while
        # others report disjoint classes. Reconcile against total tokens.
        if (
            m["uncached_input_tokens"] not in (total_in, total_in - cached)
            or not 0 <= cached <= total_in
        ):
            raise ValueError(f"Check token conventions on {row['id']}")
        model: str = meta["model_display"]["label"]
        if model.startswith(("Fable ", "Opus ", "Sonnet ", "Haiku ")):
            model = "Claude " + model
        if not m.get("total_cost_usd"):
            continue
        yield Record(
            "native",
            model,
            meta.get("reasoning_effort") or "none",
            meta["agent_display"]["label"],
            "pass_at_1",
            m["successes"] / n,
            m["total_cost_usd"] / n,
            66,
            5,
            TB,
            row["id"],
            agent_seconds=m.get("avg_trial_duration_sec"),
            fresh_m=(total_in - cached) / n / 1e6,
            read_m=cached / n / 1e6,
            output_m=m["output_tokens"] / n / 1e6,
            pass_at_2=m["pass_at_2"],
            pass_at_3=m["pass_at_3"],
            pass_at_4=m["pass_at_4"],
            pass_at_5=m["pass_at_5"],
            reported_ci95_half=m["accuracy_ci95_half_width"] / 100,
        )


def agent_index(page: str) -> Iterable[Record]:
    featured: list[Obj | str] = records(page, "rows")
    for entry in records(page, "benchmarkRows"):
        r: Obj | str = (
            featured[int(entry.rsplit(":", 1)[1])] if isinstance(entry, str) else entry
        )
        if not isinstance(r, dict):
            raise TypeError(r)
        m: Obj = r["mean"]
        if r["isUnavailable"] or not m.get("costUsd"):
            continue
        fusion: bool = r["display"]["model"] == "Copilot Fusion (max)"
        if not fusion and (r["isRouter"] or not r.get("model")):
            continue
        if r["evalCount"] != 3 or not isclose(
            r["indexScore"],
            sum(e["mean"]["reward"] for e in r["evals"]) / 3,
            abs_tol=1e-8,
        ):
            raise ValueError(f"Unmatched index and score for {r['shortLabel']}")
        yield Record(
            "agents",
            "Copilot Fusion" if fusion else r["model"]["release"]["shortName"],
            "max" if fusion else (r["model"].get("effort") or {}).get("slug", "none"),
            r["agentName"],
            "partial_credit",
            r["indexScore"],
            m["costUsd"],
            322,
            3,
            AGENTS,
            r["id"],
            agent_seconds=m["agentWallTimeSec"],
        )


def vals(cache: Path, output: Path, offline: bool) -> tuple[list[Record], str, str]:
    """The public category table exposes the exact effort and all four token classes."""
    page: Path = cache / "valsnew.html"
    if not page.exists() and not offline:
        with urlopen(VALS, timeout=60) as response:
            page.write_bytes(response.read())
    view: str = html.unescape(page.read_text(encoding="utf-8"))
    url: str = urljoin(VALS, view.split('"benchmarkViewUrl":[0,"')[1].split('"')[0])
    asset: Path = cache / "valsdata.json"
    if not asset.exists() and not offline:
        with urlopen(url, timeout=60) as response:
            asset.write_bytes(response.read())
    raw: bytes = asset.read_bytes()
    obj: Obj = json.loads(raw)
    if obj["metadata"]["version"] != "4.1":
        raise ValueError(f"{url}: changed benchmark version")
    data: Obj = obj["tasks"]
    with (output / "expert_hours.csv").open(encoding="utf-8-sig") as src:
        groups: Counter[str] = Counter(
            r["category"].lower() for r in csv.DictReader(src)
        )
    result: list[Record] = []
    category_rows: list[Obj] = []
    for key, model in VALS_LABELS.items():
        r: Obj = data["overall"][key]
        t: Obj = r["token_totals"]
        n: int = r["token_tasks_measured"]
        effort: str = r["reasoning_effort"] or r["compute_effort"] or "unspecified"
        count: int = 0
        for g, size in sorted(groups.items()):
            successes: float = data[g][key]["accuracy"] * 3 * size / 100
            if not isclose(successes, round(successes), abs_tol=0.001):
                raise ValueError(
                    f"{key} / {g}: category score did not identify success count"
                )
            count += round(successes)
            category_rows.append(
                {
                    "model": model,
                    "effort": effort,
                    "category": g,
                    "tasks": size,
                    "trials": 3 * size,
                    "successes": round(successes),
                }
            )
        if n != 66 or not isclose(count / 198, r["accuracy"] / 100, abs_tol=0.000006):
            raise ValueError(f"{key}: unmatched counts")
        fresh: int = (
            t["input_tokens"] - t["cache_write_tokens"] - t["cache_read_tokens"]
        )
        if fresh < 0:
            raise ValueError(f"{key}: inconsistent token totals")
        result.append(
            Record(
                "vals",
                model,
                effort,
                "mini-swe-agent",
                "pass_at_1",
                count / 198,
                r["cost_per_test"],
                66,
                3,
                VALS,
                key,
                agent_seconds=r["latency"],
                fresh_m=fresh / n / 1e6,
                write_m=t["cache_write_tokens"] / n / 1e6,
                read_m=t["cache_read_tokens"] / n / 1e6,
                output_m=t["output_tokens"] / n / 1e6,
                detail_url=url,
            )
        )
    with (output / "vals_categories.csv").open(
        "w", encoding="utf-8", newline=""
    ) as dst:
        writer: csv.DictWriter = csv.DictWriter(
            dst, fieldnames=list(category_rows[0]), lineterminator="\n"
        )
        writer.writeheader()
        writer.writerows(category_rows)
    return result, url, hashlib.sha256(raw).hexdigest()


def main() -> None:
    parser: argparse.ArgumentParser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cache", type=Path, default=Path(".temp/leaderboards"))
    parser.add_argument("--output", type=Path, default=Path("data/observations"))
    parser.add_argument("--offline", action="store_true")
    args: argparse.Namespace = parser.parse_args()
    args.cache.mkdir(exist_ok=True, parents=True)
    args.output.mkdir(exist_ok=True, parents=True)
    with ThreadPoolExecutor(max_workers=4) as pool:
        results: dict[str, tuple[str, str]] = dict(
            zip(
                URLS,
                pool.map(lambda key: get_page(key, args.cache, args.offline), URLS),
                strict=True,
            )
        )
    pages: dict[str, str] = {k: v[0] for k, v in results.items()}
    vals_rows, url, hash_value = vals(args.cache, args.output, args.offline)
    tabular: list[Record] = [
        *vals_rows,
        *aa_observations(pages),
        *terminal_bench(pages["tb"]),
        *agent_index(pages["aa_agent"]),
    ]
    with (args.output / "leaderboards.csv").open(
        "w", encoding="utf-8", newline=""
    ) as stream:
        writer: csv.DictWriter = csv.DictWriter(
            stream, fieldnames=[f.name for f in fields(Record)], lineterminator="\n"
        )
        writer.writeheader()
        for row in sorted(
            tabular, key=lambda a: (a.panel, a.model, a.effort, a.harness)
        ):
            writer.writerow(asdict(row))
    with (args.output / "sources.csv").open(
        "w", encoding="utf-8", newline=""
    ) as stream:
        index: Any = csv.writer(stream, lineterminator="\n")
        index.writerow(["key", "url", "html_sha256"])
        index.writerows((k, URLS[k], r[1]) for k, r in results.items())
        index.writerow(["valsdata", url, hash_value])
    print(f"Wrote {len(tabular)} observations to {args.output}")


if __name__ == "__main__":
    main()
