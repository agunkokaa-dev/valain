"""What a job does (P10.5): a backtest, a hyperopt or a verdict, from the file of the job.

The MCP server has checked what was asked for. The engine interface checks again what must never
happen: days of an exam or the holdout, and a strategy that didn't come from the compiler.
"""

import math
from collections.abc import Callable, Mapping, Sequence
from contextlib import suppress
from dataclasses import asdict, dataclass
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Any

from valain import engine
from valain.costs.fragility import score
from valain.dsl.codegen import class_name, write
from valain.dsl.parser import Strategy, parse
from valain.engine.base import Config, Engine, Timerange, is_real, log_folder
from valain.jobs import files
from valain.registry.exams import count_exams
from valain.registry.trials import GENESIS, Registry
from valain.validation import practice
from valain.validation.dsr import count_trials, expected_best
from valain.validation.verdict import (
    Costs,
    after_costs,
    cost_stress,
    cost_table,
    report,
    save,
    sharpe,
    verdict,
)
from valain.validation.walk_forward import DAY

SHOWN = 5  # combinations listed after a hyperopt

Done = tuple[str, dict[str, object]]  # the text for the agent, and what the last step says


@dataclass(frozen=True)
class Order:
    """What every job needs."""

    home: Path
    asked: Mapping[str, Any]
    strategy: Strategy
    config: Config
    engine: Engine
    tiers: Path
    build: Path  # for strategy files: another text of the same strategy has the same file name
    step: Callable[..., None]
    safe: Callable[[], None]  # called when only saving is left: a stop would leave half a result

    @property
    def registry(self) -> Path:
        return self.home / "registry"

    @property
    def idea(self) -> int | None:
        idea: int | None = self.asked["idea"]
        return idea

    @property
    def days(self) -> Timerange:
        first, last = (
            datetime.combine(date.fromisoformat(d), datetime.min.time(), UTC)
            for d in self.asked["days"]
        )
        return Timerange(first, last + DAY)


def work(home: Path, number: int, safe: Callable[[], None], tool: Engine | None = None) -> Done:
    """Do the job. safe and tool: see run()."""
    asked = files.load(home, number).asked
    strategy = parse(asked["source"])
    snapshot = home / "data" / "snapshots" / asked["snapshot"]
    money = (asked["max_open_trades"], asked["stake_amount"], asked["wallet"])
    config = Config(snapshot, tuple(asked["pairs"]), strategy.timeframe, *money)
    markets, tiers = listing(home)
    # A table with delisted coins isn't the engine's own, so it is laid over that one (D-026).
    ours = tiers if tiers.name != "margin-tiers.json" else None
    run = tool or engine.default(markets, ours)
    build = home / "build" / "strategies" / f"{datetime.now(UTC):%Y%m%dT%H%M%S%f}"
    build.mkdir(parents=True)

    def step(event: str, **facts: object) -> None:
        # An exam leaves no day, value or result here, only the window it is at (D-034).
        if asked["exam"] is not None:
            if event != "train":
                return
            window = {k: facts[k] for k in ("window", "of")}
            event, facts = "window", {**window, "text": "window {window} of {of}".format(**window)}
        with suppress(OSError, ValueError):  # steps are for looking: none may cost a result
            files.add(home, number, event, **facts)

    order = Order(home, asked, strategy, config, run, tiers, build, step, safe)
    return {"backtest": _backtest, "hyperopt": _hyperopt, "verdict": _verdict}[asked["kind"]](order)


def trials(home: Path, number: int) -> int | None:
    """How many the log of this job holds now, or None if that can't be read."""
    snapshot = home / "data" / "snapshots" / files.load(home, number).asked["snapshot"]
    try:
        log = log_folder(home / "registry", snapshot) / "trials.jsonl"
        return count_trials(Registry(log).verify())
    except OSError, ValueError:  # the job itself will say what is wrong
        return None


