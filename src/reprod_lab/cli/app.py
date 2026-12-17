"""Command-line entry point for the frozen study and custom calculations."""

from __future__ import annotations

import argparse
import csv
import json
import sys
from dataclasses import replace
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path
from typing import Any

from reprod_lab.capacity import Action
from reprod_lab.catalog import PANELS, PARTIAL_CREDIT, Catalog
from reprod_lab.cli import market as market_cli
from reprod_lab.metering import Scenario
from reprod_lab.readers import calculator
from reprod_lab.saturation import Spectrum, board_row
from reprod_lab.simulation import observed, service
from reprod_lab.study import baseline as study
from reprod_lab.study.records import Product, products


def _positive(value: str) -> float:
    x: float = float(value)
    if not 0 < x < float("inf"):
        raise argparse.ArgumentTypeError("Enter a positive finite number")
    return x


def _rate(value: str) -> float:
    p: float = float(value[:-1]) / 100 if value.endswith("%") else float(value)
    if not 0 <= p <= 1:
        raise argparse.ArgumentTypeError("Use a fraction or percent, e.g. 0.60 or 60%")
    return p


def _read_row(values: list[str], *, per_pass: bool) -> Action:
    """Accept both percent-style leaderboard columns and pass fractions."""
    label, rate, cost, budget = values
    rate = rate.strip().replace("％", "%")
    if not rate.endswith("%") and 1 < float(rate) <= 100:
        rate += "%"
    p: float = _rate(rate)
    if per_pass and p == 0:
        raise ValueError(
            f"{label}: cost per pass needs a positive pass rate; give cost per start for a zero-pass row"
        )
    return board_row(label, p, float(cost) * (p if per_pass else 1.0), float(budget))


def _week_flags(parser: argparse.ArgumentParser) -> None:
    service: argparse._MutuallyExclusiveGroup = parser.add_mutually_exclusive_group()
    service.add_argument("--demand", type=float, help="Incoming distinct jobs per week")
    service.add_argument(
        "--unlimited", action="store_true", help="Estimate saturated capacity"
    )
    parser.add_argument(
        "--floor", type=_rate, default=0, help="Minimum mean on admitted jobs"
    )
    _time_flags(parser)


def _time_flags(parser: argparse.ArgumentParser) -> None:
    parser.add_argument(
        "--windows", type=int, help="Fully usable five-hour windows per week"
    )
    parser.add_argument(
        "--agent-hours", type=_positive, help="Aggregate agent slot-hours per week"
    )
    parser.add_argument(
        "--review-hours", type=_positive, help="Human review hours per week"
    )


