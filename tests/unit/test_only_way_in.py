"""P8.2: no backtest runs without a registry entry, and the MCP server is the only way in. The one
exception is the human's command that replays a locked forward test (L.9)."""

import ast
import asyncio
import json
import re
import sys
from collections.abc import Callable, Generator, Iterator
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest
from futures_data import clean
from mcp import Client
from test_mcp_server import create
from test_verdict import DAY, STRATEGY, Scripted

from valain.data_guard.snapshot import freeze
from valain.engine import freqtrade_adapter
from valain.engine.base import BiasCheck, Config, Epoch, Result, Timerange
from valain.engine.freqtrade_adapter import Freqtrade
from valain.jobs.start import PROGRAM
from valain.registry.trials import Registry
from valain.validation import verdict

ROOT = Path(__file__).resolve().parents[2]
SRC = ROOT / "src" / "valain"
D = datetime(2025, 11, 1, tzinfo=UTC)


class Watched:
    """Stands in for Docker: notes what is logged at the moment a container starts, then fails."""

    def __init__(self, registry: Path) -> None:
        self.registry = registry
        self.started: list[tuple[str, list[str]]] = []

    def running(self) -> list[str]:
        running: dict[tuple[str, int], str] = {}
        for name in ("trials", "bias"):
            for e in Registry(self.registry / "dev" / f"{name}.jsonl").verify():
                if e["event"] == "start":
                    running[name, e["seq"]] = e["body"]["kind"]
                else:
                    del running[name, e["body"]["trial"]]
        return list(running.values())

    def __call__(self, cmd: list[str], **_: Any) -> None:
        self.started.append((cmd[cmd.index("offline") + 1], self.running()))
        raise OSError("no Docker here")


@pytest.fixture
def home(tmp_path: Path) -> Path:
    clean(tmp_path / "raw" / "futures", "A_USDT_USDT", 61, int(D.timestamp() * 1000))
    freeze(tmp_path / "raw", ["AUSDT"], tmp_path / "data" / "snapshots", made_up=True)
    (tmp_path / "data" / "markets").mkdir()
    (tmp_path / "data" / "markets" / "binance-2026-01-01.json").write_text("{}")
    tier = [{"maintenanceMarginRate": 0.004, "info": {"cum": "0"}}]
    tiers = json.dumps({"A/USDT:USDT": tier})
    (tmp_path / "data" / "markets" / "margin-tiers.json").write_text(tiers)
    return tmp_path