def _gate(o: Order, path: Path) -> None:
    o.step("say", text="checking for look-ahead and warm-up bias")
    if findings := o.engine.check_bias(path, o.config, o.days, o.registry, idea=o.idea):
        raise ValueError(f"the bias gates block this strategy: {'; '.join(findings)}")


def _backtest(o: Order) -> Done:
    path = write(o.strategy, o.build)
    _gate(o, path)
    o.step("say", text="backtest at normal and at double fees")
    normal, double = (
        after_costs(r, o.strategy, o.config, o.days, o.tiers)
        for r in o.engine.run(path, o.config, o.days, o.registry, idea=o.idea)
    )
    o.safe()
    costs = cost_stress(normal, double)
    profit = math.fsum(t.profit for t in normal[0])
    o.step("tested", window=1, trades=len(normal[0]), profit=profit, days=normal[1])
    flagged = f"{score(normal[0]):.2%}" if normal[0] else "no trades"
    log = log_folder(o.registry, o.config.snapshot) / "trials.jsonl"
    name = f"{path.stem}-{datetime.now(UTC):%Y%m%dT%H%M%S%fZ}"
    first, last = o.asked["days"]
    facts: dict[str, object] = {"costs": _costs(costs)}
    drawn = _drawn(
        o,
        name,
        lambda: practice.of_backtest(
            o.strategy, o.config, o.days, normal, double, o.engine.name(), o.tiers, log
        ),
        facts,
    )
    return "\n".join(
        [
            f"Backtest of {class_name(o.strategy)}, {first} to {last}.",
            settings(o.config),
            f"Engine: {o.engine.name()}.",
            "",
            *cost_table(costs),
            "",
            f"Trades that would have ended another way at real costs: {flagged}",
            *_idle(o.config, {t.trade.pair for t in normal[0]}),
            drawn,
            counted(o.registry, o.config),
        ]
    ), facts


def _hyperopt(o: Order) -> Done:
    epochs, seed = o.asked["epochs"], o.asked["seed"]
    path = write(o.strategy, o.build)
    _gate(o, path)
    found: list[tuple[float, Mapping[str, float], int]] = []
    traded: set[str] = set()
    end = ""
    o.step("train", window=1, of=1, train=o.asked["days"], tries=epochs, text="searching")
    try:
        for e in o.engine.hyperopt(path, o.config, o.days, o.registry, epochs, seed, idea=o.idea):
            trades, daily = after_costs(e.result, o.strategy, o.config, o.days, o.tiers)
            ratio = sharpe(daily) * math.sqrt(365)
            found.append((ratio, e.params, len(trades)))
            traded |= {t.trade.pair for t in trades}
            profit = math.fsum(t.profit for t in trades)
            o.step("try", params=dict(e.params), trades=len(trades), profit=profit, sharpe=ratio)
    except Exception as e:
        if not found:
            raise
        end = f"**It stopped before the end.** {type(e).__name__}: {e}\n"
    best = sorted(found, key=lambda f: -f[0])[:SHOWN]
    first, last = o.asked["days"]
    return "\n".join(
        [
            f"Hyperopt of {class_name(o.strategy)}, {first} to {last}: "
            f"{len(found)} combinations, {epochs} asked for, seed {seed}.",
            settings(o.config),
            f"Engine: {o.engine.name()}.",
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
            *_idle(o.config, traded),
            counted(o.registry, o.config),
        ]
    ), {}


def _verdict(o: Order) -> Done:
    v = verdict(
        o.strategy,
        o.engine,
        o.config,
        o.asked["epochs"],
        o.asked["seed"],
        o.tiers,
        o.registry,
        o.build,
        say=lambda _: None,
        step=o.step,
        open_exam=o.asked["exam"] is not None,
        idea=o.idea,
    )
    o.safe()
    facts: dict[str, object] = {}
    if v.exam is None:
        facts = {"answer": v.decision()[0], "reason": v.decision()[1], "costs": _costs(v.costs)}
        if v.variance is not None:  # the same line that its DSR was measured against
            luck = expected_best(v.trials, v.variance) * math.sqrt(365)
            facts["luck"] = {"trials": v.trials, "sharpe": luck}
    try:
        path = save(v, o.home / "reports" / "verdicts")
    except Exception as e:  # hours of work: the agent gets it anyway
        return f"{report(v)}\nNot everything could be saved: {e}", facts
    also = "Beside it: a page for the browser (.html) and all daily results (.json)."
    if v.exam is None and v.steps:  # an exam gets no candles: its days stay unseen
        also += f"\n{_drawn(o, path.stem, lambda: practice.of_verdict(v, o.config, path), facts)}"
    return f"{report(v)}\nSaved as {path}\n{also}", facts