def _offer_flags(compare: argparse.ArgumentParser, *, saturated: bool = False) -> None:
    compare.add_argument(
        "--panel",
        choices=PANELS
        if not saturated
        else tuple(k for k in PANELS if k not in PARTIAL_CREDIT),
        default="terminal",
        help="Default: AA Terminal-Bench 4.1",
    )
    compare.add_argument(
        "--plan",
        action="append",
        default=[],
        help="Exact plan name; repeatable. Default: all matched plans",
    )
    compare.add_argument(
        "--exclude",
        action="append",
        default=[],
        help="Exclude a model by label; repeatable",
    )
    compare.add_argument(
        "--personal",
        action="store_true",
        help="Five windows, 20 agent-hours, 3 hours to review; use --panel native or vals",
    )
    compare.add_argument(
        "--tries",
        type=int,
        default=1,
        help="Offer one to K attempts with verification (native; K<=5)",
    )
    compare.add_argument(
        "--review-minutes", type=float, default=3, help="Per attempted run"
    )
    compare.add_argument(
        "--failure-minutes", type=float, default=8, help="Extra review time on failure"
    )
    compare.add_argument(
        "--available",
        type=_positive,
        default=1,
        help="Capacity as multiple of nominal, e.g. 0.5",
    )
    compare.add_argument(
        "--load",
        action="append",
        default=[],
        metavar="MODEL=FACTOR",
        help="Change that model's metered cost; repeatable",
    )
    compare.add_argument(
        "--peak-share",
        type=_rate,
        default=0,
        help="Fraction at peak time on variable-price plans",
    )
    compare.add_argument(
        "--claude-mode", choices=("interactive", "headless"), default="headless"
    )
    compare.add_argument(
        "--openai-source",
        choices=("base", "md", "sa", "hn"),
        default="base",
        help="md changes Plus; sa and hn change Pro 200 (including model coverage)",
    )
    compare.add_argument(
        "--google-source", choices=("median", "p25", "p75"), default="median"
    )
    for option, description in (
        ("reference", "Use reported USD for first-party plans (diagnostic)"),
        (
            "extras",
            "Include claimable credits and separate pilot/partner balances where priced",
        ),
        (
            "burst",
            "One busy week with a full monthly balance, instead of sustainable flow",
        ),
        ("starter", "First month Kilo Pass instead of the mature streak"),
        ("github-base", "Exclude flex amounts on Copilot"),
        ("fusion-discount", "Apply the Dec 2026 promotional discount on Fusion"),
    ):
        if option == "burst" and saturated:
            continue
        compare.add_argument("--" + option, action="store_true", help=description)
    compare.add_argument("--format", choices=("table", "json", "csv"), default="table")


def _saturated_flags(sat: argparse.ArgumentParser) -> None:
    sat.add_argument(
        "--penalty",
        type=float,
        default=1.0,
        help="Cost of one failure in units of one success (default: 1)",
    )
    sat.add_argument(
        "--hedge",
        type=float,
        default=1.0,
        help="Commit to one mixture for penalties from 0 to this number",
    )
    sat.add_argument(
        "--baseline",
        type=_rate,
        default=0,
        help="Break-even reservation rate in [0,1) for the alternative anchored index",
    )
    sat.add_argument(
        "--bands",
        action="store_true",
        help="Include marginal bands and switches (table or JSON)",
    )


