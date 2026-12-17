"""Build the offline transfer reader from the ledger and its paired analyses.

The displayed aggregate statistics come from the research tables. For a model
drill-down, retain unrounded values computed from the same matched menus;
the eight-digit bridge export is too coarse for ties and ±10% boundaries.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from reprod_lab.catalog import Row, rows
from reprod_lab.market.ledger import BUDGET
from reprod_lab.research.properties import BLOCKS, Cell, Lane, Panels, _common, _read

type Value = str | int | float | None
type Score = tuple[float, float, str, tuple[tuple[str, float], ...]]

_PAIR_KEYS: tuple[str, ...] = (
    "panel_a",
    "panel_b",
    "scope",
    "block",
    "n",
    "n_positive",
    "same_efforts",
    "rho",
    "rho_peak",
    "rho_raw",
    "rho_cheap",
    "rho_drop_provider_min",
    "rho_drop_provider_max",
    "median_scale",
    "residual_factor",
    "pairs",
    "strict",
    "flips",
    "robust_pairs",
    "robust_flips",
    "leader_a",
    "leader_b",
    "a_on_b",
    "b_on_a",
    "a3_on_b",
    "b3_on_a",
)
_LABELS: frozenset[str] = frozenset(
    [
        "channel",
        "plan",
        "currency",
        "panel",
        "panel_a",
        "panel_b",
        "scope",
        "block",
        "chance_leader",
        "spi_leader",
        "peak_leader",
        "leader_a",
        "leader_b",
        "api_leader",
        "sub_leader",
    ]
)


def _value(key: str, raw: str) -> Value:
    if key in _LABELS:
        return raw
    if not raw:
        return None
    return int(raw) if raw.isdecimal() else float(raw)


def _key(row: Row) -> Lane:
    return row["channel"], row["plan"], row["currency"]


@dataclass
class _Cells:
    """Share equal menus, retaining even the non-winning settings for replay."""

    models: dict[str, int] = field(default_factory=dict)
    scores: dict[Score, int] = field(default_factory=dict)

    def index(self, cell: Cell) -> int:
        # A dominated setting can still be the source leader on another
        # workload. Its target H is needed to price a frozen effort choice.
        options: tuple[tuple[str, float], ...] = (
            tuple(cell.row_scores.items()) if len(cell.actions) > 1 else ()
        )
        key: Score = (cell.i, cell.peak, cell.best_h, options)
        return self.scores.setdefault(key, len(self.scores))

    def records(self) -> list[list[Any]]:
        # A singleton's only single-effort score is its integrated SPI.
        return [
            [spi, peak, best, dict(options)] if options else [spi, peak, best]
            for spi, peak, best, options in self.scores
        ]

    def pair(self, boards: Panels, row: Row) -> list[int]:
        panels: tuple[str, str] = (row["panel_a"], row["panel_b"])
        block: str = row.get("block", "")
        selected: tuple[str, ...] = BLOCKS[block] if block else panels
        left: int = selected.index(panels[0])
        right: int = selected.index(panels[1])
        matched: dict[str, list[Cell]] = _common(
            [boards[p] for p in selected], row["scope"]
        )
        return self.items(matched, row, left, right)

    def items(
        self, matched: dict[str, list[Cell]], row: Row, left: int, right: int
    ) -> list[int]:
        if len(matched) != int(row["n"]):
            raise ValueError(
                f"{_key(row)} {row.get('panel', row.get('panel_a'))}: "
                f"comparison reports {row['n']} models, market contains {len(matched)}"
            )
        # Flat triples avoid a nested object per model for every pair direction.
        indices: list[int] = []
        for model, cells in matched.items():
            indices.extend(
                (
                    self.models.setdefault(model, len(self.models)),
                    self.index(cells[left]),
                    self.index(cells[right]),
                )
            )
        return indices


def build_transfer_data(results: Path) -> dict[str, Any]:
    """Return one self-contained snapshot. All cells use 20 local units/month."""
    market: Path = results / "market"
    properties: Path = results / "properties"
    panels: dict[str, dict[str, str]] = {
        r["panel"]: {"label": r["label"], "unit": r["unit"]}
        for r in rows(market / "panels.csv")
        if r["metric"] == "binary"
    }
    source: dict[Lane, Panels] = _read(market)
    within: dict[Lane, dict[str, dict[str, Value]]] = {}
    for row in rows(properties / "within.csv"):
        key: Lane = _key(row)
        panel: str = row["panel"]
        if panel not in panels or len(source[key][panel]) != int(row["n"]):
            raise ValueError(
                f"{key} {panel}: incompatible market and within-board cohort"
            )
        within.setdefault(key, {})[panel] = {k: _value(k, v) for k, v in row.items()}

    compressed: _Cells = _Cells()
    pairs: dict[Lane, list[list[Any]]] = {}
    for filename in ("across.csv", "balanced.csv"):
        path: Path = properties / filename
        if not path.is_file():
            # A filtered run can cover just two panels or only singleton menus.
            continue
        for row in rows(path):
            key = _key(row)
            values: list[Any] = [_value(k, row.get(k, "")) for k in _PAIR_KEYS]
            values.append(compressed.pair(source[key], row))
            pairs.setdefault(key, []).append(values)

    billing: list[dict[str, Any]] = []
    billing_path: Path = properties / "billing.csv"
    if billing_path.is_file():
        api: Panels = next(
            boards for lane, boards in source.items() if lane[0] == "api"
        )
        for row in rows(billing_path):
            panel = row["panel"]
            matched: dict[str, list[Cell]] = _common(
                [api[panel], source[_key(row)][panel]], "shared"
            )
            billing.append(
                {
                    **{k: _value(k, v) for k, v in row.items()},
                    "items": compressed.items(matched, row, 0, 1),
                }
            )

    return {
        "budget": BUDGET,
        "panels": panels,
        "billing": billing,
        "blockPanels": {name: list(group) for name, group in BLOCKS.items()},
        "availableFiles": [
            name
            for name in (
                "across",
                "balanced",
                "within",
                "bridges",
                "billing",
                "exchange",
            )
            if (properties / f"{name}.csv").is_file()
        ],
        "models": list(compressed.models),
        "cells": compressed.records(),
        "pairKeys": [*_PAIR_KEYS, "items"],
        "lanes": [
            {
                "channel": lane[0],
                "plan": lane[1],
                "currency": lane[2],
                "within": within[lane],
                "pairs": records,
            }
            for lane, records in pairs.items()
        ],
    }
