"""P7.5: the made-up coins of the planted-edge test. The runs themselves: verdict-rule.md §5."""

import math
from pathlib import Path

import pytest
from pbo_options import loss
from planted_edge import DRIFT, FUNDING, NOISE, TURNOVER, Candle, earned, make, minutes

from valain.engine.base import is_real, log_folder

COST = 0.000634164  # of one order: a fee of 0.05%, and an impact of 3% x sqrt(2,000 / 100 million)
QUIET, BUSY = TURNOVER / 24 * 0.75, TURNOVER / 24 * 2.25


def hour(opened: float, close: float, traded: float) -> Candle:
    return opened, max(opened, close) + 0.1, min(opened, close) - 0.1, close, traded / close


def test_only_the_trends_differ() -> None:
    strong, none = (list(minutes(1, 40, DRIFT[name])) for name in ("strong", "none"))
    assert strong == list(minutes(1, 40, DRIFT["strong"]))
    step, sides = DRIFT["strong"] / 1440, set()
    for a, b in zip(strong, none, strict=True):
        extra = math.log(a[3] / a[0]) - math.log(b[3] / b[0])
        assert abs(abs(extra) - step) < 2e-6  # prices are rounded to 0.001
        assert a[4] * a[3] == pytest.approx(b[4] * b[3])  # the same money is traded
        sides.add(extra > 0)
    assert sides == {True, False}
    assert sum(c[4] * c[3] for c in none) / 40 == pytest.approx(TURNOVER, rel=0.1)
    moves = [math.log(c[3] / c[0]) for c in none]
    assert math.sqrt(sum(m * m for m in moves) / 40) == pytest.approx(NOISE, rel=0.02)


def test_its_runs_can_only_be_logged_in_dev(tmp_path: Path) -> None:
    snapshot = make(tmp_path / "home", DRIFT["strong"], days=40)
    assert not is_real(snapshot)
    assert log_folder(tmp_path / "registry", snapshot) == tmp_path / "registry" / "dev"


def test_a_long_that_ends_at_its_stop_by_hand() -> None:
    hours = [hour(100, 100, BUSY)] * 30 + [hour(100, 110, BUSY)]  # breaks out: long at 110
    hours += [hour(110, 110, QUIET)] * 29 + [hour(110, 121, QUIET)] + [hour(121, 121, QUIET)] * 19
    hours += [hour(121, 100, QUIET)] + [hour(100, 100, QUIET)] * 20  # falls: the stop at 101.2
    assert earned(hours, 20) == pytest.approx(  # it pays funding 2, 3 and 2 times
        [0, -COST - 2 * FUNDING, 0.1 - 3 * FUNDING, -0.18 - COST - 2 * FUNDING], abs=1e-8
    )


def test_a_short_that_is_reversed_by_hand() -> None:
    hours = [hour(100, 100, BUSY)] * 30 + [hour(100, 90, BUSY)]  # breaks out: short at 90
    hours += [hour(90, 90, QUIET)] * 29 + [hour(90, 95, BUSY)]  # and back: long at 95
    hours += [hour(95, 95, QUIET)] * 40
    assert earned(hours, 20) == pytest.approx(  # the short receives funding, the long pays it
        [0, -COST + 2 * FUNDING, -5 / 90 - 2 * COST + (2 - 1) * FUNDING, -3 * FUNDING], abs=1e-8
    )


def test_the_probability_of_loss_by_hand() -> None:
    steady, first, second = [1, 1.5, 1, 1.5], [1, 1.1, -1, -2], [-1, -2, 1, 1.1]
    assert loss([steady, [0.1, -0.1, 0.1, -0.1]], blocks=2) == 0  # wins both halves, earns in both
    assert loss([steady, first], blocks=2) == 0.5  # `first` wins the first half and then loses
    assert loss([first, second], blocks=2) == 1
