"""Reproduce the numeric Zapier AutomationBench 1.5.3 snapshot and retry bounds."""

import csv
import hashlib
import json
from decimal import Decimal
from pathlib import Path
from typing import Any
from urllib.request import urlopen

ROOT: Path = Path(__file__).resolve().parents[2]
OUTPUT: Path = ROOT / "data" / "benchmarks" / "automation.csv"
# Public static leaderboard asset linked from https://zapier.com/benchmarks.
SOURCE: str = (
    "https://framerusercontent.com/sites/4WTSl4BNjd1q9QFEFibC6h/"
    "MNsf504AbrREP6SvJr34fgVxXDRwbazdBMGdg53E1is.CTTInO2w.mjs"
)
SHA256: str = "02d9fb7e57cf89648bab1f127fe165173e97b01a5c8bef664925bf0fa195e91b"
TASKS: int = 100
TRIALS: int = 5


def rate(value: str) -> Decimal:
    return Decimal(value.removesuffix("%")) / 100


def two_trial_bounds(
    one: Decimal, any_five: Decimal, all_five: Decimal
) -> tuple[Decimal, Decimal]:
    """Sharp empirical pass@2 range for two random distinct trials per task."""
    counts: tuple[Decimal, ...] = (
        one * TRIALS * TASKS,
        any_five * TASKS,
        all_five * TASKS,
    )
    if any(n != int(n) for n in counts):
        raise ValueError(f"Fractional observed outcome count: {counts}")
    wins, any_count, all_count = map(int, counts)
    mixed: int = any_count - all_count
    excess: int = wins - TRIALS * all_count - mixed
    if not (0 <= all_count <= any_count <= TASKS and 0 <= excess <= 3 * mixed):
        raise ValueError(f"Incompatible five-trial counts: {counts}")
    # Of the mixed tasks, those passing 2 or 3 times (rather than 1 or 4)
    # add two more fail-then-pass ordered pairs. See docs/sources/benchmark-evidence.md.
    least: int = int(excess % 3 != 0)
    most: int = min(mixed, excess, 3 * mixed - excess)
    return (
        one + Decimal(4 * mixed + 2 * least) / (20 * TASKS),
        one + Decimal(4 * mixed + 2 * most) / (20 * TASKS),
    )


def main() -> None:
    with urlopen(SOURCE, timeout=60) as response:
        asset: bytes = response.read()
    if hashlib.sha256(asset).hexdigest() != SHA256:
        raise ValueError(f"Leaderboard asset changed: {SOURCE}")
    # Read only the published table as data. The site also embeds a separate
    # 1.0.6 archive whose tasks, trial count and success metrics differ.
    text: str = asset.decode("utf-8")
    start: int = text.index("[[1,`Gemini 4 Neon (XHigh)")
    table: list[list[Any]] = json.JSONDecoder().raw_decode(
        text[start:].replace("`", '"')
    )[0]
    if len(table) != 123 or len({row[1] for row in table}) != len(table):
        raise ValueError("Expected 123 distinct model settings")
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    with OUTPUT.open("w", newline="", encoding="utf-8") as file:
        writer: Any = csv.writer(file, lineterminator="\n")
        writer.writerow(
            (
                "benchmark",
                "version",
                "model",
                "effort",
                "tasks",
                "trials_per_task",
                "pass_at_1",
                "pass_at_5",
                "pass_all_5",
                "cost_usd",
                "mastery",
                "tool_calls",
                "promo",
                "pass_at_2_min",
                "pass_at_2_max",
            )
        )
        for _, name, single, every, once, cost, mastery, tool_calls in table:
            model, _, setting = name.rpartition(" (")
            effort: str = setting.removesuffix(")").lower()
            one, any_five, all_five = map(rate, (single, once, every))
            writer.writerow(
                (
                    "AutomationBench",
                    "1.5.3",
                    model,
                    effort,
                    TASKS,
                    TRIALS,
                    one,
                    any_five,
                    all_five,
                    cost.strip("$*"),
                    rate(mastery),
                    tool_calls,
                    int("*" in cost),
                    *two_trial_bounds(one, any_five, all_five),
                )
            )
    print(
        f"Extracted {len(table)} model settings from {len({row[1].split(' (')[0] for row in table})} models"
    )


if __name__ == "__main__":
    main()
