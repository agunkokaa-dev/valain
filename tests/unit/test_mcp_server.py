"""P8.1: every tool works from a test client, with a made-up engine."""

import asyncio
import json
import sys
from collections.abc import Awaitable, Callable, Generator
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest
import test_verdict
from futures_data import clean
from mcp import Client
from mcp.client.stdio import StdioServerParameters
from test_verdict import STRATEGY, Scripted

from valain.data_guard.snapshot import freeze
from valain.engine.base import Config, Epoch, Timerange
from valain.mcp_server import server
from valain.registry.trials import Registry
from valain.validation import verdict

ROOT = Path(__file__).resolve().parents[2]
START = datetime(2025, 9, 1, tzinfo=UTC)
TOOLS = {
    *("list_data", "strategy_language", "compile_strategy"),
    *("start_backtest", "start_hyperopt", "start_verdict", "get_result"),
}
RUN = {"source": STRATEGY.source, "pairs": ["AUSDT"]}


@pytest.fixture(scope="module")
def home(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """A project folder with one snapshot of 70 days, a market list and a margin table."""
    home = tmp_path_factory.mktemp("home")
    clean(home / "raw" / "futures", "A_USDT_USDT", 70, int(START.timestamp() * 1000))
    freeze(home / "raw", ["AUSDT"], home / "data" / "snapshots")
    (home / "data" / "markets").mkdir()
    (home / "data" / "markets" / "binance-2026-01-01.json").write_text("{}")
    tier = [{"maintenanceMarginRate": 0.004, "info": {"cum": "0"}}]
    (home / "data" / "markets" / "margin-tiers.json").write_text(json.dumps({"A/USDT:USDT": tier}))
    return home


@pytest.fixture(autouse=True)
def short(monkeypatch: pytest.MonkeyPatch, home: Path) -> None:
    monkeypatch.setattr(server, "WAIT", 60)
    monkeypatch.setitem(RUN, "snapshot_name", next((home / "data/snapshots").glob("*.json")).stem)


Call = Callable[..., Awaitable[tuple[bool, str]]]


def talk(target: Any, script: Callable[[Call], Awaitable[None]]) -> None:
    """Connect a client and run the script with a function that calls a tool."""

    async def main() -> None:
        async with Client(target, read_timeout_seconds=120) as client:
            assert {t.name for t in (await client.list_tools()).tools} == TOOLS

            async def call(name: str, **args: object) -> tuple[bool, str]:
                result = await client.call_tool(name, args)
                return not result.is_error, result.content[0].text

            await script(call)

    asyncio.run(main())


def trials(home: Path) -> int:
    path = home / "registry" / "dev" / "trials.jsonl"
    return sum(e["event"] == "start" for e in Registry(path).verify())


def test_every_tool_works(home: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(verdict, "CONFIGURATIONS", 12)
    monkeypatch.setattr(verdict, "windows", _short_windows)

    async def script(call: Call) -> None:
        ok, text = await call("list_data")
        assert ok and RUN["snapshot_name"] in text and "AUSDT: from 2025-09-01 00:00" in text
        assert "- SXPUSDT: 2020-07-21 to 2025-12-05 (delisted)" in text
        assert "2024-09-10 to 2025-03-27 (delisted), 2025-04-16 to" in text  # AERGO's two lives

        ok, text = await call("strategy_language")
        assert ok and text.startswith("# Strategy language") and "stoploss" in text

        ok, text = await call("compile_strategy", source=STRATEGY.source)
        assert ok and STRATEGY.hash() in text and "- n: 2 to 40, default 9" in text

        ok, text = await call(
            "start_backtest", **RUN, first_day="2025-09-02", last_day="2025-10-20"
        )
        assert ok and "get_result(1)" in text
        ok, text = await call("get_result", job=1)
        assert ok and "2025-09-02 to 2025-10-20" in text and "| After real costs | 49 |" in text
        assert "holds 1 trials" in text and "not a verdict" in text

        ok, text = await call(
            *("start_hyperopt",),
            **{**RUN, "first_day": "2025-09-02", "last_day": "2025-10-20", "epochs": 7},
        )
        assert ok
        ok, text = await call("get_result", job=2)
        assert ok and "7 combinations" in text and text.count("| n = ") + text.count("| k = ") == 5
        assert "holds 8 trials" in text

        ok, _ = await call("start_verdict", **RUN, epochs=3)
        assert ok
        ok, text = await call("get_result", job=3)
        assert ok and text.startswith("# Verdict on made_up: FAIL\n") and "made-up data" in text
        name = text.rsplit("Saved as ", 1)[1]
        assert (home / name).read_text("utf-8") in text
        assert f"| Trials counted | {trials(home)}:" in text

    before = trials(home)
    talk(server.create(home, Scripted()), script)
    assert before == 0 and trials(home) == 1 + 7 + (3 + 1) + 12


def _short_windows(period: Timerange, *_: object) -> tuple[verdict.Window, ...]:
    border = period.start + 35 * test_verdict.DAY
    return (verdict.Window(Timerange(period.start, border), Timerange(border, period.end)),)


def test_mistakes_are_explained_and_are_no_trials(home: Path) -> None:
    before = trials(home)
    days = {"first_day": "2025-09-02", "last_day": "2025-10-20"}

    async def script(call: Call) -> None:
        for name, args, why in [
            ("compile_strategy", {"source": "import os"}, "line 1, column 1"),
            ("start_backtest", {**RUN, **days, "source": "dsl 1"}, "can't be used: line 1"),
            ("start_backtest", {**RUN, **days, "snapshot_name": "../raw"}, "no snapshot '../raw'"),
            ("start_backtest", {**RUN, **days, "last_day": "2026-01-01"}, "holdout: off limits"),
            ("start_backtest", {**RUN, **days, "last_day": "soon"}, "dates look like 2024-01-31"),
            ("start_hyperopt", {**RUN, **days, "epochs": 0}, "at least 1"),
            ("start_hyperopt", {**RUN, **days, "last_day": "2025-09-30"}, "takes 30 days"),
            ("start_verdict", {**RUN, "source": ""}, "can't be used"),
            ("get_result", {"job": 1}, "no job 1"),
        ]:
            ok, text = await call(name, **args)
            assert not ok and why in text, (name, text)
        # These only show once the job runs.
        for n, (wrong, why) in enumerate(
            [
                ({"pairs": ["SXPUSDT"]}, "['SXPUSDT'] are not in snapshot"),
                ({"first_day": "2025-10-21"}, "is empty"),
            ],
            1,
        ):
            assert (await call("start_backtest", **{**RUN, **days, **wrong}))[0]
            ok, text = await call("get_result", job=n)
            assert not ok and why in text and f"job {n}" in text

    talk(server.create(home, Scripted()), script)
    assert trials(home) == before


def test_the_bias_gates_come_first(home: Path) -> None:
    engine = Scripted()
    before = trials(home)

    async def script(call: Call) -> None:
        text = (await call("compile_strategy", source=STRATEGY.source))[1]
        engine.findings[f"made_up_{text.split('hash ')[1][:12]}"] = "look-ahead in x"
        for n, tool in enumerate(("start_backtest", "start_hyperopt"), 1):
            days = {"first_day": "2025-09-02", "last_day": "2025-10-20"}
            assert (await call(tool, **RUN, **days))[0]
            ok, text = await call("get_result", job=n)
            assert not ok and "bias gates block" in text and "look-ahead in x" in text

    # Its own registry: a blocked file stays blocked.
    other = home.parent / "blocked"
    (other / "data").parent.mkdir()
    (home / "data").rename(other / "data")
    try:
        talk(server.create(other, engine), script)
    finally:
        (other / "data").rename(home / "data")
    assert trials(home) == before and not (other / "registry/dev/trials.jsonl").exists()


def test_one_job_at_a_time(home: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(server, "WAIT", 0.01)
    waiting: list[bool] = [True]

    class Slow(Scripted):
        def _hyperopt(
            self, path: Path, config: Config, days: Timerange, epochs: int, seed: int
        ) -> Generator[Epoch]:
            for epoch in super()._hyperopt(path, config, days, epochs, seed):
                yield epoch
                while waiting:
                    pass

    days = {"first_day": "2025-09-02", "last_day": "2025-10-20"}

    async def script(call: Call) -> None:
        assert (await call("start_hyperopt", **RUN, **days, epochs=2))[0]
        while "1 of 2 combinations" not in (text := (await call("get_result", job=1))[1]):
            assert "still running (hyperopt of made_up)" in text
        ok, text = await call("start_backtest", **RUN, **days)
        assert not ok and "job 1 (hyperopt of made_up) is still running" in text
        waiting.clear()
        while "still running" in (text := (await call("get_result", job=1))[1]):
            pass
        assert "2 combinations" in text
        assert (await call("start_backtest", **RUN, **days))[0]  # now it may

    talk(server.create(home, Slow()), script)


def test_it_speaks_over_standard_input_and_output() -> None:
    async def script(call: Call) -> None:
        ok, text = await call("compile_strategy", source=STRATEGY.source)
        assert ok and STRATEGY.hash() in text

    # The command from .mcp.json, which Claude Code reads. uv would only find the same Python.
    args = json.loads((ROOT / ".mcp.json").read_text("utf-8"))["mcpServers"]["valain"]["args"]
    assert args[:3] == ["run", "--locked", "python"]
    talk(StdioServerParameters(command=sys.executable, args=args[3:], cwd=ROOT), script)
