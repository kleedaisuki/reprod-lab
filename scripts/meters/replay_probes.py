"""Reprice single-call September Plus experiments. See docs/weekly-quota-evidence.md."""

import csv
import hashlib
import json
import urllib.request
from dataclasses import asdict, dataclass
from datetime import datetime
from itertools import groupby, pairwise
from math import inf
from pathlib import Path
from typing import Final, TypedDict

URL: Final[str] = (
    "https://raw.githubusercontent.com/kongleiwork-art/codex-cost/"
    "5f71655b14b63cc407c70eeb5314dd52efe47961/research/results.jsonl"
)
DIGEST: Final[str] = "6de04c2edc95c12f714914fed15227207c8576cf79c9a873405e0933c2792e87"

# Standard US dollars per million tokens, September 9; Sol was on promotion.
RATES: Final[dict[str, tuple[float, float, float]]] = {
    "gpt-5.5": (5, 0.5, 30),
    "gpt-5.6-sol": (4, 0.4, 20),
    "gpt-5.6-terra": (2, 0.2, 12),
    "gpt-5.6-luna": (0.2, 0.02, 1.2),
    "gpt-6-astra": (10, 1, 50),
}


class Reading(TypedDict):
    used_percent: float
    resets_at: int


class Probe(TypedDict):
    cell: str
    model: str
    effort: str
    started: str
    ok: bool
    events: int
    session_id: str
    tokens: dict[str, int]
    quota: dict[str, Reading]


@dataclass(frozen=True)
class Summary:
    cell: str
    model: str
    effort: str
    calls: int
    fresh: int
    cached: int
    output: int
    reasoning_subset: int
    api_usd: float
    five_hour_points: float
    weekly_points: float
    five_hour_usd_lower: float
    five_hour_usd_upper: float | None
    weekly_usd_lower: float
    weekly_usd_upper: float | None


@dataclass(frozen=True)
class Interval:
    call: Probe
    before: Probe
    after: Probe


@dataclass(frozen=True)
class Calibration:
    model: str
    segment: str
    lag_calls: int
    calls: int
    window_minutes: str
    usd_lower: float
    usd_upper: float | None
    result: str


def load_probes() -> list[Probe]:
    with urllib.request.urlopen(URL, timeout=30) as response:
        raw: bytes = response.read()
    if hashlib.sha256(raw).hexdigest() != DIGEST:
        raise ValueError(f"Different experiment snapshot at {URL}")
    records: list[Probe] = [json.loads(line) for line in raw.splitlines() if line]
    # This block contains all effort cells and uses one request per fresh session.
    block: list[Probe] = [
        r for r in records if "2026-09-09T00" <= r["started"] < "2026-09-09T04"
    ]
    assert len({r["session_id"] for r in block}) == len(block) == 296
    assert all(r["ok"] and r["events"] == 1 for r in block)
    for window in ("300", "10080"):
        resets: list[int] = [r["quota"][window]["resets_at"] for r in block]
        # Reported reset times jitter by seconds even when the meter is monotone.
        assert max(resets) - min(resets) <= 5
    return block


def envelope(usd: float, points: float) -> tuple[float, float | None]:
    """Two quantized endpoints imply up to one point of error in their difference."""
    low: float = round(100 * usd / (points + 1), 4)
    high: float | None = round(100 * usd / (points - 1), 4) if points > 1 else None
    return low, high


def align(block: list[Probe], lag: int) -> list[Interval]:
    # A 47-minute gap separates two campaigns; omit the interval spanning it.
    return [
        Interval(first if lag else second, first, second)
        for first, second in pairwise(block)
        if (
            datetime.fromisoformat(second["started"])
            - datetime.fromisoformat(first["started"])
        ).total_seconds()
        <= 180
    ]


def api_usd(model: str, fresh: int, cached: int, output: int) -> float:
    a, b, c = RATES[model]
    return (a * fresh + b * cached + c * output) / 1e6


