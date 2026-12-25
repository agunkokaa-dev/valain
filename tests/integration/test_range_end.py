"""P3.6: a trade that is still open when the time range ends is in the results, in the pinned
Freqtrade. Made-up prices only (Rules D5, I2). Run: make test-integration

Freqtrade ends such a trade at the open of the last candle, rounded to the tick size of the month in
which it was opened. If that misses the candle, it used to drop the trade without a word.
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
from valain.registry.trials import Registry

START, DAYS = datetime(2025, 9, 1, tzinfo=UTC), 40
FINER = datetime(2025, 10, 1, tzinfo=UTC)  # until then prices have one decimal, then three
DAY = timedelta(days=1)
END = FINER + 4 * DAY
HOLD = """dsl 1
strategy hold
timeframe {timeframe}
let k = ??(0.5..0.9, default 0.5)
{side} when close > k * close
stoploss 40%
max_hold 700h
"""
# One trade a day, and one of them is opened in the last hour of September.
DAILY = """dsl 1
strategy daily
timeframe 1h
{side} when hour > 22
stoploss 40%
max_hold 3h
"""


def price(minute: int, first: float, end: float) -> float:
    """Around 100 in September, then from `first` to `end` in a straight line. So candles open at
    their lowest or highest price, and a price with one decimal is often outside of them."""
    since = minute - (FINER - START) // timedelta(minutes=1)
    if since < 0:
        return 100.0 + 0.1 * (minute % 2)
    return round(first + (end - first) * since / (4 * 1440), 3)


@pytest.fixture(scope="module", params=[(100.04, 130.03), (100.06, 70.04)], ids=["up", "down"])
def snapshot(request: pytest.FixtureRequest, tmp_path_factory: pytest.TempPathFactory) -> Path:
    first, rows = int(START.timestamp() * 1000), []
    for i in range(DAYS * 1440):
        o, c = price(i, *request.param), price(i + 1, *request.param)
        if START + timedelta(minutes=i) < FINER:
            c = round(c, 1)
        rows.append((first + i * M, o, max(o, c), min(o, c), c, 10.0))
    names = ["date", "open", "high", "low", "close", "volume"]
    one = pl.DataFrame(rows, schema=names, orient="row")
    funding = pl.DataFrame({"date": list(range(first, first + DAYS * 24 * H, 8 * H))})
    raw = tmp_path_factory.mktemp("prices") / "raw"
    save(raw / "futures", "BTC_USDT_USDT", one, funding.with_columns(funding_rate=pl.lit(0.0001)))
    return freeze(raw, ["BTCUSDT"], raw.with_name("snapshots"), made_up=True)


def candle(snapshot: Path, timeframe: str, t: datetime) -> dict[str, float]:
    """One that a price with one decimal misses: otherwise nothing would be tested."""
    file = snapshot / "futures" / f"BTC_USDT_USDT-{timeframe}-futures.feather"
    (row,) = read(file).filter(pl.col("date") == int(t.timestamp() * 1000)).iter_rows(named=True)
    assert not row["low"] <= round(row["open"], 1) <= row["high"]
    return dict(row)


def config(snapshot: Path, timeframe: str) -> Config:
    return Config(snapshot, ("BTCUSDT",), timeframe, 1, 900.0, 1000.0)


def check(trades: tuple[Trade, ...], snapshot: Path, timeframe: str, side: str) -> None:
    last = END - (timedelta(minutes=5) if timeframe == "5m" else timedelta(hours=1))
    end = candle(snapshot, timeframe, last)
    # The old price step was 0.1. The last candle needn't be narrow: only its open has to miss.
    assert (end["high"] - end["low"] > 0.1) == (timeframe == "1h")
    price = end["open"]
    (trade,) = trades
    assert trade.open_time < FINER and trade.close_time == last
    assert trade.exit_reason == "force_exit" and trade.is_short == (side == "short")
    assert trade.close_price == price
    won = (price > trade.open_price) == (side == "long")
    assert trade.profit > 10 if won else trade.profit < -10


@pytest.mark.parametrize("side", ["long", "short"])
@pytest.mark.parametrize("timeframe", ["5m", "1h"])
def test_a_trade_open_at_the_end_never_vanishes(
    snapshot: Path, tmp_path: Path, timeframe: str, side: str
) -> None:
    path = write(parse(HOLD.format(timeframe=timeframe, side=side)), tmp_path)
    days = Timerange(FINER - 5 * DAY, END)
    results = Freqtrade(MARKETS).run(path, config(snapshot, timeframe), days, tmp_path / "registry")
    for result in results:  # at normal and at double fees
        check(result.trades, snapshot, timeframe, side)


@pytest.mark.parametrize(("timeframe", "side"), [("5m", "long"), ("1h", "short")])
def test_nor_in_a_training(snapshot: Path, tmp_path: Path, timeframe: str, side: str) -> None:
    path = write(parse(HOLD.format(timeframe=timeframe, side=side)), tmp_path)
    days, registry = Timerange(FINER - 5 * DAY, END), tmp_path / "registry"
    epochs = [
        *Freqtrade(MARKETS).hyperopt(
            path, config(snapshot, timeframe), days, registry, epochs=3, seed=1
        )
    ]
    assert len(epochs) >= 2
    for epoch in epochs:
        check(epoch.result.trades, snapshot, timeframe, side)


@pytest.mark.parametrize("side", ["long", "short"])
def test_nor_in_the_bias_gates(snapshot: Path, tmp_path: Path, side: str) -> None:
    """They cut the data one candle after each entry. If the trade vanishes there, they take it for
    one that needs later candles, and block a strategy that does nothing wrong."""
    candle(snapshot, "1h", FINER)
    path, days = write(parse(DAILY.format(side=side)), tmp_path), Timerange(FINER - 15 * DAY, END)
    engine, registry = Freqtrade(MARKETS), tmp_path / "registry"
    assert engine.check_bias(path, config(snapshot, "1h"), days, registry) == ()
    log = Registry(registry / "dev" / "bias.jsonl").verify()
    assert 15 <= log[-1]["body"]["result"]["metrics"]["trades"] < 20  # so none was left out
