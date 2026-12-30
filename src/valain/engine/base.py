"""Engine interface (P3.1): the only way the rest of the code runs a backtest (Rule F4).

Engine.run() and Engine.hyperopt() hold the rules every engine must obey and log every run and
every epoch in the trial registry (Rules I1, I2). They refuse a strategy that check_bias() has
blocked. On real snapshots it must have passed, and be exactly what the compiler wrote (Rules
I3, I4). An engine implements _run(), _hyperopt() and _check_bias().
Pairs are exchange symbols such as BTCUSDT. Only the 1% that must stay in the wallet comes from
Freqtrade.
"""

import hashlib
import json
import math
from abc import ABC, abstractmethod
from collections.abc import Generator, Iterator, Mapping
from contextlib import closing, suppress
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from itertools import zip_longest
from pathlib import Path
from typing import Any, final

from valain.data_guard.holdout import EXAM_START, HOLDOUT_END, HOLDOUT_START
from valain.data_guard.snapshot import verify_snapshot
from valain.data_guard.universe import universe
from valain.dsl.codegen import is_compiled
from valain.registry.trials import Registry

REAL_SNAPSHOTS = Path(__file__).resolve().parents[3] / "data" / "snapshots"


@dataclass(frozen=True)
class Config:
    snapshot: Path  # data/snapshots/<hash>
    pairs: tuple[str, ...]
    timeframe: str
    max_open_trades: int
    stake_amount: float  # USDT per trade
    wallet: float  # starting balance in USDT


@dataclass(frozen=True)
class Timerange:
    start: datetime  # included, UTC
    end: datetime  # excluded, UTC


@dataclass(frozen=True)
class Trade:
    pair: str
    is_short: bool
    open_time: datetime
    close_time: datetime
    open_price: float
    close_price: float
    amount: float  # in the base coin
    leverage: float
    fee_open: float  # as a fraction of the traded value
    fee_close: float
    funding: float  # USDT over the whole trade: received > 0, paid < 0
    profit: float  # USDT, after fees and funding
    exit_reason: str


@dataclass(frozen=True)
class Result:
    engine: str  # name and version, for the record (Rule I5)
    trades: tuple[Trade, ...]
    metrics: Mapping[str, float]  # as the engine reports them; verdicts use the trades


@dataclass(frozen=True)
class Epoch:
    params: Mapping[str, float]  # the values tried for the strategy's tunable parameters
    result: Result


@dataclass(frozen=True)
class BiasCheck:
    engine: str
    findings: tuple[str, ...]  # each says what is wrong; none if the strategy passes
    metrics: Mapping[str, float]  # what was measured, for the record


def is_real(snapshot: Path) -> bool:
    """Whether it is real data: all that wasn't frozen as made up, wherever it lies (Rule I2)."""
    own = REAL_SNAPSHOTS / f"{snapshot.name}.json"  # knows it better than the record of a copy
    record = own if own.exists() else snapshot.with_name(own.name)
    return not (record.is_file() and _record(record).get("made_up") is True)


def _record(path: Path) -> dict[str, Any]:
    try:
        return dict(json.loads(path.read_text("utf-8")))
    except (OSError, ValueError, TypeError) as e:
        raise ValueError(f"{path} is missing or not the record of a snapshot: {e!r}") from e


def log_folder(registry: Path, snapshot: Path) -> Path:
    """Where runs on this snapshot are logged: trials.jsonl and bias.jsonl (Rules I1, I2).

    Real data has one registry only, or some runs would be missing from the count: the one of the
    project folder that holds the snapshot in data/snapshots/. A copy of one of this project's
    snapshots belongs to this project.
    """
    if not is_real(snapshot):
        return registry / "dev"
    own = (REAL_SNAPSHOTS / f"{snapshot.name}.json").exists()  # its record, also if it was moved
    # Links are followed: a worktree with a linked data folder has no registry of its own.
    place = (REAL_SNAPSHOTS / snapshot.name if own else snapshot).resolve()
    if place.parent.parts[-2:] != ("data", "snapshots"):
        raise ValueError(f"{snapshot} is not in the data/snapshots folder of a project")
    home = place.parents[2]
    if registry.resolve() != (home / "registry").resolve():
        raise ValueError(
            f"runs on this real data are logged in {home / 'registry'}, not elsewhere. If that is "
            "no project folder, a link leads there: move the data back. A new registry would "
            "forget the trials so far"
        )
    return registry / "main"


