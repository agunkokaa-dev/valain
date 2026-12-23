"""P8.1: the MCP server drives the pinned Freqtrade, over standard input and output.

Synthetic data only (Rules D5, I2). Run: make test-integration
"""

import asyncio
import json
import sys
from datetime import UTC, datetime
from pathlib import Path

from ft import MARKETS, ROOT
from futures_data import lively
from mcp import Client
from mcp.client.stdio import StdioServerParameters

from valain.data_guard.snapshot import freeze
from valain.registry.trials import Registry

SOURCE = """dsl 1
strategy over_mcp
timeframe 1h
let n = ??(2..30, default 4)
long when close > ema(close, n) and funding_rate < 1
exit long when close < ema(close, n)
stoploss 5%
max_hold 6h
"""


def make_home(home: Path, days: int) -> str:
    """A project folder with made-up BTC data. Returns the name of its snapshot."""
    start = datetime(2025, 12, 31, tzinfo=UTC).timestamp() - (days - 1) * 86400
    lively(home / "raw" / "futures", "BTC_USDT_USDT", days, int(start * 1000))
    snapshot = freeze(home / "raw", ["BTCUSDT"], home / "data" / "snapshots", made_up=True)
    markets = home / "data" / "markets"
    markets.mkdir()
    (markets / "binance-2026-01-01.json").write_bytes(MARKETS.read_bytes())
    tier = {"maintenanceMarginRate": 0.004, "info": {"cum": "0"}}
    (markets / "margin-tiers.json").write_text(json.dumps({"BTC/USDT:USDT": [tier]}))
    return snapshot.name


async def job(client: Client, tool: str, **args: object) -> str:
    """Start a job and wait for its result."""
    started = await client.call_tool(tool, args)
    assert not started.is_error, started.content[0].text
    number = int(started.content[0].text.split()[1])
    while True:
        answer = await client.call_tool("get_result", {"job": number})
        assert not answer.is_error, answer.content[0].text
        if "is still running" not in answer.content[0].text:
            return str(answer.content[0].text)


def test_backtest_and_hyperopt_over_stdio(tmp_path: Path) -> None:
    home = tmp_path / "home"
    run = {
        **{"source": SOURCE, "snapshot_name": make_home(home, 34), "pairs": ["BTCUSDT"]},
        **{"first_day": "2025-12-01", "last_day": "2025-12-30"},
    }
    args = ["-m", "valain.mcp_server.server", "--home", str(home)]

    async def main() -> tuple[str, str]:
        env = {"PYTHONPATH": str(ROOT / "src")}  # or it would test the installed copy
        params = StdioServerParameters(command=sys.executable, args=args, env=env, cwd=ROOT)
        async with Client(params, read_timeout_seconds=60) as client:
            return await job(client, "start_backtest", **run), await job(
                client, "start_hyperopt", **run, epochs=3
            )

    backtest, hyperopt = asyncio.run(main())
    assert "| After real costs, at double fees |" in backtest and "holds 1 trials" in backtest
    assert "3 combinations, 3 asked for" in hyperopt and "holds 4 trials" in hyperopt
    log = Registry(home / "registry" / "dev" / "trials.jsonl").verify()
    assert [e["body"]["status"] for e in log if e["event"] == "finish"] == ["ok"] * 4
