"""Commands for the multi-channel price book and exact menu selection."""

from __future__ import annotations

import argparse
import csv
import json
import sys
from collections.abc import Callable, Iterable, Mapping, Sequence
from pathlib import Path
from typing import Any

from reprod_lab.catalog import WEEKS_PER_MONTH
from reprod_lab.market.ledger import (
    BUDGET,
    LEDGERS,
    PARTIAL,
    Listing,
    Record,
    Shelf,
    by_model,
    spectrum,
    summary,
)
from reprod_lab.market.sources import market
from reprod_lab.metering import Scenario
from reprod_lab.saturation import QuoteAtLoss, Spectrum

COMMANDS: tuple[str, ...] = (
    "market",
    "prices",
    "price-gap",
    "pick",
    "plan",
    "robust",
    "purchase",
)


def register(steps: Any, rate: Callable[[str], float]) -> None:
    build: argparse.ArgumentParser = steps.add_parser(
        "market", help="Recompute all prices, SPI, break-evens and the offline atlas"
    )
    build.add_argument(
        "--output",
        type=Path,
        default=Path("results"),
        help="Root for market/, tiers/ and optional study folders (default: results)",
    )
    build.add_argument(
        "--jobs",
        type=int,
        help="Maximum concurrent study processes including this one; use 1 for a serial build",
    )
    build.add_argument(
        "--studies",
        action="store_true",
        help="Also publish cross-panel, sparse selection, robust and purchase experiments",
    )
    purchase: argparse.ArgumentParser = steps.add_parser(
        "purchase", help="Choose subscriptions that withstand uncertain subsidy levels"
    )
    purchase.add_argument(
        "--results",
        type=Path,
        help="Reuse market/ and tiers/ under this root instead of pricing the selected panel from data",
    )
    purchase.add_argument("--panel", default="terminal")
    purchase.add_argument(
        "--budget",
        type=float,
        default=20.0,
        help="Total USD per month, with any remainder on direct API",
    )
    purchase.add_argument("--family", action="append")
    purchase.add_argument("--plan", action="append")
    purchase.add_argument("--scenario", action="append")
    purchase.add_argument(
        "--policy", choices=("calibrated", "stress"), default="calibrated"
    )
    purchase.add_argument("--include-teams", action="store_true")
    rank: argparse.ArgumentParser = steps.add_parser(
        "prices",
        help="Compare actual access channels; normalize to the same monthly spend",
    )
    rank.add_argument(
        "--channel", choices=(*LEDGERS, "subscription", "retired"), action="append"
    )
    rank.add_argument(
        "--plan", action="append", help="Exact plan, API, Board, Hosted or Archive"
    )
    rank.add_argument("--by", choices=("model", "plan", "effort"), default="model")
    rank.add_argument(
        "--sort",
        choices=("spi20", "spi", "raw_passes", "anchored_spi20", "spi_per_currency"),
        default="spi20",
    )
    rank.add_argument("--format", choices=("table", "csv", "json"), default="table")
    rank.add_argument("--limit", type=int, default=0, help="Top N (0 for all)")
    pick: argparse.ArgumentParser = steps.add_parser(
        "pick",
        help="Select the most useful K model/effort settings on one shared meter",
    )
    pick.add_argument("--max-rows", type=int)
    pick.add_argument("--max-models", type=int)
    pick.add_argument("--criterion", choices=("spi", "uniform"), default="spi")
    pick.add_argument(
        "--min-retained",
        type=rate,
        help="Guarantee this fraction at every quality floor, optimize SPI",
    )
    pick.add_argument("--penalty", type=float, default=1.0)
    pick.add_argument(
        "--floor",
        type=rate,
        default=0.0,
        help="Inspect the selected menu at this quality requirement",
    )
    pair: argparse.ArgumentParser = steps.add_parser(
        "price-gap",
        help="How much purchasing power would the left model need to take the lead?",
    )
    pair.add_argument("left")
    pair.add_argument("right")
    for p in (rank, pick, pair):
        p.add_argument("--panel", default="terminal")
        p.add_argument("--peak-share", type=rate, default=0.0)
        p.add_argument(
            "--calibration",
            help="Named evidence scenario, e.g. openai_cache or claude_wokey_1207",
        )
        p.add_argument(
            "--claude-mode", choices=("headless", "interactive"), default="headless"
        )
        p.add_argument(
            "--openai-source", choices=("base", "md", "sa", "hn"), default="base"
        )
        if p is not pair:
            p.add_argument("--model", action="append")
            p.add_argument("--effort", action="append")
            p.add_argument(
                "--weights", choices=("open", "closed", "unknown"), action="append"
            )
            p.add_argument("--method", action="append")
        if p is not rank:
            p.add_argument("--plan", default="API")
    plan: argparse.ArgumentParser = steps.add_parser(
        "plan", help="Select and operate subscriptions plus API from a JSON contract"
    )
    plan.add_argument("spec", help="JSON file or - for stdin")
    plan.add_argument("--output", type=Path, help="Optional JSON output")
    robust: argparse.ArgumentParser = steps.add_parser(
        "robust", help="Select a fixed menu that travels across workload panels"
    )
    robust.add_argument(
        "--rows", type=Path, help="Optional precomputed market rows.csv"
    )
    robust.add_argument(
        "--channel", choices=(*LEDGERS, "subscription", "retired"), default="api"
    )
    robust.add_argument("--plan")
    robust.add_argument("--panel", action="append")
    robust.add_argument("--k", type=int, default=2)
    robust.add_argument(
        "--group-by", choices=("model", "family", "provider"), default="model"
    )
    robust.add_argument("--metric", choices=("binary", "partial"), default="binary")
    robust.add_argument("--aggregation", choices=("mean", "balanced"), default="mean")
    robust.add_argument(
        "--missing", choices=("available", "complete"), default="available"
    )
    baseline = robust.add_mutually_exclusive_group()
    baseline.add_argument("--chance", action="store_true")
    baseline.add_argument("--baseline", type=rate, default=0.0)
    for flag in ("lower", "upper", "required", "excluded"):
        robust.add_argument(
            "--" + flag,
            action="append",
            default=[],
            metavar="PANEL=FRACTION" if flag in ("lower", "upper") else "GROUP",
        )


