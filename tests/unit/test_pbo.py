"""P7.3: the probability of backtest overfitting, against a published program and by hand."""

import math
import random
from pathlib import Path

import pytest

from valain.validation.pbo import pbo

TOYS = Path(__file__).parents[1] / "fixtures" / "pbo"


def columns(toy: int) -> list[list[float]]:
    rows = (TOYS / f"toy{toy}.csv").read_text("utf-8").split()
    return [list(c) for c in zip(*([float(x) for x in r.split(",")] for r in rows), strict=True)]


@pytest.mark.parametrize(
    ("toy", "trials", "days", "expected"),
    [(1, 6, 16, 0.914285714286), (2, 10, 32, 0.0142857142857), (4, 20, 64, 0.842857142857)],
)
def test_same_as_the_r_package(toy: int, trials: int, days: int, expected: float) -> None:
    """The R package "pbo" (CRAN), with 8 blocks; see tests/fixtures/pbo/reference.R."""
    m = columns(toy)
    assert (len(m), len(m[0])) == (trials, days)
    assert pbo(m, blocks=8) == pytest.approx(expected, abs=1e-11)


def test_the_default_is_16_blocks() -> None:
    # Worked out with exact fractions. R says 0.0671, because it is less strict with equal trials.
    assert pbo(columns(2)) == pbo(columns(2), 16) == pytest.approx(867 / 12_870, abs=1e-12)


# Four days, two blocks: two ways to split. All means are over two days with changes ±1 around them.
def block(first: int, second: int) -> list[float]:
    return [first - 1, first + 1, second - 1, second + 1]


def test_by_hand() -> None:
    steady = block(3, 3)
    # Always the best of three: rank 3 of 3 outside, both ways.
    assert pbo([steady, block(1, 2), block(2, 1)], 2) == 0
    # The best of each half is the worst of the other one.
    assert pbo([block(9, 0), block(0, 9), block(5, 5)], 2) == 1
    # Best in the first half and in the middle of the second: the middle counts as overfit.
    # The other way round, block(0, 9) is chosen and comes last.
    assert pbo([block(9, 5), block(0, 9), block(5, 0)], 2) == 1
    # With a fourth trial that is always worse, rank 3 of 4 is above the middle.
    assert pbo([block(9, 5), block(0, 9), block(5, 0), block(-9, -9)], 2) == 1 / 2


def test_equal_trials_never_help() -> None:
    assert pbo([block(3, 3)] * 5, 2) == 1
    # Two trials are equally good inside: the one that is worse outside counts.
    assert pbo([block(3, 9), block(3, 0), block(1, 5), block(1, 4)], 2) == 1 / 2
    # The same strategy with three times the stake is no better, whatever the rounding says.
    x = [2.1, 0.8, 2.7, -2.1]
    assert pbo([x, [3 * c for c in x]], 2) == 1


def test_a_trial_that_does_not_trade_has_a_score_of_zero() -> None:
    idle, loser = [0.0] * 4, block(-2, -2)
    assert pbo([idle, loser, loser], 2) == 0  # better than losing
    # And worse than winning: the winner of each half is only second in the other one, before idle.
    winners = [block(9, 1), block(1, 9)]
    assert pbo([*winners, idle, loser], 2) == 0
    assert pbo([*winners, block(5, 5), loser], 2) == 1  # third of four if it won more


def test_noise_and_skill() -> None:
    rng = random.Random(1)
    noise = [[rng.gauss(0, 1) for _ in range(400)] for _ in range(20)]
    assert 0.3 < pbo(noise, 8) < 0.7
    assert pbo([*noise, [rng.gauss(0.5, 1) for _ in range(400)]], 8) == 0


def test_all_days_count_when_the_blocks_are_uneven() -> None:
    # 5 days in 2 blocks: 2 and 3. The first trial is the best of both only thanks to the last day.
    trials = [[2.0, 4, 0, 2, 30], [0.0, 2, 2, 4, -30], [0.0, 1, 0, 1, 0]]
    assert pbo(trials, 2) == 0
    assert pbo([t[:4] for t in trials], 2) == 1


@pytest.mark.parametrize(
    ("trials", "blocks", "message"),
    [
        ([], 2, "at least two trials"),
        ([[1.0] * 4], 2, "at least two trials"),
        ([[1.0] * 4, [1.0] * 5], 2, "over the same days"),
        ([[1.0] * 31] * 2, 16, "31 days can't be cut into 16 blocks"),
        ([[1.0] * 9] * 2, 3, "3 blocks"),
        ([[1.0] * 9] * 2, 0, "0 blocks"),
        ([[1.0] * 4, [1.0, 2, 3, math.nan]], 2, "not a number"),
        ([[1.0] * 4, [1.0, None, 2, 3]], 2, "missing"),
    ],
)
def test_errors(trials: list[list[float]], blocks: int, message: str) -> None:
    with pytest.raises(ValueError, match=message):
        pbo(trials, blocks)
