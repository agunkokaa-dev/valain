"""P6.2: funding of a trade, against numbers worked out by hand."""

from dataclasses import replace
from datetime import UTC, datetime, timedelta
from pathlib import Path

import polars as pl
import pytest
from futures_data import write

from valain.costs.funding import real_funding
from valain.data_guard.dataset_hash import dataset_hash
from valain.engine.base import Config, Trade

D = datetime(2025, 12, 1, tzinfo=UTC)
H = timedelta(hours=1)
# Every 8 hours: (hours after D, rate). The mark price opens at 200 + the hour and closes at 300.
EVENTS = {"XYZUSDT": [(0, 0.001), (8, 0.002), (16, -0.001), (24, 0.003), (32, 0.001)]}
EVENTS["ABCUSDT"] = [(hour, 10 * rate) for hour, rate in EVENTS["XYZUSDT"]]
# Two coins from 07:00 to 17:00. The long pays 0.002 at 208 and receives 0.001 at 216.
PAID = 2 * (-0.002 * 208 + 0.001 * 216)
LONG = Trade("XYZUSDT", False, D + 7 * H, D + 17 * H, 100, 110, 2, 1, 0, 0, PAID, 0, "x")


def snapshot(folder: Path, marks: list[int]) -> Config:
    futures = folder / "new" / "futures"
    futures.mkdir(parents=True)

    def ms(hour: int) -> int:
        return int((D + hour * H).timestamp() * 1000)

    for pair, events in EVENTS.items():
        files = {
            "1m-futures": {"date": [ms(0), ms(40)], "volume": [1.0, 1.0]},
            "1h-funding_rate": {
                "date": [ms(h) for h, _ in events],
                "funding_rate": [rate for _, rate in events],
            },
            "1h-mark": {
                "date": [ms(h) for h in marks],
                "open": [200.0 + h for h in marks],
                "close": [300.0] * len(marks),
            },
        }
        for kind, columns in files.items():
            write(futures / f"{pair[:3]}_USDT_USDT-{kind}.feather", pl.DataFrame(columns))
    snap = (folder / "new").rename(folder / dataset_hash(folder / "new"))
    return Config(snap, tuple(EVENTS), "1h", 1, 100.0, 1000.0)


def test_funding_by_hand(tmp_path: Path) -> None:
    config = snapshot(tmp_path, list(range(41)))
    short = replace(LONG, is_short=True, funding=-PAID)
    other = replace(LONG, pair="ABCUSDT", funding=10 * PAID)
    none = replace(LONG, close_time=D + 7.5 * H, funding=0)
    assert PAID == pytest.approx(-0.4)
    assert real_funding([LONG, short, other, none], config) == pytest.approx((-0.4, 0.4, -4, 0))


def test_a_payment_at_the_open_or_close_is_never_income(tmp_path: Path) -> None:
    config = snapshot(tmp_path, list(range(41)))
    # From 08:00 to 24:00, per coin: 0.002 at 208, -0.001 at 216 and 0.003 at 224.
    first, middle, last = 0.002 * 208, -0.001 * 216, 0.003 * 224
    total = 2 * (first + middle + last)
    long = replace(LONG, open_time=D + 8 * H, close_time=D + 24 * H, funding=-total)
    assert real_funding([long], config) == pytest.approx((-total,))  # pays both
    short = replace(long, is_short=True, funding=total)
    assert real_funding([short], config) == pytest.approx((2 * middle,))  # receives neither
    # Opened and closed at the same event: one payment, not two.
    short = replace(short, close_time=short.open_time, funding=2 * first)
    assert real_funding([short, replace(short, is_short=False, funding=-2 * first)], config) == (
        pytest.approx((0, -2 * first))
    )


def test_another_amount_from_the_engine_is_an_error(tmp_path: Path) -> None:
    config = snapshot(tmp_path, list(range(41)))
    with pytest.raises(ValueError, match="the engine's funding isn't the -0.4"):
        real_funding([LONG, replace(LONG, funding=0.0)], config)


def test_a_missing_mark_price(tmp_path: Path) -> None:
    config = snapshot(tmp_path / "gap", [h for h in range(41) if h != 8])
    expected = 2 * (-0.002 * 300 + 0.001 * 216)  # at 08:00 the last known price is 300
    assert real_funding([replace(LONG, funding=expected)], config) == pytest.approx((expected,))
    with pytest.raises(ValueError, match="before the first mark price"):
        real_funding([LONG], snapshot(tmp_path / "late", list(range(1, 41))))