@pytest.fixture
def docker(home: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[Watched]:
    docker = Watched(home / "registry")
    monkeypatch.setattr(freqtrade_adapter.subprocess, "Popen", docker)
    yield docker


def test_every_container_starts_after_its_registry_entry(
    home: Path, docker: Watched, monkeypatch: pytest.MonkeyPatch
) -> None:
    snapshot = next(p for p in (home / "data/snapshots").iterdir() if p.is_dir())
    config = Config(snapshot, ("AUSDT",), "1h", 1, 100.0, 1000.0)
    days = Timerange(D, D.replace(day=20))
    strategy = home / "Some.py"
    strategy.touch()
    engine, registry = Freqtrade(home / "data/markets/binance-2026-01-01.json"), home / "registry"
    starts: tuple[Callable[[], object], ...] = (
        lambda: engine.run(strategy, config, days, registry),
        lambda: list(engine.hyperopt(strategy, config, days, registry, 5, 1)),
        lambda: engine.check_bias(strategy, config, days, registry),
    )
    for start in starts:
        with pytest.raises(OSError, match="no Docker"):
            start()
    assert docker.started == [
        ("backtesting", ["backtest"]),
        ("hyperopt", ["hyperopt"]),
        ("recursive-analysis", ["bias-check"]),
    ]
    log = Registry(registry / "dev" / "trials.jsonl").verify()
    assert [e["body"].get("status") for e in log] == [None, "failed"] * 2  # they count

    # No entry, no run.
    docker.started.clear()

    def full(*_: object) -> int:
        raise OSError("the disk is full")

    monkeypatch.setattr(Registry, "start", full)
    for start in starts:
        with pytest.raises(OSError, match="disk is full"):
            start()
    assert docker.started == []


class Watching(Scripted):
    """Notes what is logged at the moment the interface calls the engine."""

    def __init__(self, registry: Path) -> None:
        super().__init__()
        self.logs = Watched(registry)
        self.seen: list[tuple[str, list[str]]] = []

    def _run(self, *args: Any) -> Result:
        self.seen.append(("backtest", self.logs.running()))
        return super()._run(*args)

    def _hyperopt(self, *args: Any) -> Generator[Epoch]:
        self.seen.append(("hyperopt", self.logs.running()))
        yield from super()._hyperopt(*args)

    def _check_bias(self, *args: Any) -> BiasCheck:
        self.seen.append(("bias-check", self.logs.running()))
        return super()._check_bias(*args)


def test_every_tool_that_runs_something_logs_it_first(
    home: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def halves(period: Timerange, *_: object) -> tuple[verdict.Window, ...]:
        middle = period.start + 30 * DAY
        return (verdict.Window(Timerange(period.start, middle), Timerange(middle, period.end)),)

    monkeypatch.setattr(verdict, "windows", halves)
    snapshot = next((home / "data/snapshots").glob("*.json")).stem
    engine = Watching(home / "registry")
    given = {"source": STRATEGY.source, "snapshot_name": snapshot, "pairs": ["AUSDT"], "job": 1}
    given |= {"first_day": "2025-11-01", "last_day": "2025-12-05"}
    ran: dict[str, list[str]] = {}

    async def main() -> None:
        async with Client(create(home, engine)) as client:
            for tool in (await client.list_tools()).tools:
                engine.seen.clear()
                needed = set(tool.input_schema.get("required", []))
                args = {k: v for k, v in given.items() if k in needed}
                started = await client.call_tool(tool.name, args)
                if tool.name.startswith("start_"):
                    assert not started.is_error, started.content[0].text
                    number = int(started.content[0].text.split()[1])
                    result = await client.call_tool("get_result", {"job": number})
                    assert not result.is_error, result.content[0].text
                assert all(log == [kind] for kind, log in engine.seen), engine.seen
                ran[tool.name] = [kind for kind, _ in engine.seen]

    asyncio.run(main())
    assert ran == {
        **dict.fromkeys(("list_data", "list_ideas", "strategy_language"), []),
        **dict.fromkeys(("compile_strategy", "hand_in_draft", "get_result", "list_jobs"), []),
        "start_backtest": ["bias-check", "backtest", "backtest"],  # the second at double fees
        "start_hyperopt": ["bias-check", "hyperopt"],
        "start_verdict": [
            *("bias-check", "hyperopt", "bias-check", "backtest", "backtest", "hyperopt"),
        ],
    }


def parsed() -> Iterator[tuple[str, ast.Module]]:
    for path in SRC.rglob("*.py"):
        yield path.relative_to(SRC).as_posix(), ast.parse(path.read_text("utf-8"))


FLAGS = ("NEW_PROCESS_GROUP", "BREAKAWAY_FROM_JOB")
STARTS = re.compile(r"system|popen|startfile|(posix_)?spawn.*|exec[lv].*|fork.*|create_sub.*")


def where(node: ast.AST, function: str = "<module>") -> Iterator[tuple[ast.AST, str]]:
    """Every node below, with the name of the function it is in."""
    if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef):
        function = node.name
    yield node, function
    for child in ast.iter_child_nodes(node):
        yield from where(child, function)


def test_nothing_else_can_start_the_engine() -> None:
    """Only the adapter starts programs, and only the interface, which logs, calls the adapter.
    Three other places start one: the runner, which does the jobs (P10.5), Claude Code in the app's
    chat, which can start nothing itself (P10.28), and the lock of a forward test, which asks git
    whether the code is committed (L.2)."""
    programs, adapters, inner, sdk = set(), set(), set(), set()
    for file, tree in parsed():
        for node in ast.walk(tree):
            names = []
            if isinstance(node, ast.Import):
                names = [a.name for a in node.names]
            elif isinstance(node, ast.ImportFrom):
                names = [str(node.module), *(f"{node.module}.{a.name}" for a in node.names)]
            elif isinstance(node, ast.Attribute):
                names = [f".{node.attr}"]
            for name in names:
                top, last = name.split(".")[0], name.split(".")[-1]
                if top in ("subprocess", "docker", "multiprocessing", "pty", "freqtrade"):
                    programs.add(file)
                if STARTS.fullmatch(last):
                    programs.add(file)
                if "freqtrade_adapter" in name:
                    adapters.add(file)
                if top == "mcp":
                    sdk.add(file)
        for node, function in where(tree):
            if isinstance(node, ast.Attribute) and (
                node.attr in ("_run", "_hyperopt", "_check_bias", "_started", "download_days")
                or ast.unparse(node.value) == "subprocess"
            ):
                inner.add((file, function, node.attr))
    others = {"jobs/start.py", "agent/claude.py", "registry/forward.py"}
    assert programs == {"engine/freqtrade_adapter.py", *others}
    assert PROGRAM == [sys.executable, "-m", "valain.jobs"]
    assert adapters == {"engine/__init__.py"}
    assert sdk == {"mcp_server/server.py"}
    base, adapter, runner = "engine/base.py", "engine/freqtrade_adapter.py", "jobs/start.py"
    days = "download_days"  # it can only download (L.8), see the last test
    claude = "agent/claude.py"
    assert inner == {
        ("registry/forward.py", "_uncommitted", "run"),
        ("registry/forward.py", "_uncommitted", "CalledProcessError"),
        (base, "run", "_run"),
        (base, "hyperopt", "_hyperopt"),
        (base, "check_bias", "_check_bias"),
        (adapter, "_run", "_started"),
        (adapter, "_hyperopt", "_started"),
        (adapter, "_check_bias", "_started"),
        (adapter, "_started", "Popen"),
        (adapter, "_started", "run"),  # removes the container
        *((adapter, "_started", constant) for constant in ("PIPE", "STDOUT", "DEVNULL")),
        (adapter, "<module>", "Popen"),  # the type of a field
        *((adapter, days, name) for name in ("run", "DEVNULL")),
        ("engine/__init__.py", days, days),
        ("data_guard/new_days.py", "new_days", days),  # the command of the human, and no other
        # Asks Docker if it is there, and starts no container (P10.26)
        *((adapter, "ready", n) for n in ("run", "DEVNULL", "CREATE_NO_WINDOW", "TimeoutExpired")),
        *((runner, "start", name) for name in ("run", "DEVNULL")),
        (runner, "<module>", "CREATE_NO_WINDOW"),
        *((runner, "_started", f"CREATE_{flag}") for flag in FLAGS),
        *((runner, "popen", name) for name in ("Popen", "DEVNULL")),
        (runner, "_started", "Popen"),  # a type
        *((claude, name, "TimeoutExpired") for name in ("version", "signed_in", "events")),
        *((claude, "_asked", name) for name in ("run", "DEVNULL")),  # about itself
        *((claude, "__init__", name) for name in ("Popen", "PIPE")),
        (claude, "_end", "run"),  # ends it on Windows
        (claude, "_hidden", "CREATE_NO_WINDOW"),
    }


def test_only_one_command_replays_a_forward_test() -> None:
    """It takes nothing but the number of a locked test, and no tool, job or page reaches it."""
    named, used = set(), set()
    for file, tree in parsed():
        for node, function in where(tree):
            if isinstance(node, ast.Call) and ast.unparse(node.func).endswith(".run"):
                # forward is the seventh argument of Engine.run(). ** could hide it.
                hidden = any(k.arg in ("forward", None) for k in node.keywords)
                if hidden or len(node.args) > 6:
                    named.add((file, function))
            if isinstance(node, ast.Import):
                used |= {(file, a.name) for a in node.names}
            elif isinstance(node, ast.ImportFrom):
                used |= {(file, f"{node.module}.{a.name}") for a in node.names}
    assert named == {("validation/forward.py", "replay")}
    assert not {file for file, name in used if name.startswith("valain.validation.forward")}


def test_the_makefile_runs_backtests_on_made_up_data_only() -> None:
    text = (ROOT / "Makefile").read_text("utf-8").replace("\\\n", " ")
    runs = [ln for ln in text.splitlines() if re.search(r"\b(backtesting|hyperopt)\b", ln)]
    assert len(runs) == 1 and "--datadir /ft/build/smoke" in runs[0]
    compose = (ROOT / "freqtrade" / "docker-compose.yml").read_text("utf-8")
    lines = [ln.split(" #")[0].strip() for ln in compose.splitlines()]
    assert [ln for ln in lines if "../data" in ln and ln[0] != "#"] == ["- ../data/raw:/ft/raw"]
    # The two services that see real prices up to today must do nothing else.
    found: dict[str, list[str]] = {}
    for ln in compose.split("\nservices:\n")[1].splitlines():
        if re.fullmatch(r"  [\w-]+:", ln):
            name = ln.strip(" :")
        elif ln.strip() and not ln.strip().startswith("#"):
            found.setdefault(name, []).append(ln.strip())
    assert set(found) == {"freqtrade", "offline", "download", "new-days"}
    only = ["image: *freqtrade-image", 'entrypoint: ["freqtrade", "download-data"]', "volumes:"]
    only += ["- ./config:/ft/config:ro"]
    assert found["download"] == [*only, "- ../data/raw:/ft/raw"]
    # The adapter adds one folder of data/forward, and nothing else (test_new_days.py).
    assert found["new-days"] == only
