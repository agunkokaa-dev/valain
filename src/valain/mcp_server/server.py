"""MCP server (P8.1): how an AI agent uses Valain.

It has no tool that places orders or takes a key (Rule S1), and none that takes a folder: runs
always go into the project's own registry. Backtests, hyperopts and verdicts take minutes to
hours, so they run as jobs, one at a time, and get_result() asks how far one is.
How to connect an agent: README.md in this folder.
Run: python -m valain.mcp_server.server [--home DIR] (MCP over standard input and output)
--home: another project folder, for made-up data. Only the real one feeds a verdict (Rule I2).
"""

import argparse
import json
import os
import sys
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from threading import Event, Lock, Thread

from mcp.server import MCPServer
from mcp.server.mcpserver.exceptions import ToolError

from valain import engine
from valain.costs.fragility import score
from valain.data_guard.holdout import HOLDOUT_START
from valain.data_guard.universe import universe
from valain.dsl.codegen import class_name, write
from valain.dsl.parser import Strategy, parse
from valain.engine.base import Config, Engine, Timerange, log_folder
from valain.registry.trials import GENESIS, Registry
from valain.validation.dsr import MIN_DAYS, count_trials
from valain.validation.verdict import (
    after_costs,
    cost_stress,
    cost_table,
    report,
    save,
    sharpe,
    verdict,
)
from valain.validation.walk_forward import DAY

ROOT = Path(__file__).resolve().parents[3]
WAIT = 20.0  # seconds that get_result() waits, so that agents don't ask all the time
SHOWN = 5  # combinations listed after a hyperopt

INSTRUCTIONS = """Valain judges trading ideas for perpetual futures on past data. It answers one \
question: was this result found honestly, or is it luck, bias or missing costs?

The way from an idea to a verdict:
1. list_data: which frozen snapshots and coins there are.
2. strategy_language: how to write an idea down. Python is not accepted.
3. compile_strategy: checks the text.
4. start_verdict: tunes, tests and judges the idea. Takes hours on real data.
5. get_result: how far a job is, and its result.

start_backtest and start_hyperopt are for looking at one period. Be sparing with them: every \
backtest and every combination of a hyperopt is written into a registry that nobody can edit, \
counts as a trial, and makes every later verdict stricter. Decide on an idea before you see \
results. Changing it until it passes is exactly what the verdict is built to catch.

FAIL is a normal, finished answer. Report it as it is. No result here says that a strategy will \
earn money. Never open the folder data/holdout, and never run the engine around this server.
"""


@dataclass
class Job:
    what: str
    progress: str = "starting"
    result: str = ""
    error: str = ""
    done: Event = field(default_factory=Event)


