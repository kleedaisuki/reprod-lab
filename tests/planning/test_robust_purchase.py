"""Independent finite-market checks of fixed purchasing under tier uncertainty."""

import json
import sys
from itertools import product
from pathlib import Path
from typing import Any

import pytest

from reprod_lab.cli.app import main
from reprod_lab.market.ledger import write
from reprod_lab.planning.robust_purchase import (
    _Book,
    _Problem,
    _solve,
    _switches,
    choose,
)


def _check_enumeration(p: _Problem) -> None:
    worlds: list[tuple[int, ...]] = list(
        product(*(range(len(f.gains)) for f in p.groups))
    )
    carts: list[tuple[int, ...]] = [
        x
        for x in product(*(range(len(f.plans)) for f in p.groups))
        if p.cost(x) <= p.budget
    ]
    totals: dict[tuple[int, ...], list[float]] = {
        x: [p.value(x, s) for s in worlds] for x in carts
    }
    optimal: list[float] = [max(row) for row in zip(*totals.values(), strict=True)]
    guaranteed: dict[tuple[int, ...], float] = {
        x: min(a / b for a, b in zip(series, optimal, strict=True))
        for x, series in totals.items()
    }
    result: dict[str, Any] = _solve(p)
    assert result["robust"]["worst_retained"] == pytest.approx(max(guaranteed.values()))
    assert result["gap"] < 1e-8
    assert result["maximin"]["minimum_spi"] == pytest.approx(
        max(min(v) for v in totals.values())
    )
    assert result["nominal"]["nominal_spi"] == pytest.approx(optimal[0])
    for key in ("robust", "nominal", "maximin"):
        assessment: dict[str, Any] = result[key]
        actual: tuple[int, ...] = next(
            x for x in carts if p.names(x) == assessment["plans"]
        )
        assert assessment["worst_retained"] == pytest.approx(guaranteed[actual])
    for switch in _switches(p):
        key_name: str = switch["plan"]
        yes: float = max(v[0] for x, v in totals.items() if key_name in p.names(x))
        no: float = max(v[0] for x, v in totals.items() if key_name not in p.names(x))
        assert switch["critical_spi"] == pytest.approx(switch["plan_spi"] - yes + no)


def test_standalone_listings(tmp_path: Path) -> None:
    write(
        tmp_path / "plans.csv",
        [
            {
                "panel": "example",
                "channel": "api",
                "metric": "binary",
                "monthly_fee": 20,
                "spi": 2,
            }
        ],
    )
    write(
        tmp_path / "levels.csv",
        [
            {
                "scope": "plan",
                "currency": "USD",
                "panel": "example",
                "family": group,
                "plan": name,
                "fee_basis": "personal",
                "fee": fee,
                "spi": value,
            }
            for group, name, fee, value in [
                ("A", "X", 10, 10),
                ("A", "Y", 7, 8),
                ("B", "Z", 10, 9),
            ]
        ],
    )
    write(
        tmp_path / "scenarios.csv",
        [
            {
                "panel": "example",
                "family": "A",
                "plan": name,
                "scenario": "openai_cache",
                "base_spi": before,
                "spi": after,
            }
            for name, before, after in [("X", 10, 5), ("Y", 8, 7)]
        ],
    )
    out: dict[str, Any] = choose(tmp_path, tmp_path, panel="example", budget=10.0)
    assert out["nominal"]["plans"] == ["X"]
    assert out["robust"]["plans"] == ["Z"]
    assert out["robust"]["worst_retained"] == pytest.approx(0.9)
    assert out["worlds"] == 2
    assert json.loads(json.dumps(out, allow_nan=False)) == out
    _check_enumeration(_Book.load(tmp_path, tmp_path).problem("example", 10))
    cash: dict[str, Any] = choose(tmp_path, tmp_path, panel="example", budget=1.0)
    assert cash["robust"]["plans"] == []
    assert cash["robust"]["nominal_spi"] == pytest.approx(0.1)


def test_purchase_from_installed_data(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """The CLI can quote a personal seat without published tables or a checkout cwd."""
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(
        sys, "argv", ["reprod-lab", "purchase", "--budget", "200", "--policy", "stress"]
    )
    main()
    live: dict[str, Any] = json.loads(capsys.readouterr().out)
    assert live["worlds"] > 1 and live["robust"]["plans"]
    assert not list(tmp_path.iterdir())
    root: Path = Path(__file__).resolve().parents[2] / "results"
    if (root / "tiers/scenarios.csv").is_file() and (
        root / "market/plans.csv"
    ).is_file():
        monkeypatch.setattr(sys, "argv", [*sys.argv, "--results", str(root)])
        main()
        assert json.loads(capsys.readouterr().out) == live


def test_real_menus() -> None:
    root: Path = Path(__file__).resolve().parents[2] / "results"
    if (
        not (root / "tiers/scenarios.csv").exists()
        or not (root / "market/plans.csv").exists()
    ):
        pytest.skip(
            "Optional generated tier ledgers are available after running the market study."
        )
    book: _Book = _Book.load(root / "market", root / "tiers")
    real: _Problem = book.problem(
        "science", 40.0, families=("ChatGPT", "Claude", "Google AI")
    )
    assert len(real.groups) == 3 and len(real.groups[0].labels) > 1
    _check_enumeration(real)
    stress: _Problem = book.problem(
        "lcr",
        200.0,
        families=("ChatGPT", "GLM Coding", "MiniMax M Plan", "Command Code"),
        policy="stress",
    )
    _check_enumeration(stress)
