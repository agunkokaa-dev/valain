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
import math
import os
import sys
from collections.abc import Callable, Mapping, Sequence
from contextlib import suppress
from dataclasses import dataclass, field
from datetime import UTC, date, datetime
from pathlib import Path
from threading import Event, Lock, Thread
from typing import Any

from mcp.server import MCPServer
from mcp.server.mcpserver.exceptions import ToolError, UnexpectedToolError

from valain import engine
from valain.costs.data import read
from valain.costs.fragility import score
from valain.data_guard.holdout import EXAM_START, HOLDOUT_START
from valain.data_guard.universe import universe
from valain.dsl.codegen import class_name, generate, write
from valain.dsl.parser import Strategy, parse
from valain.engine.base import Config, Engine, Timerange, check_config, is_real, log_folder
from valain.registry.exams import count_exams
from valain.registry.ideas import Ideas, count_tries
from valain.registry.trials import GENESIS, Registry, locked
from valain.validation import practice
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
WAIT = 50.0  # seconds that get_result() waits, so that agents don't ask all the time
SHOWN = 5  # combinations listed after a hyperopt
MAX_EPOCHS = 1000
MAX_NAME = 60  # of a strategy: it becomes a part of file names
_LISTING = "a human has to add the delisted coins to the market list first (make listing)"
_EXAM_DAYS = f"{EXAM_START:%Y-%m-%d} to {HOLDOUT_START - DAY:%Y-%m-%d}"

INSTRUCTIONS = """Valain judges trading ideas for perpetual futures on past data. It answers one \
question: was this result found honestly, or is it luck, bias or missing costs?

The way from an idea to a verdict:
1. list_data: which frozen snapshots and coins there are, and how many exams were taken.
2. strategy_language: how to write an idea down. Python is not accepted.
3. compile_strategy: checks the text.
4. start_verdict: tunes, tests and judges the idea. Takes hours on real data.
5. get_result: how far a job is, and its result.

list_ideas shows the ideas that the human saved while watching the live market, each with its \
reason and the tries counted for it. If a run tries one of them, or a changed version of it, give \
its number as `idea`: otherwise the tries of that idea are missing from its count. Leave it out \
for anything else. Only the human saves ideas.

Real data has two kinds of days. Practice days end on 2023-12-31: improve an idea on them as \
often as you like, with start_backtest, start_hyperopt and start_verdict. A verdict on them is \
titled PRACTICE. It is never a PASS and proves nothing, because an idea can be changed until it \
fits. Exam days are 2024-01-01 to 2025-12-31. Only start_verdict with open_exam=true uses them, \
once an idea is finished. Every exam is counted, for all ideas together and also if it crashes, \
and makes these days worth less. So first ask the human whether to take one. Never change an idea \
because of what an exam showed and call the next result new. No rule for exams is good enough yet, \
so no full verdict is final: an exam can only turn an idea down. The human has decided that no \
exam is taken for now (D-034), so don't suggest one.

start_backtest and a practice verdict also save a page in reports/practice that shows every trade \
on candles. Tell the human its path: seeing the trades often shows what is wrong with an idea. The \
page also compares the idea with simply holding the same coins, and shows the longest losing \
streak, the deepest fall, and the loss if all open stops were hit at once. Always tell the human \
if the idea did worse than holding, and every warning. All of it is for looking only: no check \
uses it, and doing better than holding proves nothing. reports/practice/index.html lists every \
result, newest first. Never rank them or call one the best.

Every backtest and every combination of a hyperopt is written into a registry that is never \
edited, counts as a trial, and makes every later verdict a little stricter, on practice days too.

There are three answers. PASS: every check was met. NOT PROVEN: the test days earned money after \
real costs, but the evidence isn't enough to rule out luck. FAIL: everything else. NOT PROVEN and \
FAIL are normal, finished answers. Report them as they are, with the sentence that says which \
check decided. NOT PROVEN is no PASS and no reason to trade. No result here says that a strategy \
will earn money. Never open the folders data/holdout and data/raw: both hold the days that are \
held back. Never open the files in data/snapshots yourself: they hold the prices of the exam days, \
and looking at them is an exam that nobody counts. The saved results of an exam in \
reports/verdicts hold them too: don't open those while an idea is improved. Never run the engine \
around this server.
"""


