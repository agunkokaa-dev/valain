"""P6.1: square-root market impact, against numbers worked out by hand."""

import math
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from pathlib import Path

import polars as pl
import pytest
from futures_data import write

from valain.costs.impact import impact, market_impact
from valain.data_guard.dataset_hash import dataset_hash
from valain.engine.base import Config, Trade

D = datetime(2025, 12, 1, tzinfo=UTC)
M5, HOUR, DAY = timedelta(minutes=5), timedelta(hours=1), timedelta(days=1)
# The price stands still but for two jumps, one 24 hours less 5 minutes after the other: a 24-hour
# window that holds both has a volatility of sqrt(0.03² + 0.04²) = 0.05.
FIRST, SECOND = D + 12 * HOUR, D + 36 * HOUR - M5
# 10 coins per candle are 2880 a day, so an order of 28.8 coins is 1% of the volume.
LONG = Trade("XYZUSDT", False, SECOND, D + 40 * HOUR, 100, 110, 28.8, 1, 0, 0, 0, 0, "x")


def snapshot(folder: Path, silent_from: datetime = D + 3 * DAY) -> Config:
    rows, close = [], 100.0
    for time in (D + i * M5 for i in range(3 * 288)):
        opened = close
        close *= math.exp({FIRST: 0.03, SECOND: -0.04}.get(time, 0))
        volume = 0.0 if time >= silent_from else 10.0
        rows.append((int(time.timestamp() * 1000), opened, close, volume))
    (folder / "new" / "futures").mkdir(parents=True)
    df = pl.DataFrame(rows, schema=["date", "open", "close", "volume"], orient="row")
    write(folder / "new" / "futures" / "XYZ_USDT_USDT-5m-futures.feather", df)
    snap = (folder / "new").rename(folder / dataset_hash(folder / "new"))
    return Config(snap, ("XYZUSDT",), "5m", 1, 100.0, 1000.0)


def test_square_root_law() -> None:
    assert impact(amount=1, volume=100, volatility=0.05) == pytest.approx(0.005)
    assert impact(amount=4, volume=100, volatility=0.05) == pytest.approx(0.01)  # 4x size, 2x move


def test_impact_of_a_trade_by_hand(tmp_path: Path) -> None:
    (i,) = market_impact([LONG], snapshot(tmp_path))
    assert i.open == pytest.approx(0.05 * 0.1)  # both jumps, the second in the entry candle
    assert i.close == pytest.approx(0.04 * 0.1)  # the first one is more than a day ago
    assert i.cost == pytest.approx(28.8 * (100 * 0.005 + 110 * 0.004))


def test_the_whole_candle_of_the_order_counts(tmp_path: Path) -> None:
    five = snapshot(tmp_path)
    hour = replace(five, timeframe="1h")
    # An hourly strategy's stop, hit at any time from 11:00 to 12:00 on day 2, has the time 11:00.
    # The second jump is at 11:55: inside that hour, but not inside the 5m candle of 11:00.
    trade = replace(LONG, open_time=D, close_time=D + 35 * HOUR)
    assert market_impact([trade], hour)[0].close == pytest.approx(0.05 * 0.1)  # both jumps
    assert market_impact([trade], five)[0].close == pytest.approx(0.03 * 0.1)  # the first one


def test_less_than_a_day_of_data(tmp_path: Path) -> None:
    config = replace(snapshot(tmp_path), timeframe="1h")
    (i,) = market_impact([replace(LONG, open_time=FIRST)], config)
    # 13 hours of 120 coins, with one jump. Volume and volatility cover the same 13 hours.
    assert i.open == pytest.approx(0.03 * math.sqrt(28.8 / (13 * 120)))


def test_a_reversal_is_one_order(tmp_path: Path) -> None:
    short = replace(LONG, is_short=True, open_time=LONG.close_time, close_time=D + 45 * HOUR)
    config = snapshot(tmp_path)
    first, second = market_impact([LONG, short], config)
    alone = 0.04 * 0.1
    assert first.close == second.open == pytest.approx(alone * math.sqrt(2))
    assert second.close == pytest.approx(alone)
    # Opposite orders at the same time don't add up: here a long opens when a long closes.
    first, second = market_impact([LONG, replace(short, is_short=False)], config)
    assert first.close == second.open == pytest.approx(alone)


def test_no_price_without_trading(tmp_path: Path) -> None:
    config = snapshot(tmp_path, silent_from=D + 40 * HOUR)
    assert len(market_impact([replace(LONG, close_time=D + 63 * HOUR)], config)) == 1
    with pytest.raises(ValueError, match="XYZUSDT: no trading in the 24 hours up to 2025-12-03 16"):
        market_impact([replace(LONG, close_time=D + 64 * HOUR - M5)], config)


def test_only_unchanged_snapshots_are_read(tmp_path: Path) -> None:
    config = snapshot(tmp_path)
    with pytest.raises(ValueError, match="ABCUSDT is not in snapshot"):
        market_impact([replace(LONG, pair="ABCUSDT")], config)
    (config.snapshot / "futures" / "more.feather").write_bytes(b"")
    with pytest.raises(ValueError, match="changed after freezing"):
        market_impact([LONG], config)
