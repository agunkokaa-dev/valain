"""P3.7, P3.8: an exit ends the trade in the candle in which it happens, and the other side may open
there only if that was at the open, in the pinned Freqtrade.

Freqtrade rounds an exit to the tick size of the month in which the trade was opened. If that misses
the candle, it used to wait at that price, and the trade ran on for hours or days. test_range_end.py
has the last candle of the range. Made-up prices only (Rules D5, I2). Run: make test-integration
"""

from dataclasses import replace
from datetime import UTC, datetime, timedelta
from pathlib import Path

import polars as pl
import pytest
from ft import MARKETS
from futures_data import H, M, read, save

from valain.data_guard.snapshot import freeze
from valain.dsl.codegen import write
from valain.dsl.parser import parse
from valain.engine.base import Config, Timerange, Trade
from valain.engine.freqtrade_adapter import Freqtrade

FINER = datetime(2025, 10, 1, tzinfo=UTC)  # until then prices have one decimal, then three
HOUR, DAY = timedelta(hours=1), timedelta(days=1)
START, DAYS = FINER - 5 * DAY, 11
JUMP = FINER + 3 * DAY
OPENED = FINER - 11 * HOUR  # with 1h candles; with 5m candles it is 55 minutes earlier
ENTRY = """dsl 1
strategy enter
timeframe {timeframe}
let k = ??(0.5..0.9, default 0.5)
{side} when close > k * close
"""
WAIT = "stoploss 40%\nmax_hold 700h\n"  # nothing else ends the trade
EXITS = {
    # On Wednesday, 1 October, at 8 o'clock, and then not again
    "rule": "exit {side} when abs(weekday * 24 + hour - 56) < 1\nstoploss 40%\n",
    "max_hold": "stoploss 40%\nmax_hold 19h\n",
    "target": "stoploss 40%\ntake_profit {target}%\nmax_hold 700h\n",
}
TARGET = {"long": 1.85, "short": 1.86}
# The other side may only enter at that same hour, like a rule that waits for a crossing.
HOURS = """dsl 1
strategy turn
timeframe 1h
let hours = weekday * 24 + hour
"""
TURN = (
    HOURS
    + """{side} when hours < 56
{other} when abs(hours - 56) < 1
exit {side} when abs(hours - 56) < 1
exit {other} when hour > 23
stoploss 40%
"""
)


def price(minute: int) -> float:
    """100 in September. Then 6 cents an hour in favour of the trade, until the price jumps past
    any stop at 5% or liquidation price at 9%, without a trade in between."""
    since = minute - (FINER - START) // timedelta(minutes=1)
    if since < 0:
        return 100.1 if minute % 5 else 100.0  # so every candle opens at 100
    jumped = since - (JUMP - FINER) // timedelta(minutes=1)
    return 100.04 + 0.001 * since if jumped < 0 else 90.53 + 0.001 * jumped


@pytest.fixture(scope="module")
def snapshots(tmp_path_factory: pytest.TempPathFactory) -> dict[str, Path]:
    """One for each side: for a short the prices are mirrored at 100."""
    first, made = int(START.timestamp() * 1000), {}
    for side, sign in (("long", 1), ("short", -1)):
        rows = []
        for i in range(DAYS * 1440):
            step = 0.001 if START + timedelta(minutes=i) >= FINER else 0.0
            o, c = (round(100 + sign * (p - 100), 3) for p in (price(i), price(i) + step))
            rows.append((first + i * M, o, max(o, c), min(o, c), c, 10.0))
        names = ["date", "open", "high", "low", "close", "volume"]
        one = pl.DataFrame(rows, schema=names, orient="row")
        funding = pl.DataFrame({"date": list(range(first, first + DAYS * 24 * H, 8 * H))})
        raw = tmp_path_factory.mktemp(side) / "raw"
        funding = funding.with_columns(funding_rate=pl.lit(0.0001))
        save(raw / "futures", "BTC_USDT_USDT", one, funding)
        made[side] = freeze(raw, ["BTCUSDT"], raw.with_name("snapshots"), made_up=True)
    return made


