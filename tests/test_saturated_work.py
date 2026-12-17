"""Independent checks for observable rank credit and its board-only approximation."""

from dataclasses import replace
from itertools import product
from pathlib import Path

import numpy as np
import pytest

from reprod_lab.catalog import rows
from reprod_lab.saturated_work import (
    A,
    Mask,
    Panel,
    _holdout,
    _rank_weight,
    _read,
    _target,
    difficulty_credit,
    repeat_concentration,
)

DATA: Path = Path(__file__).resolve().parents[1] / "data"


def test_midrank_credit_is_harder_of_two_including_ties() -> None:
    # Nonuniform population: a repeated issue and a tie between two issues.
    levels: A = np.array([3, 5, 5, 1, 2], dtype=float)
    successes: A = np.array([0, 1, 0, 1, 1], dtype=float)
    population: list[int] = [0, 0, 1, 2, 3, 4]
    mass: A = np.bincount(population) / len(population)
    weights: A = _rank_weight(levels, mass[None, :])[0]
    assert weights @ mass == pytest.approx(1.0)
    expected: float = 0.0
    for i, j in product(population, repeat=2):
        a, b = levels[i], levels[j]
        expected += (
            (successes[i] + successes[j]) / 2
            if a == b
            else successes[i if a > b else j]
        )
    credit: float = expected / len(population) ** 2
    assert (successes * weights) @ mass == pytest.approx(credit)
    won: list[int] = [k for k in population if successes[k]]
    lost: list[int] = [k for k in population if not successes[k]]
    d: float = sum(float(np.sign(levels[b] - levels[a])) for a in won for b in lost) / (
        len(won) * len(lost)
    )
    assert difficulty_credit(len(won) / len(population), d) == pytest.approx(credit)


def test_noisy_cutoff_and_the_unidentified_order() -> None:
    u: A = (np.arange(100) + 0.5) / 100
    p: float = 0.62
    for d in (0.0, 0.4, 1.0):
        theta: A = (1 - d) * p + d * (u < p).astype(np.float64)
        p2: float = float((1 - (1 - theta) ** 2).mean())
        assert repeat_concentration(p, p2) == pytest.approx(d * d)
        assert np.mean(2 * u * theta) == pytest.approx(difficulty_credit(p, d))
        # Permuting the same success probabilities leaves pass@k invariant.
        assert np.mean(2 * u * theta[::-1]) == pytest.approx(difficulty_credit(p, -d))
    assert repeat_concentration(1.0, 1.0) is None


def test_same_pass_at_one_and_two_yet_different_work() -> None:
    board: Panel = _read(DATA, native=True)
    index: dict[tuple[str, str], int] = {
        (r["model"], r["effort"]): board.keys.index(r["observation_id"])
        for r in rows(DATA / "observations/native_audit.csv")
        if r["matched"] == "1"
    }
    a: int = index["GPT-6.1 Terra", "max"]
    b: int = index["Claude Opus 5", "xhigh"]
    assert board.p[a] == pytest.approx(board.p[b])
    assert board.pass_at_two[a] == pytest.approx(board.pass_at_two[b])
    keep: Mask = ~np.isin(board.family, ["gpt", "claude"])
    prob: A = np.full((1, len(board.clusters)), 1 / len(board.clusters))
    rank: A = _target(board, "rank", keep, prob)[0]
    assert rank[[a, b]] == pytest.approx([0.40542, 0.35161], abs=1e-5)
    assert board.hours is not None
    h: A = (board.rates @ board.hours) / len(board.hours)
    assert h[[a, b]] == pytest.approx([3.78258, 3.26773], abs=1e-5)
    # The fitted coefficients must be independent of both test labels,
    # even through the reference-difficulty calculation inside training.
    changed: A = board.rates.copy()
    changed[~keep] = 1 - changed[~keep]
    _, first = _holdout(board, "rank", keep)
    _, second = _holdout(replace(board, rates=changed), "rank", keep)
    for name in ("fitted", "pooled_repeat"):
        np.testing.assert_array_equal(first[name], second[name])
