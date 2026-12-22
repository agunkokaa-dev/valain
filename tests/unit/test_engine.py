from dataclasses import replace
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from fake_engine import FakeEngine
from futures_data import clean

from valain.data_guard.snapshot import freeze
from valain.engine.base import Config, Timerange, Trade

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
    result = engine.run(strategy, config, RANGE)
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
            engine.run(*bad)
    next((config.snapshot / "futures").iterdir()).unlink()  # the snapshot was tampered with
    with pytest.raises(ValueError, match="changed after freezing"):
        engine.run(strategy, config, RANGE)
    assert engine.calls == []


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
        FakeEngine(trade).run(strategy, config, RANGE)