def _parser() -> argparse.ArgumentParser:
    p: argparse.ArgumentParser = argparse.ArgumentParser(
        prog="reprod-lab",
        description="Compare saturated subscription and API productivity, then plan dispatch.",
    )
    try:
        release: str = version("reprod-lab")
    except PackageNotFoundError:
        release = "source checkout"
    p.add_argument("--version", action="version", version=f"%(prog)s {release}")
    p.add_argument(
        "--data", type=Path, help="Override the bundled or checkout data snapshot"
    )
    steps: Any = p.add_subparsers(dest="command", required=True)
    compare: argparse.ArgumentParser = steps.add_parser(
        "compare", help="Solve a plan/workload comparison"
    )
    _week_flags(compare)
    compare.add_argument(
        "--integer", action="store_true", help="Whole jobs at mean charges"
    )
    compare.add_argument(
        "--atomic-windows",
        action="store_true",
        help="Pack whole strategies in single windows; implies --integer",
    )
    _offer_flags(compare)
    sat: argparse.ArgumentParser = steps.add_parser(
        "saturate",
        help="Unlimited demand: rank prices, effective volumes and operating points",
    )
    _time_flags(sat)
    _offer_flags(sat, saturated=True)
    sat.set_defaults(burst=False)
    sat.add_argument(
        "--by-model",
        action="store_true",
        help="Group each plan by model before choosing efforts",
    )
    _saturated_flags(sat)
    calc_row: argparse.ArgumentParser = steps.add_parser(
        "read", help="Calculate from your own rows sharing one sustainable meter"
    )
    calc_row.add_argument(
        "--row",
        action="append",
        nargs=4,
        metavar=("LABEL", "PASS", "COST", "BUDGET"),
        required=True,
        help="Repeat per effort. PASS as 0.6, 60 or 60%% (1 = 100%%). COST per start, BUDGET for a week entirely at this effort.",
    )
    calc_row.add_argument(
        "--cost-per-pass",
        action="store_true",
        help="COST column is spend per success (not per start)",
    )
    calc_row.add_argument("--format", choices=("table", "csv", "json"), default="table")
    _saturated_flags(calc_row)
    measure: argparse.ArgumentParser = steps.add_parser(
        "observed", help="Use measured aggregate account blocks (CSV)"
    )
    measure.add_argument("input", type=Path)
    _week_flags(measure)
    weekly: argparse.ArgumentParser = steps.add_parser(
        "weekly", help="Calculate delivery curves from actual account weeks (CSV)"
    )
    weekly.add_argument("input", type=Path)
    weekly.add_argument(
        "--target", type=int, default=12, help="Desired weekly completions"
    )
    study_cmd: argparse.ArgumentParser = steps.add_parser(
        "study", help="Rebuild all experiments offline"
    )
    study_cmd.add_argument(
        "--output",
        type=Path,
        help="Custom root. Explicit roots retain the original flat CSV export unless --grouped is set.",
    )
    study_cmd.add_argument(
        "--grouped",
        action="store_true",
        help="Split a custom study into baseline/{saturation,workload,replay,paired}",
    )
    study_cmd.add_argument("--seed", type=int, default=117)
    study_cmd.add_argument(
        "--saturated-only",
        action="store_true",
        help="Recompute the unlimited-backlog tables without finite queue experiments",
    )
    calc: argparse.ArgumentParser = steps.add_parser(
        "calculator", help="Export a self-contained calculator"
    )
    calc.add_argument("--output", type=Path, default=Path("results/calculator.html"))
    calc.add_argument(
        "--replay",
        type=Path,
        help="CSV of finite weekly replays, defaults to sibling replay.csv when available",
    )
    market_cli.register(steps, _rate)
    return p


def _format(records: list[study.Result], mode: str) -> None:
    if mode == "json":
        for row in records:
            for field in ("usage", "shares"):
                row[field] = json.loads(row[field]) if row[field] else {}
        print(json.dumps(records, ensure_ascii=False, indent=2, allow_nan=False))
    elif mode == "csv":
        writer: csv.DictWriter = csv.DictWriter(
            sys.stdout, fieldnames=list(records[0]), lineterminator="\n"
        )
        writer.writeheader()
        writer.writerows(records)
    else:
        metric: str = "credits" if records[0]["panel"] in PARTIAL_CREDIT else "passed"
        print(
            f"{'plan':24} {'fee/mo':>11} {'admitted':>9} {metric:>9} {'rate':>7} {'fee/each':>10}  task allocation"
        )
        for r in records:
            start: str = f"{r['plan']:24} {r['currency']:3} {r['monthly_fee']:7.2f}"
            if not r["feasible"]:
                print(
                    f"{start}  infeasible (observed peak {r['max_rate']:.1%}; check the schedule and quality floor)"
                )
                continue
            ratio: str = (
                f"{r['p_admitted']:.1%}" if r["p_admitted"] is not None else "-"
            )
            fee: str = (
                f"{r['fee_per_delivery']:.3f}"
                if r["fee_per_delivery"] is not None
                else "-"
            )
            recipe: str = "; ".join(
                f"{p:.1%} {k}" for k, p in json.loads(r["shares"]).items()
            )
            print(
                f"{start} {r['admitted']:9.2f} {r['delivered']:9.2f} {ratio:>7} {fee:>10}  {recipe}"
            )
        print(
            "Conditional mean-cost scenarios; rate is per admitted job. Fee per unit requires a repeatable week."
        )


def _describe(shares: dict[str, float]) -> str:
    return "; ".join(f"{p:.2%} {name}" for name, p in shares.items()) or "idle"


