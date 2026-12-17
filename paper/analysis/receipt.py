"""Reproduce the $40 certificate from individual routes, without a cart solver.

Start from the four named endpoints and calculate their common price. Verify
the resulting supporting line against every route on the three balances.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from math import fsum, isclose
from pathlib import Path

from reprod_lab.capacity import Action, Allocation
from reprod_lab.catalog import Row, rows
from reprod_lab.saturation import Spectrum

PAPER: Path = Path(__file__).resolve().parents[1]
TABLE: Path = PAPER / "tables/receipt.tex"
RESULTS: Path = PAPER.parent / "results"
FLOOR: float = 0.6
PANEL: str = "terminal"
BUDGET: float = 40
TRIALS: int = 198


@dataclass(frozen=True, slots=True)
class Route:
    plan: str
    model: str
    effort: str
    p: float
    capacity: float

    def surplus(self, t: float) -> float:
        return self.capacity * (self.p - t)


def receipt() -> tuple[list[Route], float]:
    band: Row = next(
        r
        for r in rows(RESULTS / "portfolio/quality.csv")
        if r["panel"] == PANEL
        and float(r["budget"]) == BUDGET
        and float(r["q_lo"]) < FLOOR <= float(r["q_hi"])
    )
    plans: list[str] = json.loads(band["plans"])
    assert float(band["api"]) == 0.01
    menu: list[Route] = []
    meters: dict[str, str] = {}
    for r in rows(RESULTS / "market/rows.csv"):
        plan: str = r["plan"]
        if r["panel"] != PANEL or (plan not in plans and plan != "API"):
            continue
        usage: dict[str, float] = json.loads(r["use"])
        assert len(usage) == 1
        unit, debit = next(iter(usage.items()))
        assert meters.setdefault(plan, unit) == unit
        scale: float = (
            float(band["api"]) / float(r["monthly_fee"]) if plan == "API" else 1.0
        )
        menu.append(Route(plan, r["model"], r["effort"], float(r["p"]), scale / debit))
    assert len(set(meters.values())) == len(plans) + 1 == len(meters)
    weight: float = (FLOOR - float(band["q_lo"])) / (
        float(band["q_hi"]) - float(band["q_lo"])
    )
    required: float = (1 - weight) * float(band["d_lo"]) + weight * float(band["d_hi"])
    return menu, FLOOR / required


def main() -> None:
    menu, reported = receipt()

    def choose(plan: str, model: str, effort: str) -> Route:
        (match,) = (
            r for r in menu if (r.plan, r.model, r.effort) == (plan, model, effort)
        )
        return match

    a: Route = choose("ChatGPT Plus", "GPT-6.3 Astra", "medium")
    h: Route = choose("Google AI Pro", "Gemini 4 Hydrogen", "high")
    n: Route = choose("Google AI Pro", "Gemini 4 Neon", "high")
    e: Route = choose("API", "Muse Ember 1.1", "max")
    t: float = (h.surplus(0) - n.surplus(0)) / (h.capacity - n.capacity)
    assert 0 < t < FLOOR and isclose(h.surplus(t), n.surplus(t))
    # The Google pool spends weight on Hydrogen and the rest on Neon.
    weight: float = fsum(item.surplus(FLOOR) for item in (a, n, e)) / (
        n.surplus(FLOOR) - h.surplus(FLOOR)
    )
    assert 0 < weight < 1
    counts: dict[str, tuple[Route, float]] = {
        "Astra": (a, a.capacity),
        "Hydrogen": (h, h.capacity * weight),
        "Neon": (n, n.capacity * (1 - weight)),
        "Ember": (e, e.capacity),
    }
    starts: float = fsum(x for _, x in counts.values())
    passes: float = fsum(r.p * x for r, x in counts.values())
    assert isclose(passes, reported, rel_tol=1e-11) and isclose(
        passes, FLOOR * starts, rel_tol=1e-11
    )
    upper: list[float] = []
    separate: list[float] = []
    for route in (a, h, e):
        pool: list[Route] = [r for r in menu if r.plan == route.plan]
        best: float = max(r.surplus(t) for r in pool)
        assert best > 0 and isclose(best, route.surplus(t))
        upper.append(best)
        # Requiring each contract to meet the floor in isolation changes
        # only the quality constraint. The bill and eligible rows stay fixed.
        actions: list[Action] = [
            Action(f"{r.model} {r.effort}", r.p, {"seat": 1 / r.capacity}) for r in pool
        ]
        policy: Allocation | None = Spectrum.of(actions).curve.choose(FLOOR)
        assert policy is not None
        separate.append(policy.solved)
        print(route.plan, "rows", len(pool), "support", best, "separate", policy.solved)
    assert isclose(FLOOR * fsum(upper) / (FLOOR - t), passes, rel_tol=1e-11)
    print(
        "price",
        t,
        "surplus",
        fsum(upper),
        "passes",
        passes,
        "Hydrogen fraction",
        weight,
    )
    print("separate", fsum(separate), "gain", passes / fsum(separate) - 1)

    lines: list[str] = []
    for name, (r, x) in counts.items():
        hits: int = round(TRIALS * r.p)
        assert isclose(hits / TRIALS, r.p, rel_tol=1e-12)
        slack: float = x * (r.p - FLOOR)
        lines.append(
            rf"{name} & {hits} & {r.capacity:.4f} & {x:.4f} & {r.p * x:.4f} & ${slack:+.4f}$ \\"
        )
    lines.extend([r"\midrule", rf"Total & & & {starts:.4f} & {passes:.4f} & $0$ \\"])
    lines.append(r"\bottomrule")
    TABLE.parent.mkdir(exist_ok=True, parents=True)
    TABLE.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")


if __name__ == "__main__":
    main()