def config(snapshot: Path, timeframe: str) -> Config:
    return Config(snapshot, ("BTCUSDT",), timeframe, 1, 900.0, 1000.0)


def candle(snapshot: Path, timeframe: str, t: datetime) -> dict[str, float]:
    file = snapshot / "futures" / f"BTC_USDT_USDT-{timeframe}-futures.feather"
    (row,) = read(file).filter(pl.col("date") == int(t.timestamp() * 1000)).iter_rows(named=True)
    return dict(row)


def fits(price: float, row: dict[str, float]) -> bool:
    """Whether the candle has the price that Freqtrade makes of it: one decimal."""
    return row["low"] <= round(price, 1) <= row["high"]


def check(t: Trade, snapshot: Path, timeframe: str, side: str, end: str) -> None:
    """The trade ended in the first candle in which the rules end it, at the price they say."""
    sign = 1 if side == "long" else -1
    assert t.is_short == (side == "short") and t.open_price == 100.0
    assert t.open_time == (OPENED if timeframe == "1h" else OPENED - timedelta(minutes=55))
    if end == "target":
        want = 100 * (1 + sign * TARGET[side] / 100)
        want *= (1 + sign * t.fee_open) / (1 - sign * t.fee_close)
        minutes = round(abs(want - 100) * 1000 - 40)  # until the price is there
        step = 60 if timeframe == "1h" else 5
        closed = FINER + timedelta(minutes=minutes // step * step)
        row = candle(snapshot, timeframe, closed)
        assert row["low"] < want < row["high"]
    else:
        closed = FINER + 8 * HOUR if end == "rule" else t.open_time + 19 * HOUR
        row = candle(snapshot, timeframe, closed)
        want = row["open"]
    assert not fits(want, row)  # otherwise nothing would be tested
    assert t.close_time == closed and t.close_price == pytest.approx(want, rel=1e-9)
    assert t.exit_reason == ("exit_signal" if end == "rule" else "roi")
    assert t.profit > 0


def text(timeframe: str, side: str, end: str) -> str:
    return (ENTRY + end).format(timeframe=timeframe, side=side, target=TARGET[side])


@pytest.mark.parametrize("side", ["long", "short"])
@pytest.mark.parametrize("timeframe", ["5m", "1h"])
@pytest.mark.parametrize("end", EXITS)
def test_an_exit_that_misses_its_candle_ends_the_trade_there(
    snapshots: dict[str, Path], tmp_path: Path, end: str, timeframe: str, side: str
) -> None:
    path = write(parse(text(timeframe, side, EXITS[end])), tmp_path)
    days, registry = Timerange(FINER - 12 * HOUR, JUMP), tmp_path / "registry"
    results = Freqtrade(MARKETS).run(path, config(snapshots[side], timeframe), days, registry)
    for result in results:  # at normal and at double fees
        check(result.trades[0], snapshots[side], timeframe, side, end)


def test_also_in_a_training(snapshots: dict[str, Path], tmp_path: Path) -> None:
    path = write(parse(text("5m", "short", EXITS["target"])), tmp_path)
    days, registry = Timerange(FINER - 12 * HOUR, JUMP), tmp_path / "registry"
    epochs = [
        *Freqtrade(MARKETS).hyperopt(
            path, config(snapshots["short"], "5m"), days, registry, epochs=3, seed=1
        )
    ]
    assert len(epochs) >= 2
    for epoch in epochs:
        check(epoch.result.trades[0], snapshots["short"], "5m", "short", "target")


@pytest.mark.parametrize("side", ["long", "short"])
def test_a_target_in_the_last_candle(snapshots: dict[str, Path], tmp_path: Path, side: str) -> None:
    """The rounded open fits that candle, only the rounded target doesn't."""
    last = FINER + 31 * HOUR
    row = candle(snapshots[side], "1h", last)
    assert fits(row["open"], row)
    path = write(parse(text("1h", side, EXITS["target"])), tmp_path)
    days = Timerange(FINER - 12 * HOUR, last + HOUR)
    engine, registry = Freqtrade(MARKETS), tmp_path / "registry"
    normal, double = engine.run(path, config(snapshots[side], "1h"), days, registry)
    check(normal.trades[0], snapshots[side], "1h", side, "target")
    assert normal.trades[0].close_time == last
    (t,) = double.trades  # its target is further away, so it is still open at the end
    assert (t.close_time, t.exit_reason, t.close_price) == (last, "force_exit", row["open"])


@pytest.mark.parametrize("side", ["long", "short"])
@pytest.mark.parametrize(
    ("rest", "reason"),
    [
        (WAIT.replace("40", "5"), "stop_loss"),
        (WAIT.replace("40", "9.9") + "leverage 10\n", "liquidation"),
    ],
    ids=["stop", "liquidation"],
)
def test_a_price_that_jumps_past_the_stop(
    snapshots: dict[str, Path], tmp_path: Path, rest: str, reason: str, side: str
) -> None:
    """Then it ends at the open. Without a jump it can't miss: both are on the old tick already."""
    row = candle(snapshots[side], "1h", JUMP)
    assert not fits(row["open"], row)
    path = write(parse(text("1h", side, rest)), tmp_path)
    days = Timerange(FINER - 12 * HOUR, JUMP + DAY)
    engine, registry = Freqtrade(MARKETS), tmp_path / "registry"
    for result in engine.run(path, config(snapshots[side], "1h"), days, registry):
        t = result.trades[0]
        assert (t.open_time, t.close_time, t.exit_reason) == (OPENED, JUMP, reason)
        assert t.close_price == row["open"] and t.profit < -80


@pytest.mark.parametrize(("side", "other"), [("long", "short"), ("short", "long")])
def test_the_other_side_opens_in_the_candle_of_the_exit(
    snapshots: dict[str, Path], tmp_path: Path, side: str, other: str
) -> None:
    """dsl.md §2. It used to miss its only chance, because the exit came later."""
    turn = FINER + 8 * HOUR
    row = candle(snapshots[side], "1h", turn)
    assert not fits(row["open"], row)
    path = write(parse(TURN.format(side=side, other=other)), tmp_path)
    days, registry = Timerange(FINER - 12 * HOUR, JUMP), tmp_path / "registry"
    for result in Freqtrade(MARKETS).run(path, config(snapshots[side], "1h"), days, registry):
        assert len(result.trades) == 2
        first, second = result.trades
        assert (first.close_time, first.close_price) == (turn, row["open"])
        assert (second.open_time, second.open_price) == (turn, row["open"])
        assert first.is_short == (side == "short") and second.is_short == (other == "short")


@pytest.mark.parametrize(("side", "other"), [("long", "short"), ("short", "long")])
@pytest.mark.parametrize(
    "end",
    [
        "exit {side} when abs(hours - 55) < 1\nexit {other} when hour > 23\nstoploss 40%\n",
        "stoploss 40%\nmax_hold 18h\n",
    ],
    ids=["rule", "max_hold"],
)
def test_the_other_side_opens_there_if_the_exit_was_rounded(
    snapshots: dict[str, Path], tmp_path: Path, end: str, side: str, other: str
) -> None:
    """P3.8. The rounded exit fits its candle, but isn't its open any more."""
    turn = FINER + 7 * HOUR
    row = candle(snapshots[side], "1h", turn)
    assert fits(row["open"], row) and round(row["open"], 1) != row["open"]
    rules = "{side} when hours < 55\n{other} when abs(hours - 55) < 1\n"
    path = write(parse((HOURS + rules + end).format(side=side, other=other)), tmp_path)
    days, registry = Timerange(FINER - 12 * HOUR, FINER + DAY), tmp_path / "registry"
    for result in Freqtrade(MARKETS).run(path, config(snapshots[side], "1h"), days, registry):
        first, second = result.trades
        assert (first.close_time, first.close_price) == (turn, round(row["open"], 1))
        assert (second.open_time, second.open_price) == (turn, row["open"])
        assert first.is_short == (side == "short") and second.is_short == (other == "short")


@pytest.mark.parametrize(("side", "other"), [("long", "short"), ("short", "long")])
@pytest.mark.parametrize("end", ["target", "stop"])
def test_after_an_exit_inside_the_candle_it_waits(
    snapshots: dict[str, Path], tmp_path: Path, end: str, side: str, other: str
) -> None:
    """The open is in the past then, also if rounding puts the exit exactly on it."""
    snapshot = snapshots[side if end == "target" else other]  # it wins, or it loses
    rest = "stoploss 40%\ntake_profit 0.32%\n" if end == "target" else "stoploss 0.5%\n"
    rules = "{side} when hours < 52\n{other} when hours > 52\n"
    path = write(
        parse((HOURS + rules + rest + "max_hold 700h\n").format(side=side, other=other)), tmp_path
    )
    days, registry = Timerange(FINER - 12 * HOUR, FINER + DAY), tmp_path / "registry"
    results = Freqtrade(MARKETS).run(path, config(snapshot, "1h"), days, registry)
    for result in results:
        first, second = result.trades[:2]
        assert first.is_short != second.is_short
        assert first.exit_reason == ("roi" if end == "target" else "stop_loss")
        assert second.open_time == first.close_time + HOUR
    if end == "target":  # at normal fees it is hit above the open, and rounded to it
        first = results[0].trades[0]
        assert first.close_price == candle(snapshot, "1h", first.close_time)["open"]


@pytest.mark.parametrize(("side", "other"), [("long", "short"), ("short", "long")])
@pytest.mark.parametrize(
    ("rest", "reason"),
    [
        ("stoploss 5%\nmax_hold 700h\n", "stop_loss"),
        ("stoploss 9.9%\nmax_hold 700h\nleverage 10\n", "liquidation"),
    ],
    ids=["stop", "liquidation"],
)
def test_the_other_side_opens_where_the_price_jumped_past_the_stop(
    snapshots: dict[str, Path], tmp_path: Path, rest: str, reason: str, side: str, other: str
) -> None:
    """That is an exit at the open too, not inside the candle."""
    rules = "{side} when hours < 55\n{other} when abs(hours - 120) < 1\n"
    path = write(parse((HOURS + rules + rest).format(side=side, other=other)), tmp_path)
    days, registry = Timerange(FINER - 12 * HOUR, JUMP + DAY), tmp_path / "registry"
    rich = replace(config(snapshots[side], "1h"), wallet=10_000.0)  # there is money for another one
    for result in Freqtrade(MARKETS).run(path, rich, days, registry):
        first, second = result.trades
        assert (first.close_time, first.exit_reason) == (JUMP, reason)
        assert (second.open_time, second.open_price) == (JUMP, first.close_price)


def test_an_exit_that_fits_is_still_rounded(snapshots: dict[str, Path], tmp_path: Path) -> None:
    path = write(parse(text("1h", "long", "stoploss 40%\nmax_hold 18h\n")), tmp_path)
    days, registry = Timerange(FINER - 12 * HOUR, FINER + DAY), tmp_path / "registry"
    row = candle(snapshots["long"], "1h", FINER + 7 * HOUR)
    assert fits(row["open"], row) and row["open"] == 100.46
    for result in Freqtrade(MARKETS).run(path, config(snapshots["long"], "1h"), days, registry):
        t = result.trades[0]
        assert (t.close_time, t.close_price) == (FINER + 7 * HOUR, 100.5)