@dataclass
class Job:
    what: str
    progress: str = "starting"
    result: str = ""
    error: str = ""
    done: Event = field(default_factory=Event)


class Server(MCPServer):
    async def call_tool(self, name: str, arguments: dict[str, Any], context: Any = None) -> Any:
        """Tell the agent about every mistake. The SDK itself ignores unknown arguments, which can
        cost trials, and hides the reason of unexpected errors."""
        for tool in await self.list_tools():
            known = tool.input_schema.get("properties", {})
            if tool.name == name and (unknown := set(arguments) - set(known)):
                raise ToolError(f"{name} has no argument {sorted(unknown)}, only {sorted(known)}")
        try:
            return await super().call_tool(name, arguments, context)
        except UnexpectedToolError as e:
            cause = e.__cause__ or e
            raise ToolError(f"{name} failed. {type(cause).__name__}: {cause}") from e


def create(home: Path = ROOT, tool: Engine | None = None) -> MCPServer:
    """home: the project folder. tool: the engine, for tests; the pinned one if left out."""
    server = Server("valain", instructions=INSTRUCTIONS)
    registry = home / "registry"
    jobs: list[Job] = []
    one = Lock()
    told: set[object] = set()  # the exams that somebody was warned about

    def start(what: str, config: Config, work: Callable[[Job, Path], str]) -> str:
        """Run it in the background. One at a time: an engine run needs most of the memory.

        work gets a folder of its own for strategy files: another text of the same strategy would
        have the same file name, and replace a file that is in use.
        """
        (home / "build").mkdir(exist_ok=True)
        with one:
            for n, other in enumerate(jobs, 1):
                if not other.done.is_set():
                    raise ToolError(f"job {n} ({other.what}) is still running; one at a time")
            alone = locked(home / "build" / "job.lock", wait=False)
            try:
                alone.__enter__()
            except OSError as e:
                raise ToolError("another Valain server is running a job here; one at a time") from e
            jobs.append(job := Job(what))
            number = len(jobs)

        def run() -> None:
            try:
                build = home / "build" / "strategies" / f"{datetime.now(UTC):%Y%m%dT%H%M%S%f}"
                build.mkdir(parents=True)
                job.result = work(job, build)
            except BaseException as e:  # whatever it is, the agent must hear of it
                job.error = f"{type(e).__name__}: {e}"
                with suppress(Exception):  # the registry itself may be what is broken
                    job.error += f"\n{_counted(registry, config)}"
            finally:
                alone.__exit__(None, None, None)
                job.done.set()

        # shortcut: a job ends when the server does, and its runs stay in the registry. Move jobs
        # into a process of their own if verdicts must outlive the agent's session.
        Thread(target=run, daemon=True).start()
        return f"Job {number} has started: {what}. Ask for it with get_result({number})."

    def prepare(
        source: str, name: str, pairs: Sequence[str], stake: float, wallet: float, most: int
    ) -> tuple[Strategy, Config, Engine, Path]:
        """What every job needs, or a ToolError. Opens no data, so a pair can't lead elsewhere."""
        strategy = _parsed(source)
        if name not in _snapshots(home):
            raise ToolError(f"there is no snapshot {name!r}; list_data shows what there is")
        path = home / "data" / "snapshots" / name
        config = Config(path, tuple(pairs), strategy.timeframe, most, stake, wallet)
        try:
            check_config(config)
            log_folder(registry, path)
        except ValueError as e:
            raise ToolError(str(e)) from e
        markets, tiers = _listing(home)
        if gone := sorted(_not_ready(markets, tiers) & set(pairs)):
            raise ToolError(f"the engine can't trade {gone} yet: {_LISTING}, or leave them out")
        # A table with delisted coins isn't the engine's own, so it is laid over that one (D-026).
        ours = tiers if tiers.name != "margin-tiers.json" else None
        return strategy, config, tool or engine.default(markets, ours), tiers

    def named(idea: int | None) -> str:
        """For the name of a job. ToolError if there is no such idea."""
        if idea is None:
            return ""
        try:
            saved = len(Ideas(registry / "ideas.jsonl").verify())
        except ValueError as e:
            raise ToolError(f"the saved ideas can't be read: {e}") from e
        if not 1 <= idea <= saved:
            raise ToolError(f"there is no idea {idea}; list_ideas shows what there is")
        return f" for idea {idea}"

    def gate(
        run: Engine, path: Path, config: Config, days: Timerange, job: Job, idea: int | None
    ) -> None:
        job.progress = "checking for look-ahead and warm-up bias"
        if findings := run.check_bias(path, config, days, registry, idea=idea):
            raise ValueError(f"the bias gates block this strategy: {'; '.join(findings)}")

    @server.tool()
    def list_data() -> str:
        """The frozen snapshots, their coins and days, and the coins that are missing from them."""
        found = _snapshots(home)
        try:
            exams = str(_exams(registry / "main"))
        except (
            ValueError,
            TypeError,
            KeyError,
        ) as e:  # the coins and days are worth knowing anyway
            exams = f"can't be counted, {e!r}"
        lines = [
            f"Snapshots (times are UTC; days from {HOLDOUT_START:%Y-%m-%d} on are a holdout, off "
            "limits):"
        ]
        for name, record in found.items():
            made_up = " (made-up data, never gives a PASS)" if record.get("made_up") else ""
            lines += [f"- {name}{made_up}"]
            for pair in sorted(record["pairs"]):
                config = Config(home / "data" / "snapshots" / name, (pair,), "1h", 1, 1, 1)
                first, last = _lives(config, pair)
                late = not made_up and first >= EXAM_START.date()
                lines += [f"  - {pair}: {first} to {last}{', no practice days' if late else ''}"]
        if not found:
            lines += ["- none yet: a human runs make data, or anybody make demo for made-up data"]
        lines += [
            "",
            f"In real snapshots the practice days end on {EXAM_START - DAY:%Y-%m-%d}: improve "
            f"ideas on them. {_EXAM_DAYS} are exam days: only start_verdict with open_exam uses "
            "them, and a human decides about each exam. Made-up data has neither.",
            f"Exams taken so far, all ideas together: {exams}.",
            "",
            "All coins of the research, with the times in which they traded:",
        ]
        for symbol, periods in universe().items():
            lives = (
                f"{p.listed:%Y-%m-%d} to "
                + (f"{p.delisted:%Y-%m-%d} (delisted)" if p.delisted else "today")
                for p in periods
            )
            lines += [f"- {symbol}: {', '.join(lives)}"]
        lines += [
            "",
            "Take the delisted coins too: a verdict without them says that it is not final. A "
            "trade that is open when its coin is delisted is settled at the last price.",
        ]
        with suppress(ToolError):  # no market list yet: any run says so
            if gone := sorted(_not_ready(*_listing(home))):
                lines += [f"Not yet for {', '.join(gone)}: {_LISTING}. Leave them out until then."]
        return "\n".join(lines)

    @server.tool()
    def list_ideas() -> str:
        """The ideas that the human saved in the app: number, time (UTC), coin, price, candle length
        and reason, and how many tries the registry counts for each."""
        try:
            ideas = Ideas(registry / "ideas.jsonl").verify()
            real, made_up = (
                count_tries(Registry(registry / log / "trials.jsonl").verify())
                for log in ("main", "dev")
            )
        except ValueError as e:
            raise ToolError(f"a log can't be read: {e}") from e
        lines = []
        for idea in ideas:
            i = idea["body"]
            n = i["number"]
            extra = f", and {made_up[n]:,} on made-up data" if made_up[n] else ""
            reason = i["reason"].replace("\n", "\n   ")
            lines += [
                f"{n}. {i['coin']} at {i['price']:,.10g}, {i['candle']} candles, {idea['time']}. "
                f"Tries: {real[n]:,}{extra}.\n   {reason}"
            ]
        none = "No ideas yet: the human saves them on the Live market page of the app."
        return "\n".join(lines or [none])

    @server.tool()
    def strategy_language() -> str:
        """The full description of the strategy language, with examples."""
        return (ROOT / "docs" / "spec" / "dsl.md").read_text("utf-8")

    @server.tool()
    def compile_strategy(source: str) -> str:
        """Check a strategy text. Returns its hash and tunable values, or the first mistake with
        its line and column. Runs nothing and writes nothing, so it is not a trial."""
        strategy = _parsed(source)
        tunable = [
            f"- {name}: {tree[1]} to {tree[2]}, default {tree[3]}"
            for name, tree in _tunable(strategy).items()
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
        idea: int | None = None,
    ) -> str:
        """Backtest a strategy text with its default values over these days (2023-01-31), after
        the bias checks. Every coin needs data on all these days. On real data only practice days
        are allowed, up to 2023-12-31. Counts as one trial. Saves a page with every trade on
        candles. idea: the number of the saved idea it tries, if any, see list_ideas. Returns a
        job for get_result."""
        strategy, config, run, tiers = prepare(
            source, snapshot_name, pairs, stake_amount, wallet, max_open_trades
        )
        days = _days(first_day, last_day)
        _covered(config, days)
        of = named(idea)

        def work(job: Job, build: Path) -> str:
            path = write(strategy, build)
            gate(run, path, config, days, job, idea)
            job.progress = "backtest at normal and at double fees"
            normal, double = (
                after_costs(r, strategy, config, days, tiers)
                for r in run.run(path, config, days, registry, idea=idea)
            )
            flagged = f"{score(normal[0]):.2%}" if normal[0] else "no trades"
            log = log_folder(registry, config.snapshot) / "trials.jsonl"
            name = f"{path.stem}-{datetime.now(UTC):%Y%m%dT%H%M%S%fZ}"
            return "\n".join(
                [
                    f"Backtest of {class_name(strategy)}, {first_day} to {last_day}.",
                    _settings(config),
                    f"Engine: {run.name()}.",
                    "",
                    *cost_table(cost_stress(normal, double)),
                    "",
                    f"Trades that would have ended another way at real costs: {flagged}",
                    *_idle(config, {t.trade.pair for t in normal[0]}),
                    _drawn(
                        home,
                        name,
                        config,
                        lambda: practice.of_backtest(
                            strategy, config, days, normal, double, run.name(), tiers, log
                        ),
                    ),
                    _counted(registry, config),
                ]
            )

        return start(f"backtest of {strategy.name}{of}", config, work)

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
        idea: int | None = None,
    ) -> str:
        """Try combinations of the tunable values over these days, after the bias checks. Every
        coin needs data on all these days. On real data only practice days are allowed, up to
        2023-12-31. Every combination counts as a trial. idea: the number of the saved idea it
        tries, if any, see list_ideas. Returns a job for get_result."""
        strategy, config, run, tiers = prepare(
            source, snapshot_name, pairs, stake_amount, wallet, max_open_trades
        )
        days = _days(first_day, last_day)
        _searchable(strategy, epochs, seed)
        if days.end - days.start < MIN_DAYS * DAY:
            raise ToolError(f"to compare combinations it takes {MIN_DAYS} days or more")
        _covered(config, days)
        of = named(idea)

        def work(job: Job, build: Path) -> str:
            path = write(strategy, build)
            gate(run, path, config, days, job, idea)
            found: list[tuple[float, Mapping[str, float], int]] = []
            traded: set[str] = set()
            job.progress, end = f"0 of {epochs} combinations", ""
            try:
                for e in run.hyperopt(path, config, days, registry, epochs, seed, idea=idea):
                    trades, daily = after_costs(e.result, strategy, config, days, tiers)
                    found.append((sharpe(daily) * math.sqrt(365), e.params, len(trades)))
                    traded |= {t.trade.pair for t in trades}
                    job.progress = f"{len(found)} of {epochs} combinations"
            except Exception as e:
                if not found:
                    raise
                end = f"**It stopped before the end.** {type(e).__name__}: {e}\n"
            best = sorted(found, key=lambda f: -f[0])[:SHOWN]
            return "\n".join(
                [
                    f"Hyperopt of {class_name(strategy)}, {first_day} to {last_day}: "
                    f"{len(found)} combinations, {epochs} asked for, seed {seed}.",
                    _settings(config),
                    f"Engine: {run.name()}.",
                    f"{end}The best after real costs:",
                    "",
                    "| Values | Trades | Sharpe ratio per year |",
                    "|---|---|---|",
                    *(
                        f"| {', '.join(f'{k[2:]} = {v:.10g}' for k, v in params.items())} "
                        f"| {trades:,} | {ratio:.2f} |"
                        for ratio, params, trades in best
                    ),
                    "",
                    "The best of many always looks good on the days it was picked on.",
                    *_idle(config, traded),
                    _counted(registry, config),
                ]
            )

        return start(f"hyperopt of {strategy.name}{of}", config, work)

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
        open_exam: bool = False,
        idea: int | None = None,
    ) -> str:
        """Judge an idea. It is tuned on 365 days, tested on the next 90, and so on. Takes hours on
        real data and adds all its runs to the trial count. On real data it uses the practice days
        only, up to 2023-12-31, and the result is titled PRACTICE, never PASS. open_exam=true is
        the exam: all days up to 2025-12-31, and the answer is PASS, NOT PROVEN or FAIL. The first
        call with it starts nothing: it says what an exam costs and how many there were. Ask the
        human, then call again with the same arguments. epochs and seed can only be changed on
        made-up data. idea: the number of the saved idea it tries, if any, see list_ideas. Returns
        a job for get_result."""
        strategy, config, run, tiers = prepare(
            source, snapshot_name, pairs, stake_amount, wallet, max_open_trades
        )
        _searchable(strategy, epochs, seed)
        of = named(idea)
        if open_exam:
            if not is_real(config.snapshot):
                raise ToolError("made-up data has no exam days: leave open_exam out")
            taken = _exams(log_folder(registry, config.snapshot))
            exam = (strategy.source, config, epochs, seed, taken, idea)
            if exam not in told:
                told.add(exam)
                return (
                    f"Nothing has started yet. This is an exam: it shows how {strategy.name} does "
                    f"on the exam days, {_EXAM_DAYS}, and nobody can unsee that. All ideas "
                    f"together took {taken} before, crashed ones included, so this is exam number "
                    f"{taken + 1}. It counts as soon as it starts, for every idea, and it can't be "
                    "final, because no rule for exams has been accepted (D-033). The human has "
                    "decided that no exam is taken for now (D-034), so only go on if they ask for "
                    "it. Ask them first. If they agree, call start_verdict again with the same "
                    "arguments."
                )

        def work(job: Job, build: Path) -> str:
            def say(line: str) -> None:
                job.progress = line

            v = verdict(
                strategy,
                run,
                config,
                epochs,
                seed,
                tiers,
                registry,
                build,
                say=say,
                open_exam=open_exam,
                idea=idea,
            )
            try:
                path = save(v, home / "reports" / "verdicts")
            except Exception as e:  # hours of work: the agent gets it anyway
                return f"{report(v)}\nNot everything could be saved: {e}"
            also = "Beside it: a page for the browser (.html) and all daily results (.json)."
            if v.exam is None and v.steps:  # an exam gets no candles: its days stay unseen
                drawn = _drawn(
                    home, path.stem, config, lambda: practice.of_verdict(v, config, path)
                )
                also += f"\n{drawn}"
            return f"{report(v)}\nSaved as {path}\n{also}"

        what = f"exam number {taken + 1}: " if open_exam else ""
        return start(f"{what}verdict on {strategy.name}{of}", config, work)

    @server.tool()
    def get_result(job: int) -> str:
        """The result of a job, or how far it is. Waits up to a minute if it is still running."""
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


