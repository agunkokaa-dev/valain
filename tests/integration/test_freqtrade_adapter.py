"""P3.2, P3.4: hand-written strategy -> pinned Freqtrade on a snapshot -> trades -> registry entry.

Synthetic data only (Rules D5, I2). Run: make test-integration
"""

import hashlib
import math
import subprocess
from datetime import UTC, datetime
from pathlib import Path

import polars as pl
import pytest
from ft import MARKETS, ROOT
from futures_data import clean, read

from valain.costs.funding import real_funding
from valain.costs.impact import market_impact
from valain.data_guard.snapshot import freeze
from valain.engine.base import Config, Timerange
from valain.engine.freqtrade_adapter import Freqtrade
from valain.registry.trials import Registry

STRATEGY = ROOT / "tests" / "fixtures" / "strategies" / "ShortHoldStrategy.py"


def ms(t: datetime) -> int:
    return int(t.timestamp() * 1000)


def test_strategy_to_backtest_to_registry_entry(tmp_path: Path) -> None:
    start = datetime(2025, 12, 28, tzinfo=UTC)
    clean(tmp_path / "raw" / "futures", "BTC_USDT_USDT", days=4, start=ms(start))
    snap = freeze(tmp_path / "raw", ["BTCUSDT"], tmp_path / "snapshots", made_up=True)
    end = datetime(2025, 12, 31, tzinfo=UTC)  # excluded
    config = Config(snap, ("BTCUSDT",), "5m", 1, 100.0, 1000.0)
    result, double = Freqtrade(MARKETS).run(
        STRATEGY,
        config,
        Timerange(start, end),
        tmp_path / "registry",
    )

    def open_at(kind: str, t: datetime) -> float:
        df = read(snap / "futures" / f"BTC_USDT_USDT-{kind}.feather")
        return float(df.filter(pl.col("date") == ms(t))["open"].item())

    opened, closed = datetime(2025, 12, 30, 1, tzinfo=UTC), datetime(2025, 12, 30, 12, tzinfo=UTC)
    (t,) = result.trades
    assert (t.pair, t.is_short, t.leverage) == ("BTCUSDT", True, 2.0)
    assert (t.open_time, t.close_time, t.exit_reason) == (opened, closed, "exit_signal")
    assert t.open_price == pytest.approx(open_at("5m-futures", opened))
    assert t.close_price == pytest.approx(open_at("5m-futures", closed))
    assert t.amount * t.open_price == pytest.approx(200, rel=0.01)  # 100 USDT at 2x
    # Hand calculation: the short receives the positive rate (0.0001) once, at 08:00.
    funding = t.amount * open_at("1h-mark", datetime(2025, 12, 30, 8, tzinfo=UTC)) * 0.0001
    assert t.funding == pytest.approx(funding, rel=1e-6)
    assert real_funding(result.trades, config) == pytest.approx((funding,), rel=1e-6)  # P6.2
    received = t.amount * t.open_price * (1 - t.fee_open)
    paid = t.amount * t.close_price * (1 + t.fee_close)
    assert t.fee_open > 0 and t.profit == pytest.approx(received - paid + funding, abs=1e-6)

    # The same trade at double fees (P5.2) loses exactly the fees once more.
    (d,) = double.trades
    assert (d.open_time, d.close_time, d.amount) == (t.open_time, t.close_time, t.amount)
    assert (d.fee_open, d.fee_close) == pytest.approx((2 * t.fee_open, 2 * t.fee_close))
    fees = t.amount * (t.open_price * t.fee_open + t.close_price * t.fee_close)
    assert t.profit - d.profit == pytest.approx(fees, abs=1e-6)

    # Market impact (P6.1) by hand: volatility * sqrt(amount / volume) of the 24 hours up to the
    # end of the candle in which the order fills.
    def move(at: datetime) -> float:
        rows = read(snap / "futures" / "BTC_USDT_USDT-5m-futures.feather").rows(named=True)
        until = ms(at) + 300_000
        day = [r for r in rows if until - 86_400_000 <= r["date"] < until]
        returns = [math.log(r["close"] / r["open"]) for r in day]  # each opens at the last close
        return math.sqrt(sum(x * x for x in returns) * t.amount / sum(r["volume"] for r in day))

    (i,) = market_impact(result.trades, config)
    assert (i.open, i.close) == pytest.approx((move(opened), move(closed)))
    assert i.cost == pytest.approx(t.amount * (t.open_price * i.open + t.close_price * i.close))

    assert result.metrics["total_trades"] == 1
    assert result.metrics["backtest_end_ts"] == ms(end) - 300_000  # the last 5m candle before end
    markets = hashlib.sha256(MARKETS.read_bytes()).hexdigest()
    assert "freqtrade:2026.11@sha256:" in result.engine
    assert result.engine.endswith(f"on binance, market list {markets}")

    logged, finished = Registry(tmp_path / "registry" / "dev" / "trials.jsonl").verify()
    assert logged["body"]["strategy"]["name"] == "ShortHoldStrategy"
    assert logged["body"]["snapshot"] == snap.name
    assert finished["body"]["status"] == "ok"
    assert logged["body"]["engine"] == finished["body"]["result"]["engine"] == result.engine
    for logged_result, trade in [
        (finished["body"]["result"], t),
        (finished["body"]["result"]["double_fees"], d),
    ]:
        assert logged_result["metrics"]["profit_total_abs"] == pytest.approx(trade.profit)


def test_the_engines_container_has_no_network() -> None:
    connect = "import socket; socket.create_connection(('1.1.1.1', 443), 5)"
    cmd = ["docker", "compose", "-f", "freqtrade/docker-compose.yml", "run", "--rm", "-T"]
    cmd += ["--entrypoint", "python", "offline", "-c", connect]
    done = subprocess.run(cmd, cwd=ROOT, stderr=subprocess.PIPE)
    assert done.returncode == 1 and b"Network is unreachable" in done.stderr
