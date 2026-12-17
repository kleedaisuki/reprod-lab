"""Assemble the independent computational supplement from a frozen release.

The archive starts with the engine and measured inputs. Expected results are
hashes, so the first run actually has to generate all paper outputs.

To update inline requirements, run "uv lock --script <analysis.py>" on one
copy of each changed PEP 723 header. Keep the resulting lock in
replication/locks, named by its sorted name-version pairs. Each archive
script gets a native sibling .py.lock even when requirements are shared.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import tomllib
from collections.abc import Iterator
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

ROOT: Path = Path(__file__).resolve().parents[2]
TEMPLATES: Path = Path(__file__).with_suffix("")
DEFAULT: Path = ROOT / "results/paper/replication.zip"
SNAPSHOT: str = "2026-12-17"
ARCHIVE_DATE: tuple[int, int, int, int, int, int] = (2026, 12, 17, 0, 0, 0)

# Separating observed inputs from paper outputs makes re-running the kit
# independent of the existence of an Evidence Companion or a prior analysis.
INPUTS: dict[str, set[str]] = {
    "src/reprod_lab": {".py", ".html"},
    "tests": {".py"},
    "data": {".csv", ".md"},
    "docs": {".md"},
    "scripts/meters": {".py"},
    "scripts/sources": {".py"},
    "paper/analysis": {".py"},
    "paper/checks": {".lean", ".md"},
    "paper/data/practice-vulcan": {".csv", ".md", ""},
}


def files(root: Path, folder: str, suffixes: set[str]) -> Iterator[tuple[str, Path]]:
    for path in sorted((root / folder).rglob("*"), key=lambda p: p.as_posix()):
        name: Path = path.relative_to(root)
        if path.suffix not in suffixes or not path.is_file():
            continue
        if any(part.startswith(".") or part == "__pycache__" for part in name.parts):
            continue
        yield name.as_posix(), path


def digest(path: Path) -> str:
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def references(root: Path) -> dict[str, dict[str, str]]:
    base: dict[str, str] = {}
    for topic in ("baseline", "market", "tiers", "portfolio", "properties", "robust"):
        for name, path in files(root, f"results/{topic}", {".csv", ".json"}):
            base[name] = digest(path)
    paper: dict[str, str] = {}
    for topic, ext in (("data", ".csv"), ("figures", ".pdf"), ("tables", ".tex")):
        for name, path in files(root, f"paper/{topic}", {ext}):
            if (
                path.parent == root / "paper/data/practice-vulcan"
                or name == "paper/data/field-calls.csv"
            ):
                continue
            paper[name] = digest(path)
    return {"base": base, "paper": paper}


def metadata(root: Path) -> bytes:
    original: str = (root / "pyproject.toml").read_text(encoding="utf-8")
    anonymous: str = re.sub(r"(?ms)^authors = \[.*?^\]\n", "", original)
    expected: dict[str, object] = tomllib.loads(original)
    project: object = expected["project"]
    assert isinstance(project, dict)
    project.pop("authors", None)
    if tomllib.loads(anonymous) != expected:
        raise ValueError("Check authorship and dependency metadata in pyproject.toml")
    return anonymous.encode()


def script_lock(script: Path) -> bytes | None:
    """Map equivalent inline PEP 723 specifications to a shared uv lock."""
    source: str = script.read_text(encoding="utf-8")
    if not source.startswith("# /// script\n"):
        return None
    header: str = source.split("# /// script\n", 1)[1].split("# ///", 1)[0]
    spec: str = "\n".join(line.removeprefix("# ") for line in header.splitlines())
    parsed: dict[str, object] = tomllib.loads(spec)
    dependencies: object = parsed["dependencies"]
    assert isinstance(dependencies, list)
    key: str = "-".join(str(req).replace("==", "-") for req in sorted(dependencies))
    lock: Path = TEMPLATES / "locks" / (key + ".lock")
    content: bytes = lock.read_bytes()
    actual: dict[str, object] = tomllib.loads(content.decode())
    if parsed["requires-python"] != actual["requires-python"]:
        raise ValueError(
            f"{script.name}: Python requirement changed; refresh {lock.name}"
        )
    return content


def sources(root: Path) -> Iterator[tuple[str, bytes]]:
    yield "README.md", (TEMPLATES / "README.md").read_bytes()
    yield "run.py", (TEMPLATES / "run.py").read_bytes()
    yield "pyproject.toml", metadata(root)
    for name in (".python-version", "uv.lock", "paper/data/field-calls.csv"):
        yield name, (root / name).read_bytes()
    for folder, suffixes in INPUTS.items():
        for name, path in files(root, folder, suffixes):
            yield name, path.read_bytes()
            if folder == "paper/analysis":
                lock: bytes | None = script_lock(path)
                if lock is not None:
                    yield name + ".lock", lock
    # Keep one authorship and transformation notice across both supplements.
    dictionary: str = (root / "scripts/publication/evidence/dictionary.md").read_text(
        encoding="utf-8"
    )
    notice: str = dictionary.split("## Reuse and attribution\n", 1)[1].split(
        "\n## ", 1
    )[0]
    notice = notice.replace(
        "the Citation Register", "the Evidence Companion's Citation Register"
    )
    yield "SOURCES.md", ("# Reuse and attribution\n" + notice).encode()


def publish(root: Path, destination: Path) -> dict[str, int | str]:
    manifest: dict[str, object] = json.loads(
        (root / "results/market/manifest.json").read_bytes()
    )
    if manifest["snapshot"] != SNAPSHOT:
        raise ValueError("Update the reproduction notes for the new market snapshot")
    reference: dict[str, dict[str, str]] = references(root)
    destination.parent.mkdir(exist_ok=True, parents=True)
    sums: dict[str, str] = {}
    with ZipFile(destination, "w") as archive:

        def add(name: str, content: bytes) -> None:
            if name in sums:
                raise ValueError(f"Duplicate reproduction file {name}")
            # Keep source text stable across Git checkout EOL settings. The
            # observed CSVs, license and supplier notices retain their bytes.
            if name.endswith((".py", ".md", ".lean", ".toml", ".lock", ".html")):
                content = content.replace(b"\r\n", b"\n")
            member: ZipInfo = ZipInfo(name, ARCHIVE_DATE)
            member.create_system = 3
            member.external_attr = 0o100644 << 16
            archive.writestr(
                member, content, compress_type=ZIP_DEFLATED, compresslevel=9
            )
            sums[name] = hashlib.sha256(content).hexdigest()

        for name, content in sources(root):
            add(name, content)
        add(
            "REFERENCE.json",
            (json.dumps(reference, indent=2, sort_keys=True) + "\n").encode(),
        )
        add(
            "SHA256SUMS",
            "".join(f"{h}  {n}\n" for n, h in sorted(sums.items())).encode(),
        )
    with ZipFile(destination) as check:
        for name, h in sums.items():
            if hashlib.sha256(check.read(name)).hexdigest() != h:
                raise ValueError(f"Unreadable reproduction file {name}")
        expanded: int = sum(x.file_size for x in check.infolist())
    return {
        "files": len(sums),
        "bytes": destination.stat().st_size,
        "expanded_bytes": expanded,
        "base_outputs": len(reference["base"]),
        "paper_outputs": len(reference["paper"]),
        "scripts": sum(
            n.startswith("paper/analysis/") and n.endswith(".py") for n in sums
        ),
        "sha256": digest(destination),
    }


def main() -> None:
    parser: argparse.ArgumentParser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=DEFAULT)
    args: argparse.Namespace = parser.parse_args()
    print(json.dumps(publish(ROOT, args.output), indent=2))


if __name__ == "__main__":
    main()
