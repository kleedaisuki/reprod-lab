"""Publish the certified shared-menu choices and their per-panel witnesses."""

from __future__ import annotations

import json
from math import isclose
from pathlib import Path
from typing import Any

from reprod_lab.catalog import Row, rows
from reprod_lab.market.ledger import PANELS_ZH

type Data = dict[str, Any]
type Key = tuple[str, ...]
type Witness = tuple[float, float, float, float, tuple[str, ...], tuple[str, ...]]

_CASE: tuple[str, ...] = ("channel", "plan", "suite", "group_by", "baseline", "chance")
_RULE: tuple[str, ...] = ("weights", "aggregation", "missing")


def _key(row: Row, fields: tuple[str, ...]) -> Key:
    return tuple(row[k] for k in fields)


def _snapshot(folder: Path) -> Data:
    cases: dict[Key, Data] = {}
    for r in rows(folder / "coverage.csv"):
        cases[_key(r, _CASE)] = {
            **{name: r[name] for name in _CASE},
            "status": r["status"],
            "reason": r["reason"],
            "panels": json.loads(r["panels"]),
            "rules": {},
        }

    def rule(r: Row) -> str:
        return "_".join(_key(r, _RULE))

    def menu(r: Row) -> Data:
        case: Data = cases[_key(r, _CASE)]
        return case["rules"].setdefault(rule(r), {}).setdefault(r["k"], {})

    for r in rows(folder / "menus.csv"):
        menu(r).update(
            selected=json.loads(r["selected"]),
            score=float(r["score"]),
            greedy=json.loads(r["greedy_selected"]),
            greedyScore=float(r["greedy_score"]),
            eligible=int(r["eligible"]),
            panels={},
        )
    # Many risk settings select exactly the same dispatch frontier. Store the
    # physical observations once, separately from their scenario weights.
    witnesses: dict[Witness, int] = {}
    for r in rows(folder / "panels.csv"):
        choice: Data = menu(r)
        ratio: float = float(r["retention"])
        full: float = float(r["full_spi"])
        selected: float = float(r["selected_spi"])
        if (
            json.loads(r["selected"]) != choice["selected"]
            or full <= 0
            or not isclose(selected, ratio * full, abs_tol=1e-10)
        ):
            raise ValueError(f"Inconsistent robust menu for {r['plan']} / {r['panel']}")
        witness: Witness = (
            full,
            selected,
            ratio,
            float(r["anchor"]),
            tuple(json.loads(r["unmeasured"])),
            tuple(json.loads(r["active_modes"])),
        )
        choice["panels"][r["panel"]] = [
            witnesses.setdefault(witness, len(witnesses)),
            float(r["worst_weight"]),
        ]
    for case in cases.values():
        if (case["status"] == "unsupported") == bool(case["rules"]):
            raise ValueError(f"Inconsistent coverage: {case['plan']} / {case['suite']}")
        for choices in case["rules"].values():
            for record in choices.values():
                if set(record["panels"]) != set(case["panels"]):
                    raise ValueError(f"Incomplete robust witnesses: {case['plan']}")
    return {
        "cases": list(cases.values()),
        "data": list(witnesses),
        "labels": {
            key: PANELS_ZH.get(key, (key, key))[0]
            for case in cases.values()
            for key in case["panels"]
        },
    }


def build(root: Path) -> None:
    """Write a portable offline reader; root is the study's results directory."""
    folder: Path = root / "robust"
    payload: str = json.dumps(
        _snapshot(folder), ensure_ascii=False, allow_nan=False, separators=(",", ":")
    ).replace("<", "\\u003c")
    template: str = Path(__file__).with_suffix(".html").read_text(encoding="utf-8")
    (folder / "chooser.html").write_text(
        template.replace("{{SNAPSHOT}}", payload), encoding="utf-8", newline="\n"
    )
