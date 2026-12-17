"""Check the downloadable reader against the Python optimizer."""

import json
import shutil
import subprocess
from pathlib import Path
from typing import Any

import pytest

from reprod_lab.capacity import Allocation
from reprod_lab.catalog import Catalog, rows
from reprod_lab.metering import Scenario
from reprod_lab.readers.calculator import PANELS, build
from reprod_lab.saturation import Center, FixedMix, Spectrum, board_row
from reprod_lab.study.baseline import WORKWEEK, Offer, compare


def test_offline_export(tmp_path: Path) -> None:
    root: Path = Path(__file__).resolve().parents[2]
    catalog: Catalog = Catalog.load(root / "data")
    replay: Path = root / "results/baseline/replay/replay.csv"
    output: Path = tmp_path / "interactive" / "calculator.html"
    build(catalog, output, replay_path=replay if replay.exists() else None)
    html: str = output.read_text(encoding="utf-8")
    source: str = html.split('id="snapshot">')[1].split("</script>")[0]
    snapshot: dict[str, Any] = json.loads(source)
    assert set(snapshot["data"]) == set(PANELS)
    assert set(snapshot["main"]) <= set(snapshot["data"]["terminal"]["base"])
    assert "<script src=" not in html and "fetch(" not in html
    if replay.exists():
        base: dict[str, Any] = snapshot["replay"]["base"]
        for r in rows(replay):
            if r["scenario"] != "base" or r["method"] not in base:
                continue
            observed: dict[str, Any] = base[r["method"]][r["plan"]]
            assert observed["mean"] == float(r["mean"])
            assert observed["shares"] == json.loads(r["planned_first_shares"])
            assert observed["pr"] == float(r["pr_at_least_12"])
            if r.get("weeks_reaching_each_target"):
                assert observed["reaches"][11] / observed["n"] == observed["pr"]
                assert sum(observed["reaches"]) / observed["n"] == observed["mean"]
                assert sum(
                    (n / observed["n"]) ** 2 for n in observed["reaches"]
                ) == pytest.approx(observed["steady"])
    else:
        assert snapshot["replay"] is None
    # Optional cross-language differential check; the product needs only
    # a browser, even on computers without a local JavaScript toolchain.
    node: str | None = shutil.which("node")
    if node is None:
        return
    code: str = html[html.index("function choose(") : html.index("function detail(")]
    queries: list[list[Any]] = []
    for panel, case, scenario in [
        ("terminal", "base", Scenario()),
        ("vals", "work", WORKWEEK),
        ("native", "five", Scenario(windows=5)),
    ]:
        for item in compare(catalog, panel, scenario):
            for floor, demand in [(0, None), (0.50, 20), (0.60, 50), (1, 100)]:
                allocation: Allocation | None = item.curve.choose(floor, demand)
                expected: dict[str, Any] | None = None
                if allocation:
                    expected = {
                        "solved": allocation.solved,
                        "jobs": allocation.jobs,
                        "shares": {
                            str(i): allocation.shares[q.action.label]
                            for i, q in enumerate(item.quotes)
                            if q.action.label in allocation.shares
                        },
                    }
                queries.append([panel, case, item.plan, floor, demand, expected])
    script: str = (
        code
        + """
    const [db,queries]=JSON.parse(require('node:fs').readFileSync(0,'utf8'));
    console.log(JSON.stringify(queries.map(([p,s,n,q,d])=>choose(db.data[p][s][n],q,d??Infinity))));
    """
    )
    actual: list[Any] = json.loads(
        subprocess.check_output(
            [node, "-e", script], input=json.dumps([snapshot, queries]).encode()
        )
    )
    for query, answer in zip(queries, actual, strict=True):
        target: dict[str, Any] | None = query[-1]
        if target is None:
            assert answer is None
        else:
            for key, value in target.items():
                assert answer[key] == pytest.approx(value), query
    score_code: str = html[
        html.index("function manualKnots(") : html.index("function satPrice(")
    ]
    # A two-model view must use only its two menus, preserve source tier IDs
    # in either order, and include mixed vertices created by a sublimit.
    cases: list[tuple[str, str, str, float]] = [
        ("ChatGPT Plus", "GPT-6.2 Sol", "GPT-6.2 Astra", 0.60),
        ("ChatGPT Plus", "GPT-6.2 Astra", "GPT-6.2 Sol", 0.625),
        ("ChatGPT Plus", "GPT-6.2 Sol", "GPT-6.2 Astra", 0.67),
        ("Claude Max", "Claude Opus 5.5", "Claude Fable 5.2", 0.60),
    ]
    pair_script: str = (
        code
        + score_code
        + """
    const [offers,cases]=JSON.parse(require('node:fs').readFileSync(0,'utf8'));
    console.log(JSON.stringify(cases.map(([plan,a,b,q])=>{
      const joint=modelPair(offers[plan],a,b)[2];
      return [joint.index,choose(joint,q,Infinity)];
    })));
    """
    )
    views: list[Any] = json.loads(
        subprocess.check_output(
            [node, "-e", pair_script],
            input=json.dumps([snapshot["data"]["terminal"]["base"], cases]).encode(),
        )
    )
    board: dict[str, Offer] = {
        o.plan: o for o in compare(catalog, "terminal", Scenario())
    }
    for (plan, left, right, q), (index, solution) in zip(cases, views, strict=True):
        labels: dict[str, str] = {
            quote.action.label: str(i)
            for i, quote in enumerate(board[plan].quotes)
            if quote.obs.model in (left, right)
        }
        joint: Spectrum = Spectrum.of(
            x.action for x in board[plan].quotes if x.action.label in labels
        )
        assert index == pytest.approx(joint.index)
        point: Allocation | None = joint.curve.choose(q)
        if point is None:
            assert solution is None
        else:
            assert solution["solved"] == pytest.approx(point.solved)
            assert solution["shares"] == pytest.approx(
                {labels[k]: v for k, v in point.shares.items()}
            )
    score_script: str = (
        code
        + score_code
        + """
    const data=JSON.parse(require('node:fs').readFileSync(0,'utf8'));
    const read=(a,k)=>[0,.25,1,3].map(loss=>{
      const {index,net,quality,raw,quick,two,preserved,center,atCenter}=scoreFlow(a,k,loss);
      return {index,net,quality,raw,quick,two,preserved,
        center:center?.solved??null,atCenter:atCenter?.solved??null};
    });
    const answers=[];
    for (const board of Object.values(data))for (const offer of Object.values(board.base)){
        answers.push(read(offer.actions,offer.knots));
    }
    const sample=[["x",.9,.03],["y",.5,.01],["same",.5,.01],["dominated",.3,.04]];
    answers.push(read(sample,manualKnots(sample)));
    console.log(JSON.stringify(answers));
    """
    )
    js_scores: list[Any] = json.loads(
        subprocess.check_output(
            [node, "-e", score_script], input=json.dumps(snapshot["data"]).encode()
        )
    )
    spectra: list[Spectrum] = [
        Spectrum.from_curve(offer.curve)
        for panel in PANELS
        for offer in compare(catalog, panel, Scenario())
    ]
    spectra.append(
        Spectrum.of([board_row("x", 0.9, 3, 100), board_row("y", 0.5, 1, 100)])
    )
    for spectrum, records in zip(spectra, js_scores, strict=True):
        for loss, values in zip((0, 0.25, 1, 3), records, strict=True):
            fixed: FixedMix | None = spectrum.fixed(loss)
            center: Center | None = spectrum.center()
            assert values == pytest.approx(
                {
                    "index": spectrum.index,
                    "raw": spectrum.raw,
                    "net": spectrum.at(loss).net,
                    "quality": spectrum.quality,
                    "two": spectrum.shortcuts().two,
                    "preserved": fixed.preserved if fixed else None,
                    "center": center.mixture.solved if center else None,
                    "atCenter": center.frontier.solved if center else None,
                    "quick": max(
                        x.p**2 / max(x.use.values())
                        for x in spectrum.curve.actions.values()
                    ),
                }
            )
