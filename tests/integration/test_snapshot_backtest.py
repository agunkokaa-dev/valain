"""P2.6: a backtest reads the frozen snapshot, stops before the holdout and changes nothing.

Synthetic data only (Rules D5, I2). Run: make test-integration
"""

import shutil
from datetime import UTC, datetime

from ft import ROOT, backtest
from futures_data import clean

from valain.data_guard.holdout import HOLDOUT_START
from valain.data_guard.snapshot import freeze, verify_snapshot


def test_backtest_reads_only_the_frozen_snapshot() -> None:
    base = ROOT / "build" / "p26"  # mounted read-only at /ft/build/p26
    shutil.rmtree(base, ignore_errors=True)
    start = int(datetime(2025, 12, 28, tzinfo=UTC).timestamp() * 1000)
    clean(base / "raw" / "futures", "BTC_USDT_USDT", days=8, start=start)  # to 2026-01-05
    snap = freeze(base / "raw", ["BTCUSDT"], base / "snapshots", made_up=True)

    r = backtest(
        "p26",
        "SmokeStrategy",
        f"/ft/build/p26/snapshots/{snap.name}",
        "--data-format-ohlcv",
        "feather",
        "--pairs",
        "BTC/USDT:USDT",
    )

    end = HOLDOUT_START.timestamp() * 1000
    assert r["trades"] and all(t["close_timestamp"] < end for t in r["trades"])
    assert r["backtest_end"] == "2025-12-31 23:55:00"  # raw goes on to 2026-01-05
    verify_snapshot(snap)
