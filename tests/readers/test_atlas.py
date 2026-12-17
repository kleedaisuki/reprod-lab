"""Reconcile the offline menu reader with the research engine and small exact searches."""

import json
import shutil
import subprocess
from itertools import combinations
from pathlib import Path
from typing import Any

import pytest

from reprod_lab.capacity import Action, Allocation
from reprod_lab.catalog import rows
from reprod_lab.market.ledger import Listing, Shelf, export
from reprod_lab.market.sources import market
from reprod_lab.readers.atlas import build
from reprod_lab.saturation import Spectrum


def test_atlas_dispatch_and_evidence(tmp_path: Path) -> None:
    root: Path = Path(__file__).resolve().parents[2]
    book: dict[Shelf, list[Listing]] = market(root / "data", panels=("terminal",))
    export(book, tmp_path)
    dest: Path = tmp_path / "atlas.html"
    build(tmp_path, dest)
    page: str = dest.read_text(encoding="utf-8")
    packet: dict[str, Any] = json.loads(
        page.split('id="snapshot">')[1].split("</script>")[0]
    )
    assert len(packet["tables"]["rows"]["body"]) == sum(len(v) for v in book.values())
    assert "<script src=" not in page and "fetch(" not in page
    node: str | None = shutil.which("node")
    if node is None:
        return
    solver: str = page[
        page.index("function projectStarts") : page.index("// === End solver")
    ]
    decode: str = page[
        page.index("function decode()") : page.index("const db=decode()")
    ]
    driver: str = (
        solver
        + decode
        + """
    const raw=require('node:fs').readFileSync(0,'utf8');
    const $=()=>({textContent:raw});
    const db=decode();
    const answers=[];
    for (const plan of db.plans){
      const options=db.rows.filter(r=>r.plan===plan.plan&&r.channel===plan.channel);
      const full=optimize(options);
      const short=optimize(options,2);
      const net=optimize(options,2,.61,.25,"net");
      answers.push([full.spi, full.hull.at(-1)?.s??0, short.spi, net.best?.net??0]);
    }
    console.log(JSON.stringify(answers));
    """
    )
    result: list[list[float]] = json.loads(
        subprocess.check_output([node, "-e", driver], input=json.dumps(packet).encode())
    )
    for r, actual in zip(rows(tmp_path / "plans.csv"), result, strict=True):
        assert actual[:2] == pytest.approx([float(r["spi"]), float(r["raw_passes"])])
        if r["single_pool"] == "1":
            assert actual[2] == pytest.approx(float(r["two_modes"]))
        if r["plan"] in ("Claude Max", "Claude Ultra", "ChatGPT Plus"):
            choices: list[Action] = [
                x.action for x in book["terminal", "subscription", r["plan"]]
            ]
            index: float = 0
            net: float = 0
            for pair in combinations(choices, 2):
                spec: Spectrum = Spectrum.of(pair)
                index = max(index, spec.index)
                candidate: Allocation | None = spec.curve.choose(0.61)
                if candidate:
                    net = max(net, 1.25 * candidate.solved - 0.25 * candidate.jobs)
                for knot in spec.curve.knots:
                    if knot.p >= 0.61:
                        net = max(net, (knot.p * 1.25 - 0.25) / knot.cost)
            assert actual[2:] == pytest.approx([index, net])