def _list(raw: Any, key: str) -> list[str] | None:
    if raw is None:
        return None
    if isinstance(raw, str):
        return [raw]
    if not isinstance(raw, list) or not all(isinstance(v, str) for v in raw):
        raise ValueError(f"{key} must name one or more options")
    return raw


def _conditions(values: Mapping[str, Any]) -> Scenario:
    options: dict[str, Any] = {"persistent": True, **values}
    allowed: set[str] = {
        "windows",
        "peak_share",
        "claude_mode",
        "openai_source",
        "google_source",
        "starter",
        "github_base",
        "fusion_discount",
        "available",
        "multipliers",
        "persistent",
    }
    if unexpected := set(options) - allowed:
        raise ValueError(f"Unknown meter settings: {sorted(unexpected)}")
    choices: dict[str, tuple[str, ...]] = {
        "claude_mode": ("headless", "interactive"),
        "openai_source": ("base", "md", "hn", "sa"),
        "google_source": ("median", "p25", "p75"),
    }
    for key, valid in choices.items():
        if key in options and options[key] not in valid:
            raise ValueError(f"{key} must be one of {valid}")
    return Scenario(**options)


def solve_spec(data: Path, spec: Mapping[str, Any]) -> Record:
    """Parse the single JSON contract used by both the atlas and CLI."""
    from reprod_lab.planning.portfolio import Identity, Request, Route, solve
    from reprod_lab.planning.routes import from_book
    from reprod_lab.pricing.benefits import GRANTS

    raw: Record = dict(spec)
    custom: object = raw.pop("routes", None)
    opts: Record = {
        k: raw.pop(k)
        for k in (
            "channel",
            "include_archived",
            "grants",
            "calibration",
            "weights",
            "api_methods",
            "usd_per_cny",
            "meter",
        )
        if k in raw
    }
    req: Request = Request.from_dict(raw)
    routes: list[Route]
    audit: dict[Identity, Listing] = {}
    if custom is not None:
        if opts:
            raise ValueError(
                "A supplied route list already defines all prices; use either routes or market options"
            )
        if not isinstance(custom, list) or not all(
            isinstance(entry, dict) for entry in custom
        ):
            raise ValueError("routes must be a list of priced records")
        routes = [Route.from_dict(entry) for entry in custom]
        basis: Record = {"channel": "custom"}
    else:
        if mixed := set(req.workload) & PARTIAL:
            raise ValueError(
                f"Partial-credit panels {sorted(mixed)} have utility rather than a binary pass event; use prices or pick for the credit index."
            )
        settings: Any = opts.pop("meter", {})
        if not isinstance(settings, dict):
            raise ValueError("meter must be a mapping")
        for flag in ("include_archived", "grants"):
            if flag in opts and not isinstance(opts[flag], bool):
                raise ValueError(f"{flag} must be true or false")
        for field in ("weights", "api_methods"):
            if field in opts:
                opts[field] = _list(opts[field], field)
        calibration: str | None = opts.pop("calibration", None)
        catalog: dict[Shelf, list[Listing]] = market(
            data,
            panels=req.workload,
            scenario=_conditions(settings),
            calibration=calibration,
        )
        routes = from_book(catalog, **opts, evidence=audit)
        channel: str = opts.get("channel", "api")
        basis = {
            "channel": channel,
            "calibration": calibration,
            **opts,
            "meter": {"peak_share": 0.0, "persistent": True, **settings},
            "weeks_per_month": WEEKS_PER_MONTH,
        }
    result: Record = solve(routes, req).as_dict()
    result["pricing"] = basis
    # Return the actual price evidence with the allocation; a catalog can
    # contain legacy alternatives even for a currently active provider.
    for choice in result["choices"]:
        row: Listing | None = audit.get(
            (
                choice["panel"],
                choice["plan"],
                choice["model"],
                choice["effort"],
                choice["lane"],
            )
        )
        if row:
            if choice["lane"] == "claimed-api":
                choice["grant_source"] = GRANTS[choice["plan"]].source
            choice.update(
                {
                    "channel": row.channel,
                    "method": row.method,
                    "status": row.status,
                    "source": row.source,
                    "benchmark": row.obs.source,
                    "evidence_id": row.meter,
                }
            )
    return result