def calibrate(
    series: list[Interval], model: str, efforts_only: bool, lag: int, window: str
) -> Calibration:
    """Intersect all pairwise rounding constraints in each uninterrupted run."""
    low, high = 0.0, inf
    count: int = 0
    prefixes: list[tuple[float, float]] = []
    spend: float = 0
    previous: Probe | None = None
    for pair in series:
        probe: Probe = pair.call
        if probe["model"] != model or (
            efforts_only and not probe["cell"].startswith(("effort/", "astra/"))
        ):
            continue
        if previous is not pair.before:
            spend = 0
            prefixes = [(0.0, pair.before["quota"][window]["used_percent"])]
        previous = pair.after
        tokens: dict[str, int] = probe["tokens"]
        cached: int = tokens["cached_input_tokens"]
        spend += api_usd(
            model, tokens["input_tokens"] - cached, cached, tokens["output_tokens"]
        )
        count += 1
        reading: float = pair.after["quota"][window]["used_percent"]
        for start_cost, start_reading in prefixes:
            delta: float = reading - start_reading
            cost: float = spend - start_cost
            low = max(low, 100 * cost / (delta + 1))
            if delta > 1:
                high = min(high, 100 * cost / (delta - 1))
        prefixes.append((spend, reading))
    result: str = (
        "lower_only" if high == inf else "compatible" if low < high else "empty"
    )
    return Calibration(
        model,
        "effort" if efforts_only else "all",
        lag,
        count,
        window,
        round(low, 5),
        round(high, 5) if high < inf else None,
        result,
    )


def summarize(cell: str, data: list[Probe], end: Probe) -> Summary:
    model: str = data[0]["model"]
    fresh: int = sum(r["tokens"]["input_tokens"] for r in data)
    cached: int = sum(r["tokens"]["cached_input_tokens"] for r in data)
    fresh -= cached
    output: int = sum(r["tokens"]["output_tokens"] for r in data)
    reasoning: int = sum(r["tokens"]["reasoning_output_tokens"] for r in data)
    assert all(r["tokens"]["cache_write_input_tokens"] == 0 for r in data)
    usd: float = api_usd(model, fresh, cached, output)

    def movement(window: str) -> float:
        return (
            end["quota"][window]["used_percent"]
            - data[0]["quota"][window]["used_percent"]
        )

    burst: float = movement("300")
    week: float = movement("10080")
    return Summary(
        cell,
        model,
        data[0]["effort"],
        len(data),
        fresh,
        cached,
        output,
        reasoning,
        round(usd, 8),
        burst,
        week,
        *envelope(usd, burst),
        *envelope(usd, week),
    )


def write_rows(name: str, rows: list[Summary] | list[Calibration]) -> None:
    with (Path(__file__).resolve().parents[2] / "data/quotas" / name).open(
        "w", newline="", encoding="utf-8"
    ) as out:
        writer: csv.DictWriter[str] = csv.DictWriter(
            out, fieldnames=list(asdict(rows[0])), lineterminator="\n"
        )
        writer.writeheader()
        writer.writerows(asdict(row) for row in rows)


def main() -> None:
    block: list[Probe] = load_probes()
    rows: list[Summary] = []
    # The source found that readings lag the charged request by one call.
    for cell, group in groupby(align(block, 1), key=lambda r: r.call["cell"]):
        data: list[Interval] = list(group)
        rows.append(summarize(cell, [r.call for r in data], data[-1].after))
    write_rows("effort_probes.csv", rows)
    fits: list[Calibration] = []
    for lag in (1, 0):
        series: list[Interval] = align(block, lag)
        for model in RATES:
            for window in ("300", "10080"):
                fits.append(calibrate(series, model, False, lag, window))
                if model in ("gpt-5.6-sol", "gpt-6-astra"):
                    fits.append(calibrate(series, model, True, lag, window))
    write_rows("probe_calibrations.csv", fits)


if __name__ == "__main__":
    main()