def check_config(config: Config) -> None:
    """Raise ValueError unless the pairs are in the snapshot's record and the money makes sense.

    Opens no data: a pair becomes a part of a file name, so it must be checked before that.
    """
    known = _record(config.snapshot.with_name(f"{config.snapshot.name}.json")).get("pairs", {})
    if not config.pairs:
        raise ValueError(f"no pairs given: the snapshot has {', '.join(sorted(known))}")
    if unknown := set(config.pairs) - set(known):
        raise ValueError(
            f"pairs {sorted(unknown)} are not in snapshot {config.snapshot.name}, "
            f"which has {', '.join(sorted(known))}"
        )
    if len(set(config.pairs)) < len(config.pairs):
        raise ValueError(f"a pair is given twice: {', '.join(config.pairs)}")
    if config.max_open_trades < 1 or not all(
        0 < money < math.inf for money in (config.stake_amount, config.wallet)
    ):
        raise ValueError(
            "max_open_trades must be at least 1, and stake_amount and wallet more than 0, not "
            f"{config.max_open_trades}, {config.stake_amount} and {config.wallet}"
        )
    if config.stake_amount > config.wallet * 0.99:  # Freqtrade keeps 1% back, and would fail later
        raise ValueError("stake_amount can be at most 99% of the wallet")


def _iso(t: datetime) -> str:
    return t.astimezone(UTC).isoformat().replace("+00:00", "Z")


