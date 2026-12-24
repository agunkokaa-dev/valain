"""P6.5: the equity curve after real costs, worked out by hand."""

from dataclasses import replace
from datetime import UTC, datetime, timedelta
from pathlib import Path

import polars as pl
import pytest
from futures_data import write

from valain.costs.equity import equity
from valain.costs.fragility import LIQUIDATED, Repriced
from valain.data_guard.dataset_hash import dataset_hash
from valain.engine.base import Config, Timerange, Trade

D, H = datetime(2025, 12, 1, tzinfo=UTC), timedelta(hours=1)
LONG = Trade("XYZUSDT", False, D + 30 * H, D + 80 * H, 100, 110, 2, 1, 0, 0, 0, 20, "x")
SHORT = replace(LONG, is_short=True)


@pytest.fixture
def config(tmp_path: Path) -> Config:
    """Five days in which the mark price is 100 + the hour: 124 and 148 at the first midnights."""
    futures = tmp_path / "new" / "futures"
    futures.mkdir(parents=True)
    hours = range(5 * 24)
    dates = [int((D + h * H).timestamp() * 1000) for h in hours]
    mark = pl.DataFrame({"date": dates, "open": [100.0 + h for h in hours]})
    write(futures / "XYZ_USDT_USDT-1h-mark.feather", mark)
    snap = (tmp_path / "new").rename(tmp_path / dataset_hash(tmp_path / "new"))
    return Config(snap, ("XYZUSDT",), "1h", 2, 100.0, 1000.0)


def curve(
    trades: list[tuple[Trade, float]], config: Config, start: int = 0, end: int = 120
) -> list[float]:
    repriced = [Repriced(t, t.close_time, profit, "") for t, profit in trades]
    df = equity(repriced, config, Timerange(D + start * H, D + end * H))
    hours = [start, *range(start // 24 * 24 + 24, end, 24), end]
    assert df["time"].to_list() == [int((D + h * H).timestamp() * 1000) for h in hours]
    return df["equity"].to_list()


def test_open_trades_count_at_the_mark_price(config: Config) -> None:
    # Two coins from hour 30 to 80. At hours 48 and 72 the mark price is 148 and 172.
    assert curve([(LONG, 17)], config) == [1000, 1000, 1096, 1144, 1017, 1017]
    assert curve([(SHORT, -23)], config) == [1000, 1000, 904, 856, 977, 977]
    # Two trades add up: together the price moves cancel out.
    assert curve([(LONG, 17), (SHORT, -23)], config) == [1000, 1000, 1000, 1000, 994, 994]
    assert curve([], config) == [1000] * 6


def test_midnight_belongs_to_the_new_day(config: Config) -> None:
    # Opened at one midnight and closed at the next: open at 48, worth 2 * (148 - 100) there.
    day = replace(LONG, open_time=D + 24 * H, close_time=D + 48 * H)
    assert curve([(day, 17)], config) == [1000, 1000, 1096, 1017, 1017, 1017]
    # Stopped in its first candle: Freqtrade gives that the time at which the candle opened.
    first = replace(LONG, open_time=D, close_time=D)
    assert curve([(first, -5)], config) == [1000, 995, 995, 995, 995, 995]
    # Closed at the very end: nothing may be left open.
    last = replace(LONG, close_time=D + 120 * H)
    assert curve([(last, 17)], config)[-2:] == [1000 + 2 * 96, 1017]


def test_a_part_of_a_day_at_both_ends(config: Config) -> None:
    trade = replace(LONG, close_time=D + 50 * H)
    assert curve([(trade, 17)], config, start=30, end=60) == [1000, 1096, 1017]
    with pytest.raises(ValueError, match="this trade isn't inside"):
        curve([(trade, 17)], config, start=31)


def test_a_liquidated_trade_ends_when_it_was_liquidated(config: Config) -> None:
    dead = Repriced(SHORT, D + 40 * H, -100, LIQUIDATED)  # the engine kept it until hour 80
    assert equity([dead], config, Timerange(D, D + 120 * H))["equity"].to_list() == [
        *(1000, 1000, 900, 900, 900, 900)
    ]


def test_a_missing_mark_price_at_midnight_is_an_error(config: Config) -> None:
    futures = config.snapshot.parent / "gap" / "futures"
    futures.mkdir(parents=True)
    old = pl.read_ipc(config.snapshot / "futures" / "XYZ_USDT_USDT-1h-mark.feather")
    midnight = int((D + 48 * H).timestamp() * 1000)
    write(futures / "XYZ_USDT_USDT-1h-mark.feather", old.filter(pl.col("date") != midnight))
    gap = futures.parent.rename(config.snapshot.with_name(dataset_hash(futures.parent)))
    with pytest.raises(ValueError, match=f"no mark price at {midnight}"):
        curve([(LONG, 17)], replace(config, snapshot=gap))