def _print(value: Any, path: Path | None = None) -> None:
    text: str = json.dumps(value, ensure_ascii=False, allow_nan=False, indent=2)
    if path:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text + "\n", encoding="utf-8", newline="\n")
    else:
        print(text)


def _filter(
    book: Mapping[Shelf, Sequence[Listing]], args: argparse.Namespace
) -> IteratorGroup:
    seen: dict[str, set[str]] = {"plan": set(), "model": set(), "effort": set()}
    rank: bool = args.command == "prices"
    plans: list[str] | None = args.plan if rank else [args.plan]
    for (_, channel, name), menu in book.items():
        if plans and name not in plans:
            continue
        if rank and (
            (args.channel and channel not in args.channel)
            or (
                not args.channel
                and not plans
                and channel not in ("api", "subscription")
            )
        ):
            continue
        match: list[Listing] = []
        for item in menu:
            if args.command != "price-gap" and any(
                options and value not in options
                for options, value in (
                    (args.model, item.model),
                    (args.effort, item.obs.effort),
                    (args.weights, item.api.weights),
                    (args.method, item.method),
                )
            ):
                continue
            seen["plan"].add(name)
            seen["model"].add(item.model)
            seen["effort"].add(item.obs.effort)
            match.append(item)
        if match:
            yield match
    for field, names in seen.items():
        requested: Iterable[str] = (
            (plans or ()) if field == "plan" else (getattr(args, field, None) or ())
        )
        missing: set[str] = set(requested) - names
        if missing:
            raise ValueError(f"{args.panel}: no matching {field}: {sorted(missing)}")