def _drawn(
    home: Path,
    name: str,
    config: Config,
    result: Callable[[], tuple[dict[str, Any], list[practice.Part]]],
) -> str:
    """Save the practice page. If that fails, the agent still gets the result it belongs to."""
    words: list[str] = []
    try:
        doc, parts = result()
        words = doc["honest"]["words"]
        path = practice.save(doc, config, parts, home / "reports" / "practice", name)
        last = f"Every trade on candles, for the human to open in a browser: {path}"
    except Exception as e:
        last = f"The page with the trades could not be saved: {type(e).__name__}: {e}"
    try:
        practice.overview(home / "reports" / "practice")
    except Exception as e:
        last += f"\nThe overview of all results is not up to date: {type(e).__name__}: {e}"
    return "\n".join([*words, last])


def _listing(home: Path) -> tuple[Path, Path]:
    """The newest market list and margin table; those with delisted coins sort after the others."""
    folder = home / "data" / "markets"
    markets, tiers = (
        sorted(folder.glob("binance-*.json")),
        sorted(folder.glob("margin-tiers*.json")),
    )
    if not markets or not tiers:
        raise ToolError("the market list or margin table is missing: make markets margin-tiers")
    return markets[-1], tiers[-1]


def _not_ready(markets: Path, tiers: Path) -> set[str]:
    """The delisted coins of the universe that are missing in one of these files."""
    symbols = json.loads(markets.read_text("utf-8")).get("symbols", [])
    listed = {m["symbol"] for m in symbols if m["status"] == "TRADING"}  # Freqtrade skips others
    known = {name.partition("/")[0] + "USDT" for name in json.loads(tiers.read_text("utf-8"))}
    return {p for p, lives in universe().items() if lives[-1].delisted} - (listed & known)


