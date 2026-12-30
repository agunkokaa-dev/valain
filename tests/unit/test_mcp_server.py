"""P8.1: every tool works from a test client, with a made-up engine."""

import asyncio
import json
import math
import random
import re
import shutil
import sys
import time
from collections.abc import Awaitable, Callable, Generator
from dataclasses import replace
from datetime import UTC, datetime
from pathlib import Path
from threading import Event, Thread
from typing import Any

import pytest
from futures_data import clean, forward_snapshot
from mcp import Client
from mcp.client.stdio import StdioServerParameters
from test_verdict import DAY, STRATEGY, Scripted

from valain.costs.equity import equity
from valain.costs.fragility import reprice
from valain.data_guard.holdout import EXAM_START
from valain.data_guard.snapshot import freeze
from valain.data_guard.universe import Period
from valain.engine.base import Config, Engine, Epoch, Result, Timerange
from valain.jobs import files, work
from valain.jobs.__main__ import run
from valain.mcp_server import server
from valain.registry.ideas import Ideas
from valain.registry.limits import ALL, limit
from valain.registry.trials import Registry
from valain.validation import verdict
from valain.validation.dsr import daily_changes, track

ROOT = Path(__file__).resolve().parents[2]
START = datetime(2025, 9, 1, tzinfo=UTC)
TOOLS = {
    *("list_data", "list_ideas", "strategy_language", "compile_strategy", "hand_in_draft"),
    *("start_backtest", "start_hyperopt", "start_verdict", "get_result", "list_jobs"),
}
RUN: dict[str, Any] = {"source": STRATEGY.source, "pairs": ["AUSDT"]}
DAYS = {"first_day": "2025-09-02", "last_day": "2025-10-20"}


@pytest.fixture(scope="module")
def home(tmp_path_factory: pytest.TempPathFactory) -> Path:
    return project(tmp_path_factory.mktemp("home"), "A")


def in_a_thread(engine: Engine) -> Callable[[Path, int], bool]:
    """Does a job here, with a made-up engine. test_jobs.py starts the real program."""

    def start(home: Path, number: int) -> bool:
        Thread(target=run, args=(home, number, lambda: None, engine), daemon=True).start()
        while not files.load(home, number).steps:
            time.sleep(0.01)
        return False

    return start


def create(home: Path, engine: Engine) -> Any:
    return server.create(home, in_a_thread(engine))


def project(home: Path, *coins: str) -> Path:
    """A project folder with one snapshot of 70 days, a market list and a margin table."""
    for coin in coins:
        clean(home / "raw" / "futures", f"{coin}_USDT_USDT", 70, int(START.timestamp() * 1000))
    freeze(home / "raw", [f"{c}USDT" for c in coins], home / "data" / "snapshots", made_up=True)
    (home / "data" / "markets").mkdir()
    (home / "data" / "markets" / "binance-2026-01-01.json").write_text("{}")
    tier = [{"maintenanceMarginRate": 0.004, "info": {"cum": "0"}}]
    (home / "data" / "markets" / "margin-tiers.json").write_text(
        json.dumps({f"{c}/USDT:USDT": tier for c in coins})
    )
    return home