def create(home: Path = ROOT, tool: Engine | None = None) -> MCPServer:
    """home: the project folder. tool: the engine, for tests; the pinned one if left out."""
    server = MCPServer("valain", instructions=INSTRUCTIONS)
    registry, build = home / "registry", home / "build" / "strategies"
    jobs: list[Job] = []
    one = Lock()

    def start(what: str, work: Callable[[Job], str]) -> str:
        """Run it in the background. One at a time: an engine run needs most of the memory."""
        with one:
            for n, job in enumerate(jobs, 1):
                if not job.done.is_set():
                    raise ToolError(f"job {n} ({job.what}) is still running; one at a time")
            jobs.append(job := Job(what))
            number = len(jobs)

        def run() -> None:
            try:
                job.result = work(job)
            except Exception as e:  # whatever it is, the agent must hear of it
                job.error = f"{type(e).__name__}: {e}"
            finally:
                job.done.set()

        # shortcut: a job ends when the server does, and its runs stay in the registry. Move jobs
        # into a process of their own if verdicts must outlive the agent's session.
        Thread(target=run, daemon=True).start()
        return f"Job {number} has started: {what}. Ask for it with get_result({number})."

    def snapshot(name: str) -> Path:
        path = home / "data" / "snapshots" / name
        if name not in _snapshots(home):
            raise ToolError(f"there is no snapshot {name!r}; list_data shows what there is")
        return path

    def tools() -> tuple[Engine, Path]:
        """The engine and the margin table."""
        markets = sorted((home / "data" / "markets").glob("binance-*.json"))
        tiers = home / "data" / "markets" / "margin-tiers.json"
        if not markets or not tiers.is_file():
            raise ToolError(
                "the market list or margin table is missing: `make markets margin-tiers`"
            )
        return tool or engine.default(markets[-1]), tiers

    def prepared(
        source: str, name: str, pairs: Sequence[str], first: str, last: str, money: Config
    ) -> tuple[Strategy, Path, Config, Timerange]:
        strategy = _parsed(source)
        config = Config(
            *(snapshot(name), tuple(pairs), strategy.timeframe),
            *(money.max_open_trades, money.stake_amount, money.wallet),
        )
        build.mkdir(parents=True, exist_ok=True)
        try:
            a, b = (datetime.strptime(d, "%Y-%m-%d").replace(tzinfo=UTC) for d in (first, last))
        except ValueError as e:
            raise ToolError(f"dates look like 2024-01-31: {e}") from e
        if b + DAY > HOLDOUT_START:
            raise ToolError(f"days from {HOLDOUT_START:%Y-%m-%d} on are the holdout: off limits")
        return strategy, write(strategy, build), config, Timerange(a, b + DAY)

    def gate(run: Engine, path: Path, config: Config, days: Timerange, job: Job) -> None:
        job.progress = "checking for look-ahead and warm-up bias"
        if findings := run.check_bias(path, config, days, registry):
            raise ValueError(f"the bias gates block this strategy: {'; '.join(findings)}")

    def counted(config: Config) -> str:
        log = Registry(log_folder(registry, config.snapshot) / "trials.jsonl").verify()
        return (
            f"The registry now holds {count_trials(log):,} trials, and all of them count in every "
            "later verdict. This is not a verdict: only start_verdict gives one. "
            f"Last hash of the registry: {log[-1]['hash'] if log else GENESIS}"
        )

    @server.tool()
    def list_data() -> str:
        """The frozen snapshots, their coins and days, and the coins that are missing from them."""
        found = _snapshots(home)
        lines = ["Snapshots (times are UTC; days from 2026-01-01 on are a holdout, off limits):"]
        for name, record in found.items():
            lines += [f"- {name}"]
            lines += [f"  - {pair}: from {t}" for pair, t in sorted(record["pairs"].items())]
        if not found:
            lines += ["- none yet: README.md says how to make one"]
        lines += ["", "All coins of the research, with the times in which they traded:"]
        for symbol, periods in universe().items():
            lives = (
                f"{p.listed:%Y-%m-%d} to {f'{p.delisted:%Y-%m-%d} (delisted)' if p.delisted else 'today'}"  # noqa: E501
                for p in periods
            )
            lines += [f"- {symbol}: {', '.join(lives)}"]
        lines += ["", "The engine can't trade delisted coins yet (D-026). Leave them out of the"]
        lines += ["pairs; a verdict without them says that it is not final."]
        return "\n".join(lines)

    @server.tool()
    def strategy_language() -> str:
        """The full description of the strategy language, with examples."""
        return (ROOT / "docs" / "spec" / "dsl.md").read_text("utf-8")

    @server.tool()
    def compile_strategy(source: str) -> str:
        """Check a strategy text. Returns its hash and tunable values, or the first mistake with
        its line and column. Runs nothing, so it is not a trial."""
        strategy = _parsed(source)
        build.mkdir(parents=True, exist_ok=True)
        write(strategy, build)
        tunable = [
            f"- {name}: {tree[1]} to {tree[2]}, default {tree[3]}"
            for name, tree in strategy.lets
            if isinstance(tree, tuple) and tree[0] == "??"
        ]
        return "\n".join(
            [
                f"OK: {strategy.name}, {strategy.timeframe} candles, hash {strategy.hash()}",
                "Tunable values:",
                *(tunable or ["- none, so there can be no verdict: use ??(low..high, default x)"]),
            ]
        )

    @server.tool()
    def start_backtest(
        source: str,
        snapshot_name: str,
        pairs: list[str],
        first_day: str,
        last_day: str,
        stake_amount: float = 1000,
        wallet: float = 10000,
        max_open_trades: int = 3,
    ) -> str:
        """Backtest a strategy text with its default values over these days (2024-01-31), after
        the bias checks. Counts as one trial. Returns a job for get_result."""
        run, tiers = tools()
        money = Config(Path(), (), "", max_open_trades, stake_amount, wallet)
        strategy, path, config, days = prepared(
            source, snapshot_name, pairs, first_day, last_day, money
        )

        def work(job: Job) -> str:
            gate(run, path, config, days, job)
            job.progress = "backtest at normal and at double fees"
            normal, double = (
                after_costs(r, strategy, config, days, tiers)
                for r in run.run(path, config, days, registry)
            )
            flagged = f"{score(normal[0]):.2%}" if normal[0] else "no trades"
            return "\n".join(
                [
                    f"Backtest of {class_name(strategy)} on {', '.join(pairs)}, {first_day} to "
                    f"{last_day}",
                    "",
                    *cost_table(cost_stress(normal, double)),
                    "",
                    f"Trades that would have ended another way at real costs: {flagged}",
                    counted(config),
                ]
            )

        return start(f"backtest of {strategy.name}", work)

    @server.tool()
    def start_hyperopt(
        source: str,
        snapshot_name: str,
        pairs: list[str],
        first_day: str,
        last_day: str,
        epochs: int = 50,
        seed: int = 1,
        stake_amount: float = 1000,
        wallet: float = 10000,
        max_open_trades: int = 3,
    ) -> str:
        """Try combinations of the tunable values over these days, after the bias checks. Every
        combination counts as a trial. Returns a job for get_result."""
        run, tiers = tools()
        money = Config(Path(), (), "", max_open_trades, stake_amount, wallet)
        strategy, path, config, days = prepared(
            source, snapshot_name, pairs, first_day, last_day, money
        )
        if epochs < 1 or seed < 1:
            raise ToolError("epochs and seed must be at least 1")
        if days.end - days.start < MIN_DAYS * DAY:
            raise ToolError(f"to compare combinations it takes {MIN_DAYS} days or more")

        def work(job: Job) -> str:
            gate(run, path, config, days, job)
            found: list[tuple[float, Mapping[str, float], int]] = []
            job.progress = f"0 of {epochs} combinations"
            for e in run.hyperopt(path, config, days, registry, epochs, seed):
                trades, daily = after_costs(e.result, strategy, config, days, tiers)
                found.append((sharpe(daily) * 365**0.5, e.params, len(trades)))
                job.progress = f"{len(found)} of {epochs} combinations"
            best = sorted(found, key=lambda f: -f[0])[:SHOWN]
            return "\n".join(
                [
                    f"Hyperopt of {class_name(strategy)} on {', '.join(pairs)}, {first_day} to "
                    f"{last_day}: {len(found)} combinations. The best after real costs:",
                    "",
                    "| Values | Trades | Sharpe ratio per year |",
                    "|---|---|---|",
                    *(
                        f"| {', '.join(f'{k[2:]} = {v:g}' for k, v in params.items())} "
                        f"| {trades:,} | {ratio:.2f} |"
                        for ratio, params, trades in best
                    ),
                    "",
                    "The best of many always looks good on the days it was picked on.",
                    counted(config),
                ]
            )

        return start(f"hyperopt of {strategy.name}", work)

    @server.tool()
    def start_verdict(
        source: str,
        snapshot_name: str,
        pairs: list[str],
        epochs: int = 100,
        seed: int = 1,
        stake_amount: float = 1000,
        wallet: float = 10000,
        max_open_trades: int = 3,
    ) -> str:
        """Judge an idea on all days of a snapshot: PASS or FAIL. It is tuned on 365 days, tested on
        the next 90, and so on. Takes hours on real data and adds all its runs to the trial count,
        so decide on everything before you start. Returns a job for get_result."""
        run, tiers = tools()
        strategy = _parsed(source)
        config = Config(
            *(snapshot(snapshot_name), tuple(pairs), strategy.timeframe),
            *(max_open_trades, stake_amount, wallet),
        )

        def work(job: Job) -> str:
            def say(line: str) -> None:
                job.progress = line

            v = verdict(strategy, run, config, epochs, seed, tiers, registry, build, say=say)
            path = save(v, home / "reports" / "verdicts")
            return f"{report(v)}\nSaved as {path.relative_to(home).as_posix()}"

        return start(f"verdict on {strategy.name}", work)

    @server.tool()
    def get_result(job: int) -> str:
        """The result of a job, or how far it is. Waits a little while if it is still running."""
        if not 1 <= job <= len(jobs):
            raise ToolError(
                f"there is no job {job} since this server started; finished verdicts are in "
                "reports/verdicts"
            )
        found = jobs[job - 1]
        found.done.wait(WAIT)
        if not found.done.is_set():
            return f"Job {job} is still running ({found.what}): {found.progress}"
        if found.error:
            raise ToolError(f"job {job} ({found.what}) failed. {found.error}")
        return found.result

    return server


def _parsed(source: str) -> Strategy:
    try:
        return parse(source)
    except ValueError as e:
        raise ToolError(f"this strategy can't be used: {e}") from e


def _snapshots(home: Path) -> dict[str, dict[str, dict[str, str]]]:
    """The records of all frozen snapshots, newest first."""
    files = sorted(
        (home / "data" / "snapshots").glob("*.json"), key=lambda p: p.stat().st_mtime, reverse=True
    )
    return {f.stem: json.loads(f.read_text("utf-8")) for f in files}


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description="Valain's MCP server, over standard input and output.")
    ap.add_argument("--home", type=Path, default=ROOT, help="project folder, for made-up data")
    # MCP clients pass on few variables, and without this one Docker can't find `docker compose`.
    if sys.platform == "win32":
        os.environ.setdefault("PROGRAMFILES", f"{os.environ['SYSTEMDRIVE']}\\Program Files")
    create(ap.parse_args().home.resolve()).run()
