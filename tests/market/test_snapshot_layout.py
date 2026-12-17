"""Reusing a saved data directory should reproduce the same priced evidence."""

from pathlib import Path
from shutil import copyfile

from reprod_lab.catalog import Catalog, market_table
from reprod_lab.market.sources import snapshot
from reprod_lab.pricing.api_rates import RateBook

DATA: Path = Path(__file__).resolve().parents[2] / "data"


def test_saved_flat_snapshot_retains_observations_and_pricing(tmp_path: Path) -> None:
    for source in DATA.rglob("*.csv"):
        dest: Path = tmp_path / source.relative_to(DATA)
        if source.parent.parent == DATA / "market" and source.parent.name in {
            "aa",
            "automation",
            "legacy",
        }:
            dest = tmp_path / "market" / source.name
        dest.parent.mkdir(parents=True, exist_ok=True)
        copyfile(source, dest)

    original: Catalog = snapshot(DATA)
    original_terms: RateBook = RateBook.load(DATA)
    assert snapshot(tmp_path) == original
    assert RateBook.load(tmp_path) == original_terms

    # A refresh can write a grouped AA card while older runs stay flat.
    # The grouped card is authoritative even if a stale flat copy remains.
    old: Path = tmp_path / "market/aa_models.csv"
    new: Path = old.parent / "aa" / old.name
    new.parent.mkdir()
    copyfile(old, new)
    assert market_table(tmp_path, "aa_models") == new
    assert market_table(tmp_path, "aa_tokens") == old.parent / "aa_tokens.csv"
