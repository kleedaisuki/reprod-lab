"""Reproduce the two different decisions: transferring a model and an effort."""

from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path
from typing import Any

import pytest

from reprod_lab.catalog import rows
from reprod_lab.market.ledger import Listing, Shelf, export
from reprod_lab.market.sources import market
from reprod_lab.readers.transfer import build
from reprod_lab.research.properties import run


def test_offline_transfer_preserves_direction_and_cohort(tmp_path: Path) -> None:
    data: Path = Path(__file__).resolve().parents[2] / "data"
    panels: tuple[str, ...] = (
        "terminal",
        "science",
        "documents",
        "automation",
        "automation_legacy",
    )
    book: dict[Shelf, list[Listing]] = {
        key: items
        for key, items in market(data, panels=panels).items()
        if key[1] == "api" or key[2] == "ChatGPT Plus"
    }
    export(book, tmp_path / "market")
    study: Path = tmp_path / "properties"
    run(tmp_path / "market", study)
    labels: Path = tmp_path / "market" / "panels.csv"
    labels.write_text(
        labels.read_text(encoding="utf-8").replace(
            "GDP.pdf", "GDP.pdf</script><script>unexpected()</script>"
        ),
        encoding="utf-8",
    )
    build(tmp_path)
    page: str = (study / "index.html").read_text(encoding="utf-8")
    assert "fetch(" not in page and "<script src=" not in page
    assert "<script>unexpected()" not in page
    packet: str = page.split('id="snapshot">')[1].split("</script>")[0]
    db: dict[str, Any] = json.loads(packet)
    assert "unexpected()" in db["panels"]["documents"]["unit"]
    assert db["blockPanels"]["domains"] == list(panels[:4])
    assert {lane["channel"] for lane in db["lanes"]} == {"api", "subscription"}
    assert len(db["billing"]) == sum(1 for _ in rows(study / "billing.csv"))
    assert sum(len(lane["pairs"]) for lane in db["lanes"]) == sum(
        1 for name in ("balanced", "across") for _ in rows(study / f"{name}.csv")
    )
    node: str | None = shutil.which("node")
    if node is None:
        return
    logic: str = page.split('<script>\n"use strict";')[1].split(
        "// End of transfer model."
    )[0]
    driver: str = (
        logic
        + """
const db=JSON.parse(require('node:fs').readFileSync(0,'utf8'));
const pairs=decodeLane(db,db.lanes.find(l=>l.channel==="api"));
const go=(source,target,block,scope)=>{
 const v=pairOptions(db,pairs,{source,target,block,scope});
 return analysis(db,v.pair,source);
};
for(const lane of db.lanes)for(const p of decodeLane(db,lane)) {
 const c=analysis(db,p,p.panel_a);
 if(c.rows.length!==p.n||c.flips.length!==p.flips||c.flips.filter(f=>f.robust).length!==p.robust_flips)
  throw Error("Inconsistent reversals: "+[p.panel_a,p.panel_b,p.scope,p.block]);
}
const original=go("science","documents","domains","menu");
const reverse=go("documents","science","domains","menu");
const shared=go("science","documents","","shared");
const fixed=go("science","documents","","fixed");
const efforts=go("terminal","automation_legacy","","shared");
const model=efforts.rows.find(m=>m.name==="GPT-6.2 Astra");
const tied=rank([{a:{spi:1}},{a:{spi:4}},{a:{spi:1}}],"a");
const row=billingOptions(db,{billPanel:"terminal",billPlan:"ChatGPT Plus"}).pair;
const price=analysis(db,row,"api");
const flipped=analysis(db,row,"subscription");
const matched=price.rows.reduce((total,x)=>{
 if(x.a.peak!==x.b.peak||Object.keys(x.a.scores).sort().join()!==Object.keys(x.b.scores).sort().join())
  throw Error("Billing should only replace the meter");
 return total+Object.keys(x.a.scores).length;
},0);
console.log(JSON.stringify({
 counts:[original.rows.length,original.flips.length,original.flips.filter(f=>f.robust).length],
 change:[original.a[0].name,original.a[0].b.rank,original.b[0].name,original.b[0].a.rank],
 keeps:[original.keep,reverse.keep,original.shortlist],
 shared:[shared.rows.length,shared.leader],
 fixed:[fixed.rows.length,fixed.leader],
 settings:[model.a.effort,model.b.effort],
 hold:[frozenEffort(model.a,model.b).retained,frozenEffort(model.b,model.a).retained],
 price:[price.leader,price.targetLeader,price.rows.length,matched,price.flips.length],
 swap:[price.keep,flipped.keep,price.a[0].b.spi/price.a[0].a.spi],
 tied:tied.map(x=>x.a.rank)
}));
"""
    )
    seen: dict[str, Any] = json.loads(
        subprocess.check_output([node, "-e", driver], input=packet.encode())
    )
    assert seen["counts"] == [20, 101, 84]
    assert seen["change"] == ["GPT-6.3 Astra", 16, "GPT-6 Luna", 11]
    assert seen["keeps"] == pytest.approx([0.058155759, 0.060790424, 0.35233037])
    assert seen["shared"] == [50, "GPT-6.2 Sol"]
    assert seen["fixed"] == [50, "Muse Ember 1.1"]
    assert seen["settings"] == ["low", "medium"]
    assert seen["hold"] == pytest.approx([0.89595925, 0.60821486])
    assert seen["price"] == ["GPT-6.2 Sol", "GPT-6.3 Astra", 8, 43, 3]
    assert seen["swap"] == pytest.approx([0.49469119, 0.88580969, 10.174613])
    assert seen["tied"] == [1, 2.5, 2.5]
