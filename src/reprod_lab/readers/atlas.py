"""Publish the frozen price/plan comparisons as a self-contained offline reader."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from reprod_lab.catalog import WEEKS_PER_MONTH, rows

_NUMERIC: frozenset[str] = frozenset(
    [
        "monthly_fee",
        "spi",
        "spi_per_currency",
        "spi20",
        "raw_passes",
        "p",
        "benchmark_usd_per_attempt",
        "usd_per_attempt",
        "cost_per_attempt",
        "weekly_share_per_start",
        "starts",
        "agent_seconds",
        "choices",
        "peak_p",
        "one_mode",
        "two_modes",
        "net_at_one",
        "quality",
        "models",
        "chance",
        "anchored_spi",
        "api_write_bound_usd",
        "api_short_usd",
    ]
)
_COMMON: str = (
    "panel metric channel plan model provider family weights status currency "
    "monthly_fee spi spi_per_currency spi20 raw_passes chance anchored_spi"
)
_SCORES: str = (
    _COMMON + " efforts choices peak_p one_mode two_modes net_at_one quality models"
)
_TABLES: dict[str, str] = {
    "panels": "panel label metric unit",
    "plans": _SCORES,
    "models": _SCORES,
    "rows": _COMMON
    + (
        " effort harness p benchmark_usd_per_attempt usd_per_attempt weekly_share_per_start"
        " starts method use benchmark_url meter_url comment agent_seconds cost_per_attempt"
        " calibration api_status api_method benchmark_cost_basis api_short_usd api_write_bound_usd"
    ),
}


def _snapshot(market: Path) -> dict[str, Any]:
    # Encode repeated labels and source URLs once across the four files.
    symbols: dict[str, int] = {}
    tables: dict[str, Any] = {}
    for name, keys in _TABLES.items():
        fields: list[str] = keys.split()
        text: list[bool] = [k not in _NUMERIC and k != "use" for k in fields]
        body: list[list[Any]] = []
        for r in rows(market / f"{name}.csv"):
            record: list[Any] = []
            for k, categorical in zip(fields, text, strict=True):
                raw: str = r.get(k, "")
                if categorical:
                    record.append(symbols.setdefault(raw, len(symbols)))
                elif not raw:
                    record.append(None)
                elif k == "use":
                    record.append(json.loads(raw))
                else:
                    record.append(float(raw))
            body.append(record)
        tables[name] = {"keys": fields, "text": text, "body": body}
    return {"symbols": list(symbols), "tables": tables, "weeks": WEEKS_PER_MONTH}


def build(market: Path, destination: Path) -> None:
    """Embed a market result directory; no code or data is fetched on opening."""
    data: str = json.dumps(
        _snapshot(market), ensure_ascii=False, allow_nan=False, separators=(",", ":")
    ).replace("<", "\\u003c")
    page: str = Path(__file__).with_name("atlas.html").read_text(encoding="utf-8")
    destination.parent.mkdir(exist_ok=True, parents=True)
    destination.write_text(
        page.replace("{{SNAPSHOT}}", data), encoding="utf-8", newline="\n"
    )