type IteratorGroup = Iterable[list[Listing]]


def _ranking(groups: Sequence[list[Listing]], args: argparse.Namespace) -> None:
    records: list[Record] = []
    for block in groups:
        if args.by == "plan":
            records.append(summary(block, whole=True))
        elif args.by == "effort":
            records.extend(v.record() for v in block)
        else:
            records.extend(summary(m) for m in by_model(block).values())
    if not records:
        raise ValueError("No matching priced options")
    if args.limit < 0:
        raise ValueError("--limit must be zero or a positive integer")
    records.sort(
        key=lambda r: (r["currency"] != "USD", r["currency"], -float(r[args.sort] or 0))
    )
    if args.limit:
        records = records[: args.limit]
    if args.format == "json":
        _print(records)
    elif args.format == "csv":
        writer: csv.DictWriter[str] = csv.DictWriter(
            sys.stdout, fieldnames=list(records[0]), lineterminator="\n"
        )
        writer.writeheader()
        writer.writerows(records)
    else:
        print(
            f"{args.panel} | {records[0]['metric']} | weekly SPI, units of work and SPI per USD {BUDGET:g}/month"
        )
        print(
            "channel       purchase                              fee/mo     SPI/week   SPI20     volume   peak     model / effort"
        )
        for r in records:
            scaled: str = f"{r['spi20']:8.3f}" if r["spi20"] is not None else "       -"
            model: str = r["model"] or r.get("best_row", "")
            if args.by == "effort":
                model += f" / {r['effort']}  {r['cost_per_attempt']:.6g} {r['currency']}/start  {r['method']}"
            print(
                f"{r['channel']:13} {r['plan']:32} {r['currency']} {r['monthly_fee']:8.2f} {r['spi']:10.3f} {scaled} {r['raw_passes']:10.3f}  {r.get('peak_p', r.get('p')):6.2%}  {model}"
            )


def _pick(menu: Sequence[Listing], args: argparse.Namespace) -> Record:
    from reprod_lab.planning.sparse_spi import (
        Retention,
        SparseChoice,
        UniformChoice,
        robust_tiers,
        select_spi,
        uniform_retention,
    )

    full: Spectrum = spectrum(menu)
    selected: Spectrum
    guarantee: Retention
    target: float | None = args.min_retained
    if args.criterion == "uniform" or target is not None:
        exact: UniformChoice = robust_tiers(
            full.curve.actions.values(),
            max_rows=args.max_rows,
            max_models=args.max_models,
            model_by_label={i.action.label: i.model for i in menu},
            min_retained=target,
        )
        guarantee, selected = exact, exact.spectrum
    else:
        solution: SparseChoice = select_spi(
            full.curve.actions.values(),
            max_rows=args.max_rows,
            max_models=args.max_models,
            model_by_label={i.action.label: i.model for i in menu},
        )
        selected = solution.spectrum
        guarantee = uniform_retention(selected, full)
    allocation = selected.curve.choose(args.floor)
    net: QuoteAtLoss = selected.at(args.penalty)
    return {
        "panel": args.panel,
        "plan": args.plan,
        "unit": "credit" if args.panel in PARTIAL else "binary",
        "currency": menu[0].currency,
        "monthly_fee": menu[0].fee,
        "menu": [k.label for k in selected.curve.knots],
        "weekly_spi": selected.index,
        "full_spi": full.index,
        "index_retained": selected.index / full.index if full.index else 1.0,
        "uniform_retention": guarantee.retained,
        "witness": {
            "quality_floor": guarantee.quality_floor,
            "penalty": guarantee.failure_penalty,
        },
        "at_floor": {
            "q": args.floor,
            "attainable": allocation is not None,
            "passes": allocation.solved if allocation else None,
            "mean": allocation.p if allocation else None,
            "job_shares": allocation.shares if allocation else {},
        },
        "at_penalty": {"lambda": args.penalty, "net": net.net, "recipe": net.shares}
        if args.panel not in PARTIAL
        else None,
    }


