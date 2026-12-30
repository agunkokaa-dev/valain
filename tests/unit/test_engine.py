import hashlib
import json
import shutil
import sys
from collections.abc import Callable
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from functools import partial
from pathlib import Path

import polars as pl
import pytest
from fake_engine import FakeEngine
from futures_data import clean, forward_snapshot
from test_dsl_parser import EXAMPLES

from valain.costs.data import read
from valain.data_guard.snapshot import freeze
from valain.dsl.codegen import write
from valain.dsl.parser import parse
from valain.engine import base
from valain.engine.base import BiasCheck, Config, Result, Timerange, Trade
from valain.registry.exams import count_exams
from valain.registry.trials import Registry

D = datetime(2025, 12, 1, tzinfo=UTC)
DAY = timedelta(days=1)
RANGE = Timerange(D, D + 2 * DAY)
EXAM = "a test"  # these are exam days, and real data needs one for them (D-033)
NEW_YEAR = int(datetime(2024, 1, 1, tzinfo=UTC).timestamp() * 1000)
TRADE = Trade(
    "XYZUSDT", False, D, D + DAY, 100.0, 110.0, 1.0, 1.0, 0.0005, 0.0005, -0.01, 9.88, "x"
)


@pytest.fixture
def config(tmp_path: Path) -> Config:
    clean(tmp_path / "raw" / "futures", "XYZ_USDT_USDT", 2, int(D.timestamp() * 1000))
    snap = freeze(tmp_path / "raw", ["XYZUSDT"], tmp_path / "snapshots", made_up=True)
    return Config(snap, ("XYZUSDT",), "5m", 1, 100.0, 1000.0)


@pytest.fixture
def real(tmp_path: Path, config: Config) -> Config:
    """The same data, as if it had been downloaded, in a project folder."""
    snap = freeze(tmp_path / "raw", ["XYZUSDT"], tmp_path / "data" / "snapshots")
    return replace(config, snapshot=snap)


@pytest.fixture
def strategy(tmp_path: Path) -> Path:
    path = tmp_path / "Some.py"
    path.write_text("")
    return path


def test_run_returns_trades_and_metrics(config: Config, strategy: Path) -> None:
    engine = FakeEngine(TRADE)
    result, double = engine.run(strategy, config, RANGE, strategy.parent / "registry")
    assert result.trades == (TRADE,) and result.metrics == {"profit": 9.88}
    assert double.trades == (replace(TRADE, fee_open=0.001, fee_close=0.001, profit=1.0),)
    assert engine.calls == [(strategy, config, RANGE)] * 2


def test_double_fees_must_be_charged(config: Config, strategy: Path) -> None:
    class Ignores(FakeEngine):
        def _run(self, strategy: Path, config: Config, timerange: Timerange, _: object) -> Result:
            return super()._run(strategy, config, timerange, None)

    registry = strategy.parent / "registry"
    with pytest.raises(ValueError, match="did not charge the fee of 0.001"):
        Ignores(TRADE).run(strategy, config, RANGE, registry)
    with pytest.raises(ValueError, match="charged no fees"):
        FakeEngine(replace(TRADE, fee_open=0, fee_close=0)).run(strategy, config, RANGE, registry)
    engine = FakeEngine()  # no trades, so the fees change nothing
    result, double = engine.run(strategy, config, RANGE, registry)
    assert result == double and len(engine.calls) == 1
    log = bodies(strategy)
    assert [e["status"] for e in log[1::2]] == ["failed", "failed", "ok"]
    assert log[-1]["result"]["double_fees"]["fee"] is None


