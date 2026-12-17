"""Reconcile the portable reader's panel witnesses with every frozen objective."""

import json
import shutil
from math import fsum, isclose
from pathlib import Path
from typing import Any

from reprod_lab.catalog import rows
from reprod_lab.readers.robust import build


def test_standalone_shared_menu(tmp_path: Path) -> None:
    source: Path = Path(__file__).resolve().parents[2] / "results/robust"
    folder: Path = tmp_path / "robust"
    folder.mkdir()
    for name in ("coverage.csv", "menus.csv", "panels.csv"):
        shutil.copyfile(source / name, folder / name)
    build(tmp_path)
    html: str = (folder / "chooser.html").read_text(encoding="utf-8")
    data: dict[str, Any] = json.loads(
        html.split('id="payload">')[1].split("</script>")[0]
    )
    assert len(data["cases"]) == sum(1 for _ in rows(source / "coverage.csv"))
    count: int = 0
    witnesses: int = 0
    for case in data["cases"]:
        if case["status"] == "unsupported":
            assert not case["rules"] and case["reason"]
            continue
        for rule, choices in case["rules"].items():
            previous: float = 0.0
            for k in sorted(choices, key=int):
                record: dict[str, Any] = choices[k]
                count += 1
                assert len(record["selected"]) <= int(k)
                assert record["score"] + 1e-10 >= max(previous, record["greedyScore"])
                previous = record["score"]
                points: list[tuple[float, float]] = []
                for panel in case["panels"]:
                    i, weight = record["panels"][panel]
                    full, selected, ratio, _, gaps, _modes = data["data"][i]
                    witnesses += 1
                    assert isclose(selected / full, ratio, abs_tol=1e-10)
                    assert set(gaps) <= set(record["selected"])
                    if rule.endswith("_complete"):
                        assert not gaps
                    if weight > 0:
                        points.append((weight, ratio))
                assert isclose(fsum(w for w, _ in points), 1.0)
                expected: float
                if "_balanced_" in rule:
                    expected = (
                        1 / fsum(w / v for w, v in points)
                        if all(v for _, v in points)
                        else 0.0
                    )
                else:
                    expected = fsum(w * v for w, v in points)
                assert isclose(expected, record["score"], abs_tol=1e-10)
    assert count == sum(1 for _ in rows(source / "menus.csv"))
    assert witnesses == sum(1 for _ in rows(source / "panels.csv"))
