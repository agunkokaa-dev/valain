"""P8.1: the MCP server drives the pinned Freqtrade, over standard input and output.

Synthetic data only (Rules D5, I2). Run: make test-integration
"""

import asyncio
import json
from pathlib import Path

from ft import ROOT
from make_demo import make_home
from mcp import Client
from mcp.client.stdio import StdioServerParameters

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
    demo = json.loads((home / "mcp.json").read_text("utf-8"))["mcpServers"]["valain-demo"]

    async def main() -> tuple[str, str]:
        env = {"PYTHONPATH": str(ROOT / "src")}  # or it would test the installed copy
        params = StdioServerParameters(
            command=demo["command"], args=demo["args"], env=env, cwd=ROOT
        )
        async with Client(params, read_timeout_seconds=60) as client:
            return await job(client, "start_backtest", **run), await job(
                client, "start_hyperopt", **run, epochs=3
            )

    backtest, hyperopt = asyncio.run(main())
    assert "| After real costs, at double fees |" in backtest and "holds 1 trials" in backtest
    (saved,) = (home / "reports" / "practice").glob("*.json")
    page, result = saved.with_suffix(".html"), json.loads(saved.read_text("utf-8"))
    # P9.4: its trades on candles. P9.5: next to holding the coins, and in the overview.
    assert str(page) in backtest and "Nothing was left out" in page.read_text("utf-8")
    assert f"| After real costs | {len(result['trades'])} |" in backtest
    assert "simply holding the coins: " in result["honest"]["words"][0] in backtest
    assert page.name in page.with_name("index.html").read_text("utf-8")
    assert "3 combinations, 3 asked for" in hyperopt and "holds 4 trials" in hyperopt
    log = Registry(home / "registry" / "dev" / "trials.jsonl").verify()
    assert [e["body"]["status"] for e in log if e["event"] == "finish"] == ["ok"] * 4
