"""Reconcile both sides of every frozen purchase switch with actual dispatch."""

import json
import shutil
import subprocess
from pathlib import Path
from typing import Any

from reprod_lab.catalog import rows
from reprod_lab.readers.budget import build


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
    """
    )
    subprocess.run([node, "-e", script], input=data.encode(), check=True)
