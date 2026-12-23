"""Make a project folder with made-up BTC data, to try the MCP server without any download.

The prices are random, so no strategy can be good on them. Runs there are for practice: they are
logged in the folder's registry/dev/ and never give a PASS (Rules D5, I2).
Usage: python tests/fixtures/make_demo.py <new folder>
"""

import json
import sys
from datetime import UTC, datetime
from pathlib import Path

from futures_data import lively

from valain.data_guard.snapshot import freeze

MARKETS = Path(__file__).with_name("binance_markets.json")
DAYS = 480  # one training of 365 days and one test of 90, plus the warm-up


def make_home(home: Path, days: int = DAYS) -> str:
    """Returns the name of the snapshot. The days end where the holdout would start."""
    home.mkdir(parents=True)
    start = datetime(2025, 12, 31, tzinfo=UTC).timestamp() - (days - 1) * 86400
    lively(home / "raw" / "futures", "BTC_USDT_USDT", days, int(start * 1000))
    snapshot = freeze(home / "raw", ["BTCUSDT"], home / "data" / "snapshots", made_up=True)
    markets = home / "data" / "markets"
    markets.mkdir()
    (markets / "binance-2026-01-01.json").write_bytes(MARKETS.read_bytes())
    tier = {"maintenanceMarginRate": 0.004, "info": {"cum": "0"}}
    (markets / "margin-tiers.json").write_text(json.dumps({"BTC/USDT:USDT": [tier]}))
    return snapshot.name


if __name__ == "__main__":
    print(f"Made-up snapshot {make_home(Path(sys.argv[1]))}")