def _parsed(source: str) -> Strategy:
    try:
        source.encode("utf-8")  # or the finished report could not be saved
        strategy = parse(source)
        generate(strategy)  # finds what the text alone doesn't show, such as too long a warm-up
    except ValueError as e:
        raise ToolError(f"this strategy can't be used: {e}") from e
    if len(strategy.name) > MAX_NAME:
        raise ToolError(f"the name of the strategy is longer than {MAX_NAME} letters")
    return strategy


def _tunable(strategy: Strategy) -> dict[str, tuple[Any, ...]]:
    lets = strategy.lets
    return {name: tree for name, tree in lets if isinstance(tree, tuple) and tree[0] == "??"}


def _searchable(strategy: Strategy, epochs: int, seed: int) -> None:
    """Refuse what would fail only after the engine has started, and cost a trial."""
    if not _tunable(strategy):
        raise ToolError("this strategy has nothing to tune: use ??(low..high, default x)")
    if not 1 <= epochs <= MAX_EPOCHS or not 1 <= seed < 2**32:
        raise ToolError(f"epochs must be 1 to {MAX_EPOCHS}, and seed 1 to {2**32 - 1}")


def _days(first: str, last: str) -> Timerange:
    """Both days included. The engine checks this again."""
    try:
        a, b = (datetime.strptime(d, "%Y-%m-%d").replace(tzinfo=UTC) for d in (first, last))
    except ValueError as e:
        raise ToolError(f"dates look like 2024-01-31: {e}") from e
    if b >= HOLDOUT_START:
        raise ToolError(f"days from {HOLDOUT_START:%Y-%m-%d} on are the holdout: off limits")
    if b < a:
        raise ToolError(f"the last day {last} is before the first day {first}")
    return Timerange(a, b + DAY)