class Engine(ABC):
    @final
    def run(
        self,
        strategy: Path,
        config: Config,
        timerange: Timerange,
        registry: Path,
        exam: str | None = None,
        idea: int | None = None,
        forward: int | None = None,
    ) -> tuple[Result, Result]:
        """Backtest one strategy file on a verified snapshot. Raises ValueError on any breach.

        Returns the result at the engine's own fees, and that of the same backtest at double fees
        (P5.2). Both are logged as one trial: the second one isn't another attempt.
        registry: the folder with main/ and dev/. Runs on real data are logged in main, those on
        made-up data in dev. Input that is refused before the engine starts is not a trial.
        exam: the name of the exam that this run belongs to. Without one, the exam days of real
        data are refused (D-033).
        idea: the number of the saved idea that it tries, if any (P10.3). Only for the record.
        forward: the number of the forward test that this run belongs to. Only with it, days after
        the holdout are allowed, and then only those, on the snapshot frozen for that test (L.7).
        """
        log, trial = _checked_input(
            "backtest", self._name(), strategy, config, timerange, registry, exam, idea, forward
        )
        number = log.start(trial)
        try:
            result = self._run(strategy, config, timerange, None)
            _check_trades(result, config, timerange)
            double, fee = result, None
            if result.trades:  # without trades there are no fees to double
                fee = 2 * max(max(t.fee_open, t.fee_close) for t in result.trades)
                double = self._run(strategy, config, timerange, fee)
                _check_trades(double, config, timerange)
                _check_fees(double, fee)
        except BaseException as e:  # Ctrl+C too: an aborted run is still a trial
            log.finish(number, "failed", _error(e))
            raise
        log.finish(
            number, "ok", {**_summary(result), "double_fees": {"fee": fee, **_summary(double)}}
        )
        return result, double

    @final
    def hyperopt(
        self,
        strategy: Path,
        config: Config,
        timerange: Timerange,
        registry: Path,
        epochs: int,
        seed: int,
        exam: str | None = None,
        idea: int | None = None,
    ) -> Iterator[Epoch]:
        """Try up to `epochs` combinations of the tunable parameters, one trial each.

        Yields every epoch as soon as it is logged; nothing runs before the first one is asked
        for. An engine may stop early, e.g. when no untried combination is left. If the run fails
        or the caller stops, the epoch that was under way counts too, as failed.
        """
        if epochs < 1 or seed < 1:
            raise ValueError(f"epochs and seed must be at least 1, not {epochs} and {seed}")
        log, trial = _checked_input(
            "hyperopt", self._name(), strategy, config, timerange, registry, exam, idea
        )
        found = self._hyperopt(strategy, config, timerange, epochs, seed)
        trial |= {"epochs": epochs, "seed": seed}
        return self._logged(found, log, trial, config, timerange, epochs)

    def _logged(
        self,
        found: Generator[Epoch],
        log: Registry,
        trial: dict[str, Any],
        config: Config,
        timerange: Timerange,
        epochs: int,
    ) -> Iterator[Epoch]:
        # Only the first epoch is logged before it runs: the engine may skip any later one.
        done, first = 0, log.start({**trial, "epoch": 1})
        trial["first"] = first

        def number() -> int:
            return log.start({**trial, "epoch": done + 1}) if done else first

        try:
            with closing(found):
                for epoch in found:
                    _check_trades(epoch.result, config, timerange)
                    result = {"params": dict(epoch.params), **_summary(epoch.result)}
                    log.finish(number(), "ok", result)
                    done += 1
                    yield epoch
            if not done:
                raise RuntimeError("the hyperopt ended without a single epoch")
        except BaseException as e:
            if done < epochs:
                with suppress(ValueError):  # a stop just after "ok" was written: it has ended
                    log.finish(number(), "failed", _error(e))
            raise

    @final
    def check_bias(
        self,
        strategy: Path,
        config: Config,
        timerange: Timerange,
        registry: Path,
        exam: str | None = None,
        idea: int | None = None,
    ) -> tuple[str, ...]:
        """The bias gates (P5.1): what is wrong with a strategy file, or () if it passes.

        A finding blocks this file for good. If the check can't be completed, e.g. because there
        are too few trades, it raises and the strategy has not passed. It is not a trial, because
        nobody sees the results of its backtests; it is logged in bias.jsonl instead.
        """
        log, entry = _checked_input(
            "bias-check", self._name(), strategy, config, timerange, registry, exam, idea
        )
        number = log.start(entry)
        try:
            check = self._check_bias(strategy, config, timerange)
        except BaseException as e:
            log.finish(number, "failed", _error(e))
            raise
        metrics = _finite(check.metrics)
        result = {"engine": check.engine, "findings": list(check.findings), "metrics": metrics}
        log.finish(number, "ok", result)
        return check.findings

    @final
    def name(self) -> str:
        return self._name()

    @abstractmethod
    def _name(self) -> str:
        """Name and version, and the hash of any market list used, for the record (Rule I5)."""

    @abstractmethod
    def _run(
        self, strategy: Path, config: Config, timerange: Timerange, fee: float | None
    ) -> Result:
        """Run the backtest. Called only by run(), after its checks.

        fee: charged on every entry and exit, as a fraction of the traded value. None: the
        engine's own fees.
        """

    @abstractmethod
    def _hyperopt(
        self, strategy: Path, config: Config, timerange: Timerange, epochs: int, seed: int
    ) -> Generator[Epoch]:
        """Yield each epoch when it is done. Must stop all work when the generator is closed."""

    @abstractmethod
    def _check_bias(self, strategy: Path, config: Config, timerange: Timerange) -> BiasCheck:
        """Look for look-ahead and warm-up bias. Must raise if the check wasn't completed."""


