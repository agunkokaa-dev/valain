"""The verdict (P7.4, P7.8): one idea in, PASS, NOT PROVEN or FAIL out, with all that is needed to
check it (Rule I5). On real data it is only PRACTICE unless the exam is opened (P7.9).

It tunes the strategy on each training window, trades each test window once with what was found,
and judges the joined test days after real costs. Rules and limits: docs/spec/verdict-rule.md §4.
"""

import hashlib
import json
import math
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import asdict, dataclass, replace
from datetime import UTC, datetime, timedelta
from itertools import zip_longest
from pathlib import Path
from statistics import variance

from valain.costs.data import read
from valain.costs.equity import equity
from valain.costs.fragility import LIQUIDATED, Repriced, reprice, score
from valain.costs.funding import real_funding
from valain.costs.impact import market_impact
from valain.data_guard.audit import gaps
from valain.data_guard.holdout import EXAM_START, HOLDOUT_START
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
from valain.registry.exams import count_exams
from valain.registry.trials import GENESIS, Registry
from valain.validation import honest, page
from valain.validation.dsr import (
    MIN_DAYS,
    count_trials,
    daily_changes,
    deflated_sharpe,
    sharpe,
    track,
)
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

REAL_COSTS = "After real costs"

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
class Paid:
    """One trade of the tests at normal fees, and what became of its result. All in USDT.

    before - fees + funding - impact + liquidation is its profit after real costs.
    """

    window: int  # counted from 1
    trade: Repriced
    before: float  # any costs
    fees: float
    funding: float  # received > 0, paid < 0
    impact: float
    liquidation: float  # what the liquidation changed; 0 for all others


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
    practice: bool  # real data, practice days only: never a PASS either (D-033)
    exam: int | None  # its number among all exams, if it used the exam days of real data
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
    changes: tuple[Sequence[float], Sequence[float]]  # each tested day: at normal, at double fees
    trades: tuple[Paid, ...]
    tries: Mapping[str, Sequence[float]]  # each tested day of the random configurations
    coins: Mapping[str, Mapping[str, object]]  # first and last day, and gaps, of their data
    honest: Mapping[str, object]  # next to holding the coins, and the risk: no check uses it (P9.5)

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
        return not self.practice and self._judged()[0] == "PASS"

    @property
    def final(self) -> bool:
        """Nothing on real data is, until the human has accepted a rule for exams (D-033)."""
        return not self.real and not self.missing

    def decision(self) -> tuple[str, str]:
        """The answer, and a sentence that says which check decided (D-031)."""
        answer, why = self._judged()
        because = {
            "PASS": f"This is a PASS because {why}.",
            "NOT PROVEN": f"This is NOT PROVEN because of {why}.",
            "FAIL": f"This is a FAIL because {why}.",
        }
        if not self.practice:
            return answer, because[answer]
        there = {
            "PASS": f"{why}",
            "NOT PROVEN": f"it missed {why}",
            "FAIL": f"it fails because {why}",
        }
        return "PRACTICE", (
            f"This is PRACTICE because only days up to {_day(EXAM_START - DAY)} were used. "
            f"On these days {there[answer]}."
        )

    def _judged(self) -> tuple[str, str]:
        """What the checks say, and why, whatever the days were."""
        if self.real and all(ok for *_, ok in self.checks()):
            return "PASS", "every check was met"
        dsr, pbo, flagged, gates, _ = self.checks()
        earned = self.costs[REAL_COSTS].profit
        loss = f"the test days made no money after real costs ({earned:,.2f} USDT)"
        why = []
        if self.problems and not self.blocked:
            why = [f"there was a problem ({' '.join(self.problems[0].split())})"]
            if (
                not earned > 0
                and len(self.changes[0]) == (self.tested.end - self.tested.start) // DAY
            ):
                why += [loss]
        elif not gates[-1]:
            why = ["not every strategy file passed the bias gates"]
        else:
            if not flagged[-1]:
                why += [
                    f"{flagged[1]} of the trades were flagged by the cost stress, not {flagged[2]}"
                ]
            if not earned > 0:
                why += [loss]
            if any(score is None or math.isnan(score) for score in (self.dsr, self.pbo)):
                why += ["a score is missing"]
        missed = [c for c in (dsr, pbo) if not c[-1]]
        if not why and not missed:
            why = ["made-up data never gives a PASS (Rule I2), although every check was met"]
        if why:
            return "FAIL", " and ".join(why)
        return "NOT PROVEN", " and ".join(
            f"the {name}, which is {x} and not {need}" for name, x, need, _ in missed
        )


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
    step: Callable[..., object] = lambda event, **facts: None,
    open_exam: bool = False,
    idea: int | None = None,
) -> Verdict:
    """Judge one idea on all days of the snapshot. Takes hours on real data.

    On real data it uses the practice days only, and the result is PRACTICE. open_exam: use the
    exam days too. That is an exam, and it counts for all ideas, also if it crashes (D-033).

    config: which pairs and how much money. epochs: combinations to try in each training.
    build: the folder for generated strategy files. say: gets a line per step, never a result.
    step: gets the name and the facts of each step, results too, for the file of the job (P10.5).
    idea: the number of the saved idea, which every run then has in the registry (P10.3).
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
    if open_exam and not real:
        raise ValueError("made-up data has no exam days: leave open_exam out")
    practice = real and not open_exam
    until = EXAM_START if practice else HOLDOUT_START
    check_config(config)
    tunable = [(f"p_{name}", tree) for name, tree in strategy.lets if tree[0] == "??"]
    if open_exam and not tunable:  # its report would show an exam number that never counts
        raise ValueError("nothing to tune, so there is no exam: use ??(low..high, default x)")
    for end in (1, 2):  # setting them must work, and not only be tried after the first training
        tuned(strategy, {name: float(str(tree[end])) for name, tree in tunable})
    verify_snapshot(config.snapshot)
    logs = log_folder(registry, config.snapshot)
    registered = Registry(logs / "trials.jsonl")
    before = registered.verify()
    tiers = hashlib.sha256(margin_tiers.read_bytes()).hexdigest()
    plan = _plan(config, train, test, until)
    coins = {pair: _coin(config, pair, until) for pair in config.pairs}
    whole = Timerange(plan[0][0].test.start, plan[-1][0].test.end)
    exam = number = None
    if open_exam:
        if whole.end <= EXAM_START:
            raise ValueError("this snapshot has no exam days: leave open_exam out")
        number = count_exams(before, Registry(logs / "bias.jsonl").verify()) + 1
        exam = f"{datetime.now(UTC):%Y%m%dT%H%M%S%fZ}"  # a name of its own in the registry
    if whole.end - whole.start < MIN_DAYS * DAY:
        raise ValueError(f"only {_days(whole)} would be tested, and it takes {MIN_DAYS} days")
    pairs = tuple(p for p in config.pairs if any(p in tested for *_, tested in plan))
    step(
        "plan",
        windows=[{"train": _ends(w.train), "test": _ends(w.test), "pairs": t} for w, _, t in plan],
    )
    build.mkdir(parents=True, exist_ok=True)

    checked: set[Path] = set()
    blocked = ""
    problems: list[str] = []

    def gate(s: Strategy, config: Config, days: Timerange) -> Path:
        nonlocal blocked
        path = write(s, build)
        if path not in checked:
            blocked = "one could not be checked"
            if findings := engine.check_bias(path, config, days, registry, exam, idea):
                blocked = "one is blocked"
                raise ValueError(f"the bias gates block {path.stem}: {'; '.join(findings)}")
            blocked = ""
            checked.add(path)
        return path

    def price(result: Result, config: Config, days: Timerange) -> Priced:
        return after_costs(result, strategy, config, days, margin_tiers)

    def tell(event: str, text: str, **facts: object) -> None:
        say(text)
        step(event, text=text, **facts)

    def tried(params: Mapping[str, float], priced: Priced) -> float:
        """The daily Sharpe ratio of a combination."""
        trades, daily = priced
        found, profit = sharpe(daily), math.fsum(t.profit for t in trades)
        yearly = found * math.sqrt(365)
        step("try", params=dict(params), trades=len(trades), profit=profit, sharpe=yearly)
        return found

    steps: list[Step] = []
    paid: list[Paid] = []
    trades: dict[bool, list[Repriced]] = {False: [], True: []}  # at normal and at double fees
    changes: dict[bool, list[float]] = {False: [], True: []}
    tries: dict[str, list[float]] = {}
    try:
        if not tunable:
            raise ValueError("nothing to tune, so there is no PBO: use ??(low..high, default x)")
        first = replace(config, pairs=plan[0][1])
        untuned = gate(strategy, first, plan[0][0].train)
        for n, (window, known, tested) in enumerate(plan, 1):
            here = f"window {n} of {len(plan)}"
            upto = _day(window.train.end - DAY)
            tell("train", f"{here}: training until {upto}", window=n, of=len(plan), tries=epochs)
            old, new = replace(config, pairs=known), replace(config, pairs=tested)
            found = [
                (tried(e.params, price(e.result, old, window.train)), e.params)
                for e in engine.hyperopt(
                    untuned, old, window.train, registry, epochs, seed, exam, idea
                )
            ]
            params = max(found, key=lambda f: f[0])[1]  # the first one, if several are equal
            best = tuned(strategy, params)
            path = gate(best, old, window.train)
            upto = _day(window.test.end - DAY)
            tell("test", f"{here}: test until {upto}", window=n, params=dict(params))
            runs = engine.run(path, new, window.test, registry, exam, idea)
            for double, result in enumerate(runs):
                priced, daily = price(result, new, window.test)
                trades[bool(double)] += priced
                changes[bool(double)] += daily
                if not double:
                    profit = math.fsum(t.profit for t in priced)
                    s = Step(window, tested, params, best.hash(), len(priced), profit)
                    steps.append(s)
                    paid += _paid(n, priced, new)
                    step("tested", window=n, trades=s.trades, profit=profit, days=daily)
        text = f"{CONFIGURATIONS} random configurations over all tested days"
        tell("configurations", text, tries=CONFIGURATIONS)
        everything = replace(config, pairs=pairs)
        for e in engine.hyperopt(
            untuned, everything, whole, registry, CONFIGURATIONS, seed, exam, idea
        ):
            priced, daily = price(e.result, everything, whole)
            tries[_json(e.params)] = daily
            tried(e.params, (priced, daily))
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
        practice=practice,
        exam=number,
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
            **({"days": "practice" if practice else "practice and exam"} if real else {}),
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
        changes=(changes[False], changes[True]),
        trades=tuple(paid),
        tries=tries,
        coins=coins,
        honest=honest.numbers(
            *(strategy, config, _traded(steps), trades[False], changes[False], changes[True]),
            exam=number is not None,
        ),
    )


def _traded(steps: Iterable[Step]) -> dict[str, Timerange]:
    """From when to when each pair was part of the tests."""
    days: dict[str, Timerange] = {}
    for step in steps:
        for pair in step.pairs:
            first = days.get(pair, step.window.test)
            days[pair] = Timerange(first.start, step.window.test.end)
    return days


def _paid(window: int, trades: Sequence[Repriced], config: Config) -> list[Paid]:
    """reprice() only gives the profit after all costs, so its parts are worked out again here."""
    original = [r.trade for r in trades]
    funding, impacts = real_funding(original, config), market_impact(original, config)
    found = []
    for r, t, received, i in zip(trades, original, funding, impacts, strict=True):
        fees = t.amount * (t.open_price * t.fee_open + t.close_price * t.fee_close)
        before = t.profit - t.funding + fees
        kept = before - fees + received - i.cost
        dead = r.profit - kept if r.change == LIQUIDATED else 0.0
        found.append(Paid(window, r, before, fees, received, i.cost, dead))
    return found


def _coin(config: Config, pair: str, until: datetime) -> dict[str, object]:
    """What there is of a coin before `until`, and the candles that are missing in between."""
    holes = {}
    for kind in ("1m-futures", "5m-futures", "1h-futures", "1h-mark"):
        times = read(config, pair, kind, [])["time"]
        times = times.filter(times < int(until.timestamp() * 1000))
        found = gaps(times, STEP[kind.split("-")[0]])
        holes[kind] = [{"from": _time(a), "to": _time(b), "candles": n} for a, b, n in found]
        if kind == f"{config.timeframe}-futures":
            days = {"first": _time(int(times[0])), "last": _time(int(times[-1]))}
    return {**days, "gaps": holes}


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
        REAL_COSTS: line((t.profit for t in normal[0]), normal[1]),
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


def needed(config: Config, epochs: int, open_exam: bool = False) -> int:
    """The most trials that a verdict can add to the registry. Freqtrade never tries a combination
    twice in one search, so rules with few possible values add less."""
    practice = is_real(config.snapshot) and not open_exam
    plan = _plan(config, TRAIN, TEST, EXAM_START if practice else HOLDOUT_START)
    return len(plan) * (epochs + 1) + CONFIGURATIONS


def _plan(
    config: Config, train: timedelta, test: timedelta, until: datetime
) -> list[tuple[Window, tuple[str, ...], tuple[str, ...]]]:
    """The windows over all days before `until`, each with the pairs to train on and to test.

    A pair joins with the first training that it covers from the start, and stays until its data
    ends. A pair that is delisted in a training is part of that training, but not of its test.
    """
    lives = {}
    for pair in config.pairs:
        time = read(config, pair, f"{config.timeframe}-futures", [])["time"]
        lives[pair] = (int(time[0]), int(time[-1]) + STEP[config.timeframe])

    def date(ms: int) -> datetime:
        return datetime.fromtimestamp(ms / 1000, UTC)

    if late := [
        f"{p} (starts {date(a):%Y-%m-%d})" for p, (a, _) in lives.items() if date(a) >= until
    ]:
        raise ValueError(
            f"no practice days for {', '.join(late)}: they end on {until - DAY:%Y-%m-%d} (D-033). "
            "Leave it out"
        )
    start = date(-(-min(a for a, _ in lives.values()) // DAY_MS) * DAY_MS)
    end = min(date(max(b for _, b in lives.values()) // DAY_MS * DAY_MS), until)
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


PRACTISED = (
    "An idea may be changed on practice days as often as one likes, until it fits them. So a good "
    "result here proves nothing, can't be a PASS and is no reason to trade (D-033)."
)
NO_RULE = (
    "The practice days in it may have been fitted, and no rule that judges the exam days alone has "
    "been accepted yet (D-033)."
)
NOT_PROVEN = (
    "The test days earned money after real costs, but the evidence isn't enough to rule out luck. "
    "It is no PASS and no reason to trade."
)


def report(v: Verdict) -> str:
    """Everything that Rule I5 asks for, as Markdown."""

    def number(x: float | None) -> str:
        return "not calculated" if x is None else f"{x:.3g}"

    answer, why = v.decision()
    final = "" if v.final or v.practice else " (not final)"
    lines = [f"# Verdict on {v.strategy.name}: {answer}{final}", ""]
    lines += [why + (f" {NOT_PROVEN}" if answer == "NOT PROVEN" else ""), ""]
    if not v.real:
        lines += [
            "**A test run on made-up data. It says nothing about the strategy** (Rule I2).",
            "",
        ]
    if v.practice:
        lines += [f"**Practice.** {PRACTISED}", ""]
    if v.exam is not None:
        lines += [
            f"**Exam number {v.exam}.** All ideas together took {v.exam - 1:,} before this one, "
            "crashed ones included. It was allowed to use the exam days: "
            f"{_day(EXAM_START)} to {_day(HOLDOUT_START - DAY)}.",
            "",
            f"**Not final.** {NO_RULE}",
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
        *([] if v.exam is None else [f"| Exam number | {v.exam}, among the exams of all ideas |"]),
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


def trade_row(t: Paid) -> dict[str, object]:
    """As in the saved results."""
    r, o = t.trade, t.trade.trade
    return {
        "window": t.window,
        "pair": o.pair,
        "side": "short" if o.is_short else "long",
        "opened": _time(o.open_time),
        "closed": _time(r.closed),
        "amount": o.amount,
        "open_price": o.open_price,
        "close_price": o.close_price,
        "engine_profit": o.profit,
        "before_costs": t.before,
        "fees": t.fees,
        "funding": t.funding,
        "impact": t.impact,
        "liquidation": t.liquidation,
        "profit": r.profit,
        "flag": r.change,
    }


def day_rows(
    start: datetime, normal: Sequence[float], double: Sequence[float]
) -> list[dict[str, object]]:
    """What each day changed, at normal and at double fees. The second run can break off earlier."""
    return [
        {"day": _day(start + i * DAY), "normal": a, "double": b}
        for i, (a, b) in enumerate(zip_longest(normal, double))
    ]


def results(v: Verdict) -> dict[str, object]:
    """Everything behind the report, so that it can be worked out again: verdict-rule.md §4."""

    answer, why = v.decision()
    return {
        "format": 2,  # since D-033 "final" is never true on real data
        "strategy": {"name": v.strategy.name, "source": v.strategy.source},
        "made_up": not v.real,
        "practice": v.practice,
        "exam": v.exam,
        "answer": answer,
        "reason": why,
        "final": v.final,
        "checks": [
            {"name": name, "result": result, "needed": needed, "met": met}
            for name, result, needed, met in v.checks()
        ],
        "scores": {"dsr": v.dsr, "pbo": v.pbo, "flagged": v.flagged},
        "limits": {"dsr": MIN_DSR, "pbo": MAX_PBO, "flagged": MAX_FLAGGED},
        "problems": list(v.problems),
        "hashes": {
            "snapshot": v.snapshot,
            "strategy": v.strategy.hash(),
            "config": v.config_hash,
            "margin_table": v.margin_tiers,
            "registry_head": v.registry_head,
        },
        "engine": v.engine,  # its version, and the hashes of its image and data files
        "settings": dict(v.settings),
        "trials": {
            "counted": v.trials,
            "before": v.earlier[0],
            "first": v.earlier[1],
            "variance_measured": v.measured,
            "variance_luck": _luck(v.tested),
            "variance_used": v.variance,
        },
        "costs": [{"name": name, **asdict(c)} for name, c in v.costs.items()],
        "windows": [
            {
                "train": [_day(s.window.train.start), _day(s.window.train.end - DAY)],
                "test": [_day(s.window.test.start), _day(s.window.test.end - DAY)],
                "pairs": list(s.pairs),
                "params": dict(s.params),
                "strategy": s.dsl_hash,
                "trades": s.trades,
                "profit": s.profit,
            }
            for s in v.steps
        ],
        "tested": [_day(v.tested.start), _day(v.tested.end - DAY)],
        "days": day_rows(v.tested.start, *v.changes),
        "trades": [trade_row(t) for t in v.trades],
        "configurations": [
            {"params": json.loads(k), "profit": math.fsum(t), "days": list(t)}
            for k, t in v.tries.items()
        ],
        "coins": dict(v.coins),
        "missing": {s: _ended(s) for s in v.missing},
        "honest": dict(v.honest),
    }


def save(v: Verdict, folder: Path) -> Path:
    """Write the report under a new name, with its results as JSON and as a page beside it.

    Returns the path of the report.
    """
    folder.mkdir(parents=True, exist_ok=True)
    name = f"{v.strategy.name}-{v.strategy.hash()[:12]}-{v.config_hash[:8]}"
    path = folder / f"{name}-{datetime.now(UTC):%Y%m%dT%H%M%SZ}.md"
    text = report(v)
    with path.open("x", encoding="utf-8", newline="\n") as f:  # never over an older one
        f.write(text)
    found = _json(results(v))
    with path.with_suffix(".json").open("x", encoding="utf-8", newline="\n") as f:
        f.write(found + "\n")
    page.write(json.loads(found), path.with_suffix(".html"))
    return path


def _time(t: datetime | int) -> str:
    """Minutes are enough: everything happens at the open of a candle."""
    at = t if isinstance(t, datetime) else datetime.fromtimestamp(t / 1000, UTC)
    return f"{at:%Y-%m-%dT%H:%MZ}"


def _day(t: datetime) -> str:
    return f"{t:%Y-%m-%d}"


def _ends(t: Timerange) -> list[str]:
    """The first and the last day."""
    return [_day(t.start), _day(t.end - DAY)]


def _days(t: Timerange) -> str:
    return f"{_day(t.start)} to {_day(t.end - DAY)}"


def _life(symbol: str) -> str:
    end = _ended(symbol)
    return f"{symbol} (delisted {end})" if end else symbol


def _ended(symbol: str) -> str | None:
    end = universe()[symbol][-1].delisted
    return _day(end) if end else None
