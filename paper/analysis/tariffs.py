"""Reconstruct fixed carts and check the reported upgrade intervals by LP.

The reference comparison uses the unrounded debit vectors in the route
ledger. Only the alternative Codex meter uses the underlying token split.
"""

from __future__ import annotations

import json
from collections import Counter, defaultdict
from collections.abc import Sequence
from dataclasses import dataclass
from math import fsum, isclose
from pathlib import Path

from scipy.optimize import OptimizeResult, linprog

from reprod_lab.capacity import Action
from reprod_lab.catalog import rows
from reprod_lab.market.tier_effects import floor_regions, inverse
from reprod_lab.saturation import Spectrum

ROOT: Path = Path(__file__).resolve().parents[2]
RESULTS: Path = ROOT / "results"
PLUS: str = "ChatGPT Plus"
GO: str = "OpenCode Go"
GOAT: str = "Command Code GOAT"
GOOGLE: str = "Google AI Pro"
type Ledger = dict[tuple[str, str], list[Action]]


def arms() -> Ledger:
    book: defaultdict[tuple[str, str], list[Action]] = defaultdict(list)
    for r in rows(RESULTS / "market/rows.csv"):
        if r["channel"] in {"api", "subscription"}:
            book[r["panel"], r["plan"]].append(
                Action(
                    " / ".join((r["plan"], r["model"], r["effort"])),
                    float(r["p"]),
                    json.loads(r["use"]),
                )
            )
    return dict(book)


def three_class(menu: Sequence[Action]) -> list[Action]:
    """Move cache writes to ordinary input without changing the allowance."""
    ratios: dict[str, float] = {}
    for r in rows(ROOT / "data/market/aa/aa_tokens.csv"):
        if r["panel"] != "terminal" or not r["model"].startswith("GPT-"):
            continue
        alternate: float = (
            (float(r["fresh_m"]) + float(r["write_m"])) * float(r["price_in"])
            + float(r["read_m"]) * float(r["price_read"])
            + float(r["output_m"]) * float(r["price_out"])
        )
        ratios[" / ".join((PLUS, r["model"], r["effort"]))] = alternate / float(
            r["api_usd"]
        )
    return [
        Action(
            m.label, m.p, {k: v * ratios.get(m.label, 1.0) for k, v in m.use.items()}
        )
        for m in menu
    ]


@dataclass(frozen=True)
class Dispatch:
    passes: float
    starts: dict[str, float]


def solve(menu: Sequence[Action], q: float, usd: float = 0.0) -> Dispatch:
    """Direct primal over every single route, independent of the inverse hull."""
    resources: list[str] = sorted({k for m in menu for k in m.use})
    matrix: list[list[float]] = [[m.use.get(k, 0.0) for m in menu] for k in resources]
    bounds: list[float] = [usd / 20 if k == "API:cash" else 1.0 for k in resources]
    matrix.append([q - m.p for m in menu])
    bounds.append(0.0)
    solution: OptimizeResult = linprog(
        [-m.p for m in menu],
        A_ub=matrix,
        b_ub=bounds,
        method="highs",
        options={
            "primal_feasibility_tolerance": 1e-9,
            "dual_feasibility_tolerance": 1e-9,
        },
    )
    if not solution.success:
        raise ArithmeticError(
            f"{menu[0].label} at q={q}, API={usd}: {solution.message}"
        )
    return Dispatch(
        -float(solution.fun),
        {m.label: float(x) for m, x in zip(menu, solution.x, strict=True) if x > 1e-9},
    )


def vote(left: float, right: float) -> str:
    if isclose(left, right, rel_tol=1e-8, abs_tol=1e-10):
        return "tie"
    return "upgrade" if left > right else "cash"


def check_upgrades(book: Ledger) -> None:
    assessed: Counter[str] = Counter()
    winners: Counter[tuple[str, str]] = Counter()
    intervals: int = 0
    large: int = 0
    gap: float = 0.0
    for r in rows(RESULTS / "tiers/topups.csv"):
        if r["same_billing_unit"] != "1":
            continue
        panel: str = r["panel"]
        upper: list[Action] = book[panel, r["high"]]
        lower: list[Action] = book[panel, r["low"]] + book[panel, "API"]
        delta: float = float(r["price_delta_usd"])
        assessed[r["winner_everywhere"]] += 1
        for a, b, winner in json.loads(r["threshold_regions_q"]):
            q: float = (a + b) / 2
            actual: str = vote(solve(upper, q).passes, solve(lower, q, delta).passes)
            if actual != winner:
                raise ArithmeticError(
                    f"{panel} / {r['high']} at {q}: {winner} vs {actual}"
                )
            intervals += 1
        if not (r["floor_600_upper"] and r["floor_600_cash"]):
            continue
        u: float = solve(upper, 0.60).passes
        c: float = solve(lower, 0.60, delta).passes
        gap = max(
            gap,
            abs(u / float(r["floor_600_upper"]) - 1),
            abs(c / float(r["floor_600_cash"]) - 1),
        )
        iu, ic = float(r["spi_upper"]), float(r["spi_cash"])
        pair: tuple[str, str] = vote(iu, ic), vote(u, c)
        winners[pair] += 1
        if (
            set(pair) == {"upgrade", "cash"}
            and min(max(u, c) / min(u, c), max(iu, ic) / min(iu, ic)) > 1.10
        ):
            large += 1
    print("Transfer counts by support:", assessed)
    print("Interval midpoints:", intervals, "maximum relative deviation at 60%:", gap)
    print("Winner contingency (SPI, F):", winners, "strict reversals over 10%:", large)


def compare_carts(book: Ledger) -> None:
    plus: list[Action] = book["terminal", PLUS]
    google: list[Action] = book["terminal", GOOGLE]
    pair: list[Action] = book["terminal", GOAT] + book["terminal", GO]
    direct: list[Action] = book["terminal", "API"]
    baseline: list[tuple[float, Spectrum]] = [
        (1.0, Spectrum.of(book["terminal", j])) for j in (GOAT, GO)
    ]
    print("GOAT plus Go SPI:", fsum(s.index for _, s in baseline))
    p: float = fsum(s.raw for _, s in baseline) / fsum(
        1 / s.curve.knots[0].cost for _, s in baseline
    )
    for q in (p, 0.60, 0.67):
        print("GOAT plus Go at", q, solve(pair, q))
    print("Go Plus", solve(book["terminal", GO + " Plus"], 0.60))
    for label, menu in (("AA", plus), ("Three-class", three_class(plus))):
        s: Spectrum = Spectrum.of(menu)
        print(label, "Plus SPI:", s.index)
        names: dict[str, str] = {"upgrade": PLUS, "cash": "GOAT plus Go", "tie": "tie"}
        regions: list[list[float | str]] = floor_regions(
            inverse(((1.0, s),)), inverse(tuple(baseline))
        )
        print("Winning cart at $20:", [(a, b, names[str(w)]) for a, b, w in regions])
        print("Plus at two-seat maximum-throughput mean:", solve(menu, p))
        print("Plus at 60%:", solve(menu, 0.60))
        print(
            "ChatGPT Plus + Google AI Pro + cent SPI:",
            s.index + Spectrum.of(google).index + Spectrum.of(direct).index / 2000,
        )
        print(
            "ChatGPT Plus + Google AI Pro + cent:",
            solve(menu + google + direct, 0.60, 0.01),
        )
        print("Leaving the cent idle:", solve(menu + google, 0.60))


def main() -> None:
    book: Ledger = arms()
    compare_carts(book)
    check_upgrades(book)


if __name__ == "__main__":
    main()
