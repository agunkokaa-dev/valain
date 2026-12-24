"""The verdict (P7.4): one idea in, PASS or FAIL out, with all that is needed to check it (Rule I5).

It tunes the strategy on each training window, trades each test window once with what was found,
and judges the joined test days after real costs. Rules and limits: docs/spec/verdict-rule.md §4.
"""

import hashlib
import json
import math
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass, replace
from datetime import UTC, datetime, timedelta
from pathlib import Path
from statistics import variance

from valain.costs.data import read
from valain.costs.equity import equity
from valain.costs.fragility import Repriced, reprice, score
from valain.data_guard.holdout import HOLDOUT_START
from valain.data_guard.quality import DAY as DAY_MS
from valain.data_guard.quality import STEP
from valain.data_guard.snapshot import verify_snapshot
from valain.data_guard.universe import universe
from valain.dsl.codegen import tuned, write
from valain.dsl.parser import Strategy
from valain.engine.base import (
    Config,
    Engine,
    Result,
    Timerange,
    check_config,
    is_real,
    log_folder,
)
from valain.registry.trials import GENESIS, Registry
from valain.validation.dsr import MIN_DAYS, count_trials, daily_changes, deflated_sharpe, track
from valain.validation.pbo import pbo
from valain.validation.walk_forward import DAY, Window, windows

# Changing any of these needs a decision by the human (Rule I7).
MIN_DSR = 0.95  # D-005
MAX_PBO = 0.05  # D-005
MAX_FLAGGED = 0.05  # D-021
TRAIN, TEST = 365 * DAY, 90 * DAY  # D-023
# For the PBO (D-027). An engine must draw this many at random before it learns from results.
CONFIGURATIONS = 30
EPOCHS, SEED = 100, 1  # on real data, or a search for a lucky seed would stay hidden (D-028)
MIN_EARNED = 10


Priced = tuple[Sequence[Repriced], list[float]]  # trades after real costs, and daily changes


@dataclass(frozen=True)
class Step:
    """One window of the walk-forward."""

    window: Window
    pairs: tuple[str, ...]  # traded in the test
    params: Mapping[str, float]  # found in the training
    dsl_hash: str  # of the strategy with these values
    trades: int
    profit: float  # USDT, after real costs


@dataclass(frozen=True)
class Costs:
    """All tests together, under one kind of costs."""

    trades: int
    profit: float  # USDT
    sharpe: float | None  # per year


@dataclass(frozen=True)
class Verdict:
    strategy: Strategy
    real: bool  # made-up data never gives a PASS (Rule I2)
    snapshot: str
    engine: str
    margin_tiers: str  # sha256
    settings: Mapping[str, object]  # all that the config hash covers
    tested: Timerange
    missing: tuple[str, ...]  # pairs that traded in these days but couldn't be tested
    checked: int  # files that passed the bias gates
    blocked: str  # what happened to one that didn't, or empty
    problems: tuple[str, ...]  # why something couldn't be calculated
    steps: tuple[Step, ...]
    costs: Mapping[str, Costs]
    tried: int  # random configurations
    earned: int  # those with a profit
    measured: float | None  # variance between the configurations' daily Sharpe ratios
    variance: float | None  # the one used for the DSR: no less than pure luck gives (D-024)
    earlier: tuple[int, str]  # runs in the registry before this verdict, and since when
    trials: int  # every run in the registry, this verdict's included
    registry_head: str
    dsr: float | None
    pbo: float | None
    flagged: float | None  # share of the trades

    @property
    def config_hash(self) -> str:
        return hashlib.sha256(_json(self.settings).encode("utf-8")).hexdigest()

    def checks(self) -> list[tuple[str, str, str, bool]]:
        """Name, result, what PASS needs, and whether it is met. What is missing is not met."""

        def text(value: float | None, form: str) -> str:
            return "could not be calculated" if value is None else format(value, form)

        return [
            (
                "Deflated Sharpe Ratio (DSR)",
                text(self.dsr, ".6f"),
                f"{MIN_DSR} or more",
                self.dsr is not None and self.dsr >= MIN_DSR,
            ),
            (
                "Probability of overfitting (PBO)",
                text(self.pbo, ".6f"),
                f"{MAX_PBO} or less",
                self.pbo is not None and self.pbo <= MAX_PBO,
            ),
            (
                "Trades flagged by the cost stress",
                text(self.flagged, ".4%"),
                f"{MAX_FLAGGED:.0%} or less",
                self.flagged is not None and self.flagged <= MAX_FLAGGED,
            ),
            (
                "Bias gates",
                f"{self.checked} files passed" + (f", {self.blocked}" if self.blocked else ""),
                "every file that ran",
                self.checked > 0 and not self.blocked,
            ),
            (
                "Nothing went wrong",
                f"{len(self.problems)} found, see below" if self.problems else "no problems",
                "no problems",
                not self.problems,
            ),
        ]

    @property
    def passed(self) -> bool:
        return self.real and all(ok for *_, ok in self.checks())


