"""P7.1: a training in the pinned Freqtrade knows nothing about the days it is tested on.

Synthetic data only (Rules D5, I2). Run: make test-integration
"""

from datetime import UTC, datetime
from pathlib import Path

import polars as pl
from ft import MARKETS
from futures_data import lively, read, write

from valain.data_guard.snapshot import freeze
from valain.dsl import codegen
from valain.dsl.parser import parse
from valain.engine.base import Config, Epoch, Timerange
from valain.engine.freqtrade_adapter import Freqtrade
from valain.validation.walk_forward import DAY, windows

# Trades all the time and reads every kind of data, so that a trade is open when the training ends.
TEXT = """dsl 1
strategy walk
timeframe 5m
let n = ??(2..12, default 4)
long when close > ema(close@1h, n) and funding_rate < 1 and volume@1h >= 0
short when close < ema(close@1h, n)
stoploss 2%
take_profit 1%
max_hold 4h
leverage 2
"""


def test_training_is_the_same_without_the_days_after_it(tmp_path: Path) -> None:
    start = datetime(2025, 11, 1, tzinfo=UTC)
    known, later = tmp_path / "known", tmp_path / "later"
    lively(later / "futures", "BTC_USDT_USDT", 30, int(start.timestamp() * 1000))
    window = windows(Timerange(start, start + 30 * DAY), 14 * DAY, 7 * DAY)[0]
    (known / "futures").mkdir(parents=True)
    for path in (later / "futures").iterdir():
        past = pl.col("date") < int(window.test.start.timestamp() * 1000)
        write(known / "futures" / path.name, read(path).filter(past))
    strategy = codegen.write(parse(TEXT), tmp_path)

    def train(raw: Path) -> list[Epoch]:
        config = Config(
            freeze(raw, ["BTCUSDT"], raw / "snapshots", made_up=True),
            ("BTCUSDT",),
            "5m",
            1,
            100,
            1e3,
        )
        engine = Freqtrade(MARKETS)
        return list(engine.hyperopt(strategy, config, window.train, tmp_path / "r", 4, seed=1))

    epochs = train(later)
    assert len({e.params["p_n"] for e in epochs}) >= 3
    for epoch in epochs:
        last = epoch.result.trades[-1]
        assert last.exit_reason == "force_exit" and last.close_time < window.test.start
    assert [(e.params, e.result.trades, e.result.metrics["loss"]) for e in epochs] == [
        (e.params, e.result.trades, e.result.metrics["loss"]) for e in train(known)
    ]
