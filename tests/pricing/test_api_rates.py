"""Pin cases where routing, release dates and token classes affect decisions."""

from dataclasses import replace
from math import isfinite
from pathlib import Path

import pytest

from reprod_lab.catalog import Catalog, Observation, Tokens, benchmark, rows
from reprod_lab.pricing.api_rates import ApiQuote, RateBook

DATA: Path = Path(__file__).resolve().parents[2] / "data"


@pytest.fixture(scope="module")
def book() -> RateBook:
    return RateBook.load(DATA)


@pytest.fixture(scope="module")
def catalog() -> Catalog:
    return Catalog.load(DATA)


def observed(catalog: Catalog, panel: str, model: str, effort: str) -> Observation:
    return next(
        o for o in catalog.observations[panel] if (o.model, o.effort) == (model, effort)
    )


def test_disjoint_tariff_and_context_preservation(
    book: RateBook, catalog: Catalog
) -> None:
    sol: Observation = observed(catalog, "terminal", "GPT-6.2 Sol", "max")
    api: ApiQuote = book.quote(sol)
    assert api.method == "list_price"
    assert api.usd == pytest.approx(sol.usd)
    # A cached write replaces ordinary input; it is not an additive surcharge.
    write: ApiQuote = book.quote(replace(sol, tokens=Tokens(1, 1, 1, 1)))
    assert write.usd == pytest.approx(2 + 2.50 + 0.10 + 10)
    haiku: Observation = observed(catalog, "terminal", "Claude Haiku 5.5", "max")
    quote: ApiQuote = book.quote(haiku)
    assert quote.usd == haiku.usd
    assert (
        quote.short_usd is not None
        and 4 * quote.short_usd < haiku.usd < 5 * quote.short_usd
    )
    # More than 272k aggregate input does not establish a single long request.
    fresh: Observation = replace(sol, usd=0, token_only=True, tokens=Tokens(1, 0, 0, 0))
    assert book.quote(fresh).usd == 2


def test_same_tokens_new_prices(book: RateBook, catalog: Catalog) -> None:
    old: Observation = observed(catalog, "rebench", "MiniMax M3", "unspecified")
    assert book.quote(old).usd == pytest.approx(old.usd / 2)
    carbon: Observation = observed(catalog, "native", "Gemini 4 Carbon", "high")
    assert book.quote(carbon).usd == pytest.approx(2 * carbon.usd, abs=0.0001)
    flash: Observation = observed(catalog, "native", "DeepSeek V4.1 Flash 1214", "max")
    assert flash.tokens is not None
    peak: float = flash.tokens.dot(Tokens(0.3, 0.3, 0.006, 1.2))
    assert book.quote(flash).usd == pytest.approx(peak)
    assert book.quote(flash, peak_share=0).usd == pytest.approx(peak / 2)
    assert book.quote(flash, peak_share=35 / 168).usd == pytest.approx(
        peak * (1 + 35 / 168) / 2
    )
    assert book.quote(
        replace(flash, tokens=None, usd=peak), peak_share=0
    ).usd == pytest.approx(peak / 2)


def test_current_historical_and_workflow_prices(
    book: RateBook, catalog: Catalog
) -> None:
    old: Observation = observed(catalog, "native", "Gemini 4 Argon", "high")
    assert book.quote(old).status == "historical"
    assert book.quote(old).usd == old.usd
    host: Observation = observed(catalog, "native", "Beam 1.0", "none")
    assert book.quote(host).status == "third_party"
    assert book.quote(replace(host, tokens=None)).usd is None
    pa: Observation = observed(catalog, "terminal", "Claude Fable 5.2", "max")
    assert "Default Fallback" in book.quote(pa).comment
    assert book.quote(pa).usd == pa.usd
    assert book.quote(replace(pa, usd=0, token_only=True)).usd is None
    assert book.quote(replace(pa, panel="aider_edit_duo")).status == "bundled"
    assert book.quote(replace(pa, panel="native30", tokens=None)).status == "historical"
    assert book.quote(replace(pa, model="unquoted version")).usd is None


def test_archived_effort_and_launch_report_reconstruction(book: RateBook) -> None:
    # Two past prices for the same release; a zero observed USD value
    # denotes missing accounting rather than free execution.
    sample: Observation = Observation(
        "gpqa",
        "Gemini 2.5 Flash Preview",
        "none",
        "AA",
        0.6,
        0,
        "https://artificialanalysis.ai",
        Tokens(1, 0, 0, 1),
        token_only=True,
    )
    assert book.quote(sample).usd == pytest.approx(0.15 + 0.60)
    thinking: ApiQuote = book.quote(replace(sample, effort="reasoning"))
    assert thinking.status == "historical" and thinking.method == "historical_price"
    assert thinking.usd == pytest.approx(0.15 + 3.5)
    assert book.quote(replace(sample, effort="unspecified")).usd is None

    labels: set[tuple[str, str]] = set()
    for row in rows(DATA / "market/automation/automation_legacy.csv"):
        trial: Observation = benchmark(row)
        price: ApiQuote = book.quote(trial)
        if trial.model.startswith("GPT-6.2 "):
            labels.add((trial.model, trial.effort))
            assert price.method == "list_price"
            assert price.usd == pytest.approx(trial.usd, abs=0.00005)
        elif "[default fallbacks]" in trial.model:
            assert price.status == "bundled" and price.usd is None
        else:
            assert price.status == "historical"
    assert len(labels) == 10


def test_every_profile_has_consistent_scope(book: RateBook, catalog: Catalog) -> None:
    models: set[str] = {
        o.model for group in catalog.observations.values() for o in group
    }
    assert all(book.rates[k].status != "unknown" for k in models)
    for rate in book.rates.values():
        if rate.status in {"current", "legacy", "third_party"}:
            assert rate.prices is not None
            if rate.weights == "open":
                assert rate.weights_source.startswith("https://huggingface.co/")
    for path in (
        "aa",
        "aa_tokens",
        "aa_unpriced",
        "legacy",
        "legacy_unpriced",
        "automation_legacy",
    ):
        for record in rows(DATA / "market" / path.split("_")[0] / f"{path}.csv"):
            obs: Observation = benchmark(record)
            price: ApiQuote = book.quote(obs)
            assert price.provider != "Unknown", obs
            if price.usd is None:
                assert price.method in {"unavailable", "bundled"}
                continue
            assert price.usd > 0 and isfinite(price.usd)
            assert price.source.startswith("https://")
            if obs.token_only:
                assert price.method in {
                    "list_price",
                    "third_party_proxy",
                    "historical_price",
                }
            if price.status == "historical":
                assert price.method in {"historical_proxy", "historical_price"}
