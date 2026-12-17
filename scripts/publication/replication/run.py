"""Reproduce the paper in the extracted kit with Python 3.14 and uv."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import subprocess
from collections.abc import Callable, Iterable, Sequence
from concurrent.futures import Future, ThreadPoolExecutor, as_completed
from graphlib import TopologicalSorter
from pathlib import Path
from time import perf_counter
from zipfile import ZipFile

ROOT: Path = Path(__file__).resolve().parent
SCRATCH: Path = ROOT / ".temp"
PAPER: Path = ROOT / "paper"
SCRIPTS: Path = PAPER / "analysis"
type Digests = dict[str, str]

# All analyses see the completed market and baseline ledgers first. These
# are the only dependencies on other paper-specific numerical extracts.
NEEDS: dict[str, tuple[str, ...]] = {
    "commitment_table": ("commitment", "exposure"),
    "decisions": ("commitment", "practice"),
    "finite_figure": ("finite_cycles",),
    "pooling_figure": ("pooling",),
    "pooling_bounds": ("pooling",),
}


def digest(path: Path) -> str:
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def hashes(raw: bytes) -> Digests:
    return {
        name: h for h, name in (r.split("  ", 1) for r in raw.decode().splitlines())
    }


def verify() -> None:
    sums: Digests = hashes((ROOT / "SHA256SUMS").read_bytes())
    for name, value in sums.items():
        if digest(ROOT / name) != value:
            raise ValueError(f"{name} differs from the distributed kit")
    print(f"Verified {len(sums)} distributed files.")


def import_evidence(source: Path, names: Iterable[str]) -> None:
    """Import just the base numerical ledgers, keeping all study inputs local."""

    def install(read: Callable[[str], bytes]) -> None:
        sums: Digests = hashes(read("SHA256SUMS"))
        for name in names:
            content: bytes = read(name)
            if hashlib.sha256(content).hexdigest() != sums[name]:
                raise ValueError(f"Evidence checksum mismatch for {name}")
            dest: Path = ROOT / name
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(content)

    if source.is_dir():
        install(lambda name: (source / name).read_bytes())
    else:
        with ZipFile(source) as archive:
            install(archive.read)


def execute(task: str, command: Sequence[str]) -> float:
    """Record each independent command's complete diagnostics even under overlap."""
    start: float = perf_counter()
    log: Path = SCRATCH / "logs" / (task + ".log")
    print(f"Start {task}: {' '.join(command)}", flush=True)
    with log.open("wb") as stream:
        proc: subprocess.CompletedProcess[bytes] = subprocess.run(
            command, check=False, cwd=ROOT, stdout=stream, stderr=subprocess.STDOUT
        )
    duration: float = perf_counter() - start
    if proc.returncode:
        tail: str = log.read_text(encoding="utf-8", errors="replace")[-3000:]
        raise RuntimeError(f"{task} exited {proc.returncode}; see {log}\n{tail}")
    print(f"Done  {task}: {duration:.2f} s", flush=True)
    return duration


def analysis(jobs: int) -> dict[str, float]:
    """Start a dependent script as soon as its last input has materialized."""
    pending: TopologicalSorter[str] = TopologicalSorter()
    for path in sorted(SCRIPTS.glob("*.py")):
        pending.add(path.stem, *NEEDS.get(path.stem, ()))
    pending.prepare()
    durations: dict[str, float] = {}
    running: dict[Future[float], str] = {}
    with ThreadPoolExecutor(max_workers=jobs) as workers:
        while pending.is_active():
            for task in pending.get_ready():
                script: Path = SCRIPTS / (task + ".py")
                mode: str = (
                    "--script" if script.with_suffix(".py.lock").is_file() else "python"
                )
                command: list[str] = [
                    "uv",
                    "run",
                    "--locked",
                    mode,
                    script.relative_to(ROOT).as_posix(),
                ]
                running[workers.submit(execute, task, command)] = task
            done: Future[float] = next(as_completed(running))
            label: str = running.pop(done)
            durations[label] = done.result()
            pending.done(label)
    return durations


def compare(expected: Digests, label: str) -> list[str]:
    differences: list[str] = []
    for name, value in expected.items():
        output: Path = ROOT / name
        if not output.is_file() or not output.stat().st_size:
            raise FileNotFoundError(f"Missing {label} output: {name}")
        if digest(output) != value:
            differences.append(name)
    print(
        f"{label}: {len(expected)} outputs, {len(expected) - len(differences)} byte-identical to the release."
    )
    if differences:
        print("Different hashes:", ", ".join(differences))
    return differences