def verdict(
    strategy: Strategy,
    engine: Engine,
    config: Config,
    epochs: int,
    seed: int,
    margin_tiers: Path,
    registry: Path,
    build: Path,
    train: timedelta = TRAIN,
    test: timedelta = TEST,
    say: Callable[[str], object] = print,
) -> Verdict:
    """Judge one idea on all days of the snapshot. Takes hours on real data.

    config: which pairs and how much money. epochs: combinations to try in each training.
    build: the folder for generated strategy files. say: gets a line per step, never a result.
    Raises ValueError for input that can't be judged at all, before anything runs. A crash of the
    engine is raised too, and gives no verdict. Everything else that goes wrong is a FAIL.
    """
    # shortcut: a run that is interrupted starts again from the beginning, and its trials stay in
    # the count. Resume from the registry once verdicts take longer than a night.
    real = is_real(config.snapshot)
    if config.timeframe != strategy.timeframe:
        raise ValueError(f"the strategy trades {strategy.timeframe}, not {config.timeframe}")
    if real and (train, test, epochs, seed) != (TRAIN, TEST, EPOCHS, SEED):
        raise ValueError(
            f"on real data every verdict has windows of {TRAIN.days} and {TEST.days} days (D-023), "
            f"{EPOCHS} epochs and seed {SEED} (D-028)"
        )
    if epochs < 1 or seed < 1:
        raise ValueError(f"epochs and seed must be at least 1, not {epochs} and {seed}")
    check_config(config)
    tunable = [(f"p_{name}", tree) for name, tree in strategy.lets if tree[0] == "??"]
    for end in (1, 2):  # setting them must work, and not only be tried after the first training
        tuned(strategy, {name: float(str(tree[end])) for name, tree in tunable})
    verify_snapshot(config.snapshot)
    registered = Registry(log_folder(registry, config.snapshot) / "trials.jsonl")
    before = registered.verify()
    tiers = hashlib.sha256(margin_tiers.read_bytes()).hexdigest()
    plan = _plan(config, train, test)
    whole = Timerange(plan[0][0].test.start, plan[-1][0].test.end)
    if whole.end - whole.start < MIN_DAYS * DAY:
        raise ValueError(f"only {_days(whole)} would be tested, and it takes {MIN_DAYS} days")
    pairs = tuple(p for p in config.pairs if any(p in tested for *_, tested in plan))
    build.mkdir(parents=True, exist_ok=True)

    checked: set[Path] = set()
    blocked = ""
    problems: list[str] = []

    def gate(s: Strategy, config: Config, days: Timerange) -> Path:
        nonlocal blocked
        path = write(s, build)
        if path not in checked:
            blocked = "one could not be checked"
            if findings := engine.check_bias(path, config, days, registry):
                blocked = "one is blocked"
                raise ValueError(f"the bias gates block {path.stem}: {'; '.join(findings)}")
            blocked = ""
            checked.add(path)
        return path

    def price(result: Result, config: Config, days: Timerange) -> Priced:
        return after_costs(result, strategy, config, days, margin_tiers)

    steps: list[Step] = []
    trades: dict[bool, list[Repriced]] = {False: [], True: []}  # at normal and at double fees
    changes: dict[bool, list[float]] = {False: [], True: []}
    tries: dict[str, list[float]] = {}
    try:
        if not tunable:
            raise ValueError("nothing to tune, so there is no PBO: use ??(low..high, default x)")
        first = replace(config, pairs=plan[0][1])
        idea = gate(strategy, first, plan[0][0].train)
        for n, (window, known, tested) in enumerate(plan, 1):
            say(f"window {n} of {len(plan)}: training until {window.train.end - DAY:%Y-%m-%d}")
            old, new = replace(config, pairs=known), replace(config, pairs=tested)
            found = [
                (sharpe(price(e.result, old, window.train)[1]), e.params)
                for e in engine.hyperopt(idea, old, window.train, registry, epochs, seed)
            ]
            params = max(found, key=lambda f: f[0])[1]  # the first one, if several are equal
            best = tuned(strategy, params)
            path = gate(best, old, window.train)
            say(f"window {n} of {len(plan)}: test until {window.test.end - DAY:%Y-%m-%d}")
            for double, result in enumerate(engine.run(path, new, window.test, registry)):
                priced, daily = price(result, new, window.test)
                trades[bool(double)] += priced
                changes[bool(double)] += daily
                if not double:
                    profit = math.fsum(t.profit for t in priced)
                    step = Step(window, tested, params, best.hash(), len(priced), profit)
                    steps.append(step)
        say(f"{CONFIGURATIONS} random configurations over all tested days")
        everything = replace(config, pairs=pairs)
        for e in engine.hyperopt(idea, everything, whole, registry, CONFIGURATIONS, seed):
            tries[_json(e.params)] = price(e.result, everything, whole)[1]
    except ValueError as e:
        problems.append(str(e))

    log = registered.verify()
    count = count_trials(log)

    def calculated(name: str, f: Callable[[], float]) -> float | None:
        try:
            return f()
        except ValueError as e:
            problems.append(f"{name}: {e}")
            return None

    dsr = odds = flagged = measured = spread = None
    earned = [t for t in tries.values() if math.fsum(t) > 0]
    if not problems:  # half a walk-forward has no score
        measured = calculated(
            "variance of the trials", lambda: variance(map(sharpe, tries.values()))
        )
        if measured is not None:
            v = spread = max(_luck(whole), measured)
            dsr = calculated("DSR", lambda: deflated_sharpe(track(changes[False]), count, v))
        odds = calculated("PBO", lambda: _overfit(earned, len(tries)))
        flagged = calculated("cost stress", lambda: score(trades[False]))

    return Verdict(
        strategy=strategy,
        real=real,
        snapshot=config.snapshot.name,
        engine=engine.name(),
        margin_tiers=tiers,
        settings={
            "pairs": list(config.pairs),
            "timeframe": config.timeframe,
            "max_open_trades": config.max_open_trades,
            "stake_amount": config.stake_amount,
            "wallet": config.wallet,
            "train_days": train.days,
            "test_days": test.days,
            "epochs": epochs,
            "seed": seed,
            "configurations": CONFIGURATIONS,
        },
        tested=whole,
        missing=_missing(pairs, whole) if real else (),
        checked=len(checked),
        blocked=blocked,
        problems=tuple(problems),
        steps=tuple(steps),
        costs=cost_stress((trades[False], changes[False]), (trades[True], changes[True])),
        tried=len(tries),
        earned=len(earned),
        measured=measured,
        variance=spread,
        earlier=(count_trials(before), before[0]["time"][:10] if before else ""),
        trials=count,
        registry_head=log[-1]["hash"] if log else GENESIS,
        dsr=dsr,
        pbo=odds,
        flagged=flagged,
    )


