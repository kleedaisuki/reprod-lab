"""Price the same observations under separate dispatch and billing contracts.

Each comparison is a ledger, not an offer to combine providers' limits.
Weekly capacity and price-normalized unit economics are computed together;
a normalized column is never a fractional subscription in the optimizer.
"""

from __future__ import annotations

import csv
import json
from collections import defaultdict
from collections.abc import Callable, Iterable, Iterator, Mapping, Sequence
from dataclasses import dataclass
from math import isclose, isfinite
from pathlib import Path
from typing import TYPE_CHECKING, Any, Literal

from reprod_lab.capacity import Action, Allocation, single_pool
from reprod_lab.catalog import (
    EFFORTS,
    PARTIAL_CREDIT,
    WEEKS_PER_MONTH,
    Catalog,
    Meter,
    Observation,
)
from reprod_lab.metering import Quote, Scenario, price_actions
from reprod_lab.saturation import Center, QuoteAtLoss, Shortcuts, Spectrum

if TYPE_CHECKING:
    from reprod_lab.pricing.api_rates import ApiQuote

type Record = dict[str, Any]
type Channel = Literal["board", "api", "archive", "hosted", "subscription", "retired"]
type Shelf = tuple[str, Channel, str]
type Quotes = Callable[[Catalog, str, Scenario], dict[str, list[Quote]]]
BUDGET: float = 20.0
# ECB euro reference table, 16 December 2026. A separate opt-in purchase
# scenario; base subscriptions retain their local contract currency.
REFERENCE_USD_PER_CNY: float = 1.0704 / 7.1843
LEDGERS: dict[Channel, str] = {
    "api": "API",
    "board": "Board",
    "hosted": "Hosted",
    "archive": "Archive",
}
API_CHANNEL: dict[str, Channel] = {
    "current": "api",
    "legacy": "api",
    "historical": "archive",
    "third_party": "hosted",
}
PARTIAL: frozenset[str] = PARTIAL_CREDIT
CHANCE: dict[str, float] = {"gpqa": 0.25, "mmmu": 0.10}
PANELS_ZH: dict[str, tuple[str, str]] = {
    "automation_legacy": ("业务自动化 · 旧版", "AutomationBench 1.0.6 · 历史任务集"),
    "terminal": ("终端 · AA", "Terminal-Bench 4.1 · mini-swe-agent · 66 题 × 3"),
    "native": ("终端 · 原生", "Terminal-Bench 4.1 · 原生智能体 · 66 题 × 5"),
    "vals": ("终端 · Vals", "Terminal-Bench 4.1 · Vals AI · 66 题 × 3"),
    "science": ("科研 · AA", "Terminal-Bench-Science 0.1 · 70 题 × 3"),
    "documents": ("长文档 · AA", "GDP.pdf · 全部评分条件达标 · 100 题 × 5"),
    "automation": ("业务自动化 · Zapier", "AutomationBench 1.5.3 · 100 题 × 5"),
    "rebench": ("代码修复 · SWE-rebench", "Python 春季 · swelike-py · 110 题"),
    "frontier": ("代码 · FrontierCode", "FrontierCode-AA 2.0 · 部分得分"),
    "agents": ("编程智能体 · AA", "Coding Agent Index 2.1 · 组合得分"),
    "hle": ("综合难题 · HLE", "HLE-Diamond · 答案命中"),
    "critpt": ("理论物理 · CritPt", "CritPt · 按榜单评分"),
    "aider": ("多语言代码 · Aider", "Polyglot · 整题含反馈"),
    "aider_edit": ("代码编辑 · Aider", "Aider Edit"),
    "aider_refactor": ("重构 · Aider", "Aider Refactor"),
    "aider_duo": ("双模型 · Aider", "架构师与编辑器合计"),
    "swe_verified_v1": ("修复 · SWE Verified v1", "SWE-bench Verified · 500 题"),
    "swe_verified_v2": ("修复 · SWE Verified v2", "SWE-bench Verified · 500 题"),
    "swe_multilingual": ("多语言修复 · SWE", "SWE-bench Multilingual · 300 题"),
    "rebench_claude": ("代码修复 · Claude", "SWE-rebench · Claude 框架"),
    "rebench_july": ("代码修复 · 七月", "SWE-rebench · 七月"),
    "native21": ("终端 · 2.1 原生", "Terminal-Bench 2.1 · 原生智能体"),
    "native21_terminus": ("终端 · 2.1 Terminus", "Terminal-Bench 2.1 · Terminus 2"),
    "native30": ("终端 · 3.0 原生", "Terminal-Bench 3.0 · 原生智能体"),
    "native40": ("终端 · 4.0 原生", "Terminal-Bench 4.0 · 原生智能体"),
    "native_science": ("科研 · 原生", "Terminal-Bench-Science 0.1 · 原生智能体"),
    "scicode": ("科研代码 · SciCode", "SciCode · 子题命中 · AA 复审中"),
    "tb21": ("终端 · 2.1 AA", "Terminal-Bench 2.1 · AA"),
    "tb40": ("终端 · 4.0 AA", "Terminal-Bench 4.0 · AA"),
    "tau3": ("银行代理 · τ³", "τ³-Banking · 工作流程通过"),
    "ifbench": ("指令遵从 · IFBench", "IFBench · 通过"),
    "gpqa": ("科学选择题 · GPQA", "GPQA Diamond · 4 选 1 · 随机基线 25%"),
    "mmmu": ("多模态 · MMMU", "MMMU Pro · 10 选 1 · 随机基线 10%"),
    "lcr": ("长上下文 · AA-LCR", "AA-LCR v1.1"),
    "hle_text": ("综合难题 · HLE 文字", "HLE · 纯文字子集"),
    "vials": ("视觉 · VIALS-AA", "VIALS-AA · 平均通过率"),
    "physics": ("物理 · FrontierPhysics", "FrontierPhysics · 单次通过率"),
    "aider_edit_duo": ("双模型编辑 · Aider", "Aider Edit · 架构师与编辑器合计"),
    "swe_verified_v0": ("修复 · SWE Verified v0", "SWE-bench Verified · 500 题"),
    "rebench_claude47": ("代码修复 · Claude 4.7", "SWE-rebench · Claude 4.7 框架"),
    "rebench_junie": ("代码修复 · Junie", "SWE-rebench · Junie"),
    "rebench_glm47": ("代码修复 · GLM-4.7", "SWE-rebench · 春季 · 105 题"),
    "rebench_codex": ("代码修复 · Codex", "SWE-rebench · Codex"),
    "rebench_july_codex": ("代码修复 · 七月 Codex", "SWE-rebench · 七月 Codex"),
    "rebench_july_claude": ("代码修复 · 七月 Claude", "SWE-rebench · 七月 Claude"),
}


