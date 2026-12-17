"""Commands for the multi-channel price book and exact menu selection."""

from __future__ import annotations

import argparse
import csv
import json
import sys
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import replace
from math import fsum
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
from reprod_lab.planning.portfolio import Identity, Request, Route, Solution, solve
from reprod_lab.planning.quality import QualityBand, at_floor, quality_curve
from reprod_lab.planning.routes import eligible_seats, from_book
from reprod_lab.pricing.benefits import GRANTS
from reprod_lab.saturation import QuoteAtLoss, Spectrum

COMMANDS: tuple[str, ...] = (
    "market",
    "prices",
    "price-gap",
    "pick",
    "plan",
    "robust",
    "purchase",
    "quality",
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
    purchase.add_argument("--scenario", action="append")
    purchase.add_argument(
        "--policy", choices=("calibrated", "stress"), default="calibrated"
    )
    quality: argparse.ArgumentParser = steps.add_parser(
        "quality",
        help="Maximize weekly passes over every pooled quality floor at one monthly budget",
    )
    for parser in (purchase, quality):
        parser.add_argument(
            "--budget",
            type=float,
            default=20.0,
            help="USD per month, including direct API spend (default: 20)",
        )
        parser.add_argument(
            "--family",
            action="append",
            help="Allow this subscription family (repeatable)",
        )
        parser.add_argument(
            "--plan",
            action="append",
            help="Allow this subscription; retain direct API (repeatable)",
        )
        parser.add_argument("--include-teams", action="store_true")
    quality.add_argument(
        "--floor",
        type=rate,
        help="Show the allocation at one pooled pass-rate requirement, e.g. 60%%; omit to list all intervals",
    )
    quality.add_argument(
        "--max-plans", type=int, help="Maximum subscriptions; 0 selects only the API"
    )
    quality.add_argument(
        "--realization",
        type=rate,
        default=1.0,
        help="Fraction of every benchmark pass probability that transfers, e.g. 90%%",
    )
    quality.add_argument(
        "--usd-per-cny",
        type=float,
        help="Also consider CNY subscriptions at this USD value of one yuan",
    )
    quality.add_argument(
        "--rotation",
        action="store_true",
        help="Allow cart changes at renewal: enforce the monthly budget each month and the pass-rate floor over all jobs",
    )
    quality.add_argument(
        "--channel",
        choices=("api", "none"),
        default="api",
        help="Use direct API for residual dollars, or only subscription allowances",
    )
    quality.add_argument(
        "--api-method", action="append", help="Restrict API price evidence (repeatable)"
    )
    quality.add_argument(
        "--grants",
        action="store_true",
        help="Include claimed provider-specific API credits",
    )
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
    for p in (rank, pick, pair, quality):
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
            if p is not quality:
                p.add_argument("--method", action="append")
        if p in (pick, pair):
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
    _attach_evidence(result["choices"], audit)
    return result


def _attach_evidence(
    choices: Iterable[Record], audit: Mapping[Identity, Listing]
) -> None:
    # Return the actual price evidence with the allocation; a catalog can
    # contain legacy alternatives even for a currently active provider.
    for choice in choices:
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
                    "benchmark_p": row.obs.p,
                    "status": row.status,
                    "source": row.source,
                    "benchmark": row.obs.source,
                    "evidence_id": row.meter,
                }
            )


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


def _operate(
    panel: str,
    band: QualityBand,
    floor: float,
    routes: Sequence[Route],
    audit: Mapping[Identity, Listing],
) -> Solution:
    # The envelope has already paid for these seats. Recover the operating
    # recipe with one continuous solve, never by relaxing the purchase.
    request: Request = Request(
        workload={panel: 1.0},
        budget=band.api_budget,
        owned=band.plans,
        plans=(*band.plans, "API"),
        floor=floor,
    )
    allocation: Solution = solve(routes, request)
    _attach_evidence(allocation.choices, audit)
    return allocation


def _renewals(
    panel: str,
    bands: Sequence[QualityBand],
    floor: float | None,
    routes: Sequence[Route],
    audit: Mapping[Identity, Listing],
) -> Record:
    from reprod_lab.planning.rotation import Rotation, rotation_at, rotation_hull

    if floor is None:
        hull: tuple[QualityBand, ...] = rotation_hull(bands)
        return {
            "intervals": "Use the first vertex up to its q. Between adjacent vertices, mix weekly starts and passes by time; q is passes divided by starts.",
            "vertices": [
                {
                    "q": b.stop,
                    "plans": list(b.plans),
                    "subscriptions": b.fee,
                    "api": b.api_budget,
                    "passes": b.value(b.stop),
                    "starts": 1 / b.cost_stop,
                }
                for b in hull
            ],
        }
    fixed: QualityBand | None = at_floor(bands, floor)
    if fixed is None:
        return {"floor": floor, "attainable": False, "passes": None, "phases": []}
    if fixed.stop == 0:
        # A priced zero-pass row attains zero utility at zero floor.
        # Idling ties it, so there is no positive-output renewal to schedule.
        return {
            "floor": floor,
            "attainable": True,
            "passes": 0.0,
            "fixed_passes": 0.0,
            "starts": 0.0,
            "quality": None,
            "spend": 0.0,
            "phases": [],
            "first_twelve_phase_indices": [],
        }
    rotation: Rotation | None = rotation_at(bands, floor)
    assert rotation is not None
    record: Record = rotation.record()
    for row, phase in zip(record["phases"], rotation.phases, strict=True):
        allocation: Solution = _operate(panel, phase.band, phase.q, routes, audit)
        row.update(
            spend=phase.band.fee + allocation.spend,
            api_spend=allocation.costs.get("api", 0.0),
            choices=allocation.choices,
        )
    return {
        **record,
        "floor": floor,
        "attainable": True,
        "fixed_passes": fixed.value(floor),
        "spend": fsum(row["time_share"] * row["spend"] for row in record["phases"]),
    }


