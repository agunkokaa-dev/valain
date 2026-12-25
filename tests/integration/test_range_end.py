"""P3.6: a trade that is still open when the time range ends is in the results, in the pinned
Freqtrade. Made-up prices only (Rules D5, I2). Run: make test-integration

Freqtrade closes such a trade at the open of the last candle, rounded to the tick size of the month
in which it was opened. If that misses the candle, it used to drop the trade without a word.
"""

from datetime import UTC, datetime, timedelta
from pathlib import Path

import polars as pl
import pytest
from ft import MARKETS
from futures_data import H, M, read, save

from valain.data_guard.snapshot import freeze
from valain.dsl.codegen import write
from valain.dsl.parser import parse
from valain.engine.base import Config, Timerange, Trade
from valain.engine.freqtrade_adapter import Freqtrade

START, DAYS = datetime(2025, 9, 1, tzinfo=UTC), 40
FINER = datetime(2025, 10, 1, tzinfo=UTC)  # until then prices have one decimal, then three
DAY = timedelta(days=1)
END = FINER + 4 * DAY
LAST = {"5m": END - timedelta(minutes=5), "1h": END - timedelta(hours=1)}


def price(minute: int, end: float) -> float:
    """Around 100 in September. After that it goes to `end` in a straight line, so candles open at
    their lowest or highest price, and those at the end don't reach a price with one decimal."""
    since = minute - (FINER - START) // timedelta(minutes=1)
    if since <= 0:
        return 100.0 + 0.1 * (minute % 2)
    return round(100 + (end - 100) * since / (4 * 1440), 3)


@pytest.fixture(scope="module", params=[103.044, 97.056])
def snapshot(request: pytest.FixtureRequest, tmp_path_factory: pytest.TempPathFactory) -> Path:
    first, rows = int(START.timestamp() * 1000), []
    for i in range(DAYS * 1440):
        o, c = price(i, request.param), price(i + 1, request.param)
        rows.append((first + i * M, o, max(o, c), min(o, c), c, 10.0))
    names = ["date", "open", "high", "low", "close", "volume"]
    one = pl.DataFrame(rows, schema=names, orient="row")
    funding = pl.DataFrame({"date": list(range(first, first + DAYS * 24 * H, 8 * H))})
    folder = tmp_path_factory.mktemp("prices")
    save(
        folder / "raw" / "futures",
        "BTC_USDT_USDT",
        one,
        funding.with_columns(funding_rate=pl.lit(0.0001)),
    )
    return freeze(folder / "raw", ["BTCUSDT"], folder / "snapshots", made_up=True)


def open_at_the_end(snapshot: Path, tmp: Path, timeframe: str, side: str) -> tuple[Trade, ...]:
    text = f"""dsl 1
strategy hold
timeframe {timeframe}
{side} when close >= close
stoploss 40%
max_hold 700h
"""
    s = parse(text)
    config = Config(snapshot, ("BTCUSDT",), timeframe, 1, 900.0, 1000.0)
    tmp.mkdir(exist_ok=True)
    days = Timerange(FINER - 5 * DAY, END)
    normal, double = Freqtrade(MARKETS).run(write(s, tmp), config, days, tmp / "registry")
    assert len(normal.trades) == len(double.trades)
    return normal.trades


@pytest.mark.parametrize("side", ["long", "short"])
@pytest.mark.parametrize("timeframe", ["5m", "1h"])
def test_a_trade_open_at_the_end_never_vanishes(
    snapshot: Path, tmp_path: Path, timeframe: str, side: str
) -> None:
    file = snapshot / "futures" / f"BTC_USDT_USDT-{timeframe}-futures.feather"
    at = pl.col("date") == int(LAST[timeframe].timestamp() * 1000)
    (last,) = read(file).filter(at).iter_rows(named=True)
    assert not last["low"] <= round(last["open"], 1) <= last["high"]  # so this is the case

    (trade,) = open_at_the_end(snapshot, tmp_path, timeframe, side)
    assert trade.open_time < FINER and trade.close_time == LAST[timeframe]
    assert trade.exit_reason == "force_exit" and trade.is_short == (side == "short")
    assert trade.close_price == last["open"]
    won = (last["open"] > 100.1) == (side == "long")
    assert trade.profit > 10 if won else trade.profit < -10
