"""P3.2, P3.4: hand-written strategy -> pinned Freqtrade on a snapshot -> trades -> registry entry.

Synthetic data only (Rules D5, I2). Run: make test-integration
"""

import hashlib
import subprocess
from datetime import UTC, datetime
from pathlib import Path

import polars as pl
import pytest
from ft import MARKETS, ROOT
from futures_data import clean, read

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
    snap = freeze(tmp_path / "raw", ["BTCUSDT"], tmp_path / "snapshots")
    end = datetime(2025, 12, 31, tzinfo=UTC)  # excluded
    result, double = Freqtrade(MARKETS).run(
        STRATEGY,
        Config(snap, ("BTCUSDT",), "5m", 1, 100.0, 1000.0),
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
    received = t.amount * t.open_price * (1 - t.fee_open)
    paid = t.amount * t.close_price * (1 + t.fee_close)
    assert t.fee_open > 0 and t.profit == pytest.approx(received - paid + funding, abs=1e-6)

    # The same trade at double fees (P5.2) loses exactly the fees once more.
    (d,) = double.trades
    assert (d.open_time, d.close_time, d.amount) == (t.open_time, t.close_time, t.amount)
    assert (d.fee_open, d.fee_close) == pytest.approx((2 * t.fee_open, 2 * t.fee_close))
    fees = t.amount * (t.open_price * t.fee_open + t.close_price * t.fee_close)
    assert t.profit - d.profit == pytest.approx(fees, abs=1e-6)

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
