"""Reproduce the external checks in Appendix practice.

Default: read the attributed numerical extracts and the archived market.
--fetch: rebuild the two extracts from pinned VulcanBench releases using
only public summary tables; no model, task, patch, or trajectory is run.
The accompanying LICENSE and NOTICE apply to the derived VulcanBench data.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import io
import json
from collections import defaultdict
from collections.abc import Iterable
from dataclasses import dataclass
from itertools import combinations
from math import isclose
from pathlib import Path
from statistics import median
from typing import Any
from urllib.request import urlopen

import numpy as np
from numpy.typing import NDArray

ROOT: Path = Path(__file__).resolve().parents[2]
DATA: Path = ROOT / "paper/data"
ARCHIVE: Path = DATA / "practice-vulcan"
CACHE: Path = ROOT / ".temp/paper/practice"
type Row = dict[str, Any]
type Values = NDArray[np.float64]
type Pair = tuple[str, str]


@dataclass(frozen=True)
class Source:
    commit: str
    document: str
    checksum: str

    @property
    def url(self) -> str:
        return (
            "https://raw.githubusercontent.com/morganlinton/VulcanBench/"
            + self.commit
            + "/"
            + self.document
        )

    def read(self, key: str) -> bytes:
        dest: Path = CACHE / key
        if not dest.exists():
            with urlopen(self.url, timeout=60) as response:
                dest.write_bytes(response.read())
        raw: bytes = dest.read_bytes()
        if hashlib.sha256(raw).hexdigest() != self.checksum:
            raise ValueError(f"{self.url}: release digest mismatch")
        return raw


SEPTEMBER: str = "ac06dc815d3fd053bae334d838d34b19fa0158b2"
OPUS: str = "ba01f039549aebd16c10f053e77b2ff27087eb54"
SOL: str = "3a3068ce44c4b05a4b03340ed106b6db83422f22"
ASTRA: str = "b4e419bc72a5614dc16a7bf418896c34616d65a6"
SOURCES: dict[str, Source] = {
    "sep-gpt": Source(
        SEPTEMBER,
        "docs/results/swe-v4-openai-family-2026-09/openai-family-efforts.csv",
        "c33658c3f14e7519ca8fae84aba5439e438bd743e34388e2e8bc678f19f22557",
    ),
    "sep-price": Source(
        SEPTEMBER,
        "docs/results/swe-v4-openai-family-2026-09/openai-family-economics-efforts.csv",
        "7295473dadac2b59aa1ce64d45ac2220d687f55ff1eab560d1365912e4e492ca",
    ),
    "sep-opus": Source(
        OPUS,
        "docs/results/swe-v4-opus55-2026-09/opus55-astra-fable-efforts.csv",
        "1fde207b0c12819d5bec7867d1c92dd3ee678d01b443defdf2e1054e4e784f90",
    ),
    "sol62": Source(
        SOL,
        "docs/results/swe-v4-gpt62-sol-2026-11/comparison.json",
        "811f455e0f811dfa20b9f2cc1af0290d8dd48cbd2a190dbdce6e717ef1be8450",
    ),
    "astra62": Source(
        ASTRA,
        "docs/results/swe-v4-gpt62-astra-2026-11/comparison.json",
        "867bca70ab44e2e22594a08115b83c9e0c2ebc879db3634dfa385e60733995aa",
    ),
    "nov-license": Source(
        ASTRA,
        "LICENSE",
        "4082b4299b2036dbae3eafc9b942486afd0a697077a238f0e3938e1ab89e0fae",
    ),
    "nov-notice": Source(
        ASTRA,
        "NOTICE",
        "79c9c06ce1b22a8a1355df49f3a2358b1f8d1532c7beb5d04dff40d9ab3c90c6",
    ),
}


def save(path: Path, data: list[Row]) -> None:
    with path.open("w", encoding="utf-8", newline="") as file:
        w: csv.DictWriter = csv.DictWriter(
            file, fieldnames=list(data[0]), lineterminator="\n"
        )
        w.writeheader()
        w.writerows(data)


def read(path: Path) -> Iterable[Row]:
    with path.open("r", encoding="utf-8-sig", newline="") as file:
        yield from csv.DictReader(file)


def extract() -> None:
    CACHE.mkdir(parents=True, exist_ok=True)
    ARCHIVE.mkdir(parents=True, exist_ok=True)
    raw: dict[str, bytes] = {key: src.read(key) for key, src in SOURCES.items()}
    for key in ("nov-notice", "nov-license"):
        (ARCHIVE / SOURCES[key].document).write_bytes(raw[key])
    save(
        ARCHIVE / "sources.csv",
        [
            {"source": key, "url": src.url, "sha256": src.checksum}
            for key, src in SOURCES.items()
        ],
    )

    def table(key: str) -> Iterable[Row]:
        return csv.DictReader(io.StringIO(raw[key].decode("utf-8-sig")))

    # Preserve the selected contrasts. Sol Max has a denominator mismatch
    # between the published cost and grade sheets and is outside this pair.
    prices: dict[Pair, Row] = {(r["model"], r["effort"]): r for r in table("sep-price")}
    older: list[Row] = []
    for key in ("sep-gpt", "sep-opus"):
        for r in table(key):
            row: Pair = (r["model"], r["effort"])
            if key == "sep-gpt":
                if row not in {("astra", "low"), ("sol", "high")}:
                    continue
                quote: Row = prices[row]
                assert quote["n"] == r["n"] == "23" and quote["minutes"] == r["minutes"]
                cost: str = quote["usd"]
                refs: str = "sep-gpt;sep-price"
                fallbacks: str = r["fallbacks"]
            else:
                if r["model"] != "opus55":
                    continue
                cost = r["usd_per_task"]
                refs = key
                fallbacks = r["fallback_runs"]
            older.append(
                {
                    "source": refs,
                    "model": {
                        "opus55": "Claude Opus 5.5",
                        "astra": "GPT-6 Astra",
                        "sol": "GPT-5.6 Sol",
                    }[r["model"]],
                    "effort": r["effort"],
                    "attempts": r["n"],
                    "passes": r["passed"],
                    "solver_usd_per_attempt": cost,
                    "minutes_per_attempt": r["minutes"],
                    "fallbacks": fallbacks,
                }
            )
    save(ARCHIVE / "september.csv", older)
    fresh: list[Row] = []
    for key in ("sol62", "astra62"):
        detail: Row = json.loads(raw[key])
        assert not detail["missing"] and not detail["excluded"]
        for trial in detail["rows"]:
            assert (
                trial["solver_cli_version"] == "codex-cli 0.166.0"
                and not trial["fallback"]
            )
            token: Row = trial["solver_receipt"]["usage"]
            assert token["cache_write_input_tokens"] == 0
            fresh.append(
                {
                    "source": key,
                    "model": detail["models"][trial["model"]].removesuffix(" in Codex"),
                    "effort": trial["effort"],
                    "task_sha256": trial["source_hashes"]["task"],
                    "issue_sha256": trial["source_hashes"]["issue"],
                    "date_utc": trial["finished_at"][:10],
                    "full_pass": int(trial["functional"] == 1),
                    "seconds": trial["duration_s"],
                    "solver_usd": trial["api_equivalent_cost_usd"],
                    "input_total": token["input_tokens"],
                    "input_cached": token["cached_input_tokens"],
                    "output_total": token["output_tokens"],
                }
            )
    save(ARCHIVE / "november.csv", fresh)


def external() -> None:
    september: list[Row] = []
    for v in read(ARCHIVE / "september.csv"):
        p: float = int(v["passes"]) / int(v["attempts"])
        cost: float = float(v["solver_usd_per_attempt"])
        minute: float = float(v["minutes_per_attempt"])
        september.append(
            {
                **v,
                "passes_per_usd": p / cost,
                "H_per_usd": p * p / cost,
                "passes_per_hour": 60 * p / minute,
            }
        )
    save(DATA / "practice-effort.csv", september)
    paired: defaultdict[Pair, dict[Pair, tuple[float, float]]] = defaultdict(dict)
    for r in read(ARCHIVE / "november.csv"):
        assert r["full_pass"] == "1"
        price: float = {"sol62": 2.0, "astra62": 8.0}[r["source"]]
        cached: int = int(r["input_cached"])
        out: int = int(r["output_total"])
        expected: float = (
            price * (int(r["input_total"]) - cached + 0.05 * cached + 5 * out) / 1e6
        )
        assert isclose(expected, float(r["solver_usd"]), abs_tol=5.1e-7)
        route: Pair = r["source"], r["effort"]
        case: Pair = r["task_sha256"], r["issue_sha256"]
        assert case not in paired[route]
        paired[route][case] = (float(r["solver_usd"]), float(r["seconds"]) / 3600)
    tasks: list[Pair] = sorted(paired["sol62", "low"])
    assert (
        len(paired) == 10
        and len(tasks) == 23
        and all(sorted(v) == tasks for v in paired.values())
    )
    facts: dict[Pair, Values] = {
        k: np.array([observations[t] for t in tasks])
        for k, observations in paired.items()
    }
    counts: Values = (
        np.asarray(
            np.vstack(
                [
                    np.ones(23),
                    np.random.default_rng(117).multinomial(
                        23, [1 / 23] * 23, size=4096
                    ),
                ]
            ),
            dtype=np.float64,
        )
        / 23.0
    )
    means: dict[Pair, Values] = {k: (counts @ v).T for k, v in facts.items()}
    # In each task resample, compare every route and all two-route
    # intersections: a two-resource LP has an optimum on this list.
    k: float = 10.0
    pure: Values = np.maximum.reduce(
        [np.minimum(k / c, 1 / t) for c, t in means.values()]
    )
    best: Values = pure.copy()
    for (ca, ta), (cb, tb) in combinations(means.values(), 2):
        div: Values = cb - ca + k * (ta - tb)
        weight: Values = np.clip(
            np.divide(k * ta - ca, div, out=np.zeros_like(div), where=div != 0), 0, 1
        )
        rate: Values = np.minimum(
            k / (ca + (cb - ca) * weight), 1 / (ta + (tb - ta) * weight)
        )
        best = np.maximum(best, rate)
    c_s, t_s = means["sol62", "low"]
    c_a, t_a = means["astra62", "low"]
    w: float = float((k * t_s[0] - c_s[0]) / (c_a[0] - c_s[0] + k * (t_s[0] - t_a[0])))
    fixed: Values = np.minimum(k / (c_s + (c_a - c_s) * w), 1 / (t_s + (t_a - t_s) * w))
    assert isclose(float(best[0]), float(fixed[0]))
    metrics: dict[str, Values] = {
        "sol_usd": c_s,
        "astra_usd": c_a,
        "sol_seconds": 3600 * t_s,
        "astra_seconds": 3600 * t_a,
        "sol_dollars_per_hour": c_s / t_s,
        "astra_dollars_per_hour": c_a / t_a,
        "best_single_each_draw": pure,
        "best_mix_each_draw": best,
        "gain_reoptimized": best / pure - 1,
        "fixed_astra_job_share": np.full_like(pure, w),
        "fixed_mix": fixed,
        "gain_fixed": fixed / pure - 1,
    }
    save(
        DATA / "practice-hours.csv",
        [
            {
                "measure": name,
                "sample": v[0],
                "resample_025": np.quantile(v[1:], 0.025),
                "resample_975": np.quantile(v[1:], 0.975),
            }
            for name, v in metrics.items()
        ],
    )


def matched() -> None:
    panels: defaultdict[Pair, dict[str, Row]] = defaultdict(dict)
    for r in read(ROOT / "results/market/rows.csv"):
        if r["channel"] == "board" and r["metric"] == "binary":
            panels[r["model"], r["effort"]][r["panel"]] = r
    checks: list[tuple[str, Pair, Pair]] = [
        ("migration", ("GPT-6 Astra", "low"), ("GPT-5.6 Sol", "high")),
        ("upgrade", ("Claude Opus 5.5", "medium"), ("Claude Opus 5", "max")),
        ("effort", ("Claude Opus 5.5", "medium"), ("Claude Opus 5.5", "high")),
    ]
    details: list[Row] = []
    for label, a, b in checks:
        out: list[Row] = []
        for panel in sorted(panels[a].keys() & panels[b].keys()):
            left: Row = panels[a][panel]
            right: Row = panels[b][panel]
            if left["harness"] != right["harness"]:
                continue
            p_l, p_r = [float(z["p"]) for z in (left, right)]
            c_l, c_r = [float(z["benchmark_usd_per_attempt"]) for z in (left, right)]
            assert p_r > 0
            out.append(
                {
                    "contrast": label,
                    "panel": panel,
                    "harness": left["harness"],
                    "left": a[0] + " " + a[1],
                    "right": b[0] + " " + b[1],
                    "p_left": p_l,
                    "p_right": p_r,
                    "c_left": c_l,
                    "c_right": c_r,
                    "H_ratio": (p_l / p_r) ** 2 * c_r / c_l,
                }
            )
        print(
            label,
            len(out),
            sum(z["p_left"] > z["p_right"] for z in out),
            sum(z["H_ratio"] > 1 for z in out),
            median(z["H_ratio"] for z in out),
        )
        details.extend(out)
    save(DATA / "practice-panels.csv", details)


def main() -> None:
    parser: argparse.ArgumentParser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--fetch",
        action="store_true",
        help="Rebuild the source extracts from pinned public results",
    )
    if parser.parse_args().fetch:
        extract()
    external()
    matched()


if __name__ == "__main__":
    main()