def _quality(
    data: Path, book: Mapping[Shelf, Sequence[Listing]], args: argparse.Namespace
) -> Record:
    """Choose one indivisible cart at a time; only its routes may be mixed."""

    if args.panel in PARTIAL:
        raise ValueError(f"{args.panel}: quality requires a binary pass-rate panel")
    groups: dict[str, tuple[str, ...]] = eligible_seats(
        data,
        book,
        include_teams=args.include_teams,
        include_cny=args.usd_per_cny is not None,
        plans=args.plan,
        families=args.family,
    )
    allowed: set[str] = {plan for seats in groups.values() for plan in seats}
    if args.channel == "api":
        allowed.add("API")
    if missing := set(args.plan or ()) - allowed:
        raise ValueError(f"{args.panel}: no eligible plan: {sorted(missing)}")
    families: set[str] = {v.removesuffix(" Business") for v in args.family or ()}
    if missing := families - groups.keys():
        raise ValueError(f"{args.panel}: no eligible family: {sorted(missing)}")
    audit: dict[Identity, Listing] = {}
    # Keep the direct price card to value grants even for a seat-only purchase.
    selected: dict[Shelf, Sequence[Listing]] = {
        key: menu for key, menu in book.items() if key[2] in allowed or key[1] == "api"
    }
    offers: list[Route] = from_book(
        selected,
        channel=args.channel,
        usd_per_cny=args.usd_per_cny,
        weights=args.weights,
        api_methods=args.api_method,
        grants=args.grants,
        evidence=audit,
    )
    routes: list[Route] = [
        r if args.realization == 1 else replace(r, p=r.p * args.realization)
        for r in offers
        if (not args.model or r.model in args.model)
        and (not args.effort or r.effort in args.effort)
    ]
    for label, requested, actual in (
        ("model", args.model, {r.model for r in routes}),
        ("effort", args.effort, {r.effort for r in routes}),
    ):
        if missing := set(requested or ()) - actual:
            raise ValueError(f"{args.panel}: no matching {label}: {sorted(missing)}")
    bands: tuple[QualityBand, ...] = quality_curve(
        routes, args.budget, exclusive=groups.values(), max_plans=args.max_plans
    )
    result: Record = {
        "panel": args.panel,
        "budget": args.budget,
        "unit": "expected passes per saturated week; USD per month",
        "rotation": args.rotation,
        "max_floor": bands[-1].stop if bands else None,
        "pricing": {
            "channel": args.channel,
            "usd_per_cny": args.usd_per_cny,
            "realization": args.realization,
            "max_plans": args.max_plans,
            "one_tier_per_family": True,
            "include_teams": args.include_teams,
            "grants": args.grants,
            "families": args.family,
            "plans": args.plan,
            "models": args.model,
            "efforts": args.effort,
            "weights": args.weights,
            "api_methods": args.api_method,
            "calibration": args.calibration,
            "peak_share": args.peak_share,
            "claude_mode": args.claude_mode,
            "openai_source": args.openai_source,
        },
    }
    if args.rotation:
        return {**result, **_renewals(args.panel, bands, args.floor, routes, audit)}
    if args.floor is None:
        return {
            **result,
            "intervals": "(q_lo, q_hi], including zero on the first piece; passes_lo is the right limit",
            "breakpoints": sorted({q for b in bands for q in (b.start, b.stop)}),
            "segments": [b.record() for b in bands],
        }
    band: QualityBand | None = at_floor(bands, args.floor)
    result.update(floor=args.floor, attainable=band is not None)
    if band is None:
        return {**result, "passes": None, "choices": []}
    allocation: Solution = _operate(args.panel, band, args.floor, routes, audit)
    return {
        **result,
        "plans": list(band.plans),
        "subscriptions": band.fee,
        "api_budget": band.api_budget,
        "api_spend": allocation.costs.get("api", 0.0),
        "spend": band.fee + allocation.spend,
        "starts": allocation.starts,
        "passes": allocation.passes,
        "quality": allocation.quality,
        "choices": allocation.choices,
        "segment": band.record(),
    }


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
    book: dict[Shelf, list[Listing]] = market(
        data, panels=[args.panel], scenario=scenario, calibration=args.calibration
    )
    if args.command == "quality":
        _print(_quality(data, book, args))
        return
    groups: list[list[Listing]] = list(_filter(book, args))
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