def after_costs(
    result: Result, strategy: Strategy, config: Config, days: Timerange, margin_tiers: Path
) -> Priced:
    """The trades of one result after real costs, and what the account won or lost each day."""
    trades = reprice(result.trades, strategy, config, margin_tiers)
    return trades, daily_changes(equity(trades, config, days))


def cost_stress(normal: Priced, double: Priced) -> dict[str, Costs]:
    """The same trades under three kinds of costs. double: from the run at double fees."""

    def line(profits: Iterable[float], daily: Sequence[float] | None) -> Costs:
        total = list(profits)
        try:
            yearly = None if daily is None else track(daily).sharpe * math.sqrt(365)
        except ValueError:
            yearly = None
        return Costs(len(total), math.fsum(total), yearly)

    return {
        "As the engine reports it": line((t.trade.profit for t in normal[0]), None),
        "After real costs": line((t.profit for t in normal[0]), normal[1]),
        "After real costs, at double fees": line((t.profit for t in double[0]), double[1]),
    }


def cost_table(costs: Mapping[str, Costs]) -> list[str]:
    return [
        "| | Trades | Result (USDT) | Sharpe ratio per year |",
        "|---|---|---|---|",
        *(
            f"| {name} | {c.trades:,} | {c.profit:,.2f} "
            f"| {'not calculated' if c.sharpe is None else f'{c.sharpe:.2f}'} |"
            for name, c in costs.items()
        ),
    ]