def effort_key(effort: str) -> tuple[int, str]:
    return (EFFORTS.index(effort) if effort in EFFORTS else len(EFFORTS), effort)


def encode(value: object) -> str:
    return json.dumps(
        value,
        ensure_ascii=False,
        allow_nan=False,
        sort_keys=True,
        separators=(",", ":"),
    )


def write(path: Path, records: Iterable[Mapping[str, Any]]) -> None:
    iterator: Iterator[Mapping[str, Any]] = iter(records)
    first: Mapping[str, Any] | None = next(iterator, None)
    if first is None:
        raise ValueError(f"{path.name}: empty export")
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as stream:
        writer: csv.DictWriter[str] = csv.DictWriter(
            stream, fieldnames=list(first), lineterminator="\n"
        )
        writer.writeheader()
        writer.writerow(first)
        writer.writerows(iterator)


@dataclass(frozen=True, slots=True)
class Listing:
    obs: Observation
    api: ApiQuote
    channel: Channel
    plan: str
    currency: str
    fee: float
    action: Action
    method: str
    source: str
    comment: str
    meter: str
    calibration: str

    @property
    def shelf(self) -> Shelf:
        return (self.obs.panel, self.channel, self.plan)

    @property
    def model(self) -> str:
        return self.obs.model

    @property
    def debit(self) -> float:
        return max(self.action.use.values())

    @property
    def standalone(self) -> float:
        """Outlay per start at full use, in the account's currency."""
        return self.debit * self.fee / WEEKS_PER_MONTH

    @property
    def status(self) -> str:
        if self.channel == "subscription":
            return "active"
        if self.channel == "retired":
            return "historical"
        return self.api.status

    def scaled(self, spi: float, raw: float, anchored: float) -> Record:
        scale: float = WEEKS_PER_MONTH / self.fee
        return {
            "currency": self.currency,
            "monthly_fee": self.fee,
            "spi": spi,
            "spi_per_currency": spi * scale,
            "spi20": spi * BUDGET / self.fee if self.currency == "USD" else None,
            "raw_passes": raw,
            "passes_per_currency": raw * scale,
            "chance": CHANCE.get(self.obs.panel, 0.0),
            "anchored_spi": anchored,
            "anchored_spi20": anchored * BUDGET / self.fee
            if self.currency == "USD"
            else None,
        }

    def identity(self) -> Record:
        return {
            "panel": self.obs.panel,
            "metric": "partial" if self.obs.panel in PARTIAL else "binary",
            "channel": self.channel,
            "plan": self.plan,
            "model": self.model,
            "provider": self.api.provider,
            "family": self.api.family,
            "weights": self.api.weights,
            "status": self.status,
        }

    def record(self) -> Record:
        p: float = self.obs.p
        n: float = 1 / self.debit
        chance: float = CHANCE.get(self.obs.panel, 0.0)
        return {
            **self.identity(),
            "effort": self.obs.effort,
            "harness": self.obs.harness,
            "p": p,
            "benchmark_usd_per_attempt": self.obs.usd
            if not self.obs.token_only
            else None,
            "benchmark_cost_basis": cost_basis(self.obs),
            "usd_per_attempt": self.standalone if self.currency == "USD" else None,
            "cost_per_attempt": self.standalone,
            "weekly_share_per_start": self.debit,
            "starts": n,
            **self.scaled(
                n * p * p, n * p, n * (max(0.0, p - chance) / (1 - chance)) ** 2
            ),
            "cost_per_pass": self.standalone / p if p else None,
            "api_status": self.api.status,
            "api_method": self.api.method,
            "api_short_usd": self.api.short_usd,
            "api_write_bound_usd": self.api.writes_usd,
            "method": self.method,
            "use": encode(self.action.use),
            "agent_seconds": self.obs.seconds,
            "benchmark_id": self.obs.source_id,
            "meter_id": self.meter,
            "calibration": self.calibration,
            "benchmark_url": self.obs.source,
            "meter_url": self.source,
            "comment": self.comment,
        }


