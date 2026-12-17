"""Reconcile both sides of every frozen purchase switch with actual dispatch."""

import json
import shutil
import subprocess
from pathlib import Path
from typing import Any

from reprod_lab.catalog import rows
from reprod_lab.readers.budget import _quality, build


def test_pre_quality_publication_remains_readable(tmp_path: Path) -> None:
    assert _quality(tmp_path / "quality.csv", {}) == {}


def test_offline_budget_bands(tmp_path: Path) -> None:
    directory: Path = Path(__file__).resolve().parents[2] / "results/portfolio"
    destination: Path = tmp_path / "chooser.html"
    build(directory, destination)
    html: str = destination.read_text(encoding="utf-8")
    data: str = html.split('id="payload">')[1].split("</script>")[0]
    decoded: dict[str, Any] = json.loads(data)
    assert decoded["specs"] == json.loads(
        (directory / "scenarios.json").read_text(encoding="utf-8")
    )
    assert sum(
        len(s["bands"])
        for group in decoded["schedules"].values()
        for s in group.values()
    ) == sum(1 for _ in rows(directory / "budgets.csv"))
    for key, file in (("quality", "quality.csv"), ("qualitySPI", "quality_spi.csv")):
        assert sum(
            len(bands) for panel in decoded[key].values() for bands in panel.values()
        ) == sum(1 for _ in rows(directory / file))
    node: str | None = shutil.which("node")
    if node is None:
        return
    script: str = (
        html[html.index("function evaluate(") : html.index("function getPolicy(")]
        + """
    const D=JSON.parse(require('node:fs').readFileSync(0,'utf8'));
    const check=(actual,expected,key)=>{
      if(!(Math.abs(actual-expected)<1e-8*Math.max(1,expected)))throw new Error(key+": "+actual+" vs "+expected);
    };
    for (const [panel,goals] of Object.entries(D.schedules)){
      const lanes=D.lanes[panel];
      for (const [goal,curve] of Object.entries(goals)){
        curve.bands.forEach(([a,b],pos)=>{
          for (const cash of [a,b==null?a+15:(a+b)/2]){
            const r=evaluate(curve,cash),key=[panel,goal,cash];
            check(r.pos,pos,key);
            const sources=r.plans.map(k=>[lanes[k].policy,1]);
            if(r.api>0)sources.push([lanes.API.policy,r.api]);
            const mix=combine(sources,goal==="passes"?0:goal==="net" ? 0.5 : null);
            const passes=mix.reduce((v,[i,n])=>v+n*D.items[i][4],0);
            const starts=mix.reduce((v,[i,n])=>v+n,0);
            // The common-price centroid delivers SPI divided by the peak price.
            const peak=Math.max(0,...sources.flatMap(([p])=>p.map(row=>row[1])));
            check(goal==="passes"?passes:goal==="net"?2*passes-starts:passes*peak,r.value,key);
          }
        });
      }
    }
    for(const [name,goal] of Object.entries(D.cases)){
      const s=goal.spi;
      const weighted=combine([[s.intervals,1]],null);
      const counts=new Map(weighted);
      for(const [i,n] of s.dispatch)check(counts.get(i)||0,n,name);
    }
    // Reconstruct allocations from independent lane prices, including both
    // sides of every discontinuity. A global quality floor binds on all starts.
    for(const [panel,cases] of Object.entries(D.quality)){
      for(const [budget,bands] of Object.entries(cases)){
        const lanes=D.lanes[panel],hull=renewalHull(bands),spi=D.qualitySPI[panel][budget];
        for(const b of bands){
          const vertices=operatingPoints(lanes,b.plans,b.api);
          for(const q of [(b.q_lo+b.q_hi)/2,b.q_hi]){
            const key=[panel,budget,q];
            const fixed=floorAt(bands,q),mix=floorDispatch(vertices,q);
            if(fixed.band!==b||!mix||mix.p<q-1e-10)throw new Error(key+": floor");
            check(fixed.value,mix.s,key);
            check(mix.choices.reduce((s,[i,n])=>s+D.items[i][4]*n,0),mix.s,key);
            const alternative=floorAt(spi,q),renewal=renewalAt(hull,q,fixed);
            if(alternative&&alternative.value>fixed.value*(1+1e-8))throw new Error(key+": SPI");
            if(!renewal.phases.length)continue;
            const [a,z]=renewal.phases;
            check(a.time+z.time,1,key);
            check(a.time*a.passes_hi+z.time*z.passes_hi,renewal.value,key);
            check(renewal.value/(a.time/a.d_hi+z.time/z.d_hi),q,key);
          }
        }
        check(floorAt(bands,0).value,bands[0].passes_lo,panel);
      }
    }
    // At 67% the high-output seat alone is infeasible. A fractional seat
    // would be wrong in the fixed comparison, yet rotation at renewals works.
    const example=D.quality.terminal["20"],fixed=floorAt(example,.67);
    const rotation=renewalAt(renewalHull(example),.67,fixed);
    if(!(fixed.value<4 && rotation.value>10 && rotation.phases.length===2))
      throw new Error("fixed purchase and renewal rotation were conflated");
    """
    )
    subprocess.run([node, "-e", script], input=data.encode(), check=True)
