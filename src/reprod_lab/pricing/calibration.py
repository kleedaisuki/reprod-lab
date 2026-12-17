"""Alternative measured denominators, scoped by account, model and effort."""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Iterator, Mapping
from dataclasses import replace
from math import isfinite
from pathlib import Path

from reprod_lab.catalog import Row, rows
from reprod_lab.market.ledger import Listing, Shelf

type RuleKey = tuple[str, str, str]
type Rules = dict[RuleKey, Row]


def evidence(data: Path) -> Iterator[Row]:
    seen: set[str] = set()
    for name in ("openai", "claude", "google", "aggregators"):
        path: Path = data / "tier" / (name + ".csv")
        if not path.exists():
            continue
        for line, r in enumerate(rows(path), 2):
            if r["id"] in seen:
                raise ValueError(f"{path}:{line}: duplicate evidence {r['id']}")
            if r["base_multiplier"]:
                value: float = float(r["base_multiplier"])
                if not r["scenario"] or not isfinite(value) or value <= 0:
                    raise ValueError(f"{path}:{line}: invalid tier scenario")
            seen.add(r["id"])
            yield r


def rule_sets(data: Path) -> dict[str, Rules]:
    groups: defaultdict[str, Rules] = defaultdict(dict)
    for r in evidence(data):
        if not r["base_multiplier"]:
            continue
        key: RuleKey = (r["plan"], r["model"], r["effort"])
        group: Rules = groups[r["scenario"]]
        if key in group:
            raise ValueError(f"Two multipliers for {r['scenario']} / {key}")
        group[key] = r
    return dict(groups)


def lookup(rules: Rules, item: Listing) -> Row | None:
    for model, effort in (
        (item.model, item.obs.effort),
        (item.model, ""),
        ("", item.obs.effort),
        ("", ""),
    ):
        row: Row | None = rules.get((item.plan, model, effort))
        if row:
            return row
    return None


def reprice(item: Listing, rule: Row | None) -> Listing:
    if rule is None:
        return item
    factor: float = float(rule["base_multiplier"])
    # A weekly measurement identifies neither burst throughput nor labor.
    # A common weekly sublimit changes in the same proportion as the pool.
    weekly: bool = rule["scenario"].startswith(("openai_", "claude_", "google_"))
    usage: dict[str, float] = {
        k: (
            v / factor
            if (k.endswith((":week", ":fable")) if weekly else ":" in k)
            else v
        )
        for k, v in item.action.use.items()
    }
    return replace(
        item,
        action=replace(item.action, use=usage),
        meter=rule["id"],
        source=rule["source_url"],
        calibration=rule["scenario"],
        comment=rule["notes"],
    )


def apply(
    book: Mapping[Shelf, list[Listing]], data: Path, name: str
) -> dict[Shelf, list[Listing]]:
    cases: dict[str, Rules] = rule_sets(data)
    if name not in cases:
        raise ValueError(f"Unknown calibration: {name}; choose from {sorted(cases)}")
    rules: Rules = cases[name]
    return {
        key: [reprice(x, lookup(rules, x)) for x in values]
        if key[1] == "subscription"
        else values
        for key, values in book.items()
    }