def cost_basis(obs: Observation) -> str:
    if obs.token_only:
        return "tokens_only"
    return "reconstructed" if obs.source_id.startswith("repriced:") else "reported"


def _payg(obs: Observation, api: ApiQuote, channel: Channel, cost: float) -> Listing:
    board: bool = channel == "board"
    if not isfinite(cost) or cost <= 0:
        raise ValueError(
            f"{obs.panel}/{obs.name}: {channel} requires a positive cost, got {cost}"
        )
    label: str = LEDGERS[channel]
    basis: str = cost_basis(obs)
    comment: str = (
        "Historical token replay; charge reconstructed at the documented rates."
        if basis == "reconstructed"
        else "Recorded evaluation price; independent of current API availability."
    )
    return Listing(
        obs,
        api,
        channel,
        label,
        "USD",
        BUDGET,
        Action(obs.name, obs.p, {label + ":cash": cost * WEEKS_PER_MONTH / BUDGET}),
        basis if board else api.method,
        obs.source if board else api.source,
        comment if board else api.comment,
        label,
        basis if board else api.status,
    )


def seat(q: Quote, api: ApiQuote, channel: Channel) -> Listing:
    if q.action.p != q.obs.p or q.attempts_limit != 1:
        raise ValueError(
            f"Different trial policies cannot share an effort row: {q.action.label}"
        )
    m: Meter = q.meter
    return Listing(
        q.obs,
        api,
        channel,
        m.plan,
        *m.price,
        q.action,
        q.method,
        m.row.get("source_url", ""),
        m.row.get("notes", ""),
        m.key,
        m.row.get("basis", ""),
    )


def collect(
    catalog: Catalog,
    prices: Callable[[Observation], ApiQuote],
    scenario: Scenario,
    *,
    extra: Quotes | None = None,
    retired: Quotes | None = None,
    panels: Iterable[str] | None = None,
) -> Iterator[Listing]:
    """The measured work stays fixed; only the mapping to a meter changes."""
    for panel in catalog.observations if panels is None else panels:
        matched: dict[str, ApiQuote] = {}
        for obs in catalog.observations[panel]:
            api: ApiQuote = prices(obs)
            matched[obs.name] = api
            if not obs.token_only:
                yield _payg(obs, api, "board", obs.usd)
            if api.usd is not None:
                yield _payg(obs, api, API_CHANNEL[api.status], api.usd)
        if panel in ("aider_duo", "aider_edit_duo"):
            continue
        loaders: tuple[tuple[Channel, Quotes | None], ...] = (
            ("subscription", price_actions),
            ("subscription", extra),
            ("retired", retired),
        )
        for channel, loader in loaders:
            if loader:
                for block in loader(catalog, panel, scenario).values():
                    for q in block:
                        yield seat(q, matched[q.obs.name], channel)