def options() -> argparse.Namespace:
    parser: argparse.ArgumentParser = argparse.ArgumentParser(description=__doc__)
    source: argparse._MutuallyExclusiveGroup = parser.add_mutually_exclusive_group()
    source.add_argument(
        "--evidence",
        type=Path,
        metavar="PATH",
        help="Use an extracted Evidence Companion or its ZIP for the base ledgers.",
    )
    source.add_argument(
        "--reuse",
        action="store_true",
        help="Use the base ledgers already under results/.",
    )
    parser.add_argument(
        "--jobs",
        type=int,
        default=min(4, os.process_cpu_count() or 1),
        help="Maximum parallel processes for each major stage.",
    )
    parser.add_argument(
        "--tests",
        action="store_true",
        help="Run the shipped engine tests after reconstruction.",
    )
    parser.add_argument(
        "--lean",
        action="store_true",
        help="Run the optional proof with installed Lean 4.36.0.",
    )
    parser.add_argument(
        "--offline",
        action="store_true",
        help="Use cached Python distributions and packages only.",
    )
    parser.add_argument(
        "--verify-only",
        action="store_true",
        help="Check the original kit's source and input digests, then exit.",
    )
    parser.add_argument(
        "--strict",
        action="store_true",
        help="Require release-identical bytes for all outputs.",
    )
    args: argparse.Namespace = parser.parse_args()
    if args.jobs < 1:
        parser.error("--jobs must be positive")
    return args


def main() -> None:
    args: argparse.Namespace = options()
    if args.verify_only:
        verify()
        return
    start: float = perf_counter()
    if args.offline:
        os.environ["UV_OFFLINE"] = "1"
    for key in ("UV_PROJECT_ENVIRONMENT", "VIRTUAL_ENV", "PYTHONPATH", "PYTHONHOME"):
        os.environ.pop(key, None)
    os.environ["PYTHONUTF8"] = "1"
    os.environ["MPLBACKEND"] = "Agg"
    os.environ["MPLCONFIGDIR"] = str(SCRATCH / "matplotlib")
    for folder in (SCRATCH / "logs", PAPER / "tables", PAPER / "figures"):
        folder.mkdir(parents=True, exist_ok=True)
    expected: dict[str, Digests] = json.loads((ROOT / "REFERENCE.json").read_bytes())
    timings: dict[str, float] = {}
    uv: list[str] = ["uv", "run", "--locked", "python"]
    engine: list[str] = [*uv, "-m", "reprod_lab"]
    if args.evidence:
        import_evidence(args.evidence, expected["base"])
    elif not args.reuse:
        timings["baseline"] = execute(
            "baseline",
            [*engine, "study", "--seed", "117", "--output", "results", "--grouped"],
        )
        timings["market"] = execute(
            "market",
            [
                *engine,
                "market",
                "--studies",
                "--jobs",
                str(args.jobs),
                "--output",
                "results",
            ],
        )
    different: list[str] = compare(expected["base"], "Base ledgers")
    timings.update(analysis(args.jobs))
    different.extend(compare(expected["paper"], "Paper"))
    if args.tests:
        timings["pytest"] = execute(
            "pytest", [*uv, "-m", "pytest", "-q", "--basetemp=.temp/test-cases"]
        )
    if args.lean:
        lean: list[str] = (
            ["elan", "run", "leanprover/lean4:v4.36.0", "lean"]
            if shutil.which("elan")
            else ["lean"]
        )
        timings["lean"] = execute(
            "lean", [*lean, "-DwarningAsError=true", "paper/checks/Polygon.lean"]
        )
    report: Path = ROOT / "reproduction.json"
    elapsed: float = perf_counter() - start
    record: dict[str, object] = {
        "mode": "evidence" if args.evidence else "reuse" if args.reuse else "rebuild",
        "jobs": args.jobs,
        "duration_seconds": elapsed,
        "stages_seconds": timings,
        "different_hashes": different,
        "base_outputs": len(expected["base"]),
        "paper_outputs": len(expected["paper"]),
    }
    report.write_text(
        json.dumps(record, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    print(f"Finished in {elapsed:.2f} s. See reproduction.json and .temp/logs/.")
    if args.strict and different:
        raise SystemExit("Release byte comparison failed; see reproduction.json")


if __name__ == "__main__":
    main()