def _lives(config: Config, pair: str) -> tuple[date, date]:
    """The first and last day of a coin in the snapshot."""
    hours = read(config, pair, "1h-futures", [])["time"]
    first, last = (datetime.fromtimestamp(hours[i] / 1000, UTC).date() for i in (0, -1))
    return first, last


def _covered(config: Config, days: Timerange) -> None:
    """Freqtrade leaves out a coin without data, and a hyperopt doesn't even say so. The engine
    refuses exam days as well (D-033), but only after the job has started."""
    if is_real(config.snapshot) and days.end > EXAM_START:
        raise ToolError(
            f"{_EXAM_DAYS} are exam days: off limits here. Use practice days, up to "
            f"{EXAM_START - DAY:%Y-%m-%d}. Only start_verdict with open_exam may use the others"
        )
    for pair in config.pairs:
        first, last = _lives(config, pair)
        if days.start.date() < first or (days.end - DAY).date() > last:
            raise ToolError(f"{pair} has data from {first} to {last} only: change days or coins")


def _idle(config: Config, traded: set[str]) -> list[str]:
    idle = ", ".join(p for p in config.pairs if p not in traded)
    hint = "If that is a surprise, stake_amount may be below the exchange's minimum."
    return [f"No trades in {idle}. {hint}"] if idle else []