def test_bad_input_never_reaches_the_engine(config: Config, strategy: Path) -> None:
    engine = FakeEngine()
    holdout = Timerange(D, datetime(2026, 1, 1, 0, 1, tzinfo=UTC))
    for bad, match in [
        ((strategy, config, holdout), "holdout"),
        ((strategy, config, Timerange(D, D)), "empty"),
        ((strategy.with_name("None.py"), config, RANGE), "no strategy file"),
        ((strategy, replace(config, pairs=("XYZUSDT", "ABCUSDT")), RANGE), "'ABCUSDT'.*not in"),
        ((strategy, replace(config, pairs=()), RANGE), r"no pairs given"),
    ]:
        with pytest.raises(ValueError, match=match):
            engine.run(*bad, strategy.parent / "registry")
    next((config.snapshot / "futures").iterdir()).unlink()  # the snapshot was tampered with
    with pytest.raises(ValueError, match="changed after freezing"):
        engine.run(strategy, config, RANGE, strategy.parent / "registry")
    assert engine.calls == []
    assert not (strategy.parent / "registry").exists()  # nothing ran, so no trial


@pytest.mark.parametrize(
    ("trade", "match"),
    [
        (replace(TRADE, pair="ABCUSDT"), "pair it was not given"),
        (replace(TRADE, open_time=D - DAY), "outside"),
        (replace(TRADE, close_time=D + 3 * DAY), "outside"),
    ],
)
def test_impossible_trades_are_refused(
    config: Config, strategy: Path, trade: Trade, match: str
) -> None:
    with pytest.raises(ValueError, match=match):
        FakeEngine(trade).run(strategy, config, RANGE, strategy.parent / "registry")


def test_no_trade_can_outlive_a_delisting(tmp_path: Path, strategy: Path) -> None:
    # AERGO was settled on 2025-03-27 at 09:00 and launched again on 2025-04-16 at 11:00.
    start = datetime(2025, 3, 20, tzinfo=UTC)
    clean(tmp_path / "raw" / "futures", "AERGO_USDT_USDT", 2, int(start.timestamp() * 1000))
    snap = freeze(tmp_path / "raw", ["AERGOUSDT"], tmp_path / "snapshots", made_up=True)
    config, whole = Config(snap, ("AERGOUSDT",), "1h", 1, 1, 2), Timerange(start, D)
    end, again = datetime(2025, 3, 27, 9, tzinfo=UTC), datetime(2025, 4, 16, 11, tzinfo=UTC)
    trade, minute = replace(TRADE, pair="AERGOUSDT"), timedelta(minutes=1)
    for opened, closed, fine in [
        (end - DAY, end, True),
        (again, again + DAY, True),
        (end - DAY, end + minute, False),
        (again - minute, again + DAY, False),
        (end - DAY, again + DAY, False),
        (end + DAY, again - DAY, False),
    ]:
        engine = FakeEngine(replace(trade, open_time=opened, close_time=closed))
        if fine:
            engine.run(strategy, config, whole, tmp_path / "registry")
            continue
        with pytest.raises(ValueError, match="was delisted on 2025-03-27 09:00"):
            engine.run(strategy, config, whole, tmp_path / "registry")

    # SXP, for good
    end, sxp = datetime(2025, 12, 5, 9, tzinfo=UTC), replace(config, pairs=("SXPUSDT",))
    for closed in (end, end + minute):
        result = Result("fake 1", (replace(TRADE, pair="SXPUSDT", close_time=closed),), {})
        if closed == end:
            base._check_trades(result, sxp, Timerange(start, end + DAY))
            continue
        with pytest.raises(ValueError, match="was delisted on 2025-12-05 09:00"):
            base._check_trades(result, sxp, Timerange(start, end + DAY))


