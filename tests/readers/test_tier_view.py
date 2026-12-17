"""Exercise the browser's tier comparisons against the underlying market records."""

from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path
from typing import Any

import pytest

from reprod_lab.catalog import rows
from reprod_lab.market.ledger import Listing, Shelf, write
from reprod_lab.market.sources import market
from reprod_lab.market.tier_effects import run as compute_effects
from reprod_lab.market.tiers import main_tables
from reprod_lab.readers.tiers import build


def test_tier_reader_matches_choices_and_upgrade_denominators(tmp_path: Path) -> None:
    data: Path = Path(__file__).resolve().parents[2] / "data"
    book: dict[Shelf, list[Listing]] = market(data, panels=["terminal"])
    plans: set[str] = {
        "ChatGPT Plus",
        "ChatGPT Pro 100",
        "ChatGPT Pro 200",
        "ChatGPT Pro 500",
        "OpenCode Go",
        "OpenCode Go Plus",
        "OpenCode Go Teams",
    }
    subset: dict[Shelf, list[Listing]] = {
        k: v for k, v in book.items() if k[1] == "api" or k[2] in plans
    }
    tiers: Path = tmp_path / "tiers"
    main_tables(data, subset, tiers)
    compute_effects(subset, tiers)
    write(
        tmp_path / "market/panels.csv",
        [{"panel": "terminal", "label": "终端", "unit": "AA", "metric": "binary"}],
    )
    write(
        tiers / "scenarios.csv",
        [
            {
                "panel": "terminal",
                "family": "ChatGPT",
                "plan": "ChatGPT Plus",
                "scenario": "alternative",
                "base_spi": 1,
                "spi": 0,
                "spi20": 0,
                "ratio": 0,
                "source_url": "https://example.com/",
                "notes": "</script><script>unexpected();</script>",
            }
        ],
    )
    path: Path = tiers / "index.html"
    build(tiers, path)
    html: str = path.read_text(encoding="utf-8")
    assert "<script>unexpected()" not in html
    assert "fetch(" not in html and "<script src=" not in html
    packet: dict[str, Any] = json.loads(
        html.split('id="snapshot">')[1].split("</script>")[0]
    )
    published: list[dict[str, str]] = list(rows(tiers / "levels.csv"))
    assert len(packet["tables"]["levels"]["body"]) == len(published)
    node: str | None = shutil.which("node")
    if node is None:
        return
    code: str = html.split('<script>\n"use strict";')[1].split(
        "// End of offline decision model."
    )[0]
    script: str = (
        code
        + """
const db=decode(JSON.parse(require('node:fs').readFileSync(0,'utf8')));
const data=index(db);
const answers=[];
for(const r of db.levels){
 const state={panel:r.panel,family:r.family,plan:r.plan,
      model:r.scope==='plan'?ALL:r.model,effort:r.scope==='effort'?r.effort:ALL};
 const view=options(data,state),selected=view.chosen;
 const step=compareStep(data,selected);
 answers.push([key(selected),selected.spi,selected.api_same_gain,
               selected.api_all_gain,step?.prev?.plan,step?.alternative]);
}
const curves=db.topups.map(row=>{
  const offers={upper:JSON.parse(row.inverse_upper),cash:JSON.parse(row.inverse_cash)};
  return [row.panel,row.low,row.high,...[0,.5,.55,.6,.625,.65,.7,.8,.9,1].map(q=>compareFloor(offers,q))];
});
console.log(JSON.stringify({answers,curves,zero:fmt(db.scenarios[0].spi),absent:fmt(null),
  attempted:link('javascript:alert(1)','Bad')}));
"""
    )
    received: dict[str, Any] = json.loads(
        subprocess.check_output([node, "-e", script], input=json.dumps(packet).encode())
    )
    assert received["curves"]
    for curve, r in zip(received["curves"], rows(tiers / "topups.csv"), strict=True):
        assert curve[:3] == [r["panel"], r["low"], r["high"]]
        for i, k in enumerate(
            (
                "passes",
                "floor_500",
                "floor_550",
                "floor_600",
                "floor_625",
                "floor_650",
                "floor_700",
                "floor_800",
                "floor_900",
            )
        ):
            for mode in ("upper", "cash"):
                value: str = r[f"{k}_{mode}"]
                if value:
                    assert curve[3 + i][mode] == pytest.approx(float(value), rel=1e-10)
                else:
                    assert curve[3 + i][mode] is None
        assert curve[-1]["winner"] == "neither"
    assert (
        received["zero"] == "0"
        and received["absent"] == "—"
        and received["attempted"] == ""
    )
    upgrades: dict[tuple[str, ...], dict[str, str]] = {}
    fields: tuple[str, ...] = ("panel", "family", "plan", "scope", "model", "effort")
    for record in rows(tiers / "upgrades.csv"):
        upgrades[tuple(record[k] for k in fields)] = record
    by_key: dict[tuple[str, ...], dict[str, str]] = {
        tuple(r[k] for k in fields): r for r in published
    }
    for actual, expected in zip(received["answers"], published, strict=True):
        identity: tuple[str, ...] = tuple(json.loads(actual[0]))
        assert identity == tuple(expected[k] for k in fields)
        assert actual[1:4] == [
            float(expected[k]) if expected[k] else None
            for k in ("spi", "api_same_gain", "api_all_gain")
        ]
        upgrade: dict[str, str] | None = upgrades.get(identity)
        if upgrade is None:
            assert actual[4] is None and actual[5] is None
            continue
        assert actual[4] == upgrade["prev_plan"]
        before: dict[str, str] = by_key[(*identity[:2], actual[4], *identity[3:])]
        if upgrade["topup_spi"]:
            assert actual[5] == pytest.approx(
                float(upgrade["topup_spi"]) - float(before["spi"])
            )
            assert actual[5] * float(upgrade["incremental_vs_api"]) == pytest.approx(
                float(upgrade["delta_spi"]), abs=1e-8
            )
        else:
            assert actual[5] is None
