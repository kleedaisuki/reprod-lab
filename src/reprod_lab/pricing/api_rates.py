"""Price a frozen benchmark attempt without converting it into plan credits."""

from __future__ import annotations

from dataclasses import dataclass, field
from math import isclose, isfinite
from pathlib import Path
from typing import Self

from reprod_lab.catalog import (
    Observation,
    Row,
    Tokens,
    canonical,
    market_table,
    number,
    rows,
)


@dataclass(frozen=True, slots=True)
class ApiQuote:
    usd: float | None
    method: str
    status: str
    provider: str
    family: str
    weights: str
    source: str
    comment: str
    short_usd: float | None = None
    writes_usd: float | None = None


@dataclass(frozen=True, slots=True)
class Rate:
    provider: str
    family: str
    weights: str
    status: str
    prices: Tokens | None
    source: str
    weights_source: str
    comment: str
    context: int | None = None
    max_output: int | None = None
    vision: bool | None = None

    def transfer_gap(self, obs: Observation) -> str | None:
        """Known incompatibilities between a hosted route and an observed run."""
        if self.vision is False and obs.panel in {"mmmu", "hle"}:
            return "The evaluated panel includes images; this route only establishes text access."
        # A mean above a hard cap rules out an unchanged single-call replay.
        # This test is deliberately inapplicable to multi-call agent totals.
        if (
            obs.tokens
            and self.context
            and obs.panel
            in {"gpqa", "ifbench", "hle", "hle_text", "mmmu", "documents", "lcr"}
        ):
            t: Tokens = obs.tokens
            if (t.fresh + t.read + t.write + t.out) * 1e6 > self.context:
                return f"Mean single-prompt volume exceeds this route's {self.context}-token context."
            if self.max_output and t.out * 1e6 > self.max_output:
                return f"Mean single-prompt output exceeds this route's {self.max_output}-token limit."
        return None

    @classmethod
    def parse(cls, row: Row) -> Self:
        if row["status"] not in {
            "current",
            "legacy",
            "historical",
            "third_party",
            "unknown",
            "bundled",
        } or row["weights"] not in {"open", "closed", "unknown"}:
            raise ValueError(f"{row['model']}: unknown price or weight status")
        values: list[float | None] = [
            number(row, field) for field in ("fresh", "write", "read", "out")
        ]
        prices: Tokens | None = None
        if all(v is not None for v in values):
            prices = Tokens(*(v for v in values if v is not None))
        elif any(v is not None for v in values):
            raise ValueError(f"{row['model']}: incomplete rate vector")
        return cls(
            row["provider"],
            row["family"],
            row["weights"],
            row["status"],
            prices,
            row["source"],
            row["weights_source"],
            row["comment"],
            int(row["context"]) if row.get("context") else None,
            int(row["max_output"]) if row.get("max_output") else None,
            {"0": False, "1": True}.get(row.get("vision", "")),
        )


def _historical(obs: Observation) -> bool:
    # Old aggregate-only runs do not establish today's token consumption.
    return obs.tokens is None and (
        obs.panel.startswith(("aider", "swe_verified", "swe_multilingual"))
        or obs.panel in {"native30", "native_science", "automation_legacy"}
    )


def _context_ceiling(model: str, short: float, output: float) -> float | None:
    """Cost if every request in the trace had paid its long-context tariff."""
    if model == "Claude Haiku 5.5":
        return 5 * short
    if model == "Muse Ember":
        return 3 * short
    if model in {"Grok 4.3", "Grok 4.5", "Grok 4.6", "Grok 4.7", "MiniMax M3"}:
        return 2 * short
    if model.startswith(("GPT-6", "GPT-5.6")) or model in {
        "GPT-5.4",
        "GPT-5.5",
        "Gemini 3.1 Pro",
        "Gemini 3.1 Pro Preview",
    }:
        return 2 * short - 0.5 * output
    return None