def _checked_input(
    kind: str,
    engine: str,
    strategy: Path,
    config: Config,
    timerange: Timerange,
    registry: Path,
    exam: str | None,
    idea: int | None,
    forward: int | None = None,
) -> tuple[Registry, dict[str, Any]]:
    """The log for this run and its start entry, or ValueError if a rule is broken."""
    if forward is None:
        if not timerange.start < timerange.end <= HOLDOUT_START:
            raise ValueError(
                f"{timerange} is empty or reaches into the holdout ({HOLDOUT_START}) or beyond it"
            )
    elif exam is not None:
        raise ValueError("a run can't belong to an exam and to a forward test")
    elif not HOLDOUT_END <= timerange.start < timerange.end:
        raise ValueError(
            f"{timerange} is empty or starts before {HOLDOUT_END}: a forward test has only the "
            "days after the holdout (D-036)"
        )
    if not strategy.is_file():
        raise ValueError(f"no strategy file at {strategy}")
    verify_snapshot(config.snapshot)
    check_config(config)
    record = _record(config.snapshot.with_name(f"{config.snapshot.name}.json"))
    if (frozen_for := record.get("forward")) != forward:
        raise ValueError(
            f"snapshot {config.snapshot.name} was frozen with forward={frozen_for}, and this run "
            f"has forward={forward}: a forward test and its snapshot belong together"
        )
    starts, end = record["pairs"], f"{timerange.end:%Y-%m-%d %H:%M}"
    if late := [f"{p} (starts {starts[p]})" for p in config.pairs if starts[p] >= end]:
        raise ValueError(f"{', '.join(late)} has no data in these days")  # or it would be skipped
    real = is_real(config.snapshot)
    if real and exam is None and forward is None and timerange.end > EXAM_START:
        raise ValueError(
            f"{timerange} reaches into the exam days (from {EXAM_START:%Y-%m-%d} on), and this run "
            "belongs to no exam (D-033)"
        )
    if real and not is_compiled(strategy):
        raise ValueError(f"{strategy} is not exactly what the compiler writes (Rules I3, I4)")
    settings = asdict(config)
    del settings["snapshot"]
    entry = {
        "kind": kind,
        "engine": engine,
        "strategy": {
            "name": strategy.stem,
            "sha256": hashlib.sha256(strategy.read_bytes()).hexdigest(),
        },
        "config": settings,
        "snapshot": config.snapshot.name,
        "timerange": [_iso(timerange.start), _iso(timerange.end)],
        **({} if exam is None else {"exam": exam}),
        **({} if idea is None else {"idea": idea}),
        **({} if forward is None else {"forward": forward}),
    }
    folder = log_folder(registry, config.snapshot)
    checks = Registry(folder / "bias.jsonl")
    if kind == "bias-check":
        return checks, entry
    _check_gates(checks, entry, must_pass=real)
    return Registry(folder / "trials.jsonl"), entry


def _check_gates(checks: Registry, trial: dict[str, Any], must_pass: bool) -> None:
    """Raise ValueError if this strategy file is blocked, or has not passed although it must."""

    def key(entry: dict[str, Any]) -> tuple[str, str]:
        return entry["strategy"]["sha256"], entry["config"]["timeframe"]

    log = checks.verify()
    same = {e["seq"] for e in log if e["event"] == "start" and key(e["body"]) == key(trial)}
    ends = [e["body"] for e in log if e["event"] == "finish" and e["body"]["trial"] in same]
    done = [end["result"]["findings"] for end in ends if end["status"] == "ok"]
    name = trial["strategy"]["name"]
    if found := [f for findings in done for f in findings]:
        raise ValueError(f"{name} is blocked by the bias gates: {'; '.join(found)}")
    if must_pass and not done:
        raise ValueError(f"{name} has not passed the bias gates yet: run check_bias() first")


def _check_trades(result: Result, config: Config, timerange: Timerange) -> None:
    lives = universe()
    for t in result.trades:
        if t.pair not in config.pairs:
            raise ValueError(f"{result.engine} traded a pair it was not given: {t}")
        if not timerange.start <= t.open_time <= t.close_time <= timerange.end:
            raise ValueError(f"{result.engine} traded outside {timerange}: {t}")
        # Nobody can hold a position after a delisting, also if the perp is launched again later.
        periods = lives.get(t.pair, ())
        for a, b in zip_longest(periods, periods[1:]):
            if a.delisted and t.close_time > a.delisted and (b is None or t.open_time < b.listed):
                raise ValueError(f"{t.pair} was delisted on {a.delisted}: {t}")


def _check_fees(result: Result, fee: float) -> None:
    if fee <= 0:
        raise ValueError(f"{result.engine} charged no fees, so there is nothing to double")
    for t in result.trades:
        if not (math.isclose(t.fee_open, fee) and math.isclose(t.fee_close, fee)):
            raise ValueError(f"{result.engine} did not charge the fee of {fee} it was given: {t}")


def _summary(result: Result) -> dict[str, Any]:
    trades = json.dumps([asdict(t) for t in result.trades], sort_keys=True, default=_iso)
    return {
        "engine": result.engine,
        "metrics": _finite(result.metrics),
        "trades": len(result.trades),
        "trades_sha256": hashlib.sha256(trades.encode("utf-8")).hexdigest(),
    }


def _finite(metrics: Mapping[str, float]) -> dict[str, float | None]:
    return {k: v if math.isfinite(v) else None for k, v in metrics.items()}


def _error(e: BaseException) -> dict[str, str]:
    return {"error": f"{type(e).__name__}: {e}"[-1000:]}