def _bounds(items: Sequence[str]) -> dict[str, float]:
    result: dict[str, float] = {}
    for item in items:
        panel, sep, raw = item.partition("=")
        if not sep or not panel:
            raise ValueError(f"{item}: expected PANEL=FRACTION")
        result[panel] = float(raw[:-1]) / 100 if raw.endswith("%") else float(raw)
    return result


def dispatch(args: argparse.Namespace, data: Path) -> None:
    if args.command == "purchase":
        from reprod_lab.planning import robust_purchase

        _print(
            robust_purchase.choose(
                args.results / "market" if args.results else data,
                args.results / "tiers" if args.results else None,
                panel=args.panel,
                budget=args.budget,
                families=args.family,
                plans=args.plan,
                scenarios=args.scenario,
                policy=args.policy,
                include_teams=args.include_teams,
            )
        )
        return
    if args.command == "market":
        from reprod_lab.research.publish import publish

        _print(
            publish(data, args.output / "market", studies=args.studies, jobs=args.jobs)
        )
        return
    if args.command == "plan":
        text: str = (
            sys.stdin.read()
            if args.spec == "-"
            else Path(args.spec).read_text(encoding="utf-8-sig")
        )
        spec: Any = json.loads(text)
        if not isinstance(spec, dict):
            raise ValueError("Expected a JSON request object")
        _print(solve_spec(data, spec), args.output)
        return
    if args.command == "robust":
        from reprod_lab.planning import robust_menu

        panels: Sequence[str] = args.panel or robust_menu.DEFAULT_PANELS
        plan: str | None = args.plan or LEDGERS.get(args.channel)
        if not plan:
            raise ValueError("Select a subscription with --plan")
        source: Path | Iterable[Mapping[str, Any]]
        if args.rows:
            source = args.rows
        else:
            live: dict[Shelf, list[Listing]] = market(data, panels=panels)
            source = (
                v.record()
                for block in live.values()
                for v in block
                if v.plan == plan and v.channel == args.channel
            )
        _print(
            robust_menu.choose(
                source,
                channel=args.channel,
                plan=plan,
                panels=panels,
                k=args.k,
                group_by=args.group_by,
                lower=_bounds(args.lower),
                upper=_bounds(args.upper),
                missing=args.missing,
                metric=args.metric,
                baseline=args.baseline,
                required=args.required,
                excluded=args.excluded,
                chance=args.chance,
                aggregation=args.aggregation,
            ).record()
        )
        return
    scenario: Scenario = Scenario(
        persistent=True,
        peak_share=args.peak_share,
        claude_mode=args.claude_mode,
        openai_source=args.openai_source,
    )
    groups: list[list[Listing]] = list(
        _filter(
            market(
                data,
                panels=[args.panel],
                scenario=scenario,
                calibration=args.calibration,
            ),
            args,
        )
    )
    if args.command == "prices":
        _ranking(groups, args)
        return
    if len(groups) != 1:
        raise ValueError("Select exactly one priced ledger")
    if args.command == "pick":
        _print(_pick(groups[0], args))
        return
    from reprod_lab.market.economics import threshold

    names: dict[str, list[Listing]] = by_model(groups[0])
    if args.panel in PARTIAL:
        raise ValueError("Choose a binary workload to compare failure prices")
    result: Record = threshold(spectrum(names[args.left]), spectrum(names[args.right]))
    result["switch_lambdas"] = json.loads(result["switch_lambdas"])
    _print(
        {
            "panel": args.panel,
            "plan": args.plan,
            "left": args.left,
            "right": args.right,
            **result,
        }
    )