def group(items: Iterable[Listing]) -> dict[Shelf, list[Listing]]:
    book: defaultdict[Shelf, list[Listing]] = defaultdict(list)
    unique: set[tuple[Shelf, str]] = set()
    for item in items:
        shelf: Shelf = item.shelf
        key: tuple[Shelf, str] = (shelf, item.obs.name)
        if key in unique:
            raise ValueError(f"Duplicate observation in one menu: {key}")
        unique.add(key)
        if book[shelf]:
            ref: Listing = book[shelf][0]
            if ref.currency != item.currency or not isclose(ref.fee, item.fee):
                raise ValueError(
                    f"Mixing monthly terms: {shelf}, {ref.fee} vs {item.fee}"
                )
        book[shelf].append(item)
    for block in book.values():
        block.sort(key=lambda i: (i.model, effort_key(i.obs.effort)))
    return dict(book)


def by_model(items: Iterable[Listing]) -> dict[str, list[Listing]]:
    result: defaultdict[str, list[Listing]] = defaultdict(list)
    for item in items:
        result[item.model].append(item)
    return dict(result)


def spectrum(menu: Iterable[Listing]) -> Spectrum:
    return Spectrum.of(v.action for v in menu)


def summary(menu: Sequence[Listing], *, whole: bool = False) -> Record:
    a: Listing = menu[0]
    f: Spectrum = spectrum(menu)
    h: Shortcuts = f.shortcuts()
    center: Center | None = f.center()
    net: QuoteAtLoss = f.at(1)
    common: Record = a.identity()
    if whole:
        for key in ("model", "family", "provider", "weights", "status"):
            common[key] = ""

    def recipe(allocation: Allocation | None) -> str:
        return encode(allocation.shares) if allocation else ""

    return {
        **common,
        **a.scaled(f.index, f.raw, f.moment(baseline=CHANCE.get(a.obs.panel, 0.0))),
        "efforts": "|".join(sorted({i.obs.effort for i in menu}, key=effort_key)),
        "choices": len(menu),
        "models": len({i.model for i in menu}),
        "peak_p": f.curve.knots[-1].p,
        "bands": len(f.bands),
        "one_mode": h.one,
        "two_modes": h.two,
        "quality": f.quality,
        "single_pool": int(single_pool(list(f.curve.actions.values()))),
        "best_row": max(menu, key=lambda v: v.obs.p**2 / v.debit).obs.name,
        "two_recipes": encode([f.curve.recipes[k.label] for k in h.pair]),
        "frontier": encode([f.curve.recipes[k.label] for k in f.curve.knots]),
        "raw_recipe": encode(f.at(0).shares),
        "net_at_one": net.net if a.obs.panel not in PARTIAL else None,
        "net_recipe": encode(net.shares) if a.obs.panel not in PARTIAL else "",
        "center_passes": center.mixture.solved if center else None,
        "center_recipe": recipe(center.mixture if center else None),
        "optimized_center_passes": center.frontier.solved if center else None,
        "optimized_recipe": recipe(center.frontier if center else None),
    }


def export(book: Mapping[Shelf, Sequence[Listing]], destination: Path) -> None:
    write(
        destination / "rows.csv",
        (item.record() for menu in book.values() for item in menu),
    )
    write(
        destination / "models.csv",
        (summary(part) for menu in book.values() for part in by_model(menu).values()),
    )
    write(
        destination / "plans.csv", (summary(menu, whole=True) for menu in book.values())
    )
    write(
        destination / "panels.csv",
        (
            {
                "panel": key,
                "metric": "partial" if key in PARTIAL else "binary",
                "label": PANELS_ZH.get(key, (key, key))[0],
                "unit": PANELS_ZH.get(key, (key, key))[1],
            }
            for key in dict.fromkeys(k[0] for k in book)
        ),
    )
