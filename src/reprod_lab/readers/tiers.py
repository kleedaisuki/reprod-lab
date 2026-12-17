"""Build a self-contained comparison of paid tiers at fixed levels of access."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from reprod_lab.catalog import rows
from reprod_lab.market.ledger import REFERENCE_USD_PER_CNY

_KEY: str = "panel family plan scope model effort"
_TABLES: dict[str, str] = {
    "panels": "panel label unit metric",
    "levels": _KEY
    + (
        " currency fee fee_usd spi spi20 raw_passes peak_p choices compared_choices"
        " api_same_gain api_all_gain api_equivalent_monthly api_market_equivalent_monthly effort_cost direct_cost"
        " basis calibrations meter_url grant_usd spi_with_grant fee_basis api_method"
        " best_single grant_url price_if_intro price_if_annual"
    ),
    "upgrades": _KEY
    + (
        " prev_plan fee_ratio capacity_ratio unit_ratio delta_spi incremental_vs_api"
        " common_unit_ratio access_factor winning_vs_topup same_meter_delta_spi"
        " extra_access_spi lost_access_spi matched topup_spi same_billing_unit"
    ),
    "scenarios": "panel family plan scenario base_spi spi spi20 ratio source_url notes",
    "evidence": "plan model effort client period evidence metric value low high unit reference scenario source_url notes",
    "topups": "panel low high price_delta_usd inverse_upper inverse_cash threshold_regions_q",
}
_TEXT: frozenset[str] = frozenset(
    (
        _KEY + " label unit metric currency basis calibrations meter_url prev_plan"
        " winning_vs_topup scenario source_url notes fee_basis api_method best_single grant_url"
        " client period evidence reference"
    ).split()
)


def _snapshot(tiers: Path, market: Path) -> dict[str, Any]:
    # The long evidence and pricing labels repeat on every setting. Emit
    # their dictionary once, preserving numeric precision and empty fields.
    symbols: dict[str, int] = {}
    tables: dict[str, Any] = {}
    for table, columns in _TABLES.items():
        fields: list[str] = columns.split()
        text: list[bool] = [
            key in _TEXT or (table == "topups" and key != "price_delta_usd")
            for key in fields
        ]
        body: list[list[int | float | None]] = []
        path: Path = (market if table == "panels" else tiers) / f"{table}.csv"
        if table in ("evidence", "topups") and not path.exists():
            continue
        for row in rows(path):
            if table == "topups" and "inverse_upper" not in row:
                # Earlier exports contain a few sampled floors only. They
                # cannot support an exact interactive threshold comparison.
                break
            values: list[int | float | None] = []
            for field, is_text in zip(fields, text, strict=True):
                value: str = row[field]
                if is_text:
                    values.append(symbols.setdefault(value, len(symbols)))
                else:
                    values.append(float(value) if value else None)
            body.append(values)
        tables[table] = {"fields": fields, "text": text, "body": body}
    return {
        "symbols": list(symbols),
        "tables": tables,
        "usd_per_cny": REFERENCE_USD_PER_CNY,
    }


def build(tiers: Path, destination: Path, *, market: Path | None = None) -> None:
    """Render the tier study next to its CSVs, or to a user-selected file."""
    snapshot: str = json.dumps(
        _snapshot(tiers, market if market is not None else tiers.parent / "market"),
        ensure_ascii=False,
        allow_nan=False,
        separators=(",", ":"),
    ).replace("<", "\\u003c")
    template: str = Path(__file__).with_name("tiers.html").read_text(encoding="utf-8")
    destination.parent.mkdir(exist_ok=True, parents=True)
    destination.write_text(
        template.replace("{{SNAPSHOT}}", snapshot), encoding="utf-8", newline="\n"
    )