def test_every_run_is_logged(config: Config, strategy: Path) -> None:
    registry = strategy.parent / "registry"
    FakeEngine(TRADE).run(strategy, config, RANGE, registry)
    with pytest.raises(ValueError):
        FakeEngine(replace(TRADE, pair="ABCUSDT")).run(strategy, config, RANGE, registry)

    class Interrupted(FakeEngine):
        def _run(self, *_: object) -> Result:
            raise KeyboardInterrupt

    with pytest.raises(KeyboardInterrupt):
        Interrupted().run(strategy, config, RANGE, registry)

    assert [p.name for p in registry.iterdir()] == ["dev"]  # Rule I2
    start, ok, _, breach, _, stopped = (
        e["body"] for e in Registry(registry / "dev" / "trials.jsonl").verify()
    )
    assert start["strategy"] == {"name": "Some", "sha256": hashlib.sha256(b"").hexdigest()}
    assert start["snapshot"] == config.snapshot.name and start["engine"] == "fake 1"
    assert start["timerange"] == ["2025-12-01T00:00:00Z", "2025-12-03T00:00:00Z"]
    assert start["config"] == {
        "pairs": ["XYZUSDT"], "timeframe": "5m", "max_open_trades": 1,
        "stake_amount": 100.0, "wallet": 1000.0,
    }  # fmt: skip
    assert ok["status"] == "ok" and ok["result"]["trades"] == 1
    assert ok["result"]["metrics"] == {"profit": 9.88} and len(ok["result"]["trades_sha256"]) == 64
    double = ok["result"]["double_fees"]  # part of the same trial (P5.2)
    assert (double["fee"], double["trades"], double["metrics"]) == (0.001, 1, {"profit": 1.0})
    assert double["trades_sha256"] != ok["result"]["trades_sha256"]
    assert breach["status"] == "failed" and "not given" in breach["result"]["error"]
    assert stopped["status"] == "failed" and "KeyboardInterrupt" in stopped["result"]["error"]


def tune(engine: FakeEngine, config: Config, strategy: Path, epochs: int, seed: int = 7):
    return engine.hyperopt(strategy, config, RANGE, strategy.parent / "registry", epochs, seed)


def bodies(strategy: Path, name: str = "trials.jsonl") -> list[dict]:
    log = strategy.parent / "registry" / "dev" / name
    return [e["body"] for e in Registry(log).verify()]


def test_every_epoch_is_a_trial(config: Config, strategy: Path) -> None:
    """Counted are the epochs that ran, here 3 of the 5 asked for. Each is logged first."""
    for n, epoch in enumerate(tune(FakeEngine(TRADE, TRADE, TRADE), config, strategy, epochs=5)):
        assert epoch.params == {"p_n": n} and epoch.result.trades == (TRADE,)
        assert len(bodies(strategy)) == 2 * (n + 1)
    starts, ends = bodies(strategy)[::2], bodies(strategy)[1::2]
    assert [(s["kind"], s["epoch"], s["epochs"], s["seed"]) for s in starts] == [
        ("hyperopt", n, 5, 7) for n in (1, 2, 3)
    ]
    assert [s.get("first") for s in starts] == [None, 0, 0]  # which entries belong together
    assert [e["status"] for e in ends] == ["ok"] * 3
    assert ends[2]["result"]["params"] == {"p_n": 2} and ends[2]["result"]["trades"] == 1
    assert ends[2]["result"]["metrics"] == {"loss": None}