@dataclass(frozen=True, slots=True)
class RateBook:
    rates: dict[str, Rate]
    policies: dict[str, str] = field(default_factory=dict)
    historical_effort: dict[tuple[str, str], Rate] = field(default_factory=dict)
    board_rates: dict[str, Tokens] = field(default_factory=dict)

    @classmethod
    def load(cls, data: Path) -> Self:
        rates: dict[str, Rate] = {}
        policies: dict[str, str] = {}
        historical_effort: dict[tuple[str, str], Rate] = {}
        board_rates: dict[str, Tokens] = {}
        for file in ("major", "challengers", "hosted", "supplement", "serverless"):
            path: Path = data / "api" / f"{file}.csv"
            for row in rows(path):
                model: str = canonical(row["model"])
                if model in rates:
                    raise ValueError(f"{path}: duplicate API terms for {model}")
                rates[model] = Rate.parse(row)
        # A published score can identify the architecture and its creator,
        # even when there is no evidence for a directly billable endpoint.
        aa: Path = market_table(data, "aa_models")
        if aa.is_file():
            for row in rows(aa):
                model = canonical(row["model"])
                fields: tuple[str, ...] = (
                    "price_in",
                    "price_write",
                    "price_read",
                    "price_out",
                )
                if all(row[k] for k in fields):
                    board_rates[row["observation_id"]] = Tokens(
                        *(float(row[k]) for k in fields)
                    )
                if "Fallback" in row["variant_name"]:
                    policies[row["observation_id"]] = row["variant_name"]
                if model not in rates:
                    rates[model] = Rate(
                        row["provider"],
                        row["family"],
                        {"1": "open", "0": "closed"}.get(
                            row["open_weights"], "unknown"
                        ),
                        "unknown",
                        None,
                        row["source_url"],
                        row["source_url"],
                        "",
                    )
        archive: Path = data / "api" / "historical.csv"
        if archive.is_file():
            for row in rows(archive):
                model = canonical(row["model"])
                base: Rate = rates[model]
                if base.status not in {"historical", "unknown"}:
                    raise ValueError(
                        f"{archive}: cannot replace active terms for {model}"
                    )
                terms: Rate = Rate.parse(
                    {
                        **row,
                        "status": "historical",
                        "weights": base.weights,
                        "weights_source": base.weights_source,
                        "provider": base.provider,
                        "family": base.family,
                    }
                )
                effort: str = row.get("effort", "")
                if effort:
                    if (model, effort) in historical_effort:
                        raise ValueError(
                            f"{archive}: duplicate archived rate for {model} / {effort}"
                        )
                    historical_effort[model, effort] = terms
                else:
                    rates[model] = terms
        return cls(rates, policies, historical_effort, board_rates)

    def quote(self, obs: Observation, *, peak_share: float = 1.0) -> ApiQuote:
        """Standard global rates per start. A billed historical run stays historical."""
        if not 0 <= peak_share <= 1:
            raise ValueError("peak_share must be between zero and one")
        key: str = canonical(obs.model)
        rate: Rate = (
            self.historical_effort.get((key, obs.effort))
            or self.rates.get(key)
            or Rate(
                "Unknown", obs.model, "unknown", "unknown", None, obs.source, "", ""
            )
        )
        status: str = rate.status
        source: str = rate.source
        short: float | None = None
        writes: float | None = None

        def result(usd: float | None, method: str, reason: str) -> ApiQuote:
            if usd is not None and (usd <= 0 or not isfinite(usd)):
                raise ValueError(
                    f"{obs.panel}/{obs.name}: nonpositive or nonfinite quote"
                )
            return ApiQuote(
                usd,
                method,
                status,
                rate.provider,
                rate.family,
                rate.weights,
                source,
                " ".join(x for x in (rate.comment, reason) if x),
                short,
                writes,
            )

        if status == "bundled" or obs.panel in (
            "agents",
            "aider_duo",
            "aider_edit_duo",
        ):
            # Agent bundles can contain auxiliary models and several unrelated
            # price bases. A single-model endpoint is not a substitute.
            status = "bundled"
            source = obs.source
            return result(
                None,
                "bundled",
                "Composite or routed service; use the recorded board channel.",
            )
        if status == "historical" or _historical(obs):
            use_archive: bool = status == "historical" and obs.token_only
            status = "historical"
            if use_archive and rate.prices is not None and obs.tokens is not None:
                short = obs.tokens.dot(rate.prices)
                if short > 0:
                    return result(
                        short,
                        "historical_price",
                        "Historical token transfer; no observed bill.",
                    )
                short = None
            source = obs.source
            if obs.token_only:
                return result(None, "unavailable", "No recorded historical charge.")
            return result(
                obs.usd,
                "historical_proxy",
                "Archived rate reconstruction."
                if obs.source_id.startswith("repriced:")
                else "Recorded historical attempt only.",
            )
        if status == "unknown":
            return result(None, "unavailable", "No confirmed matching direct product.")
        factor: float = 1
        if rate.provider == "DeepSeek" and status in {"current", "legacy"}:
            factor = (1 + peak_share) / 2
        prices: Tokens | None = rate.prices
        policy: str | None = self.policies.get(obs.source_id)
        if policy:
            # Default fallback can change the model used by individual calls.
            # Repricing all tokens at the primary model's rate erases this.
            if obs.tokens is not None and prices is not None:
                short = obs.tokens.dot(prices)
            if obs.token_only:
                return result(
                    None, "unavailable", f"{policy}: no per-model token split."
                )
            return result(
                obs.usd,
                "benchmark_proxy",
                f"{policy}: AA bill for the evaluated fallback policy, not primary-only execution.",
            )
        if obs.tokens is None or prices is None:
            if status == "third_party" or obs.token_only:
                return result(
                    None,
                    "unavailable",
                    "Insufficient evidence for a token-price transfer.",
                )
            return result(
                obs.usd * factor,
                "benchmark_proxy",
                "Board price proxy; no exact four-class replay.",
            )
        short = obs.tokens.dot(prices) * factor
        if short <= 0:
            short = None
            if status == "third_party" or obs.token_only:
                return result(None, "unavailable", "No metered text to reprice.")
            return result(
                obs.usd * factor,
                "benchmark_proxy",
                "Recorded spend; incomplete token totals.",
            )
        missing_split: bool = obs.panel.startswith(("native", "rebench"))
        if missing_split and prices.fresh != prices.write:
            writes = obs.tokens.as_writes.dot(prices) * factor
        if status == "third_party":
            gap: str | None = rate.transfer_gap(obs)
            if gap:
                return result(None, "unavailable", gap)
            return result(
                short,
                "third_party_proxy",
                "Token transfer to a hosted route; standard context.",
            )
        if obs.panel == "automation_legacy":
            return result(
                short,
                "list_price",
                "Four token classes from the launch report; reasoning included in output.",
            )
        # An aggregate trajectory can span hundreds of requests. The summed
        # input is not the length of any individual request. Preserve a bill
        # consistent with published context tiers rather than dropping the
        # observed premium from the cheapest models.
        long: float | None = _context_ceiling(
            obs.model, writes or short, prices.out * obs.tokens.out
        )
        # SWE-rebench preserves historical prices (e.g. twice today's M3
        # rates). A price change there is not evidence of long prompts.
        observed_bill: bool = (
            not obs.token_only
            and not obs.source_id.startswith("repriced:")
            and not obs.panel.startswith("rebench")
        )
        # If the benchmark's documented price vector already explains the
        # charge (e.g. AA lists 1.25x for M3 writes), a pure tariff change
        # suffices. Do not misidentify this as a context-length premium.
        original: Tokens | None = self.board_rates.get(obs.source_id)
        if original and isclose(obs.usd, obs.tokens.dot(original), rel_tol=1e-6):
            observed_bill = False
        if observed_bill and long and short * 1.0001 < obs.usd <= long * 1.0001:
            return result(
                obs.usd,
                "benchmark_proxy",
                "Preserve observed cache / long-context premium; short price shown separately.",
            )
        if (
            observed_bill
            and writes
            and short < obs.usd <= writes
            and not isclose(short, obs.usd, rel_tol=1e-4)
        ):
            return result(
                obs.usd,
                "benchmark_proxy",
                "Recorded price inside unresolved cache-write interval.",
            )
        return result(
            short,
            "list_price",
            "Token replay; unresolved cache writes counted as fresh."
            if writes
            else "Standard short-context token replay.",
        )
