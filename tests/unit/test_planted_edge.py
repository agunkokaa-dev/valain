"""P7.5: the made-up coins of the planted-edge test. The runs themselves: verdict-rule.md §5."""

import math
from pathlib import Path

import pytest
from planted_edge import DRIFT, FUNDING, NOISE, TURNOVER, earned, make, minutes

from valain.engine.base import is_real, log_folder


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


def test_what_a_strategy_earns_by_hand() -> None:
    def hour(opened: float, close: float, traded: float) -> tuple[float, ...]:
        return opened, max(opened, close) + 0.1, min(opened, close) - 0.1, close, traded / close

    quiet, busy = TURNOVER / 24 * 0.75, TURNOVER / 24 * 2.25
    hours = [hour(100, 100, busy)] * 30 + [hour(100, 110, busy)]  # breaks out: long at 110
    hours += [hour(110, 110, quiet)] * 29 + [hour(110, 121, quiet)] + [hour(121, 121, quiet)] * 19
    hours += [hour(121, 100, quiet)] + [hour(100, 100, quiet)] * 20  # falls: the stop at 101.2
    cost = 0.0005 + NOISE * math.sqrt(2000 / TURNOVER)
    assert earned(hours, 20) == pytest.approx(  # funding 2, 3 and 1 times; hour 80 hits the stop
        [0, -cost - 2 * FUNDING, 0.1 - 3 * FUNDING, -0.18 - cost - 2 * FUNDING]
    )
