"""P2.8: delisted pairs in the pinned Freqtrade, with our market list and margin table (D-026).

Made-up prices under the names SXP and AERGO (Rules D5, I2), because the times of a delisting come
from universe.json. Run: make test-integration
"""

import hashlib
import json
import random
from datetime import UTC, datetime, timedelta
from pathlib import Path

import polars as pl
import pytest
from ft import MARKETS
from futures_data import M, read, save

from valain.costs.fragility import reprice
from valain.data_guard.listing import write_files
from valain.data_guard.snapshot import freeze
from valain.data_guard.universe import universe
from valain.dsl.codegen import write
from valain.dsl.parser import parse
from valain.engine.base import Config, Result, Timerange
from valain.engine.freqtrade_adapter import Freqtrade
from valain.registry.trials import Registry
from valain.validation.verdict import report, verdict

Made = tuple[Path, Path, Path]
DAY, HOUR = timedelta(days=1), timedelta(hours=1)
GONE = datetime(2025, 12, 5, 9, tzinfo=UTC)  # SXP
PAUSE = datetime(2025, 3, 27, 9, tzinfo=UTC)  # AERGO, and its second launch
BACK = datetime(2025, 4, 16, 11, tzinfo=UTC)
# All the money in one trade, so BTC gets a trade only when the other coin's is over.
MONEY = {"max_open_trades": 1, "stake_amount": 900.0, "wallet": 1000.0}
HOLD = """dsl 1
strategy hold
timeframe {timeframe}
{side} when close >= close
"""
OPEN = "stoploss 40%\nmax_hold 700h\n"  # nothing but a delisting ends the trade


def ms(t: datetime) -> int:
    return int(t.timestamp() * 1000)


def prices(
    folder: Path, symbol: str, start: datetime, days: int, finer: datetime | None = None
) -> None:
    """Five files of a pair. Like `make delisted`, they have no candle while it was delisted.
    finer: until then SXP's prices have three decimals. Its last minute has only one price."""
    rng, price, rows = random.Random(symbol), 1.0, []
    for i in range(days * 1440):
        new = round(price * (1 + rng.gauss(0, 0.0004)), 4)
        wide = 0.0002
        if symbol == "SXPUSDT" and start + timedelta(minutes=i) == GONE:  # its last minute
            new, wide = round(0.99 * price, 4), 0.03 * price
        high, low = round(max(price, new) + wide, 4), round(min(price, new) - wide, 4)
        rows.append((ms(start) + i * M, price, high, low, new, rng.randint(1000, 90000) / 10))
        price = new
    names = ["date", "open", "high", "low", "close", "volume"]
    one = pl.DataFrame(rows, schema=names, orient="row")
    if finer and symbol == "SXPUSDT":
        early, last = pl.col("date") < ms(finer), pl.col("date") == ms(GONE)
        one = one.with_columns(
            pl.when(early).then(pl.col(c).round(3)).when(last).then(0.7537).otherwise(c).alias(c)
            for c in names[1:5]
        )
    funding = pl.DataFrame({"date": [ms(start + i * 8 * HOUR) for i in range(days * 3)]})
    lives = [(ms(p.listed), ms(p.delisted or datetime(2100, 1, 1))) for p in universe()[symbol]]
    alive = pl.any_horizontal(pl.col("date").is_between(a, b) for a, b in lives)
    funding = funding.with_columns(funding_rate=pl.lit(0.0001))
    save(folder, f"{symbol[:-4]}_USDT_USDT", one.filter(alive), funding.filter(alive))


def make(home: Path, start: datetime, days: int, finer: datetime | None = None) -> Made:
    """A snapshot, and the market list and margin table that `make listing` makes for it."""
    pairs = ["BTCUSDT", "SXPUSDT", "AERGOUSDT"]
    for symbol in pairs:
        prices(home / "raw" / "futures", symbol, start, days, finer)
    snapshot = freeze(home / "raw", pairs, home / "snapshots", made_up=True)
    folder = home / "markets"
    folder.mkdir()
    (folder / "binance-2026-01-01.json").write_bytes(MARKETS.read_bytes())
    tier = {"minNotional": 0, "maxNotional": 1e6, "maintenanceMarginRate": 0.004, "maxLeverage": 20}
    table = {"BTC/USDT:USDT": [{**tier, "info": {"cum": "0"}}]}
    (folder / "margin-tiers.json").write_text(json.dumps(table), encoding="utf-8")
    return snapshot, *write_files(snapshot, folder)


