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
DAYS = 480  # two windows: 365 days of training each, and tests of 90 and 25 days


def make_home(home: Path, days: int = DAYS) -> str:
    """Returns the name of the snapshot. The days end where the holdout would start.

    mcp.json in the folder connects an agent to it, from anywhere and without uv.
    """
    home.mkdir(parents=True)
    start = datetime(2025, 12, 31, tzinfo=UTC).timestamp() - (days - 1) * 86400
    lively(home / "raw" / "futures", "BTC_USDT_USDT", days, int(start * 1000))
    snapshot = freeze(home / "raw", ["BTCUSDT"], home / "data" / "snapshots", made_up=True)
    markets = home / "data" / "markets"
    markets.mkdir()
    (markets / "binance-2026-01-01.json").write_bytes(MARKETS.read_bytes())
    tier = {"maintenanceMarginRate": 0.004, "info": {"cum": "0"}}
    (markets / "margin-tiers.json").write_text(json.dumps({"BTC/USDT:USDT": [tier]}))
    server = ["-m", "valain.mcp_server.server", "--home", str(home.resolve())]
    demo = {"mcpServers": {"valain-demo": {"command": sys.executable, "args": server}}}
    (home / "mcp.json").write_text(json.dumps(demo, indent=2) + "\n", encoding="utf-8")
    return snapshot.name


if __name__ == "__main__":
    folder = Path(sys.argv[1])
    if folder.exists():
        sys.exit(f"{folder} exists already. Use it, or delete it if it is incomplete.")
    print(f"Made-up snapshot {make_home(folder)}")