@pytest.fixture(scope="module")
def two(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """Like home, with two coins."""
    return project(tmp_path_factory.mktemp("two"), "A", "B")


@pytest.fixture(autouse=True)
def short(monkeypatch: pytest.MonkeyPatch, home: Path, two: Path) -> None:
    monkeypatch.setattr(server, "WAIT", 60)
    for folder in (home, two):  # it may be deleted, and then the jobs start at 1 again
        shutil.rmtree(folder / "build", ignore_errors=True)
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


def pages(home: Path) -> list[Path]:
    found = (home / "reports" / "practice").glob("*.html")
    return sorted(p for p in found if p.name != "index.html")


def rows(home: Path, days: Timerange, n: int, name: str, fee: float = 0.0005) -> tuple[float, str]:
    """The line of a table for one result, worked out again from the trades alone."""
    config = Config(home / "data/snapshots" / RUN["snapshot_name"], ("AUSDT",), "1h", 3, 1e3, 1e4)
    trades = Scripted()._trades(n, config, days, fee).trades
    priced = reprice(trades, STRATEGY, config, home / "data/markets/margin-tiers.json")
    sharpe = track(daily_changes(equity(priced, config, days))).sharpe * math.sqrt(365)
    profit = "" if name.startswith("n = ") else f"{sum(t.profit for t in priced):,.2f} | "
    return sharpe, f"| {name} | {len(priced)} | {profit}{sharpe:.2f} |"


def test_every_tool_works(home: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(verdict, "CONFIGURATIONS", 12)
    monkeypatch.setattr(verdict, "windows", _short_windows)
    monkeypatch.setattr(work, "score", lambda trades: len(trades) / 1000)
    days = Timerange(START + DAY, START + 50 * DAY)

    async def script(call: Call) -> None:
        ok, text = await call("list_data")
        assert ok and f"- {RUN['snapshot_name']} (made-up data" in text
        assert "  - AUSDT: 2025-09-01 to 2025-11-09" in text
        assert "- SXPUSDT: 2020-07-21 to 2025-12-05 (delisted)" in text
        assert "2024-09-10 to 2025-03-27 (delisted), 2025-04-16 to" in text  # AERGO's two lives
        assert "is settled at the last price.\nNot yet for AERGOUSDT, SXPUSDT: a human has" in text

        ok, text = await call("strategy_language")
        assert ok and text.startswith("# Strategy language") and "stoploss" in text

        ok, text = await call("compile_strategy", source=STRATEGY.source)
        assert ok and STRATEGY.hash() in text and "- n: 2 to 40, default 9" in text
        assert not (home / "build").exists()  # it writes nothing

        ok, text = await call("start_backtest", **RUN, **DAYS)
        assert ok and "get_result(1)" in text
        ok, text = await call("get_result", job=1)
        assert ok and "2025-09-02 to 2025-10-20" in text and RUN["snapshot_name"] in text
        assert "**Made-up data: this says nothing about the strategy.**" in text
        assert "Wallet 10,000 USDT, 1,000 USDT per trade, at most 3 open trades" in text
        assert rows(home, days, 9, "After real costs")[1] in text
        assert rows(home, days, 9, "After real costs, at double fees", 0.001)[1] in text
        assert "ended another way at real costs: 4.90%" in text  # of the 49 trades
        config = Config(
            home / "data/snapshots" / RUN["snapshot_name"], ("AUSDT",), "1h", 3, 1e3, 1e4
        )
        reported = sum(t.profit for t in Scripted()._trades(9, config, days, 0.0005).trades)
        assert f"| As the engine reports it | 49 | {reported:,.2f} |" in text
        assert "holds 1 trials" in text and "Only start_verdict gives a verdict" in text
        log = Registry(home / "registry" / "dev" / "trials.jsonl").verify()
        assert text.endswith(f"Last hash of the registry: {log[-1]['hash']}")
        (tested,) = pages(home)
        assert f"Every trade on candles, for the human to open in a browser: {tested}\n" in text
        found = json.loads(tested.with_suffix(".json").read_text("utf-8"))
        assert (found["kind"], len(found["trades"]), found["trials"]) == ("backtest", 49, 1)
        assert found["hashes"]["registry head"] == log[-1]["hash"]
        assert found["days"] == ["2025-09-02", "2025-10-20"] and found["made_up"]
        assert found["costs"][1]["profit"] == pytest.approx(
            sum(t["profit"] for t in found["trades"])
        )
        assert "\n".join([*found["honest"]["words"], "Every trade on candles"]) in text
        assert found["honest"]["result"] == pytest.approx(found["costs"][1]["profit"])
        assert (found["honest"]["trades"], found["honest"]["holding"]["money"]) == (49, 1000)
        assert '"n = 9, k = ' in tested.read_text("utf-8")  # the values it ran with

        ok, _ = await call("start_hyperopt", **RUN, **DAYS, epochs=7, seed=2)
        assert ok
        ok, text = await call("get_result", job=2)
        assert ok and "7 combinations, 7 asked for, seed 2" in text and "holds 8 trials" in text
        drawn = random.Random(f"2 {days}").sample(range(2, 41), 7)
        best = sorted((rows(home, days, n, f"n = {n}, k = 0.5") for n in drawn), reverse=True)
        shown = [ln for ln in text.splitlines() if ln.startswith("| n = ")]
        assert shown == [line for _, line in best[:5]]

        ok, _ = await call("start_verdict", **RUN, epochs=3)
        assert ok
        ok, text = await call("get_result", job=3)
        assert ok and text.startswith("# Verdict on made_up: FAIL\n") and "made-up data" in text
        name = text.rsplit("Saved as ", 1)[1].split("\n", 1)[0]
        assert (home / name).read_text("utf-8") in text
        (page,) = set(pages(home)) - {tested}  # none for a hyperopt
        assert page.stem == Path(name).stem and str(page) in text
        found = json.loads(page.with_suffix(".json").read_text("utf-8"))
        verdict_ = json.loads((home / name).with_suffix(".json").read_text("utf-8"))
        assert [t["profit"] for t in found["trades"]] == [t["profit"] for t in verdict_["trades"]]
        assert (found["kind"], found["answer"]) == ("verdict", "FAIL")
        assert found["honest"] == verdict_["honest"]
        overview = (page.parent / "index.html").read_text("utf-8")
        assert overview.index(page.name) < overview.index(tested.name)  # newest first
        assert (page.parent / found["report"]).resolve() == (home / name).with_suffix(".html")
        assert f"| Trials counted | {trials(home)}:" in text

        # The file of the job says the same as the saved results, step by step.
        steps = files.load(home, 3).steps
        planned = [{k: w[k] for k in ("train", "test", "pairs")} for w in verdict_["windows"]]
        assert next(s["windows"] for s in steps if s["event"] == "plan") == planned
        picked = [s["params"] for s in steps if s["event"] == "test"]
        assert picked == [w["params"] for w in verdict_["windows"]] and all(picked)
        at = next(i for i, s in enumerate(steps) if s["event"] == "configurations")
        found_ = [s for s in steps[at:] if s["event"] == "try"]
        for one, saved in zip(found_, verdict_["configurations"], strict=True):
            assert one["params"] == saved["params"]
            assert one["profit"] == pytest.approx(saved["profit"])
            yearly = track(saved["days"]).sharpe * math.sqrt(365)
            assert one["sharpe"] == pytest.approx(yearly)
        for window, tested_ in zip(
            verdict_["windows"], (s for s in steps if s["event"] == "tested"), strict=True
        ):
            assert (tested_["trades"], tested_["profit"]) == (window["trades"], window["profit"])
        won = [day for s in steps if s["event"] == "tested" for day in s["days"]]
        assert won == [day["normal"] for day in verdict_["days"]]
        assert steps[-1]["costs"] == verdict_["costs"] and steps[-1]["saved"] == page.stem
        assert sum(s["event"] == "try" for s in steps) == 3 + 12
        assert [s["event"] for s in steps if "window" in s] == ["train", "test", "tested"]
        text = (await call("list_jobs"))[1].splitlines()
        assert [ln.split(",")[0] for ln in text] == [
            *("3. verdict on made_up", "2. hyperopt of made_up", "1. backtest of made_up")
        ] and all(ln.endswith(": done") for ln in text)

    before = trials(home)
    talk(create(home, Scripted()), script)
    assert before == 0 and trials(home) == 1 + 7 + (3 + 1) + 12


def test_the_engine_gets_what_the_agent_asked_for(
    two: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(verdict, "CONFIGURATIONS", 3)
    monkeypatch.setattr(verdict, "windows", _short_windows)
    seen: list[tuple[Any, ...]] = []

    class Noting(Scripted):
        def _run(self, path: Path, config: Config, *args: Any) -> Result:
            seen.append((config.pairs, config.max_open_trades, config.stake_amount, config.wallet))
            return super()._run(path, config, *args)

        def _hyperopt(
            self, path: Path, config: Config, days: Timerange, epochs: int, seed: int
        ) -> Generator[Epoch]:
            money = (config.max_open_trades, config.stake_amount, config.wallet)
            seen.append((config.pairs, *money, epochs, seed))
            yield from super()._hyperopt(path, config, days, epochs, seed)

    name = next((two / "data" / "snapshots").glob("*.json")).stem
    given = {"source": STRATEGY.source, "snapshot_name": name, "pairs": ["BUSDT", "AUSDT"]}
    given |= {"stake_amount": 700, "wallet": 5000, "max_open_trades": 2}
    asked = (("BUSDT", "AUSDT"), 2, 700, 5000)

    async def script(call: Call) -> None:
        for n, (tool, more, expected) in enumerate(
            [
                ("start_backtest", DAYS, {asked}),
                ("start_hyperopt", {**DAYS, "epochs": 2, "seed": 5}, {(*asked, 2, 5)}),
                (
                    "start_verdict",
                    {"epochs": 2, "seed": 5},
                    {asked, (*asked, 2, 5), (*asked, 3, 5)},
                ),
            ],
            1,
        ):
            seen.clear()
            assert (await call(tool, **given, **more))[0]
            ok, text = await call("get_result", job=n)
            assert ok and set(seen) == expected, (tool, text, seen)
            if tool != "start_verdict":
                assert "Coins: BUSDT, AUSDT. Wallet 5,000 USDT, 700 USDT per trade" in text

    talk(create(two, Noting()), script)


def test_every_run_for_an_idea_is_counted_for_it(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(verdict, "CONFIGURATIONS", 3)
    monkeypatch.setattr(verdict, "windows", _short_windows)
    project(tmp_path, "A")
    ideas = Ideas(tmp_path / "registry" / "ideas.jsonl")
    given = {**RUN, "snapshot_name": next((tmp_path / "data/snapshots").glob("*.json")).stem}
    tools = {"start_backtest": DAYS, "start_hyperopt": {**DAYS, "epochs": 2}}
    tools |= {"start_verdict": {"epochs": 2}}

    def logged(log: str) -> list[object]:
        found = Registry(tmp_path / "registry" / "dev" / log).verify()
        return [e["body"].get("idea") for e in found if e["event"] == "start"]

    async def script(call: Call) -> None:
        ok, text = await call("list_ideas")
        assert ok and text.startswith("No ideas yet")
        ideas.add("SOL", 123.0, "5s", "Buyers wait\nbelow")
        ideas.add("WIF", 0.00012345, "5m", "It falls too fast")
        for idea in (0, -1, 3):
            for tool, more in tools.items():
                ok, text = await call(tool, **given, **more, idea=idea)
                assert not ok and f"there is no idea {idea}; list_ideas shows" in text
        assert not (tmp_path / "registry" / "dev").exists()
        before = 0
        for job, (tool, more) in enumerate(tools.items(), 1):
            ok, text = await call(tool, **given, **more, idea=2)
            assert ok and " for idea 2" in text
            assert (await call("get_result", job=job))[0]
            assert len(logged("trials.jsonl")) > before
            before = len(logged("trials.jsonl"))
        assert set(logged("trials.jsonl")) == set(logged("bias.jsonl")) == {2}
        assert (await call("start_backtest", **given, **DAYS))[0]
        assert (await call("get_result", job=4))[0]
        assert logged("trials.jsonl") == [2] * before + [None]

        ok, text = await call("list_ideas")
        first, second = Ideas(ideas.path).verify()
        assert ok and text == (
            f"1. SOL at 123, 5s candles, {first['time']}. Tries: 0.\n   Buyers wait\n   below\n"
            f"2. WIF at 0.00012345, 5m candles, {second['time']}. "
            f"Tries: 0, and {before} on made-up data.\n   It falls too fast"
        )
        ideas.path.write_bytes(ideas.path.read_bytes().replace(b"below", b"above"))
        ok, text = await call("list_ideas")
        assert not ok and "a log can't be read" in text and "line 1" in text
        ok, text = await call("start_backtest", **given, **DAYS, idea=1)
        assert not ok and "the saved ideas can't be read" in text
        assert len(logged("trials.jsonl")) == before + 1

    talk(create(tmp_path, Scripted()), script)


def real(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> str:
    """A project with real data, as far as the code can tell: 61 practice days for A, none for C.
    The name of its snapshot."""
    november = int(datetime(2023, 11, 1, tzinfo=UTC).timestamp() * 1000)
    raw, data = tmp_path / "raw" / "futures", tmp_path / "data"
    clean(raw, "A_USDT_USDT", 95, november)
    clean(raw, "C_USDT_USDT", 25, november + 70 * 86_400_000)
    name = freeze(tmp_path / "raw", ["AUSDT", "CUSDT"], data / "snapshots").name
    (data / "markets").mkdir()
    (data / "markets" / "binance-2026-01-01.json").write_text("{}")
    tier = [{"maintenanceMarginRate": 0.004, "info": {"cum": "0"}}]
    (data / "markets" / "margin-tiers.json").write_text(json.dumps({"A/USDT:USDT": tier}))
    monkeypatch.setattr(verdict, "CONFIGURATIONS", 3)
    monkeypatch.setattr(verdict, "EPOCHS", 2)
    monkeypatch.setattr(verdict, "windows", lambda period, *_: _short_windows(period, 30))
    return name


PRACTICE = {"first_day": "2023-11-05", "last_day": "2023-12-31"}


def test_the_ceiling_holds_back_every_run_on_real_data(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """P10.16: with an idea and without, before anything is written down."""
    name, registry = real(tmp_path, monkeypatch), tmp_path / "registry"
    day = int(START.timestamp() * 1000)
    clean(tmp_path / "raw2" / "futures", "A_USDT_USDT", 70, day)
    made_up = freeze(
        tmp_path / "raw2", ["AUSDT"], tmp_path / "data" / "snapshots", made_up=True
    ).name
    given = {"source": STRATEGY.source, "snapshot_name": name, "pairs": ["AUSDT"]}
    away = {**given, "snapshot_name": made_up, **DAYS}
    log, engine = Registry(registry / "main" / "trials.jsonl"), Scripted()
    runs: list[tuple[str, dict[str, Any], int]] = [
        ("start_backtest", PRACTICE, 1),
        ("start_hyperopt", {**PRACTICE, "epochs": 2}, 2),
        ("start_verdict", {"epochs": 2}, 6),
    ]

    def used() -> int:
        return sum(e["event"] == "start" for e in log.verify())

    async def refused(call: Call, tool: str, why: str, **args: Any) -> None:
        before = used(), files.numbers(tmp_path), len(engine.calls)
        ok, text = await call(tool, **args)
        assert not ok and why in text, text
        assert (used(), files.numbers(tmp_path), len(engine.calls)) == before

    async def script(call: Call) -> None:
        Ideas(registry / "ideas.jsonl").add("SOL", 1.0, "5s", "why")
        limit(registry, 1, 1000)  # an idea with room of its own is held back by the ceiling too
        job = 1
        assert (await call("start_backtest", **away))[0]  # tries on made-up data don't count here
        assert (await call("get_result", job=job))[0]
        for tool, more, needs in runs:
            for idea in ({}, {"idea": 1}):
                before = used()
                limit(registry, ALL, before + needs - 1)
                why = f"needs up to {needs} tries. All runs on real data together have used "
                why += f"{before}, and the human allows {before + needs - 1}. Nothing was started."
                await refused(call, tool, why, **given, **more, **idea)
                limit(registry, ALL, before + needs)  # just enough
                ok, text = await call(tool, **given, **more, **idea)
                assert ok, text
                job += 1
                assert (await call("get_result", job=job))[0] and used() == before + needs
        # The limit of an idea still holds below the ceiling, and it says which one it was.
        limit(registry, ALL, 1000)
        limit(registry, 1, 3)
        why = "Idea 1 has used 9, and the human allows 3. Nothing was started."
        await refused(call, "start_backtest", why, **given, **PRACTICE, idea=1)
        # Made-up data has no ceiling, not even with a damaged file.
        limit(registry, ALL, 0)
        assert (await call("start_backtest", **away, idea=1))[0]
        job += 1
        assert (await call("get_result", job=job))[0]
        for damage in (None, "{", '{"all": "many"}', '{"all": -1}'):
            if damage:
                (registry / "limits.json").write_text(damage)
                for idea in ({}, {"idea": 1}):
                    why = "limits.json is damaged"
                    await refused(call, "start_backtest", why, **given, **PRACTICE, **idea)
            before, job = used(), job + 1
            assert (await call("start_backtest", **away))[0]
            assert (await call("get_result", job=job))[0] and used() == before
        # Without a ceiling all is as before.
        (registry / "limits.json").unlink()
        assert (await call("start_backtest", **given, **PRACTICE))[0]
        assert (await call("get_result", job=job + 1))[0]

    talk(create(tmp_path, engine), script)


def test_no_exam_is_started_however_often_it_is_asked_for(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """D-034, P10.16. With a made-up engine."""
    given = {"source": STRATEGY.source, "snapshot_name": real(tmp_path, monkeypatch)}
    given |= {"pairs": ["AUSDT"], "epochs": 2, "open_exam": True}
    engine = Scripted()

    async def script(call: Call) -> None:
        Ideas(tmp_path / "registry" / "ideas.jsonl").add("SOL", 1.0, "5s", "why")
        for more in ({}, {}, {"idea": 1}, {"idea": 1}, {"stake_amount": 500}, {}):
            ok, text = await call("start_verdict", **given, **more)
            assert not ok and "no exam is taken for now" in text and "D-034" in text, text
        assert engine.calls == [] and files.numbers(tmp_path) == []
        assert not (tmp_path / "registry" / "main").exists()
        assert "are exam days: closed for now" in (await call("list_data"))[1]

    talk(create(tmp_path, engine), script)
    assert "EXAMS_OPEN = False\n" in Path(server.__file__).read_text("utf-8")  # it is no setting


def test_exam_days_need_an_exam(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """How exams work once the human has opened them."""
    monkeypatch.setattr(server, "EXAMS_OPEN", True)
    name = real(tmp_path, monkeypatch)
    given = {"source": STRATEGY.source, "snapshot_name": name, "pairs": ["AUSDT"]}
    log = Registry(tmp_path / "registry" / "main" / "trials.jsonl")
    engine = Scripted()

    def last_day() -> datetime:
        return max(days.end for *_, days in engine.calls) - DAY

    async def script(call: Call) -> None:
        ok, text = await call("list_data")
        assert ok and "practice days end on 2023-12-31: improve ideas" in text
        assert "2024-01-01 to 2025-12-31 are exam days" in text
        assert "  - CUSDT: 2024-01-10 to 2024-02-03, no practice days" in text
        assert "  - AUSDT: 2023-11-01 to 2024-02-03\n" in text
        assert "Exams taken so far, all ideas together: 0." in text

        for tool in ("start_backtest", "start_hyperopt"):
            for first, last in (("2023-12-01", "2024-01-01"), ("2024-01-01", "2024-02-01")):
                ok, text = await call(tool, **given, first_day=first, last_day=last)
                assert not ok and "2024-01-01 to 2025-12-31 are exam days: off limits" in text
        assert engine.calls == [] and not log.path.exists()
        days = {"first_day": "2023-11-05", "last_day": "2023-12-31"}
        for n, tool in enumerate(("start_backtest", "start_hyperopt"), 1):
            assert (await call(tool, **given, **days))[0]
            ok, text = await call("get_result", job=n)
            assert ok and "Exams taken, all ideas together: 0." in text
        assert len(pages(tmp_path)) == 1  # of the backtest

        assert (await call("start_verdict", **given, epochs=2))[0]
        ok, text = await call("get_result", job=3)
        assert ok and text.startswith("# Verdict on made_up: PRACTICE\n"), text
        assert last_day() == datetime(2023, 12, 31, tzinfo=UTC)
        assert len(pages(tmp_path)) == 2 and any(str(p) in text for p in pages(tmp_path))
        for path in pages(tmp_path):
            minutes = json.loads(path.read_text("utf-8").split('id="data">')[1].split("<")[0])
            assert minutes["days"][1] <= EXAM_START.timestamp() / 60  # and no candle after it

        # The exam says first what it is, and starts only when it is asked for again.
        before = len(log.verify())
        asked = {**given, "epochs": 2, "open_exam": True}
        Ideas(tmp_path / "registry" / "ideas.jsonl").add("SOL", 1.0, "5s", "why")
        limit(tmp_path / "registry", 1, 5)  # said before anybody asks the human about an exam
        ok, text = await call("start_verdict", **asked, idea=1)
        assert not ok and "this verdict needs up to 6 tries. Idea 1 has used 0" in text
        for args in (asked, {**asked, "stake_amount": 500}):  # another exam, another warning
            ok, text = await call("start_verdict", **args)
            assert ok and text.startswith("Nothing has started yet. This is an exam: it shows")
            assert "the exam days, 2024-01-01 to 2025-12-31, and nobody can unsee that" in text
            assert "took 0 before, crashed ones included, so this is exam number 1." in text
        assert len(log.verify()) == before and last_day() < datetime(2024, 1, 1, tzinfo=UTC)
        ok, text = await call("start_verdict", **asked)
        assert ok and "Job 4 has started: exam number 1: verdict on made_up" in text
        assert "it dies if your session ends" in text and "It goes on" not in text  # as here
        ok, text = await call("get_result", job=4)
        assert ok and "**Exam number 1.** All ideas together took 0" in text, text
        assert " (not final)\n" in text.split("\n\n")[0] + "\n"
        assert last_day() == datetime(2024, 2, 3, tzinfo=UTC)
        assert "on candles" not in text and len(pages(tmp_path)) == 2  # an exam gets no candles
        # What anybody can see of it while it runs: its number and its window (D-034).
        job = files.load(tmp_path, 4)
        assert (job.asked["exam"], "days" in job.asked) == (1, False)
        apart = ("time", "pid", "trials")
        facts = [{k: v for k, v in s.items() if k not in apart} for s in job.steps]
        assert facts == [
            {"event": "begin"},
            {"event": "window", "window": 1, "of": 1, "text": "window 1 of 1"},
            {"event": "end", "state": "done"},
        ]
        ok, text = await call("start_verdict", **asked)  # it counts now, so it is another one
        assert ok and "Nothing has started yet." in text and "took 1 before" in text
        assert "all ideas together: 1." in (await call("list_data"))[1]

        # One that crashes counts too, and its file doesn't say on which day.
        def crash(*_: object) -> Result:
            raise RuntimeError("nothing on 2024-01-20")

        with monkeypatch.context() as broken:
            broken.setattr(engine, "_run", crash)
            assert (await call("start_verdict", **asked))[0]
            assert "2024-01-20" in (await call("get_result", job=5))[1]
        assert "2024" not in files.path(tmp_path, 5).read_text("utf-8")
        assert "all ideas together: 2." in (await call("list_data"))[1]
        with log.path.open(
            "a", encoding="utf-8"
        ) as f:  # a torn line hides the count, not the coins
            f.write("{")
        ok, text = await call("list_data")
        assert (
            ok and "all ideas together: can't be counted, " in text and "AUSDT: 2023-11-01" in text
        )

    talk(create(tmp_path, engine), script)


def test_a_coin_that_is_left_out_is_named(two: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    class OnlyA(Scripted):
        def _trades(self, n: float, config: Config, *args: Any) -> Result:
            return super()._trades(n, replace(config, pairs=("AUSDT",)), *args)

    name = next((two / "data" / "snapshots").glob("*.json")).stem
    given = {**RUN, "snapshot_name": name, "pairs": ["AUSDT", "BUSDT"]}
    whole = {"first_day": "2025-09-01", "last_day": "2025-11-09"}  # all days of the snapshot
    lives = server._lives

    async def script(call: Call) -> None:
        for n, tool in enumerate(("start_backtest", "start_hyperopt"), 1):
            assert (await call(tool, **given, **whole))[0]
            ok, text = await call("get_result", job=n)
            assert ok and "No trades in BUSDT. If that is a surprise" in text
        late = lambda c, p: (lives(c, p)[0].replace(day=5 if p == "BUSDT" else 1), lives(c, p)[1])  # noqa: E731
        monkeypatch.setattr(server, "_lives", late)
        ok, text = await call("start_hyperopt", **given, **whole)
        assert not ok and "BUSDT has data from 2025-09-05 to 2025-11-09 only" in text

    talk(create(two, OnlyA()), script)


def test_delisted_coins_need_their_files(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    folder = project(tmp_path, "A", "B") / "data" / "markets"
    name = next((tmp_path / "data" / "snapshots").glob("*.json")).stem
    given = {**RUN, **DAYS, "snapshot_name": name, "pairs": ["BUSDT", "AUSDT"]}
    born = datetime(2024, 1, 1, tzinfo=UTC)
    monkeypatch.setattr(server, "universe", lambda: {"AUSDT": (Period(born, born + DAY),)})
    given_to: list[tuple[Path, Path | None]] = []

    def default(markets: Path, tiers: Path | None) -> None:
        given_to.append((markets, tiers))
        raise RuntimeError("stop here")

    monkeypatch.setattr(work.engine, "default", default)

    def start(home: Path, number: int) -> bool:
        run(home, number, lambda: None)
        return True

    async def script(call: Call) -> None:
        ok, text = await call("start_backtest", **given)
        assert not ok and "can't trade ['AUSDT'] yet: a human has to add the delisted coins" in text
        assert "make listing" in text
        assert "Not yet for AUSDT: " in (await call("list_data"))[1]
        assert (await call("start_backtest", **{**given, "pairs": ["BUSDT"]}))[0]
        ok, text = await call("get_result", job=1)
        assert not ok and "stop here" in text  # the engine has its own table: nothing is laid over
        assert given_to.pop() == (folder / "binance-2026-01-01.json", None)

        doc = [{"symbol": "AUSDT", "status": s} for s in ("SETTLING", "TRADING")]
        both = [folder / f"{x}_with-delisted.json" for x in ("binance-2026-01-01", "margin-tiers")]
        both[0].write_text(json.dumps({"symbols": doc[:1]}))
        assert "Not yet for AUSDT: " in (await call("list_data"))[1]  # listed, but it doesn't trade
        both[0].write_text(json.dumps({"symbols": doc[1:]}))
        assert "Not yet for" not in (await call("list_data"))[1]  # the margin table has it already
        both[1].write_text("{}")
        assert "Not yet for AUSDT: " in (await call("list_data"))[1]
        both[1].write_bytes((folder / "margin-tiers.json").read_bytes())
        assert (await call("start_backtest", **given))[0]
        ok, text = await call("get_result", job=2)
        assert not ok and "stop here" in text and given_to.pop() == tuple(both)

    talk(server.create(tmp_path, start), script)


def test_a_verdict_that_cannot_be_saved_is_told(
    home: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def full(*_: object) -> Path:
        raise RuntimeError("No space left on device")

    monkeypatch.setattr(verdict, "CONFIGURATIONS", 2)
    monkeypatch.setattr(verdict, "windows", _short_windows)
    monkeypatch.setattr(work, "save", full)

    async def script(call: Call) -> None:
        assert (await call("start_verdict", **RUN, epochs=1))[0]
        ok, text = await call("get_result", job=1)
        assert ok and text.startswith("# Verdict on made_up: FAIL")
        assert text.endswith("Not everything could be saved: No space left on device")
        ok, text = await call("compile_strategy", source=STRATEGY.source + "# \ud800")
        assert not ok and "surrogates not allowed" in text

    talk(create(home, Scripted()), script)


def test_a_page_that_cannot_be_saved_is_told(home: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    def full(*_: object) -> None:
        raise OSError("disk full")

    chart = work.practice.chart
    monkeypatch.setattr(work.practice, "chart", full)

    async def script(call: Call) -> None:
        assert (await call("start_backtest", **RUN, **DAYS))[0]
        ok, text = await call("get_result", job=1)
        assert ok and "| After real costs | 49 |" in text
        assert "The page with the trades could not be saved: OSError: disk full\n" in text
        assert "simply holding the coins: " in text and "The overview" not in text

        def locked(*_: object) -> None:
            raise PermissionError("in use")

        monkeypatch.setattr(work.practice, "chart", chart)
        monkeypatch.setattr(work.practice, "overview", locked)
        assert (await call("start_backtest", **RUN, **DAYS))[0]
        ok, text = await call("get_result", job=2)
        assert ok and "Every trade on candles, for the human to open in a browser: " in text
        assert "The overview of all results is not up to date: PermissionError: in use" in text

    talk(create(home, Scripted()), script)


def test_a_damaged_registry_is_told(home: Path) -> None:
    log = home / "registry" / "dev" / "trials.jsonl"
    log.parent.mkdir(parents=True, exist_ok=True)
    before = log.read_bytes() if log.exists() else None
    log.write_bytes((before or b"") + b'{"seq": 1, "ha')

    async def script(call: Call) -> None:
        for n, tool in enumerate(("start_backtest", "start_hyperopt", "start_verdict"), 1):
            assert (await call(tool, **RUN, **({} if tool == "start_verdict" else DAYS)))[0]
            ok, text = await call("get_result", job=n)
            assert not ok and "failed. " in text and "trials.jsonl" in text, text

    try:
        talk(create(home, Scripted()), script)
    finally:
        log.write_bytes(before) if before is not None else log.unlink()


def test_a_job_without_a_result_says_why(home: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    class Nothing(Scripted):
        def _trades(self, *args: Any) -> Result:
            return replace(super()._trades(*args), trades=())

        def _hyperopt(self, *args: Any) -> Generator[Epoch]:
            if args[-1] == 7:
                raise RuntimeError("Docker is not there")
            yield from super()._hyperopt(*args)

    async def script(call: Call) -> None:
        for n, (tool, more, fine, why) in enumerate(
            [
                ("start_backtest", {"wallet": 1234567.5}, True, "No trades in AUSDT. If that"),
                ("start_hyperopt", {"epochs": 2}, True, "No trades in AUSDT. If that"),
                ("start_hyperopt", {"epochs": 2, "seed": 7}, False, "Docker is not there"),
            ],
            1,
        ):
            assert (await call(tool, **RUN, **DAYS, **more))[0]
            ok, text = await call("get_result", job=n)
            assert ok is fine and why in text and "holds" in text, text
            assert "wallet" not in more or "Wallet 1,234,567.5 USDT" in text
        markets = home / "data" / "markets"
        for name in ("binance-2026-01-01.json", "margin-tiers.json"):
            (markets / name).rename(home / name)
            ok, text = await call("start_backtest", **RUN, **DAYS)
            (home / name).rename(markets / name)
            assert not ok and "make markets margin-tiers" in text

    talk(create(home, Nothing()), script)


def test_the_snapshot_of_a_forward_test_is_never_listed_or_taken(tmp_path: Path) -> None:
    project(tmp_path, "A")
    folder = tmp_path / "data" / "snapshots"
    (old,) = (p.stem for p in folder.glob("*.json"))
    new = forward_snapshot(folder, "A", 3).name

    async def script(call: Call) -> None:
        ok, text = await call("list_data")
        assert ok and old in text and new not in text and "2027" not in text
        for tool, more in (
            ("start_backtest", DAYS),
            ("start_hyperopt", DAYS),
            ("start_verdict", {}),
        ):
            ok, text = await call(tool, **{**RUN, "snapshot_name": new}, **more)
            assert not ok and f"there is no snapshot '{new}'" in text

    talk(create(tmp_path, Scripted()), script)
    assert not (tmp_path / "registry").exists() and not files.numbers(tmp_path)


def _short_windows(period: Timerange, train: object, *_: object) -> tuple[verdict.Window, ...]:
    border = period.start + (train if isinstance(train, int) else 35) * DAY
    return (verdict.Window(Timerange(period.start, border), Timerange(border, period.end)),)


def test_mistakes_are_explained_and_are_no_trials(home: Path) -> None:
    before = trials(home)
    vault = home / "data" / "vault" / "futures"
    vault.mkdir(parents=True)
    (vault / "A_USDT_USDT-1h-futures.feather").write_bytes(b"secret")

    async def script(call: Call) -> None:
        for name, args, why in [
            ("compile_strategy", {"source": "import os"}, "line 1, column 1"),
            ("compile_strategy", {"source": long_name}, "longer than 60 letters"),
            ("start_backtest", {**RUN, **DAYS, "source": "dsl 1"}, "can't be used: line 1"),
            ("start_backtest", {**RUN, **DAYS, "snapshot_name": "../raw"}, "no snapshot '../raw'"),
            *(
                (tool, {**RUN, **DAYS, "last_day": day}, "off limits: first the holdout, then")
                for tool in ("start_backtest", "start_hyperopt")
                for day in ("2026-01-01", "2026-12-31", "2027-01-01", "9999-12-31")
            ),
            ("start_backtest", {**RUN, **DAYS, "last_day": "soon"}, "dates look like 2024-01-31"),
            ("start_backtest", {**RUN, **DAYS, "last_day": "2025-09-01"}, "before the first day"),
            ("start_backtest", {**RUN, **DAYS, "stake": 5}, "no argument ['stake'], only ["),
            (
                "start_backtest",
                {**RUN, **DAYS, "last_day": "2025-11-10"},
                "2025-09-01 to 2025-11-09",
            ),
            ("start_hyperopt", {**RUN, **DAYS, "first_day": "2025-08-31"}, "has data from 2025-09"),
            ("start_verdict", {**RUN, "source": slow}, "candles of warm-up"),
            ("start_hyperopt", {**RUN, **DAYS, "seed": 2**32}, "seed 1 to 4294967295"),
            ("start_hyperopt", {**RUN, **DAYS, "source": fixed}, "has nothing to tune"),
            ("start_hyperopt", {**RUN, **DAYS, "epochs": 0}, "must be 1 to 1000"),
            ("start_verdict", {**RUN, "epochs": 0}, "must be 1 to 1000"),
            ("start_verdict", {**RUN, "seed": 0}, "seed 1 to 4294967295"),
            ("start_verdict", {**RUN, "open_exam": True}, "made-up data has no exam days"),
            ("start_verdict", {**RUN, "source": fixed}, "has nothing to tune"),
            ("start_hyperopt", {**RUN, **DAYS, "epochs": 1001}, "must be 1 to 1000"),
            ("start_hyperopt", {**RUN, **DAYS, "last_day": "2025-09-30"}, "takes 30 days"),
            ("start_verdict", {**RUN, "source": ""}, "can't be used"),
            ("start_verdict", {**RUN, "epochs": 1001}, "must be 1 to 1000"),
            ("get_result", {"job": 1}, "no job 1; list_jobs shows"),
        ]:
            ok, text = await call(name, **args)
            assert not ok and why in text, (name, text)
        for tool in ("start_backtest", "start_hyperopt", "start_verdict"):
            given = {**RUN, **({} if tool == "start_verdict" else DAYS)}
            for wrong, why in [
                ({"pairs": ["SXPUSDT"]}, "['SXPUSDT'] are not in snapshot"),
                ({"pairs": ["AUSDT", "../../../vault/futures/../AUSDT"]}, "are not in snapshot"),
                ({"pairs": ["../../vault/futures/AUSDT"]}, "are not in snapshot"),
                ({"pairs": [str(vault / "AUSDT")]}, "are not in snapshot"),
                ({"pairs": []}, "no pairs given: the snapshot has "),
                ({"pairs": ["AUSDT", "AUSDT"]}, "given twice"),
                ({"max_open_trades": 0}, "at least 1"),
                ({"stake_amount": -5}, "more than 0"),
                ({"wallet": 0}, "more than 0"),
                ({"stake_amount": 9901}, "at most 99% of the wallet"),
            ]:
                ok, text = await call(tool, **{**given, **wrong})
                assert not ok and why in text, (tool, text)

    fixed = re.sub(r"\?\?\(.*?default ([-\d. ]+)\)", r"\1", STRATEGY.source)
    assert "??" not in fixed
    slow = STRATEGY.source.replace("1h", "5m").replace("rsi(close, 5)", "rsi(close@1h, 249)")
    long_name = STRATEGY.source.replace("strategy made_up", f"strategy {'a' * 61}")
    talk(create(home, Scripted()), script)
    assert trials(home) == before


def test_what_goes_wrong_in_a_job_is_told(home: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    class Panic(BaseException):
        """Like the one that Polars raises. It is no Exception."""

    class Broken(Scripted):
        def _run(self, *_: object) -> Result:
            raise Panic("out of memory")

        def _hyperopt(self, *args: Any) -> Generator[Epoch]:
            for n, epoch in enumerate(super()._hyperopt(*args)):
                if n == 3:
                    raise PermissionError("Docker has gone")
                yield epoch

    before = trials(home)

    async def script(call: Call) -> None:
        assert (await call("start_backtest", **RUN, **DAYS))[0]
        ok, text = await call("get_result", job=1)
        assert not ok and "Panic: out of memory" in text and f"holds {before + 1} trials" in text
        # What a hyperopt found before it stopped was paid for, so it is shown.
        assert (await call("start_hyperopt", **RUN, **DAYS, epochs=9))[0]
        ok, text = await call("get_result", job=2)
        assert ok and "3 combinations, 9 asked for" in text and text.count("| n = ") == 3
        assert "**It stopped before the end.** PermissionError: Docker has gone" in text

        (home / "data" / "snapshots" / "notes.json").write_text("[]")
        try:
            ok, text = await call("list_data")
        finally:
            (home / "data" / "snapshots" / "notes.json").unlink()
        assert not ok and "notes.json is not the record of a snapshot" in text
        monkeypatch.setattr(server, "universe", lambda: 1 / 0)
        ok, text = await call("list_data")
        assert not ok and "ZeroDivisionError: division by zero" in text

    talk(create(home, Broken()), script)


def test_a_second_text_of_a_strategy_disturbs_nothing(
    home: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Its file has the same name, because the DSL hash leaves comments out."""
    monkeypatch.setattr(server, "WAIT", 0.01)
    files: list[Path] = []

    class Slow(Scripted):
        def _hyperopt(self, path: Path, *args: Any) -> Generator[Epoch]:
            files.append(path)
            before = path.read_bytes()
            for epoch in super()._hyperopt(path, *args):
                yield epoch
                go.wait(30)
                assert path.read_bytes() == before

    go = Event()
    other = {**RUN, "source": STRATEGY.source + "# the same rules\n"}

    async def script(call: Call) -> None:
        assert (await call("start_hyperopt", **RUN, **DAYS, epochs=2))[0]
        while "1 of 2" not in (await call("get_result", job=1))[1]:
            pass
        assert (await call("compile_strategy", source=other["source"]))[0]
        assert not (await call("start_backtest", **other, **DAYS))[0]
        go.set()
        while "still running" in (text := (await call("get_result", job=1))[1]):
            pass
        assert "2 combinations, 2 asked for" in text
        assert (await call("start_hyperopt", **other, **DAYS, epochs=1))[0]
        while "still running" in (await call("get_result", job=2))[1]:
            pass

    talk(create(home, Slow()), script)
    assert files[0].name == files[1].name and files[0].parent != files[1].parent


def test_the_bias_gates_come_first(home: Path) -> None:
    engine = Scripted()
    before = trials(home)

    async def script(call: Call) -> None:
        text = (await call("compile_strategy", source=STRATEGY.source))[1]
        engine.findings[f"made_up_{text.split('hash ')[1][:12]}"] = "look-ahead in x"
        for n, tool in enumerate(("start_backtest", "start_hyperopt"), 1):
            assert (await call(tool, **RUN, **DAYS))[0]
            ok, text = await call("get_result", job=n)
            assert not ok and "bias gates block" in text and "look-ahead in x" in text

    # Its own registry: a blocked file stays blocked.
    other = home.parent / "blocked"
    (other / "data").parent.mkdir()
    (home / "data").rename(other / "data")
    try:
        talk(create(other, engine), script)
    finally:
        (other / "data").rename(home / "data")
    assert trials(home) == before and not (other / "registry/dev/trials.jsonl").exists()


def test_one_job_at_a_time_also_for_two_servers(
    home: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(server, "WAIT", 0.01)
    go = Event()

    class Slow(Scripted):
        def _hyperopt(self, *args: Any) -> Generator[Epoch]:
            for epoch in super()._hyperopt(*args):
                yield epoch
                go.wait(30)

    async def script(call: Call) -> None:
        assert (await call("start_hyperopt", **RUN, **DAYS, epochs=2))[0]
        while "1 of 2 combinations" not in (text := (await call("get_result", job=1))[1]):
            assert "still running (hyperopt of made_up)" in text
        ok, text = await call("start_backtest", **RUN, **DAYS)
        assert not ok and "job 1 (hyperopt of made_up) is still running" in text
        async with Client(create(home, Slow())) as second:
            result = await second.call_tool("start_backtest", {**RUN, **DAYS})
            assert result.is_error and "job 1 (hyperopt of made_up) is" in result.content[0].text
            go.set()
            while "still running" in (text := (await call("get_result", job=1))[1]):
                pass
            assert "2 combinations" in text
            assert not (await second.call_tool("start_backtest", {**RUN, **DAYS})).is_error
            while "still" in (await second.call_tool("get_result", {"job": 2})).content[0].text:
                pass

    talk(create(home, Slow()), script)


def test_it_speaks_over_standard_input_and_output(home: Path) -> None:
    async def script(call: Call) -> None:
        ok, text = await call("compile_strategy", source=STRATEGY.source)
        assert ok and STRATEGY.hash() in text
        ok, text = await call("list_data")
        assert ok and RUN["snapshot_name"] in text

    # The command from .mcp.json, which Claude Code reads. uv would only find the same Python.
    args = json.loads((ROOT / ".mcp.json").read_text("utf-8"))["mcpServers"]["valain"]["args"]
    assert args == ["run", "--locked", "python", "-m", "valain.mcp_server.server"]
    params = StdioServerParameters(
        command=sys.executable,
        args=[*args[3:], "--home", str(home)],
        env={"PYTHONPATH": str(ROOT / "src")},  # or it would test the installed copy
        cwd=ROOT,
    )
    talk(params, script)