def _rank(items: list[Product], args: argparse.Namespace) -> None:
    reports: list[study.Result] = []
    for product in items:
        row: study.Result = product.summary(args.penalty, args.hedge, args.baseline)
        if args.bands:
            row["spectrum"] = [
                {**b, "recipe": json.loads(b["recipe"])} for b in product.blocks()
            ]
        reports.append(row)
    reports.sort(key=lambda r: r["index_above_reservation"], reverse=True)
    if args.format == "json":
        for r in reports:
            for name in (
                "single_recipe",
                "pair_recipes",
                "net_recipe",
                "fixed_recipe",
                "center_recipe",
                "optimized_center_recipe",
            ):
                r[name] = json.loads(r[name]) if r[name] else {}
        print(json.dumps(reports, indent=2, ensure_ascii=False, allow_nan=False))
    elif args.format == "csv":
        if args.bands:
            for r in reports:
                r["spectrum"] = json.dumps(r["spectrum"], ensure_ascii=False)
        _format(reports, "csv")
    else:
        print(
            f"Unlimited queue / sustainable week. Net penalty = {args.penalty:g}; base index I uses all efforts."
        )
        anchor: str = f"{'I(base)':>10}" if args.baseline else ""
        print(
            f"{'plan / model':27} {'raw':>9} {'H':>9} {'H2':>9} {'I':>9} {anchor}{'net':>9}  chosen at penalty"
        )
        for r in reports:
            title: str = r["plan"] + ((" / " + r["model"]) if r["model"] else "")
            bonus: str = (
                f"{r['index_above_reservation']:10.2f}" if args.baseline else ""
            )
            print(
                f"{title:27} {r['raw_passes']:9.2f} {r['one_mode']:9.2f} {r['two_modes']:9.2f} {r['index']:9.2f} {bonus}{r['net']:9.2f}  {_describe(json.loads(r['net_recipe']))}"
            )
            if not args.bands:
                continue
            for block in reversed(r["spectrum"]):
                switch: str = (
                    f"{block['penalty_to']:.4f}"
                    if block["penalty_to"] is not None
                    else "inf"
                )
                print(
                    f"    {block['extra_pass_probability']:.4f}^2 / {block['extra_share']:.6g} = {block['cost_view_contribution']:8.3f}  loss {block['penalty_from']:.4f}..{switch}  {_describe(block['recipe'])}"
                )
            if r["center_recipe"]:
                print(
                    f"    Center at {r['equivalent_quality']:.2%}: {r['center_passes']:.2f} passes; {_describe(json.loads(r['center_recipe']))}"
                )
                print(
                    f"    Best at this quality: {r['optimized_center_passes']:.2f} passes; {_describe(json.loads(r['optimized_center_recipe']))}"
                )
            if r["fixed_recipe"]:
                print(
                    f"    Fixed for [0, {args.hedge:g}]: retain >= {r['fixed_retained']:.2%} of informed optimum; task shares {_describe(json.loads(r['fixed_recipe']))}"
                )
        print(
            "Raw = maximum expected passes. H/H2/I = one-, two-, all-mode comparative scores in perfect-job equivalents."
        )


def _settings(args: argparse.Namespace) -> Scenario:
    base: Scenario = study.WORKWEEK if args.personal else Scenario()
    adjustments: dict[str, float] = {}
    for pair in args.load:
        name, _, factor = pair.rpartition("=")
        if not name or not factor:
            raise ValueError(f"--load expects MODEL=FACTOR, got {pair}")
        adjustments[name] = float(factor)
    return replace(
        base,
        windows=args.windows if args.windows is not None else base.windows,
        agent_hours=args.agent_hours or base.agent_hours,
        review_hours=args.review_hours or base.review_hours,
        review_minutes=args.review_minutes,
        failure_minutes=args.failure_minutes,
        max_tries=args.tries,
        peak_share=args.peak_share,
        available=args.available,
        multipliers=adjustments,
        omit=frozenset(args.exclude),
        claude_mode=args.claude_mode,
        openai_source=args.openai_source,
        google_source=args.google_source,
        reference=args.reference,
        extras=args.extras,
        burst=args.burst,
        starter=args.starter,
        github_base=args.github_base,
        fusion_discount=args.fusion_discount,
    )