def _json(doc: Mapping[str, object]) -> str:
    return json.dumps(doc, sort_keys=True, separators=(",", ":"))


def sharpe(changes: Sequence[float]) -> float:
    """Per day; 0 without a single trade, as in the PBO."""
    return track(changes).sharpe if any(changes) else 0.0


def _luck(days: Timerange) -> float:
    """Variance between daily Sharpe ratios over these days if no trial has any skill."""
    return 1 / ((days.end - days.start) // DAY - 1)


def _overfit(earned: Sequence[Sequence[float]], tried: int) -> float:
    if len(earned) < MIN_EARNED:
        raise ValueError(
            f"only {len(earned)} of {tried} configurations earned anything after real costs, "
            f"and it takes {MIN_EARNED} to compare them"
        )
    return pbo(earned)


def _plan(
    config: Config, train: timedelta, test: timedelta
) -> list[tuple[Window, tuple[str, ...], tuple[str, ...]]]:
    """The windows over all days of the snapshot, each with the pairs to train on and to test.

    A pair joins with the first training that it covers from the start, and stays until its data
    ends. A pair that is delisted in a training is part of that training, but not of its test.
    """
    lives = {}
    for pair in config.pairs:
        time = read(config, pair, f"{config.timeframe}-futures", [])["time"]
        lives[pair] = (int(time[0]), int(time[-1]) + STEP[config.timeframe])

    def date(ms: int) -> datetime:
        return datetime.fromtimestamp(ms / 1000, UTC)

    start = date(-(-min(a for a, _ in lives.values()) // DAY_MS) * DAY_MS)
    end = min(date(max(b for _, b in lives.values()) // DAY_MS * DAY_MS), HOLDOUT_START)
    plan = []
    for window in windows(Timerange(start, end), train, test):
        known = tuple(p for p, (a, b) in lives.items() if date(a) <= window.train.start < date(b))
        tested = tuple(p for p in known if window.test.start < date(lives[p][1]))
        if not tested:
            raise ValueError(f"no pair has data for a training and its test in {window}")
        plan.append((window, known, tested))
    return plan


def _missing(tested: Iterable[str], days: Timerange) -> tuple[str, ...]:
    """The pairs of the universe that traded in these days but aren't among the tested ones."""
    return tuple(
        symbol
        for symbol, lives in universe().items()
        if symbol not in tested
        and any(p.listed < days.end and (p.delisted or days.end) > days.start for p in lives)
    )


def report(v: Verdict) -> str:
    """Everything that Rule I5 asks for, as Markdown."""

    def number(x: float | None) -> str:
        return "not calculated" if x is None else f"{x:.3g}"

    word = "PASS" if v.passed else "FAIL"
    lines = [f"# Verdict on {v.strategy.name}: {word}{' (not final)' if v.missing else ''}", ""]
    if not v.real:
        lines += [
            "**A test run on made-up data. It says nothing about the strategy** (Rule I2).",
            "",
        ]
    if v.missing:
        lines += [
            f"**Not final.** These coins traded in the tested days but are missing here: "
            f"{', '.join(map(_life, v.missing))}. Leaving out coins, above all delisted ones, can "
            "make a result look better than it was (Rule D4, D-026).",
            "",
        ]
    if v.real:
        lines += [
            f"**Hand-picked coins.** The universe is {len(universe())} hand-picked coins "
            f"({', '.join(universe())}), not a fair sample of all Binance perps. So even a verdict "
            'without "not final" can carry selection bias.',
            "",
        ]
    lines += [
        "This judges how honestly the strategy was found, on past data. It says nothing about "
        "what it will earn.",
        "",
        "| Check | Result | Needed for PASS | |",
        "|---|---|---|---|",
        *(f"| {a} | {b} | {c} | {'ok' if ok else '**FAIL**'} |" for a, b, c, ok in v.checks()),
        "",
    ]
    lines += [f"- Problem: {p}" for p in v.problems]
    lines += [""] * bool(v.problems)
    lines += [
        "## Cost stress",
        "",
        "All test windows together:",
        "",
        *cost_table(v.costs),
        "",
        "## Walk-forward",
        "",
        "| Training | Test | Coins | Values found | Trades | Result after real costs (USDT) |",
        "|---|---|---|---|---|---|",
        *(
            f"| {_days(s.window.train)} | {_days(s.window.test)} | {', '.join(s.pairs)} "
            f"| {', '.join(f'{k[2:]} = {x:.10g}' for k, x in s.params.items())} | {s.trades:,} "
            f"| {s.profit:,.2f} |"
            for s in v.steps
        ),
        "",
        "## Record",
        "",
        "| | |",
        "|---|---|",
        f"| Trials counted | {v.trials:,}: every run in the registry, failed ones too |",
        f"| Before this verdict | {v.earlier[0]:,} trials"
        + (f", the first on {v.earlier[1]} |" if v.earlier[1] else ": its registry was empty |"),
        f"| Registry head | `{v.registry_head}` |",
        f"| Variance used for the DSR | {number(v.variance)}: the larger one of the next two |",
        f"| - between the {v.tried} configurations | {number(v.measured)}, daily Sharpe ratios |",
        f"| - from luck alone | {number(_luck(v.tested))}, over the tested days |",
        f"| Configurations that earned | {v.earned} of {v.tried} |",
        f"| Tested days | {_days(v.tested)} |",
        f"| Snapshot | `{v.snapshot}` |",
        f"| DSL hash | `{v.strategy.hash()}` |",
        f"| Config hash | `{v.config_hash}` |",
        f"| Config | `{_json(v.settings)}` |",
        f"| Seed | {v.settings['seed']}, for every search |",
        f"| Engine | {v.engine} |",
        f"| Margin table | `{v.margin_tiers}` |",
        "| Rules | docs/spec/verdict-rule.md §4; limits: D-005, D-021, D-023; how trials are "
        "counted and compared: D-024, D-027, D-028. Which ones the human has accepted: "
        "docs/DECISIONS.md |",
        "",
        "## Strategy",
        "",
        "```",
        v.strategy.source.replace("\r", "").strip(),  # a lone one could end this block
        "```",
    ]
    return "\n".join(lines) + "\n"


def save(v: Verdict, folder: Path) -> Path:
    """Write the report under a new name and return its path."""
    folder.mkdir(parents=True, exist_ok=True)
    name = f"{v.strategy.name}-{v.strategy.hash()[:12]}-{v.config_hash[:8]}"
    path = folder / f"{name}-{datetime.now(UTC):%Y%m%dT%H%M%SZ}.md"
    text = report(v)
    with path.open("x", encoding="utf-8", newline="\n") as f:  # never over an older one
        f.write(text)
    return path


def _days(t: Timerange) -> str:
    return f"{t.start:%Y-%m-%d} to {t.end - DAY:%Y-%m-%d}"


def _life(symbol: str) -> str:
    end = universe()[symbol][-1].delisted
    return f"{symbol} (delisted {end:%Y-%m-%d})" if end else symbol