def _costs(costs: Mapping[str, Costs]) -> list[dict[str, object]]:
    """As in the saved results."""
    return [{"name": name, **asdict(c)} for name, c in costs.items()]


def _drawn(
    o: Order,
    name: str,
    result: Callable[[], tuple[dict[str, Any], Sequence[practice.Part]]],
    facts: dict[str, object],
) -> str:
    """Save the practice page, and add its name and figures to the facts of the last step. If that
    fails, the agent still gets the result it belongs to."""
    folder = o.home / "reports" / "practice"
    words: list[str] = []
    try:
        doc, parts = result()
        honest = doc["honest"]
        words = honest["words"]
        survival = honest.get("survival")
        facts["honest"] = {
            "fall": honest.get("deepest_fall"),
            "fall_share": honest.get("deepest_fall_share"),
            "worst_fall_share": honest.get("worst_fall_share"),
            # at normal fees, like all the other numbers here
            "survival": survival and {k: v for k, v in survival.items() if k != "double"},
            "holding": honest["holding"].get("profit"),
        }
        path = practice.save(doc, o.config, parts, folder, name)
        facts["saved"] = name
        last = f"Every trade on candles, for the human to open in a browser: {path}"
    except Exception as e:
        last = f"The page with the trades could not be saved: {type(e).__name__}: {e}"
    try:
        practice.overview(folder)
    except Exception as e:
        last += f"\nThe overview of all results is not up to date: {type(e).__name__}: {e}"
    return "\n".join([*words, last])


def listing(home: Path) -> tuple[Path, Path]:
    """The newest market list and margin table; those with delisted coins sort after the others."""
    folder = home / "data" / "markets"
    markets, tiers = (
        sorted(folder.glob("binance-*.json")),
        sorted(folder.glob("margin-tiers*.json")),
    )
    if not markets or not tiers:
        raise ValueError("the market list or margin table is missing: make markets margin-tiers")
    return markets[-1], tiers[-1]


def _idle(config: Config, traded: set[str]) -> list[str]:
    idle = ", ".join(p for p in config.pairs if p not in traded)
    hint = "If that is a surprise, stake_amount may be below the exchange's minimum."
    return [f"No trades in {idle}. {hint}"] if idle else []


def settings(config: Config) -> str:
    made_up = "**Made-up data: this says nothing about the strategy.** "
    return ("" if is_real(config.snapshot) else made_up) + (
        f"Coins: {', '.join(config.pairs)}. Wallet {config.wallet:,.10g} USDT, "
        f"{config.stake_amount:,.10g} USDT per trade, "
        f"at most {config.max_open_trades} open trades. Snapshot {config.snapshot.name}."
    )


def exams(logs: Path) -> int:
    return count_exams(*(Registry(logs / f"{name}.jsonl").verify() for name in ("trials", "bias")))


def counted(registry: Path, config: Config) -> str:
    folder = log_folder(registry, config.snapshot)
    log = Registry(folder / "trials.jsonl").verify()
    taken = (
        f"Exams taken, all ideas together: {exams(folder)}. " if is_real(config.snapshot) else ""
    )
    return (
        f"The registry now holds {count_trials(log):,} trials, and all of them count in every "
        f"later verdict. Only start_verdict gives a verdict. {taken}"
        f"Last hash of the registry: {log[-1]['hash'] if log else GENESIS}"
    )
