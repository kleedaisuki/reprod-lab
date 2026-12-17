"""Expand the public Artificial Analysis charts; keep the prior study immutable.

    uv run scripts/sources/fetch_market_aa.py [--offline]

HTML and response bodies stay under .temp. All public row totals already
average repeated runs. No task text or answer records enter this export.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
from collections import Counter, defaultdict
from collections.abc import Iterable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict, fields
from math import isclose, isfinite
from pathlib import Path
from time import sleep
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.request import urlopen

from fetch_leaderboards import AA, PANELS, Record, get_page, records

from reprod_lab.catalog import canonical

type Row = dict[str, Any]
ROOT: Path = Path(__file__).resolve().parents[2]
CACHE: Path = ROOT / ".temp/market-aa"
OUT: Path = ROOT / "data/market/aa"
ALIASES: dict[str, str] = {
    "GPT-4o mini": "GPT-4o Mini",
    "GPT-4.1 mini": "GPT-4.1 Mini",
    "GPT-4.1 nano": "GPT-4.1 Nano",
    "GPT-5 mini": "GPT-5 Mini",
    "GPT-5 nano": "GPT-5 Nano",
    "GPT-5.1 Codex mini": "GPT-5.1 Codex Mini",
    "Amazon Ergo": "Amazon Ergo 1.0",
    "MiMo-V2.5-Pro": "MiMo V2.5 Pro",
    "MiMo-V2.5": "MiMo V2.5",
    "Qwen3.5 397B A17B": "Qwen3.5 397B-A17B",
    "GPT-5.4 mini": "GPT-5.4 Mini",
    "GPT-5.4 nano": "GPT-5.4 Nano",
    "Claude 4.5 Haiku": "Claude Haiku 4.5",
    "Claude 4.5 Sonnet": "Claude Sonnet 4.5",
    "MiniMax-M3.1-Flash": "MiniMax M3.1 Flash",
    "MiniMax-M2.7": "MiniMax M2.7",
    "Inkling 2 Small": "Inkling Small 2",
    "Tencent Hy4": "Hy4",
    "Tencent Hy4 Flash": "Hy4 Flash",
    "Qwen3.8 Max (0902)": "Qwen3.8-Max-0902",
    "Qwen3.6 35B A3B": "Qwen3.6 35B-A3B",
}
# Date-stamped releases can carry misleadingly generic display strings.
DATED: dict[str, str] = {
    "deepseek-v4-1-flash-0910": "DeepSeek V4.1 Flash 0910",
    "qwen3-8-max-0803": "Qwen3.8-Max-0803",
}


def name(m: Row) -> str:
    release: Row = m["release"]
    key: str = release["name"]
    return DATED.get(release["slug"], canonical(ALIASES.get(key, key)))


def family(label: str) -> str:
    if label.startswith(("o1", "o3", "o4")):
        return "OpenAI o-series"
    if label.startswith("Hyper"):
        return label.split()[0]
    for prefix in (
        "GPT",
        "gpt-oss",
        "Claude",
        "Gemini",
        "Gemma",
        "GLM",
        "Qwen",
        "DeepSeek",
        "Kimi",
        "MiMo",
        "Mistral",
        "Ministral",
        "Llama",
        "Grok",
        "Hy",
        "Nemotron",
        "MiniMax",
        "Ling",
        "LFM",
        "ERNIE",
        "Muse",
        "Inkling",
        "Granite",
        "Solar",
        "Step",
    ):
        if label.startswith(prefix):
            return prefix
    if label.startswith("NVIDIA Nemotron"):
        return "Nemotron"
    return label.split()[0]


def save(target: Path, fields: list[str], values: Iterable[Row]) -> None:
    target.parent.mkdir(parents=True, exist_ok=True)
    with target.open("w", newline="", encoding="utf-8") as file:
        writer: csv.DictWriter = csv.DictWriter(
            file, fieldnames=fields, lineterminator="\n"
        )
        writer.writeheader()
        writer.writerows(values)


def observed_price(variants: list[Row], field: str) -> float | None:
    # Tiered prices, fallbacks and blends can imply several rates even
    # within the same model. Keep a single price only where identified.
    prices: set[float] = set()
    for m in variants:
        if not (m.get("evalCost") or {}).get("total") or not m.get("evalCacheTokens"):
            continue
        tokens: float = (
            m["tokenCounts"]["outputTokens"]
            if field == "output"
            else m["evalCacheTokens"][field]
        )
        if tokens:
            prices.add(round(m["evalCost"][field] * 1_000_000 / tokens, 8))
    return next(iter(prices)) if len(prices) == 1 else None


def metadata(dataset: dict[str, list[Row]], releases: dict[str, Row]) -> dict[str, Row]:
    grouped: defaultdict[str, list[Row]] = defaultdict(list)
    for panel in dataset.values():
        for m in panel:
            grouped[m["slug"]].append(m)
    result: dict[str, Row] = {}
    for slug, group in sorted(grouped.items()):
        m: Row = group[0]
        release: str = m["release"]["slug"]
        if any(other["release"]["slug"] != release for other in group):
            raise ValueError(f"{slug} spans multiple releases")
        live: Row = releases.get(slug, {})
        basis: str = (
            "model-page"
            if live.get("price1mInputTokens") and live.get("price1mOutputTokens")
            else "evaluation-implied"
            if any((v.get("evalCost") or {}).get("total") for v in group)
            else "unavailable"
        )
        use_list: bool = basis == "model-page"
        result[slug] = {
            "model": name(m),
            "observation_id": slug,
            "provider": m["creator"]["name"],
            "family": family(name(m)),
            "open_weights": int(m["isOpenWeights"])
            if m.get("isOpenWeights") is not None
            else "",
            "deprecated": int(m["deprecated"])
            if m.get("deprecated") is not None
            else "",
            "release_date": m.get("releaseDate", ""),
            "price_in": live.get("price1mInputTokens")
            if use_list
            else observed_price(group, "nonCacheInput"),
            "price_read": live.get("cacheHitPrice")
            if use_list
            else observed_price(group, "cacheRead"),
            "price_write": observed_price(group, "cacheWrite"),
            "price_out": live.get("price1mOutputTokens")
            if use_list
            else observed_price(group, "output"),
            "source_url": AA + "models/" + release,
            "price_basis": basis,
            "effort": effort(m),
            "default_effort": (
                (live.get("release") or {}).get("defaultEffort") or {}
            ).get("slug", ""),
            "reasoning": int(m["isReasoning"])
            if m.get("isReasoning") is not None
            else "",
            "variant_name": m["name"],
            "variant_id": m["id"],
            "release_slug": release,
        }
    return result


def release_rows(slugs: list[str]) -> dict[str, Row]:
    release_data: dict[str, Row] = {}
    for slug in slugs:
        if not (CACHE / f"{slug}.html").exists():
            continue
        # A digest-indexed local parse avoids repeated decoding of hundreds
        # of MB of unchanged pages while experimenting with chart joins.
        pocket: Path = CACHE / "parsed" / (digest(slug + ".html") + ".json")
        if pocket.is_file():
            release_data.update(json.loads(pocket.read_bytes()))
            continue
        try:
            page: str = get_page(slug, CACHE, True)[0]
        except ValueError:
            continue
        part: dict[str, Row] = {}
        if '"initialModels":' not in page:
            continue
        for m in records(page, "initialModels"):
            if isinstance(m, dict) and m["release"]["slug"] == slug:
                part[m["slug"]] = {
                    k: m.get(k)
                    for k in (
                        "release",
                        "price1mInputTokens",
                        "price1mOutputTokens",
                        "cacheHitPrice",
                        "intelligenceIndexCostPerTask",
                    )
                }
        pocket.parent.mkdir(parents=True, exist_ok=True)
        pocket.write_text(json.dumps(part), encoding="utf-8")
        release_data.update(part)
    return release_data


def digest(filename: str) -> str:
    return hashlib.sha256((CACHE / filename).read_bytes()).hexdigest()


def effort(m: Row) -> str:
    # AA has both unlabelled reasoning and unlabelled non-reasoning variants.
    # Forty releases would collide if missing numeric effort meant "none".
    return (m.get("effort") or {}).get("slug") or (
        "reasoning" if m.get("isReasoning") else "none"
    )


# task counts from the methodology, repeats from it or the released
# score grid. The latter is a consistency check, not a sample-size claim.
# panel: URL slug, label, tasks, repeats, harness, pass column, notes.
SUITES: dict[str, tuple[str, str, int, int, str, str, str]] = {
    "terminal": (
        "terminalbench-4-1",
        "Terminal-Bench 4.1",
        66,
        3,
        "mini-swe-agent",
        "score",
        "All checks must pass. Same tasks as tb40; revised verifiers.",
    ),
    "science": (
        "terminal-bench-science",
        "Terminal-Bench-Science 0.1",
        70,
        3,
        "mini-swe-agent",
        "score",
        "Research tasks.",
    ),
    "documents": (
        "gdp-pdf",
        "GDP.pdf",
        100,
        5,
        "AA GDP.pdf",
        "score",
        "Pass all criteria on an individual run.",
    ),
    "frontier": (
        "frontiercode-2-0",
        "FrontierCode-AA 2.0",
        132,
        3,
        "Stirrup",
        "score",
        "Partial credit; workload equivalents only.",
    ),
    "hle": (
        "hle-diamond",
        "HLE-Diamond",
        1000,
        1,
        "AA HLE-Diamond",
        "score",
        "No tools; official matching prompt. Includes image questions.",
    ),
    "critpt": (
        "critpt-v2-hard",
        "CritPt v2 Hard",
        40,
        5,
        "Stirrup",
        "score",
        "40-task hard subset; see the second chart on the full v2 page.",
    ),
    "tb21": (
        "terminalbench-2-1",
        "Terminal-Bench 2.1",
        89,
        3,
        "Terminus 2",
        "score",
        "Legacy suite. E2B sandbox.",
    ),
    "tb40": (
        "terminalbench-4-0",
        "Terminal-Bench 4.0",
        66,
        3,
        "mini-swe-agent",
        "score",
        "Earlier verifiers for the 4.1 task panel. Dependent evidence.",
    ),
    "tau3": (
        "tau3-banking",
        "τ³-Banking",
        97,
        5,
        "tau2-bench 1.0.1",
        "score",
        "Simulated banking customer service, outcome-verified.",
    ),
    "scicode": (
        "scicode",
        "SciCode",
        288,
        3,
        "SciCode v1.0.1",
        "score",
        "Subproblem unit. Under review at AA. 3-repeat-compatible grid.",
    ),
    "ifbench": (
        "ifbench",
        "IFBench",
        294,
        5,
        "AA IFBench",
        "score",
        "Single-turn loose prompt-level accuracy.",
    ),
    "gpqa": (
        "gpqa-diamond",
        "GPQA Diamond",
        198,
        5,
        "AA GPQA",
        "score",
        "Four choices: random baseline 0.25. 5-repeat-compatible grid except GPT-5 Medium (3).",
    ),
    "mmmu": (
        "mmmu-pro",
        "MMMU Pro",
        1730,
        1,
        "AA MMMU",
        "score",
        "Ten choices: random baseline 0.10. One-run-compatible grid.",
    ),
    "lcr": (
        "artificial-analysis-long-context-reasoning",
        "AA-LCR v1.1",
        100,
        3,
        "AA-LCR v1.1",
        "score",
        "Long-document reasoning. 3-repeat-compatible grid.",
    ),
    "hle_text": (
        "humanitys-last-exam",
        "HLE text (May 2025)",
        2158,
        1,
        "AA HLE text",
        "score",
        "Text subset. One-run-compatible grid. Compare with HLE-Diamond as dependent evidence.",
    ),
    "physics": (
        "frontierphysics",
        "FrontierPhysics · pass@1",
        54,
        3,
        "Stirrup",
        "passAt1",
        "Pass verifier plus all blocking criteria, not the partial headline rating.",
    ),
    "vials": (
        "vials-aa",
        "VIALS-AA · mean pass",
        161,
        3,
        "Stirrup",
        "averagePassRate",
        "Single-run average; header score requires success in all three repetitions.",
    ),
}
UNAVAILABLE: dict[str, str] = {
    "aime25": "aime-2025",
    "livecode": "livecodebench",
    "math500": "math-500",
    "mmlupro": "mmlu-pro",
}
BASELINE: dict[str, float] = {"gpqa": 0.25, "mmmu": 0.1}
WEIGHTS: dict[str, float] = {
    **{k: v[2] for k, v in PANELS.items()},
    "hle": 0.1,
    "critpt": 0.1,
}


def urlslug(slug: str) -> str:
    return "critpt-v2" if slug == "critpt-v2-hard" else slug


def charturl(slug: str) -> str:
    return AA + "evaluations/" + urlslug(slug)


def get(target: tuple[str, str], offline: bool) -> None:
    key, url = target
    path: Path = CACHE / key
    if path.exists():
        return
    if offline:
        raise FileNotFoundError(path)
    for i in range(3):
        try:
            with urlopen(url, timeout=50) as response:
                raw: bytes = response.read()
            if key.endswith(".json"):
                json.loads(raw)
            path.write_bytes(raw)
            sleep(0.25)
            return
        except URLError, HTTPError, TimeoutError:
            if i == 2:
                raise
            sleep(1 + i)


def snapshots(
    offline: bool,
) -> tuple[dict[str, list[Row]], dict[str, dict[str, Row]], dict[str, str]]:
    CACHE.mkdir(parents=True, exist_ok=True)
    slugs: dict[str, str] = {k: v[0] for k, v in SUITES.items()} | UNAVAILABLE
    urls: dict[str, str] = {
        s + ".json": AA + "api/evaluations/" + s + "/models" for s in slugs.values()
    }
    urls.update(
        {
            "evaluations_" + urlslug(v[0]) + ".html": charturl(v[0])
            for v in SUITES.values()
        }
    )
    with ThreadPoolExecutor(4) as pool:
        list(pool.map(lambda item: get(item, offline), urls.items()))
    dataset: dict[str, list[Row]] = {
        k: json.loads((CACHE / (s + ".json")).read_bytes()) for k, s in slugs.items()
    }
    heads: dict[str, dict[str, Row]] = {}
    for k, (s, *_) in SUITES.items():
        page: str = get_page("evaluations_" + urlslug(s), CACHE, True)[0]
        if k == "critpt":
            page = page[page.index('"slug":"critpt-v2-hard","initialModels":') :]
        heads[k] = {
            r["slug"]: r for r in records(page, "initialModels") if isinstance(r, dict)
        }
        if set(heads[k]) != set(records(page, "defaultSlugs")):
            raise ValueError(f"{k}: default variation list changed")
    return dataset, heads, urls


def component_cost(slug: str, live: Row) -> float | None:
    parts: Row = live.get("intelligenceIndexCostPerTask") or {}
    return next(
        (
            v["weightedCostPerTask"]
            for v in parts.get("evaluations", [])
            if v["slug"] == slug
        ),
        None,
    )


def extract(
    dataset: dict[str, list[Row]],
    heads: dict[str, dict[str, Row]],
    urls: dict[str, str],
    offline: bool,
) -> None:
    slugs: list[str] = sorted(
        {
            m["release"]["slug"]
            for panel in SUITES
            for m in dataset[panel]
            if m.get("evalCost") or m.get("evalCacheTokens")
        }
    )
    detail: dict[str, str] = {s + ".html": AA + "models/" + s for s in slugs}
    with ThreadPoolExecutor(4) as pool:
        list(pool.map(lambda item: get(item, offline), detail.items()))
    urls.update(detail)
    live: dict[str, Row] = release_rows(slugs)
    meta: dict[str, Row] = metadata({k: dataset[k] for k in SUITES}, live)
    prior: Path = ROOT / "data/observations/leaderboards.csv"
    with prior.open(encoding="utf-8-sig", newline="") as file:
        old: dict[tuple[str, str], Row] = {
            (r["panel"], r["observation_id"]): r
            for r in csv.DictReader(file)
            if r["panel"] in PANELS
        }
    target: dict[str, list[Row]] = {"base": [], "priced": [], "unpriced": []}
    coverage: list[Row] = []
    archive: list[Row] = []
    suites: list[Row] = []
    checks: Counter[str] = Counter()
    for panel, (slug, label, tasks, reps, harness, score_col, note) in SUITES.items():
        metric: str = "partial_credit" if panel == "frontier" else "pass_at_1"
        suites.append(
            {
                "panel": panel,
                "label": label,
                "tasks": tasks,
                "repeats": reps,
                "metric": metric,
                "source_url": charturl(slug),
                "notes": note,
                "random_baseline": BASELINE.get(panel),
            }
        )
        observed: set[tuple[str, str]] = set()
        for m in dataset[panel]:
            ident: str = m["slug"]
            cfg: Row = meta[ident]
            title: str = cfg["model"]
            mode: str = cfg["effort"]
            if (title, mode) in observed:
                raise ValueError(f"{panel}: overlapping variants {title}, {mode}")
            observed.add((title, mode))
            n: int = 3 if (panel, ident) == ("gpqa", "gpt-5-medium") else reps
            p: float = m[score_col]
            cost: Row = m.get("evalCost") or {}
            total: float = cost.get("total", 0.0)
            usd: float = total / tasks
            units: Row = m.get("evalCacheTokens") or {}
            counts: Row = m.get("tokenCounts") or {}
            prev: Row = old.get((panel, ident), {})
            head: Row = heads[panel].get(ident, {})
            if head:
                chart_cost: float = (
                    head["evalCost"]["total"]
                    if isinstance(head.get("evalCost"), dict)
                    else 0
                )
                if not isclose(head[score_col], p, abs_tol=1e-8) or not isclose(
                    chart_cost, total, rel_tol=1e-6
                ):
                    raise ValueError(
                        f"{slug}/{ident}: initial and selectable charts differ"
                    )
            if not (0 <= p <= 1 and total >= 0 and isfinite(total)):
                raise ValueError(f"{slug}/{ident}: invalid chart values")
            if (
                units
                and counts
                and not isclose(
                    sum(units.values()), counts["inputTokens"], abs_tol=0.01
                )
            ):
                raise ValueError(f"{slug}/{ident}: overlapping token classes")
            if cost and not isclose(
                sum(
                    cost[k]
                    for k in ("nonCacheInput", "cacheWrite", "cacheRead", "output")
                ),
                total,
                abs_tol=1e-8,
            ):
                raise ValueError(f"{slug}/{ident}: cost ledger mismatch")
            status: str = "base" if prev else "priced"
            if (
                metric == "pass_at_1"
                and abs(p * tasks * n - round(p * tasks * n)) > 1e-5
            ):
                status = "off_grid"
            elif not units or not counts:
                status = "missing_usage"
            elif not total:
                status = "unpriced"
            weighted: float | None = component_cost(slug, live.get(ident, {}))
            if panel in WEIGHTS and weighted and total:
                if not isclose(weighted / WEIGHTS[panel], usd, rel_tol=1e-5):
                    raise ValueError(
                        f"{slug}/{ident}: mismatched index component {weighted} vs {usd}"
                    )
                checks[panel] += 1
            if prev:
                if (
                    status != "base"
                    or not isclose(float(prev["api_usd"]), usd, rel_tol=1e-8)
                    or not isclose(float(prev["reward"]), p, abs_tol=1e-8)
                ):
                    raise ValueError(
                        f"{slug}/{ident}: prior score, cost or grid changed"
                    )
                if canonical(prev["model"]) != title or prev["effort"] != mode:
                    raise ValueError(
                        f"{slug}/{ident}: prior identity changed {title} {mode}"
                    )
            coverage.append(
                {
                    "panel": panel,
                    "model": title,
                    "effort": mode,
                    "observation_id": ident,
                    "headline": int(bool(head)),
                    "status": status,
                    "source_url": charturl(slug),
                    "reward": p,
                    "published_total_usd": cost.get("total"),
                    "weighted_usd": weighted,
                    "average_run_input_tokens": counts.get("inputTokens"),
                    "average_run_output_tokens": counts.get("outputTokens"),
                }
            )
            # Old HLE scores were rounded and the old LCR rows have 30% or
            # 60% of the typical measured input mass. An assumed divisor is
            # useful for sensitivity, but never a current matched quote.
            if status == "off_grid" and total:
                for divisor in {"hle_text": (2000, 2158, 2500), "lcr": (30, 60, 100)}[
                    panel
                ]:
                    archive.append(
                        {
                            "panel": panel,
                            "model": title,
                            "effort": mode,
                            "observation_id": ident,
                            "release_date": cfg["release_date"],
                            "reward": p,
                            "published_total_usd": total,
                            "hypothetical_divisor": divisor,
                            "scenario_usd_per_start": total / divisor,
                            "scenario_passes_per_usd": p * divisor / total,
                            "scenario_spi_per_usd": p * p * divisor / total,
                            "source_url": charturl(slug),
                        }
                    )
            if status not in target:
                continue
            row: Row = asdict(
                Record(
                    panel,
                    title,
                    mode,
                    harness,
                    metric,
                    p,
                    usd,
                    tasks,
                    n,
                    cfg["source_url"],
                    ident,
                    fresh_m=units["nonCacheInput"] / tasks / 1e6,
                    write_m=units["cacheWrite"] / tasks / 1e6,
                    read_m=units["cacheRead"] / tasks / 1e6,
                    output_m=counts["outputTokens"] / tasks / 1e6,
                    price_in=cfg["price_in"],
                    price_read=cfg["price_read"],
                    price_out=cfg["price_out"],
                    detail_url=charturl(slug),
                )
            )
            if prev:
                # The historical claims remain byte-for-byte unchanged. Expose
                # only the four missing quantities in the replacement view.
                for k, v in prev.items():
                    if v:
                        row[k] = v
            if status == "unpriced":
                row["api_usd"] = None
            target[status].append(row)
    for panel, slug in UNAVAILABLE.items():
        for m in dataset[panel]:
            if m.get("evalCost") or m.get("tokenCounts"):
                raise ValueError(f"{panel} now includes usage; inspect coverage")
            coverage.append(
                {
                    "panel": panel,
                    "model": name(m),
                    "effort": effort(m),
                    "observation_id": m["slug"],
                    "headline": "",
                    "status": "no_panel_prices",
                    "source_url": charturl(slug),
                    "reward": m["score"],
                }
            )
    if len(target["base"]) != len(old):
        raise ValueError(f"Only {len(target['base'])} of {len(old)} prior rows matched")
    for status, file_name in [
        ("base", "aa_tokens.csv"),
        ("priced", "aa.csv"),
        ("unpriced", "aa_unpriced.csv"),
    ]:
        save(
            OUT / file_name,
            [f.name for f in fields(Record)],
            sorted(target[status], key=lambda r: (r["panel"], r["model"], r["effort"])),
        )
    save(OUT / "aa_panels.csv", list(suites[0]), suites)
    save(OUT / "aa_models.csv", list(next(iter(meta.values()))), meta.values())
    save(
        OUT / "aa_archive.csv",
        list(archive[0]),
        sorted(
            archive,
            key=lambda r: (r["panel"], r["observation_id"], r["hypothetical_divisor"]),
        ),
    )
    save(
        OUT / "aa_coverage.csv",
        list(coverage[0]),
        sorted(coverage, key=lambda r: (r["panel"], r["observation_id"])),
    )
    save(
        OUT / "aa_sources.csv",
        ["file", "url", "sha256"],
        (
            {"file": k, "url": url, "sha256": digest(k)}
            for k, url in sorted(urls.items())
        ),
    )
    print("Validated index components:", checks)
    print("Exported:", Counter(r["status"] for r in coverage))


def main() -> None:
    parser: argparse.ArgumentParser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--offline", action="store_true", help="Reparse cached public responses"
    )
    args: argparse.Namespace = parser.parse_args()
    dataset, heads, urls = snapshots(args.offline)
    extract(dataset, heads, urls, args.offline)


if __name__ == "__main__":
    main()
