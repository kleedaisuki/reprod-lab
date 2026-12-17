"""Offline publication and controlled comparisons on the expanded market."""

import os


def _init_worker() -> None:
    # Keep this initializer importable before NumPy/SciPy load in a spawned
    # worker. The study already owns a CPU lane; respect explicit host limits.
    for variable in (
        "OPENBLAS_NUM_THREADS",
        "MKL_NUM_THREADS",
        "BLIS_NUM_THREADS",
        "OMP_NUM_THREADS",
    ):
        os.environ.setdefault(variable, "1")
