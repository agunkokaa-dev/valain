"""P8.2: no backtest runs without a registry entry, and the MCP server is the only way in."""

import ast
import asyncio
import re
from collections.abc import Iterator
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest
from futures_data import clean
from mcp import Client

from valain.data_guard.snapshot import freeze
from valain.engine import freqtrade_adapter
from valain.engine.base import Config, Timerange
from valain.engine.freqtrade_adapter import Freqtrade
from valain.mcp_server import server
from valain.registry.trials import Registry

ROOT = Path(__file__).resolve().parents[2]
SRC = ROOT / "src" / "valain"
D = datetime(2025, 11, 1, tzinfo=UTC)
SOURCE = """dsl 1
strategy some
timeframe 1h
let n = ??(2..30, default 4)
long when close > ema(close, n)
exit long when close < ema(close, n)
stoploss 5%
"""


class Watched:
    """Stands in for Docker: notes what is logged at the moment a container starts, then fails."""

    def __init__(self, registry: Path) -> None:
        self.registry = registry
        self.started: list[tuple[str, list[str]]] = []

    def __call__(self, cmd: list[str], **_: Any) -> None:
        running: dict[int, str] = {}
        for name in ("trials", "bias"):
            for e in Registry(self.registry / "dev" / f"{name}.jsonl").verify():
                if e["event"] == "start":
                    running[e["seq"]] = e["body"]["kind"]
                else:
                    del running[e["body"]["trial"]]
        self.started.append((cmd[cmd.index("offline") + 1], list(running.values())))
        raise OSError("no Docker here")


@pytest.fixture
def home(tmp_path: Path) -> Path:
    clean(tmp_path / "raw" / "futures", "A_USDT_USDT", 40, int(D.timestamp() * 1000))
    freeze(tmp_path / "raw", ["AUSDT"], tmp_path / "data" / "snapshots", made_up=True)
    (tmp_path / "data" / "markets").mkdir()
    (tmp_path / "data" / "markets" / "binance-2026-01-01.json").write_text("{}")
    (tmp_path / "data" / "markets" / "margin-tiers.json").write_text("{}")
    return tmp_path


@pytest.fixture
def docker(home: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[Watched]:
    docker = Watched(home / "registry")
    monkeypatch.setattr(freqtrade_adapter.subprocess, "Popen", docker)
    yield docker


def test_every_container_starts_after_its_registry_entry(home: Path, docker: Watched) -> None:
    snapshot = next(p for p in (home / "data/snapshots").iterdir() if p.is_dir())
    config = Config(snapshot, ("AUSDT",), "1h", 1, 100.0, 1000.0)
    days = Timerange(D, D.replace(day=20))
    strategy = home / "Some.py"
    strategy.touch()
    engine, registry = Freqtrade(home / "data/markets/binance-2026-01-01.json"), home / "registry"
    for start in (
        lambda: engine.run(strategy, config, days, registry),
        lambda: list(engine.hyperopt(strategy, config, days, registry, 5, 1)),
        lambda: engine.check_bias(strategy, config, days, registry),
    ):
        with pytest.raises(OSError, match="no Docker"):
            start()
    assert docker.started == [
        ("backtesting", ["backtest"]),
        ("hyperopt", ["hyperopt"]),
        ("recursive-analysis", ["bias-check"]),
    ]
    log = Registry(registry / "dev" / "trials.jsonl").verify()
    assert [e["body"].get("status") for e in log] == [None, "failed"] * 2  # they count


def test_every_tool_that_runs_something_logs_it_first(home: Path, docker: Watched) -> None:
    snapshot = next((home / "data/snapshots").glob("*.json")).stem
    run = {"source": SOURCE, "snapshot_name": snapshot, "pairs": ["AUSDT"]}
    days = {"first_day": "2025-11-01", "last_day": "2025-12-05"}

    async def main() -> None:
        async with Client(server.create(home)) as client:
            for tool in (await client.list_tools()).tools:
                before = len(docker.started)
                needed = set(tool.input_schema.get("required", []))
                args = {k: v for k, v in {**run, **days, "job": 1}.items() if k in needed}
                started = await client.call_tool(tool.name, args)
                if tool.name.startswith("start_") and tool.name != "start_verdict":
                    assert not started.is_error, started.content[0].text
                    number = int(started.content[0].text.split()[1])
                    result = await client.call_tool("get_result", {"job": number})
                    assert result.is_error and "no Docker here" in result.content[0].text
                    assert len(docker.started) == before + 1
                else:  # a verdict needs more days than there are here
                    assert len(docker.started) == before, tool.name

    asyncio.run(main())
    assert docker.started and all(logged for _, logged in docker.started)


def parsed() -> Iterator[tuple[str, ast.Module]]:
    for path in SRC.rglob("*.py"):
        yield path.relative_to(SRC).as_posix(), ast.parse(path.read_text("utf-8"))


def test_nothing_else_can_start_the_engine() -> None:
    """Only the adapter starts programs, and only the interface, which logs, calls the adapter."""
    programs, adapters, inner, sdk = set(), set(), set(), set()
    for file, tree in parsed():
        for node in ast.walk(tree):
            names = []
            if isinstance(node, ast.Import):
                names = [a.name for a in node.names]
            elif isinstance(node, ast.ImportFrom):
                names = [str(node.module), *(f"{node.module}.{a.name}" for a in node.names)]
            for name in names:
                top = name.split(".")[0]
                if top in ("subprocess", "docker", "multiprocessing", "pty", "freqtrade"):
                    programs.add(file)
                if "freqtrade_adapter" in name:
                    adapters.add(file)
                if top == "mcp":
                    sdk.add(file)
            if isinstance(node, ast.Attribute):
                if node.attr in ("_run", "_hyperopt", "_check_bias"):
                    inner.add(file)
                if node.attr in ("system", "popen", "execv", "execve", "spawnv", "startfile"):
                    programs.add(file)
    assert programs == {"engine/freqtrade_adapter.py"}
    assert adapters == {"engine/__init__.py"}
    assert inner == {"engine/base.py"}
    assert sdk == {"mcp_server/server.py"}


def test_the_makefile_runs_backtests_on_made_up_data_only() -> None:
    text = (ROOT / "Makefile").read_text("utf-8").replace("\\\n", " ")
    runs = [ln for ln in text.splitlines() if re.search(r"\b(backtesting|hyperopt)\b", ln)]
    assert len(runs) == 1 and "--datadir /ft/build/smoke" in runs[0]
