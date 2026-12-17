"""Publish the self-contained, directional SPI transfer reader."""

from __future__ import annotations

import json
from pathlib import Path

from reprod_lab.readers.transfer_data import build_transfer_data


def build(root: Path) -> None:
    """Keep the original panel and cohort semantics in the embedded snapshot."""
    data: str = json.dumps(
        build_transfer_data(root),
        ensure_ascii=False,
        allow_nan=False,
        separators=(",", ":"),
    ).replace("<", "\\u003c")
    template: str = Path(__file__).with_suffix(".html").read_text(encoding="utf-8")
    destination: Path = root / "properties" / "index.html"
    destination.parent.mkdir(exist_ok=True, parents=True)
    destination.write_text(
        template.replace("{{SNAPSHOT}}", data), encoding="utf-8", newline="\n"
    )
