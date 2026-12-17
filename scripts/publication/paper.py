"""Typeset the self-contained acmart manuscript and prepare its editable source."""

from __future__ import annotations

import argparse
import hashlib
import os
import re
import shutil
import subprocess
import sys
import zipfile
from datetime import UTC, datetime
from pathlib import Path

ROOT: Path = Path(__file__).resolve().parents[2]
PAPER: Path = ROOT / "paper"
BUILD: Path = ROOT / ".temp/paper/tex"
OUTPUT: Path = ROOT / "results/paper"
DATE: datetime = datetime(2026, 12, 17, tzinfo=UTC)
ARCHIVE: str = "acmart-source.zip"
DOCUMENT: str = "principles.pdf"


def run(arguments: list[str], cwd: Path, label: str) -> None:
    env: dict[str, str] = os.environ.copy()
    # The paper has a dated evidence vintage. Keep TeX's build clock stable so
    # page labels, PDF dates and byte-level comparisons refer to that vintage.
    env.update(
        SOURCE_DATE_EPOCH=str(int(DATE.timestamp())),
        FORCE_SOURCE_DATE="1",
        BIBINPUTS=str(PAPER) + os.pathsep + env.get("BIBINPUTS", "") + os.pathsep,
    )
    invocation: subprocess.CompletedProcess[bytes] = subprocess.run(
        arguments,
        cwd=cwd,
        env=env,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        check=False,
    )
    text: str = invocation.stdout.decode("utf-8", errors="replace")
    (BUILD / f"{label}.txt").write_text(text, encoding="utf-8")
    if invocation.returncode:
        print("\n".join(text.splitlines()[-36:]), file=sys.stderr)
        raise RuntimeError(f"{label} exited with code {invocation.returncode}")
    print(
        label
        + ": "
        + next((s for s in text.splitlines() if s.startswith("Output written")), "ok"),
        flush=True,
    )


def tex(pass_number: int) -> None:
    run(
        [
            "pdflatex",
            "-halt-on-error",
            "-file-line-error",
            "-interaction=nonstopmode",
            "-recorder",
            "-output-directory=" + str(BUILD),
            "main.tex",
        ],
        PAPER,
        f"pdflatex-{pass_number}",
    )


def state() -> str:
    signature = hashlib.sha256()
    for ext in (".aux", ".out", ".toc"):
        file: Path = BUILD / ("main" + ext)
        if file.is_file():
            signature.update(file.read_bytes())
    return signature.hexdigest()


def compile_document(*, once: bool = False) -> None:
    BUILD.mkdir(parents=True, exist_ok=True)
    tex(1)
    if once:
        return
    run(["bibtex", "main"], BUILD, "bibtex")
    for number in range(2, 7):
        previous: str = state()
        tex(number)
        if number >= 3 and previous == state():
            break
    else:
        raise RuntimeError("Cross-references have not converged; inspect the TeX log")


def warnings() -> list[str]:
    content: str = (BUILD / "main.log").read_text(encoding="utf-8", errors="replace")
    found: list[str] = re.findall(
        r"^(?:.*Warning:.*|Overfull .*|Missing character:.*|.*multiply defined.*|.*duplicate ignored.*)$",
        content,
        flags=re.MULTILINE,
    )
    blg: Path = BUILD / "main.blg"
    if blg.exists():
        found.extend(
            re.findall(
                "^Warning--.*$",
                blg.read_text(encoding="utf-8", errors="replace"),
                flags=re.MULTILINE,
            )
        )
    return found


def archive() -> None:
    members: dict[str, Path] = {"main.bbl": BUILD / "main.bbl"}
    for subdir, suffix in (
        ("sections", ".tex"),
        ("appendix", ".tex"),
        ("tables", ".tex"),
        ("figures", ".pdf"),
        ("bib", ".bib"),
    ):
        for path in (PAPER / subdir).glob("*" + suffix):
            members[path.relative_to(PAPER).as_posix()] = path
    for name in ("main.tex", "preamble.tex", "README.md"):
        members[name] = PAPER / name
    with zipfile.ZipFile(
        BUILD / ARCHIVE, "w", compression=zipfile.ZIP_DEFLATED
    ) as bundle:
        for name, path in sorted(members.items()):
            info: zipfile.ZipInfo = zipfile.ZipInfo(name, DATE.timetuple()[:6])
            info.external_attr = 0o100644 << 16
            bundle.writestr(
                info,
                path.read_bytes(),
                compress_type=zipfile.ZIP_DEFLATED,
                compresslevel=9,
            )
    OUTPUT.mkdir(exist_ok=True, parents=True)
    shutil.copyfile(BUILD / "main.pdf", OUTPUT / DOCUMENT)
    shutil.copyfile(BUILD / ARCHIVE, OUTPUT / ARCHIVE)
    print(f"{OUTPUT / DOCUMENT} and {len(members)} source files in {OUTPUT / ARCHIVE}")


def main() -> None:
    parser: argparse.ArgumentParser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--preview", action="store_true", help="Leave the result in the build tree"
    )
    parser.add_argument(
        "--once",
        action="store_true",
        help="One layout pass on an existing build; implies preview",
    )
    parser.add_argument(
        "--package-only",
        action="store_true",
        help="Package the current proof after inspecting its log",
    )
    args: argparse.Namespace = parser.parse_args()
    if not args.package_only:
        compile_document(once=args.once)
    notices: list[str] = warnings()
    if notices:
        print(f"{len(notices)} typesetting notices", file=sys.stderr)
        for notice in notices[:15]:
            print(notice, file=sys.stderr)
    if not args.preview and not args.once:
        if notices:
            raise RuntimeError(
                "Resolve the reported typesetting notices before publication"
            )
        archive()


if __name__ == "__main__":
    main()
