import hashlib
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from fake_engine import FakeEngine
from futures_data import clean

from valain.data_guard.snapshot import freeze
from valain.engine import base
from valain.engine.base import Config, Result, Timerange, Trade
from valain.registry.trials import Registry

D = datetime(2025, 12, 1, tzinfo=UTC)
DAY = timedelta(days=1)
RANGE = Timerange(D, D + 2 * DAY)
TRADE = Trade(
    "XYZUSDT", False, D, D + DAY, 100.0, 110.0, 1.0, 1.0, 0.0005, 0.0005, -0.01, 9.88, "x"
)


@pytest.fixture
def config(tmp_path: Path) -> Config:
    clean(tmp_path / "raw" / "futures", "XYZ_USDT_USDT", 2, int(D.timestamp() * 1000))
    snap = freeze(tmp_path / "raw", ["XYZUSDT"], tmp_path / "snapshots")
    return Config(snap, ("XYZUSDT",), "5m", 1, 100.0, 1000.0)


@pytest.fixture
def strategy(tmp_path: Path) -> Path:
    path = tmp_path / "Some.py"
    path.write_text("")
    return path


def test_run_returns_trades_and_metrics(config: Config, strategy: Path) -> None:
    engine = FakeEngine(TRADE)
    result = engine.run(strategy, config, RANGE, strategy.parent / "registry")
    assert result.trades == (TRADE,) and result.metrics == {"profit": 9.88}
    assert engine.calls == [(strategy, config, RANGE)]


def test_bad_input_never_reaches_the_engine(config: Config, strategy: Path) -> None:
    engine = FakeEngine()
    holdout = Timerange(D, datetime(2026, 1, 1, 0, 1, tzinfo=UTC))
    for bad, match in [
        ((strategy, config, holdout), "holdout"),
        ((strategy, config, Timerange(D, D)), "empty"),
        ((strategy.with_name("None.py"), config, RANGE), "no strategy file"),
        ((strategy, replace(config, pairs=("XYZUSDT", "ABCUSDT")), RANGE), "'ABCUSDT'.*not in"),
        ((strategy, replace(config, pairs=()), RANGE), r"\(none\)"),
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
    assert start["snapshot"] == config.snapshot.name
    assert start["timerange"] == ["2025-12-01T00:00:00Z", "2025-12-03T00:00:00Z"]
    assert start["config"] == {
        "pairs": ["XYZUSDT"], "timeframe": "5m", "max_open_trades": 1,
        "stake_amount": 100.0, "wallet": 1000.0,
    }  # fmt: skip
    assert ok["status"] == "ok" and ok["result"]["trades"] == 1
    assert ok["result"]["metrics"] == {"profit": 9.88} and len(ok["result"]["trades_sha256"]) == 64
    assert breach["status"] == "failed" and "not given" in breach["result"]["error"]
    assert stopped["status"] == "failed" and "KeyboardInterrupt" in stopped["result"]["error"]


def test_real_snapshots_are_logged_in_main(
    config: Config, strategy: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(base, "REAL_SNAPSHOTS", config.snapshot.parent.resolve())
    FakeEngine().run(strategy, config, RANGE, strategy.parent / "registry")
    assert [p.name for p in (strategy.parent / "registry").iterdir()] == ["main"]