@pytest.fixture(scope="module")
def winter(tmp_path_factory: pytest.TempPathFactory) -> Made:
    """SXP is delisted on day 46 of 61."""
    return make(tmp_path_factory.mktemp("winter"), datetime(2025, 10, 20, tzinfo=UTC), 61)


@pytest.fixture(scope="module")
def spring(tmp_path_factory: pytest.TempPathFactory) -> Made:
    """AERGO is delisted on day 17 of 47 and comes back on day 37."""
    return make(tmp_path_factory.mktemp("spring"), datetime(2025, 3, 10, tzinfo=UTC), 47)


def run(
    made: Made, text: str, pairs: tuple[str, ...], days: Timerange, tmp: Path
) -> tuple[Result, Config, Path]:
    snapshot, markets, tiers = made
    s = parse(text)
    config = Config(snapshot, pairs, s.timeframe, **MONEY)  # type: ignore[arg-type]
    tmp.mkdir(exist_ok=True)
    result, _ = Freqtrade(markets, tiers).run(write(s, tmp), config, days, tmp / "registry")
    # The cost overlay takes these trades too: mark price, funding and volume are all there.
    assert len(reprice(result.trades, s, config, tiers)) == len(result.trades)
    return result, config, tiers


def candle(config: Config, pair: str, t: datetime, tf: str) -> dict[str, float]:
    file = config.snapshot / "futures" / f"{pair[:-4]}_USDT_USDT-{tf}-futures.feather"
    (row,) = read(file).filter(pl.col("date") == ms(t)).iter_rows(named=True)
    return dict(row)


@pytest.mark.parametrize(("timeframe", "side"), [("1h", "long"), ("5m", "short")])
def test_a_trade_ends_with_the_coin_and_frees_its_money(
    winter: Made, tmp_path: Path, timeframe: str, side: str
) -> None:
    text = HOLD.format(timeframe=timeframe, side=side) + OPEN
    days = Timerange(GONE - 2 * DAY, GONE + 2 * DAY)
    result, config, tiers = run(winter, text, ("SXPUSDT", "BTCUSDT"), days, tmp_path)
    sxp, btc = result.trades
    last = candle(config, "SXPUSDT", GONE, timeframe)
    assert last["close"] != last["open"]
    assert (sxp.pair, sxp.close_time, sxp.exit_reason) == ("SXPUSDT", GONE, "delisted")
    assert sxp.close_price == pytest.approx(last["close"])
    assert sxp.fee_close == sxp.fee_open > 0  # it costs what any exit costs
    # 900 of 1,000 USDT were in SXP. BTC could only open because they are free again.
    assert btc.pair == "BTCUSDT" and btc.open_time - GONE <= HOUR
    assert sxp.amount * sxp.open_price > 850 and btc.amount * btc.open_price > 700
    # Rule F1: the hash of each file that is laid over the container's is in the registry.
    logged = Registry(tmp_path / "registry" / "dev" / "trials.jsonl").verify()[0]["body"]["engine"]
    for path in winter[1:]:
        assert hashlib.sha256(path.read_bytes()).hexdigest() in logged and logged == result.engine


def test_a_loss_at_the_delisting_never_vanishes(tmp_path: Path) -> None:
    """Freqtrade rounds an exit to the tick of the month of the entry, here 0.001. That misses the
    only price of the last candle, 0.7537, and then the trade would never be reported."""
    start, finer = datetime(2025, 11, 25, tzinfo=UTC), datetime(2025, 12, 1, tzinfo=UTC)
    made = make(tmp_path, start, 14, finer)
    text = HOLD.format(timeframe="1h", side="long") + OPEN
    days = Timerange(finer - 2 * DAY, GONE + DAY)
    result, config, _ = run(made, text, ("SXPUSDT",), days, tmp_path)
    (sxp,) = result.trades
    last = candle(config, "SXPUSDT", GONE, "1h")
    assert last["low"] == last["high"] == 0.7537
    assert (sxp.close_time, sxp.exit_reason, sxp.close_price) == (GONE, "delisted", 0.7537)
    assert sxp.open_time < finer and sxp.profit < -100