def _settings(config: Config) -> str:
    made_up = "**Made-up data: this says nothing about the strategy.** "
    return ("" if is_real(config.snapshot) else made_up) + (
        f"Coins: {', '.join(config.pairs)}. Wallet {config.wallet:,.10g} USDT, "
        f"{config.stake_amount:,.10g} USDT per trade, "
        f"at most {config.max_open_trades} open trades. Snapshot {config.snapshot.name}."
    )


def _exams(logs: Path) -> int:
    return count_exams(*(Registry(logs / f"{name}.jsonl").verify() for name in ("trials", "bias")))


def _counted(registry: Path, config: Config) -> str:
    folder = log_folder(registry, config.snapshot)
    log = Registry(folder / "trials.jsonl").verify()
    exams = (
        f"Exams taken, all ideas together: {_exams(folder)}. " if is_real(config.snapshot) else ""
    )
    return (
        f"The registry now holds {count_trials(log):,} trials, and all of them count in every "
        f"later verdict. Only start_verdict gives a verdict. {exams}"
        f"Last hash of the registry: {log[-1]['hash'] if log else GENESIS}"
    )


def _snapshots(home: Path) -> dict[str, dict[str, Any]]:
    """The records of all frozen snapshots, newest first."""
    files = sorted(
        (home / "data" / "snapshots").glob("*.json"), key=lambda p: p.stat().st_mtime, reverse=True
    )
    found = {}
    for f in files:
        try:
            found[f.stem] = dict(json.loads(f.read_text("utf-8")))
            found[f.stem]["pairs"]
        except (ValueError, TypeError, KeyError) as e:
            raise ToolError(f"{f} is not the record of a snapshot: {e!r}") from e
    return found


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description="Valain's MCP server, over standard input and output.")
    ap.add_argument("--home", type=Path, default=ROOT, help="project folder, for made-up data")
    # MCP clients pass on few variables, and without this one Docker can't find `docker compose`.
    if sys.platform == "win32":
        drive = os.environ.get("SYSTEMDRIVE", "C:")
        os.environ.setdefault("PROGRAMFILES", f"{drive}\\Program Files")
    create(ap.parse_args().home.resolve()).run()
