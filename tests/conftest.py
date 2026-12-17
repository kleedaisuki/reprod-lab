"""Use the published study in a checkout, or reconstruct it from an sdist."""

from pathlib import Path

import pytest


@pytest.fixture(scope="session")
def publication(tmp_path_factory: pytest.TempPathFactory) -> Path:
    root: Path = Path(__file__).resolve().parents[1]
    saved: Path = root / "results"
    if saved.is_dir():
        return saved

    # Source archives ship the observations and code, not hundreds of MB
    # of derived tables. Exercise the same public build as a local reader.
    from reprod_lab.research.publish import publish

    rebuilt: Path = tmp_path_factory.mktemp("publication")
    publish(root / "data", rebuilt / "market", studies=True, jobs=None)
    return rebuilt