def main() -> None:
    parser: argparse.ArgumentParser = _parser()
    args: argparse.Namespace = parser.parse_args(sys.argv[1:] or ["saturate"])
    module: Path = Path(__file__).resolve().parents[1]
    snapshot: Path = module / "data"
    data: Path = args.data or (
        snapshot if snapshot.is_dir() else module.parents[1] / "data"
    )
    try:
        if args.command in market_cli.COMMANDS:
            market_cli.dispatch(args, data)
            return
        if args.command == "read":
            menu: Spectrum = Spectrum.of(
                _read_row(row, per_pass=args.cost_per_pass) for row in args.row
            )
            _rank([Product("custom", "Custom", "", "", None, menu)], args)
            return
        if args.command == "weekly":
            print(
                json.dumps(
                    list(service.measured(args.input, args.target)),
                    ensure_ascii=False,
                    indent=2,
                    allow_nan=False,
                )
            )
            return
        if args.command == "observed":
            print(
                json.dumps(
                    list(
                        observed.estimate(
                            args.input,
                            args.floor,
                            args.demand,
                            windows=args.windows,
                            agent_hours=args.agent_hours,
                            review_hours=args.review_hours,
                        )
                    ),
                    ensure_ascii=False,
                    indent=2,
                    allow_nan=False,
                )
            )
            return
        if args.command == "study":
            destination: Path = args.output or Path("results")
            grouped: bool = args.output is None or args.grouped
            if args.saturated_only:
                study.saturated_study(
                    data, destination, seed=args.seed, grouped=grouped
                )
            else:
                study.run(data, destination, seed=args.seed, grouped=grouped)
            replay_path: Path = (
                study.BaselineLayout(destination, grouped).tables("replay")
                / "replay.csv"
            )
            calculator.build(
                Catalog.load(data),
                destination / "calculator.html",
                replay_path=replay_path if replay_path.is_file() else None,
            )
            return
        catalog: Catalog = Catalog.load(data)
        if args.command == "calculator":
            path: Path = args.output.with_name("replay.csv")
            if not path.is_file():
                path = args.output.parent / "baseline/replay/replay.csv"
            calculator.build(
                catalog,
                args.output,
                replay_path=args.replay or (path if path.exists() else None),
            )
            print(args.output.resolve())
            return
        scenario: Scenario = _settings(args)
        if args.command == "compare" and args.atomic_windows and not scenario.windows:
            raise ValueError("Use --windows with --atomic-windows")
        unknown: set[str] = (set(scenario.multipliers) | scenario.omit) - {
            r.model for r in catalog.observations[args.panel]
        }
        if unknown:
            raise ValueError(
                f"{args.panel}: unknown model(s): {', '.join(sorted(unknown))}"
            )
        offers: list[study.Offer] = list(
            study.compare(catalog, args.panel, scenario, args.plan)
        )
        absent: set[str] = set(args.plan) - {x.plan for x in offers}
        if absent or not offers:
            raise ValueError(
                f"{args.panel}: no matched offers for {sorted(absent) or 'the supplied filters'}"
            )
        if args.command == "saturate":
            _rank(list(products(offers, by_model=args.by_model)), args)
            return
        demand: float | None = (
            None if args.unlimited else (20 if args.demand is None else args.demand)
        )
        records: list[study.Result] = [
            offer.result(
                args.floor,
                demand,
                integer=args.integer,
                atomic_windows=scenario.windows if args.atomic_windows else None,
            )
            for offer in offers
        ]
        _format(records, args.format)
    except (ValueError, KeyError, OSError, argparse.ArgumentTypeError) as exc:
        parser.error(str(exc))
