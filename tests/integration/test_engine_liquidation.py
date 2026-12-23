"""P6.3: trades that the pinned Freqtrade liquidates itself, against our own calculation.

Synthetic data only (Rules D5, I2). Run: make test-integration
"""

import subprocess
from datetime import UTC, datetime
from pathlib import Path

import pytest
from ft import MARKETS, ROOT
from futures_data import clean

from valain.costs.liquidation import liquidation_price, liquidations
from valain.data_guard.snapshot import freeze
from valain.dsl import codegen
from valain.dsl.parser import parse
from valain.engine.base import Config, Timerange
from valain.engine.freqtrade_adapter import Freqtrade

# The stop is so wide that the position is liquidated before it.
RISKY = """dsl 1
strategy risky
timeframe 1h
long when hour < 1 and weekday < 3
short when hour < 1 and weekday >= 3
stoploss 9.9%
max_hold 3d
leverage 10
"""
TIERS = "/freqtrade/freqtrade/exchange/binance_leverage_tiers.json"  # as in `make margin-tiers`


def test_freqtrades_liquidations_are_reproduced(tmp_path: Path) -> None:
    start = datetime(2025, 10, 1, tzinfo=UTC)
    raw = tmp_path / "raw" / "futures"
    clean(raw, "BTC_USDT_USDT", 80, int(start.timestamp() * 1000), sigma=0.002)
    snap = freeze(tmp_path / "raw", ["BTCUSDT"], tmp_path / "snapshots", made_up=True)
    config = Config(snap, ("BTCUSDT",), "1h", 1, 100.0, 10_000.0)
    period = Timerange(start, datetime(2025, 12, 20, tzinfo=UTC))
    strategy = codegen.write(parse(RISKY), tmp_path)
    result, _ = Freqtrade(MARKETS).run(strategy, config, period, tmp_path / "registry")

    cmd = ["docker", "compose", "-f", "freqtrade/docker-compose.yml", "run", "--rm", "-T"]
    table = subprocess.run(
        [*cmd, "--entrypoint", "cat", "offline", TIERS],
        cwd=ROOT,
        stdout=subprocess.PIPE,
        check=True,
    )
    (tmp_path / "tiers.json").write_bytes(table.stdout)
    found = liquidations(result.trades, config, tmp_path / "tiers.json")

    # When one candle passes both prices, Freqtrade reports the stop (9.9% away), although the
    # liquidation price (9.6% away) comes first. Those trades are liquidated too.
    reasons = [t.exit_reason for t in result.trades]
    assert {"liquidation", "stop_loss", "roi"} <= set(reasons)
    assert [f is not None for f in found] == [r in ("liquidation", "stop_loss") for r in reasons]
    own = [
        (t, f) for t, f in zip(result.trades, found, strict=True) if t.exit_reason == "liquidation"
    ]
    assert {t.is_short for t, _ in own} == {True, False}
    for t, f in own:
        assert f is not None
        margin = t.amount * t.open_price / 10
        price = liquidation_price(t.open_price, t.amount, margin, t.is_short, [(0.004, 0.0)])
        # Freqtrade closes 5% of the way before the liquidation price, and leaves funding out of it.
        assert t.close_price == pytest.approx(price + 0.05 * (t.open_price - price), abs=0.0011)
        assert f.price == pytest.approx(price, rel=0.01)
        # It also leaves a part of the margin. The exchange's liquidation fee takes that.
        assert f.profit == pytest.approx(-margin - t.amount * t.open_price * t.fee_open)
        assert -1.02 * margin < f.profit < t.profit < -0.9 * margin