def test_a_stop_just_after_an_epoch_was_logged_stays_a_stop(
    config: Config, strategy: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The epoch has ended then. That it can't end twice must not become the reason."""
    finish = Registry.finish

    def stopped(self: Registry, trial: int, status: str, result: dict[str, object]) -> None:
        finish(self, trial, status, result)
        raise KeyboardInterrupt

    monkeypatch.setattr(Registry, "finish", stopped)
    with pytest.raises(KeyboardInterrupt):
        list(tune(FakeEngine(TRADE, TRADE), config, strategy, epochs=2))
    assert [b["status"] for b in bodies(strategy)[1::2]] == ["ok"]


def test_an_epoch_that_fails_or_is_stopped_counts(config: Config, strategy: Path) -> None:
    bad = replace(TRADE, pair="ABCUSDT")
    with pytest.raises(ValueError, match="pair it was not given"):
        list(tune(FakeEngine(TRADE, bad, TRADE), config, strategy, epochs=3))
    assert [b["status"] for b in bodies(strategy)[1::2]] == ["ok", "failed"]

    running = tune(FakeEngine(TRADE, TRADE, TRADE), config, strategy, epochs=3)
    next(running)
    running.close()  # as when the caller stops or dies
    assert [b["status"] for b in bodies(strategy)[5::2]] == ["ok", "failed"]
    assert "GeneratorExit" in bodies(strategy)[7]["result"]["error"]

    with pytest.raises(RuntimeError, match="without a single epoch"):
        list(tune(FakeEngine(), config, strategy, epochs=3))
    assert [b["status"] for b in bodies(strategy)[9::2]] == ["failed"]

    done = tune(FakeEngine(TRADE), config, strategy, epochs=1)
    next(done)
    done.close()  # nothing was under way any more
    assert [b["status"] for b in bodies(strategy)[11::2]] == ["ok"]


def test_a_refused_hyperopt_is_not_a_trial(config: Config, strategy: Path) -> None:
    engine = FakeEngine(TRADE)
    for epochs, seed in ((0, 1), (1, 0)):  # Freqtrade takes seed 0 as "any"
        with pytest.raises(ValueError, match="at least 1"):
            tune(engine, config, strategy, epochs, seed)
    with pytest.raises(ValueError, match="not in"):
        tune(engine, replace(config, pairs=("ABCUSDT",)), strategy, 1)
    tune(engine, config, strategy, 1)  # nobody asked for an epoch
    assert engine.calls == [] and not (strategy.parent / "registry").exists()


def test_a_strategy_with_bias_is_blocked_for_good(config: Config, strategy: Path) -> None:
    engine, registry = FakeEngine(TRADE), strategy.parent / "registry"
    engine.findings = ("look-ahead in i1", "i2 changes")
    assert engine.check_bias(strategy, config, RANGE, registry) == engine.findings
    start, end = bodies(strategy, "bias.jsonl")
    assert start["kind"] == "bias-check" and end["status"] == "ok"
    assert end["result"] == {
        "engine": "fake 1", "findings": ["look-ahead in i1", "i2 changes"],
        "metrics": {"trades": 20, "drift i1": None},
    }  # fmt: skip

    engine.findings = ()  # a later check that finds nothing doesn't undo it
    assert engine.check_bias(strategy, config, RANGE, registry) == ()
    for start_it in (
        lambda: engine.run(strategy, config, RANGE, registry),
        lambda: tune(engine, config, strategy, 1),
    ):
        with pytest.raises(ValueError, match="Some is blocked.*look-ahead in i1; i2 changes"):
            start_it()
    assert engine.calls == [] and not (registry / "dev" / "trials.jsonl").exists()

    strategy.write_text("# another strategy")
    engine.run(strategy, config, RANGE, registry)


def test_exam_days_of_real_data_need_an_exam(real: Config, config: Config, tmp_path: Path) -> None:
    clean(tmp_path / "raw2" / "futures", "XYZ_USDT_USDT", 4, NEW_YEAR - 2 * 86_400_000)
    snap = freeze(tmp_path / "raw2", ["XYZUSDT"], tmp_path / "data" / "snapshots")
    border = datetime(2024, 1, 1, tzinfo=UTC)
    config, days = replace(real, snapshot=snap), Timerange(border - DAY, border)
    strategy = write(parse(EXAMPLES["ema_cross"]), tmp_path)
    engine, registry = FakeEngine(TRADE), tmp_path / "registry"

    def start_all(days: Timerange, exam: str | None) -> list[Callable[[], object]]:
        given = strategy, config, days, registry
        return [
            lambda: engine.check_bias(*given, exam),
            lambda: engine.run(*given, exam),
            lambda: list(engine.hyperopt(*given, 1, 1, exam)),
        ]

    for late in (Timerange(border - DAY, border + DAY), Timerange(border, border + DAY)):
        for start_it in start_all(late, None):
            with pytest.raises(ValueError, match="reaches into the exam days .from 2024-01-01"):
                start_it()
    assert engine.calls == [] and not registry.exists()
    engine.trades = ()
    for start_it in start_all(days, None)[:2]:
        start_it()  # practice days need nothing
    engine.trades = (replace(TRADE, open_time=border, close_time=border + DAY),)
    for start_it in start_all(late, "first"):
        start_it()
    logs = [Registry(registry / "main" / f"{n}.jsonl").verify() for n in ("bias", "trials")]
    names = [[e["body"].get("exam") for e in log if e["event"] == "start"] for log in logs]
    assert names == [[None, "first"], [None, "first", "first"]]


LATER = datetime(2027, 1, 1, tzinfo=UTC)  # the first day after the holdout (D-036)


@pytest.mark.parametrize("made_up", [True, False])
def test_no_day_from_2026_on_without_a_forward_test(
    real: Config, config: Config, tmp_path: Path, made_up: bool
) -> None:
    """Each border of the holdout, in every kind of run. Made-up data obeys the same rule."""
    old = config if made_up else real
    snapshot = forward_snapshot(old.snapshot.parent, "XYZ", 3, 1, made_up)
    strategy = write(parse(EXAMPLES["ema_cross"]), tmp_path)
    engine, registry, minute = FakeEngine(TRADE), tmp_path / "registry", timedelta(minutes=1)
    kinds = (engine.run, engine.check_bias, partial(engine.hyperopt, epochs=1, seed=1))

    def refused(config: Config, days: Timerange, match: str) -> None:
        for start_it in kinds:
            for exam in (None, EXAM):
                with pytest.raises(ValueError, match=match):
                    start_it(strategy, config, days, registry, exam=exam)

    for first in (datetime(2026, 1, 1, tzinfo=UTC), LATER - minute, LATER):
        for start in (D, first):
            for given in (old, replace(old, snapshot=snapshot)):
                refused(given, Timerange(start, first + minute), "the holdout .* or beyond it")
    refused(replace(old, snapshot=snapshot), RANGE, "frozen with forward=1.* has forward=None")
    assert engine.calls == [] and not registry.exists()
    last = Timerange(D, datetime(2026, 1, 1, tzinfo=UTC))  # up to 2025-12-31 23:59
    assert engine.check_bias(strategy, old, last, registry, EXAM) == ()
    for start_it in (kinds[1], kinds[0]):
        start_it(strategy, old, last, registry, exam=EXAM)


def test_a_forward_test_has_only_its_own_days_and_snapshot(
    config: Config, strategy: Path, tmp_path: Path
) -> None:
    later = replace(config, snapshot=forward_snapshot(config.snapshot.parent, "XYZ", 3, 1))
    engine, registry, minute = FakeEngine(), tmp_path / "registry", timedelta(minutes=1)
    days = Timerange(LATER, LATER + DAY)
    for given, at, number, exam, match in [
        *(
            (later, Timerange(start, LATER + DAY), 1, None, "starts before 2027-01-01")
            for start in (D, datetime(2026, 1, 1, tzinfo=UTC) - minute, LATER - minute)
        ),
        (later, Timerange(LATER, LATER), 1, None, "is empty"),
        (config, RANGE, 1, None, "starts before 2027-01-01"),  # research days
        (config, days, 1, None, "frozen with forward=None.* has forward=1"),
        (later, days, 2, None, "frozen with forward=1.* has forward=2"),
        (later, days, 1, EXAM, "to an exam and to a forward test"),
    ]:
        with pytest.raises(ValueError, match=match):
            engine.run(strategy, given, at, registry, exam, forward=number)
    for other in (engine.check_bias, partial(engine.hyperopt, epochs=1, seed=1)):
        with pytest.raises(TypeError, match="forward"):  # they can't name one
            other(strategy, later, days, registry, forward=1)
    assert engine.calls == [] and not registry.exists()
    engine.run(strategy, later, days, registry, forward=1)
    engine.run(strategy, config, RANGE, registry)
    assert [b.get("forward", "none") for b in bodies(strategy)[::2]] == [1, "none"]


def test_a_forward_test_on_real_data_needs_the_compiler_and_the_gates(
    real: Config, tmp_path: Path
) -> None:
    snapshot = forward_snapshot(real.snapshot.parent, "XYZ", 3, 7, made_up=False)
    strategy = write(parse(EXAMPLES["ema_cross"]), tmp_path)
    engine, registry = FakeEngine(), tmp_path / "registry"
    given = (strategy, replace(real, snapshot=snapshot), Timerange(LATER, LATER + DAY), registry)
    with pytest.raises(ValueError, match="not passed the bias gates"):
        engine.run(*given, forward=7)
    engine.check_bias(strategy, real, RANGE, registry, EXAM)
    engine.run(*given, forward=7)
    log = Registry(registry / "main" / "trials.jsonl").verify()
    assert log[0]["body"]["forward"] == 7 and "exam" not in log[0]["body"]
    assert count_exams(log, []) == 0
    strategy.write_text(strategy.read_text("utf-8") + "# edited", encoding="utf-8")
    with pytest.raises(ValueError, match="not exactly what the compiler writes"):
        engine.run(*given, forward=7)


def test_real_snapshots_need_a_passed_check_and_are_logged_in_main(
    real: Config, tmp_path: Path
) -> None:
    config = real

    class Crashed(FakeEngine):
        def _check_bias(self, *_: object) -> BiasCheck:
            raise RuntimeError("too few trades")

    engine, registry = FakeEngine(), tmp_path / "registry"
    strategy, other = (write(parse(EXAMPLES[n]), tmp_path) for n in ("ema_cross", "funding_fade"))

    def refused(config: Config, strategy: Path = strategy) -> None:
        with pytest.raises(ValueError, match="not passed the bias gates"):
            engine.run(strategy, config, RANGE, registry, EXAM)

    refused(config)
    with pytest.raises(RuntimeError, match="too few trades"):
        Crashed().check_bias(strategy, config, RANGE, registry, EXAM)
    refused(config)  # a check that didn't finish is not a pass
    assert engine.check_bias(strategy, config, RANGE, registry, EXAM) == ()
    refused(replace(config, timeframe="1h"))  # passed on 5m candles only
    refused(config, other)
    engine.run(strategy, config, RANGE, registry, EXAM)
    strategy.write_text(strategy.read_text("utf-8") + "# edited", encoding="utf-8")
    for start_it in (engine.run, engine.check_bias):
        with pytest.raises(ValueError, match="not exactly what the compiler writes"):
            start_it(strategy, config, RANGE, registry, EXAM)
    assert [p.name for p in registry.iterdir()] == ["main"]
    assert len(Registry(registry / "main" / "trials.jsonl").verify()) == 2


def test_runs_on_real_data_have_one_registry(
    real: Config, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Whoever could choose the registry could start the count of trials anew."""
    strategy = write(parse(EXAMPLES["ema_cross"]), tmp_path)
    copy = tmp_path / "copy" / "data" / "snapshots" / real.snapshot.name
    shutil.copytree(real.snapshot, copy)
    shutil.copy(real.snapshot.with_name(f"{copy.name}.json"), copy.parent)
    engine, home = FakeEngine(), tmp_path / "registry"

    def refused(config: Config, registry: Path) -> None:
        for start_it in (engine.run, engine.check_bias):
            with pytest.raises(ValueError, match="runs on this real data are logged in"):
                start_it(strategy, config, RANGE, registry, EXAM)

    refused(real, tmp_path / "other")
    refused(replace(real, snapshot=copy), home)  # another project folder has its own registry
    monkeypatch.setattr(base, "REAL_SNAPSHOTS", real.snapshot.parent)
    refused(replace(real, snapshot=copy), tmp_path / "copy" / "registry")  # but not for our data
    real.snapshot.rename(tmp_path / "moved")  # its record is still there
    refused(replace(real, snapshot=copy), tmp_path / "copy" / "registry")
    (tmp_path / "moved").rename(real.snapshot)
    # A linked data folder, as in a worktree, belongs to the project it leads to.
    tree = tmp_path / "tree"
    tree.mkdir()
    if sys.platform == "win32":
        import _winapi

        _winapi.CreateJunction(str(tmp_path / "copy" / "data"), str(tree / "data"))
    else:
        (tree / "data").symlink_to(tmp_path / "copy" / "data")
    linked = replace(real, snapshot=tree / "data" / "snapshots" / copy.name)
    with monkeypatch.context() as patch:  # code from another project folder
        patch.setattr(base, "REAL_SNAPSHOTS", tmp_path / "elsewhere")
        refused(linked, tree / "registry")
    with monkeypatch.context() as patch:
        patch.setattr(base, "REAL_SNAPSHOTS", linked.snapshot.parent)
        refused(linked, tree / "registry")
        assert base.log_folder(tmp_path / "copy" / "registry", linked.snapshot).name == "main"
    # Our own record knows better than one that calls a copy made up.
    record = copy.with_name(f"{copy.name}.json")
    record.write_text(json.dumps({**json.loads(record.read_text()), "made_up": True}))
    refused(replace(real, snapshot=copy), tmp_path / "copy" / "registry")
    monkeypatch.setattr(base, "REAL_SNAPSHOTS", tmp_path)
    record.write_text("[1]")
    with pytest.raises(ValueError, match="not the record of a snapshot"):
        base.log_folder(home, copy)
    shutil.copy(real.snapshot.with_name(record.name), record)
    monkeypatch.setattr(base, "REAL_SNAPSHOTS", real.snapshot.parent)
    with pytest.raises(ValueError, match="not in the data/snapshots folder"):
        base.log_folder(home, Path(tmp_path.anchor) / "abc")
    assert not home.exists() and not (tmp_path / "copy" / "registry").exists()
    engine.check_bias(strategy, replace(real, snapshot=copy), RANGE, home, EXAM)
    assert [p.name for p in home.iterdir()] == ["main"]


def test_a_coin_without_data_in_the_days_is_refused(
    config: Config, strategy: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Freqtrade leaves it out, and a hyperopt doesn't say so."""
    record = config.snapshot.with_name(f"{config.snapshot.name}.json")
    text = record.read_text("utf-8")
    doc = json.loads(text)
    doc["pairs"][config.pairs[0]] = f"{RANGE.end:%Y-%m-%d %H:%M}"
    record.write_text(json.dumps(doc))
    engine = FakeEngine()
    try:
        for start_it in (engine.run, engine.check_bias, partial(engine.hyperopt, epochs=1, seed=1)):
            with pytest.raises(ValueError, match="has no data in these days"):
                start_it(strategy, config, RANGE, tmp_path)
    finally:
        record.write_text(text)
    assert not (tmp_path / "dev").exists()


def test_pairs_and_money_are_checked_before_any_data_is_read(
    config: Config, strategy: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    opened: list[object] = []
    monkeypatch.setattr(pl, "read_ipc", lambda path, *_, **__: opened.append(path))
    outside = "../../vault/XYZUSDT"
    with pytest.raises(ValueError, match="is not a symbol"):
        read(replace(config, pairs=(outside,)), outside, "1h-futures", [])
    monkeypatch.setattr(base, "verify_snapshot", lambda _: None)
    engine = FakeEngine()
    for wrong, match in (
        ({"pairs": (outside,)}, "are not in snapshot"),
        ({"pairs": ("XYZUSDT", "XYZUSDT")}, "given twice"),
        ({"pairs": ()}, "no pairs given"),
        ({"stake_amount": 9901.0, "wallet": 10000.0}, "at most 99% of the wallet"),
        ({"max_open_trades": 0}, "at least 1"),
        ({"stake_amount": 0.0}, "more than 0"),
        ({"wallet": float("nan")}, "more than 0"),
        ({"wallet": float("inf")}, "more than 0"),
    ):
        with pytest.raises(ValueError, match=match):
            engine.run(strategy, replace(config, **wrong), RANGE, tmp_path)  # type: ignore[arg-type]
    assert opened == [] and not (tmp_path / "dev").exists()