def test_after_a_second_launch_a_coin_warms_up_again(spring: Made, tmp_path: Path) -> None:
    text = HOLD.format(timeframe="1h", side="long") + OPEN
    text = text.replace("close >= close", "sma(close, 30) > 0 * close")
    days = Timerange(PAUSE - 2 * DAY, BACK + 5 * DAY)
    result, config, _ = run(spring, text, ("AERGOUSDT",), days, tmp_path)
    first, second = result.trades
    assert (first.close_time, first.exit_reason) == (PAUSE, "delisted")
    assert first.close_price == pytest.approx(candle(config, "AERGOUSDT", PAUSE, "1h")["close"])
    assert second.open_time == BACK + 30 * HOUR


@pytest.mark.parametrize(
    ("name", "rest", "reason", "at"),
    [
        ("settled", OPEN, "delisted", "close"),
        ("stopped", "stoploss 2%\nmax_hold 700h\n", "stop_loss", 0.98),
        ("target", "stoploss 40%\ntake_profit 2%\nmax_hold 700h\n", "roi", 1.02),
        ("max_hold", "stoploss 40%\nmax_hold 2h\n", "roi", "open"),
        ("rule", "exit long when hour >= 9\nstoploss 40%\n", "delisted", "open"),
    ],
)
def test_what_comes_first_in_the_last_candle(
    winter: Made,
    tmp_path: Path,
    name: str,
    rest: str,
    reason: str,
    at: str | float,
) -> None:
    """The last candle goes 3% up and down, so it hits any stop or target of 2%."""
    text = HOLD.format(timeframe="1h", side="long") + rest
    days = Timerange(GONE - 3 * HOUR, GONE + DAY)
    result, config, _ = run(winter, text, ("SXPUSDT",), days, tmp_path)
    (t,) = result.trades
    last = candle(config, "SXPUSDT", GONE, "1h")
    assert last["low"] < 0.971 * last["open"] < last["close"] < last["open"] < last["high"]
    assert (t.open_time, t.close_time, t.exit_reason) == (GONE - 2 * HOUR, GONE, reason)
    price = last[at] if isinstance(at, str) else at * t.open_price
    assert t.close_price == pytest.approx(price, rel=1e-6 if isinstance(at, str) else 2e-3)


@pytest.mark.parametrize("later", [0, 1])
def test_the_bias_gates_work_across_a_delisting(spring: Made, tmp_path: Path, later: int) -> None:
    """later=1: a trade opens two candles before the end, so the check cuts the last candle."""
    snapshot, markets, tiers = spring
    s = parse("""dsl 1
strategy often
timeframe 1h
let base = ema(close, 5)
long when close > 0 * base
stoploss 5%
max_hold 4h
""")
    config = Config(snapshot, ("AERGOUSDT",), "1h", 1, 100.0, 1000.0)
    # The first 20 trades are checked, and the coin is delisted on the second day.
    days = Timerange(PAUSE - DAY + later * HOUR, BACK + 8 * DAY)
    path = write(s, tmp_path)
    engine = Freqtrade(markets, tiers)
    assert engine.check_bias(path, config, days, tmp_path / "registry") == ()
    result, _ = engine.run(path, config, days, tmp_path / "registry")
    assert "delisted" in [t.exit_reason for t in result.trades[:20]]


def test_both_coins_are_in_a_verdict(winter: Made, tmp_path: Path) -> None:
    snapshot, markets, tiers = winter
    idea = parse("""dsl 1
strategy with_delisted
timeframe 1h
let n = ??(2..30, default 4)
let k = ??(0.980..1.020, default 1.000)
long when close > k * ema(close, n) and funding_rate < 1
exit long when close < ema(close, n)
stoploss 5%
max_hold 12h
""")
    config = Config(snapshot, ("BTCUSDT", "SXPUSDT", "AERGOUSDT"), "1h", 3, 100.0, 1000.0)
    v = verdict(
        *(idea, Freqtrade(markets, tiers), config, 3, 5, tiers),
        *(tmp_path / "registry", tmp_path / "build"),
        train=30 * DAY,
        test=20 * DAY,
    )
    text = report(v)
    print(text)
    assert not v.blocked and len(v.steps) == 2
    # Nothing went wrong, but on random prices there may be too few winners for a PBO.
    assert all("configurations earned" in x for x in v.problems), v.problems
    assert not {"SXPUSDT", "AERGOUSDT"} & set(v.missing)
    assert {"SXPUSDT", "AERGOUSDT"} <= {t.trade.trade.pair for t in v.trades}
    for path in (markets, tiers):
        assert hashlib.sha256(path.read_bytes()).hexdigest() in text
