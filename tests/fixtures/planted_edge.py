"""P7.5: a verdict on a made-up coin with a planted edge, and on the same coin without it.

The design was written down before any run: docs/spec/verdict-rule.md §5. Its numbers are here.
Usage: python tests/fixtures/planted_edge.py truth        what the edge is worth, without Freqtrade
       python tests/fixtures/planted_edge.py data         only make both coins
       python tests/fixtures/planted_edge.py strong|none  the full verdict, logged in registry/dev/
"""

import json
import math
import random
import sys
from array import array
from collections.abc import Iterator, Sequence
from concurrent.futures import ProcessPoolExecutor
from datetime import UTC, datetime
from pathlib import Path
from statistics import median, variance

import polars as pl
from futures_data import H, M, save

from valain.data_guard.snapshot import freeze
from valain.dsl.parser import parse
from valain.engine.base import Config
from valain.engine.freqtrade_adapter import Freqtrade
from valain.validation import verdict as rule
from valain.validation.dsr import deflated_sharpe, track
from valain.validation.pbo import pbo

ROOT = Path(__file__).resolve().parents[2]
STRATEGY = ROOT / "docs" / "examples" / "channel_breakout.dsl"
VALUES = range(20, 101)  # of its n
DAYS = 365 + 1835  # tested as long as the first verdict on real data: 21 windows
SEED = 1  # of the prices
DRIFT = {"strong": 0.0175, "none": 0.0}  # how far a trend moves the price per day
TREND = 10  # days: the mean length of a trend
NOISE = 0.03  # volatility per day
TURNOVER = 100e6  # USDT per day
FUNDING = 0.0001  # the mean rate, every 8 hours
Candle = tuple[float, float, float, float, float]  # open, high, low, close, volume


def minutes(seed: int, days: int, drift: float) -> Iterator[Candle]:
    """The drift changes nothing but how far the trends go."""
    noise, trends, crowd = (random.Random(f"{seed} {what}") for what in ("noise", "trend", "crowd"))
    price, side, left = 2000.0, 1, 0.0
    for _ in range(days * 24):
        # One hour in six is busy, by chance: the strategy opens trades only after such an hour.
        traded = TURNOVER / 1440 * (2.25 if crowd.random() < 1 / 6 else 0.75)
        for _ in range(60):
            if left <= 0:
                side, left = -side, trends.expovariate(1 / (TREND * 1440))
            left -= 1
            move = side * drift / 1440 + noise.gauss(0, NOISE / math.sqrt(1440))
            close = round(price * math.exp(move), 3)
            high, low = max(price, close) * 1.0002, min(price, close) * 0.9998
            yield price, round(high, 3), round(low, 3), close, traded / close
            price = close


def make(home: Path, drift: float, days: int = DAYS) -> Path:
    """A project folder with this coin as BTCUSDT. Its days end where the holdout would start."""
    columns = [array("d") for _ in range(5)]
    for candle in minutes(SEED, days, drift):
        for column, x in zip(columns, candle, strict=True):
            column.append(x)
    end = int(datetime(2026, 1, 1, tzinfo=UTC).timestamp() * 1000)
    names = ("open", "high", "low", "close", "volume")
    one = pl.DataFrame(
        {"date": range(end - days * 24 * H, end, M), **dict(zip(names, columns, strict=True))}
    )
    times, rates = range(end - days * 24 * H, end, 8 * H), random.Random(f"{SEED} funding")
    funding = {"date": times, "funding_rate": [FUNDING * rates.gauss(1, 1) for _ in times]}
    save(home / "raw" / "futures", "BTC_USDT_USDT", one, pl.DataFrame(funding))
    tier = {"maintenanceMarginRate": 0.004, "info": {"cum": "0"}}
    (home / "margin-tiers.json").write_text(json.dumps({"BTC/USDT:USDT": [tier]}))
    return freeze(home / "raw", ["BTCUSDT"], home / "data" / "snapshots", made_up=True)


def judge(name: str) -> None:
    """The verdict with everything as on real data, and the money of the first real one."""
    home = ROOT / "build" / "planted" / name
    config = Config(make(home, DRIFT[name]), ("BTCUSDT",), "1h", 1, 1000.0, 10_000.0)
    v = rule.verdict(
        parse(STRATEGY.read_text("utf-8")),
        Freqtrade(Path(__file__).with_name("binance_markets.json")),
        config,
        rule.EPOCHS,
        rule.SEED,
        home / "margin-tiers.json",
        ROOT / "registry",
        home / "strategies",
        say=lambda line: print(f"{datetime.now(UTC):%H:%M:%S} {line}", flush=True),
    )
    print(rule.report(v), rule.save(v, ROOT / "reports" / "planted"), sep="\n")


def earned(hours: Sequence[Candle], n: int) -> list[float]:
    """What the strategy earns each day with this n, per USDT of position, after about real costs.

    A second, much simpler backtest: no liquidation, funding at its mean, and the same impact for
    every order. Signals at the close of a candle fill at the next open, as in dsl.md.
    """
    opened, high, low, close, volume = (pl.Series(x) for x in zip(*hours, strict=True))
    busy = volume * close > TURNOVER / 24
    top, bottom = (
        [close > high.rolling_max(k).shift(1), close < low.rolling_min(k).shift(1)] for k in (n, 20)
    )
    long, short, up, down = (
        s.fill_null(False).to_list() for s in (top[0] & busy, top[1] & busy, bottom[0], bottom[1])
    )
    cost = 0.0005 + NOISE * math.sqrt(2000 / TURNOVER)  # fee and market impact of one order
    side, entry, booked, before, days = 0, 1.0, 0.0, 0.0, []
    prices = opened.to_list()
    for i, (o, h, lo) in enumerate(zip(prices, high.to_list(), low.to_list(), strict=True)):
        if i and i % 24 == 0:
            worth = booked + side * (o / entry - 1)
            days.append(worth - before)
            before = worth
        booked -= side * FUNDING * (i % 8 == 0)
        if i and (down if side == 1 else up)[i - 1] and side:
            booked += side * (o / entry - 1) - cost
            side = 0
        if i and not side and long[i - 1] != short[i - 1]:
            side, entry = (1 if long[i - 1] else -1), o
            booked -= cost
        if side and side * ((lo if side == 1 else h) / entry - 1) <= -0.08:  # the stop
            booked -= 0.08 + cost
            side = 0
    return days


def path(seed: int, drift: float) -> tuple[dict[int, list[float]], float, float, int]:
    """One made-up history: days earned with every n, then DSR, PBO and earners by our own rule."""
    hours, candles = [], minutes(seed, DAYS, drift)
    for _ in range(DAYS * 24):
        o, h, lo, c, v = zip(*(next(candles) for _ in range(60)), strict=True)
        hours.append((o[0], max(h), min(lo), c[-1], sum(v)))
    tries = {n: earned(hours, n) for n in VALUES}
    tested: list[float] = []
    for start in range(0, DAYS - 365, 90):
        now = start + 365
        best = max(VALUES, key=lambda n: rule.sharpe(tries[n][start:now]))
        tested += tries[best][now : now + 90]
    drawn = [tries[n][365:] for n in random.Random(seed).sample(VALUES, rule.CONFIGURATIONS)]
    good = [t for t in drawn if sum(t) > 0]
    spread = max(1 / (len(tested) - 1), variance(map(rule.sharpe, drawn)))
    dsr = deflated_sharpe(track(tested), 1520, spread)  # as many trials as the first real verdict
    return tries, dsr, pbo(good) if len(good) >= rule.MIN_EARNED else math.nan, len(good)


def truth(paths: int = 40) -> None:
    for name, drift in DRIFT.items():
        with ProcessPoolExecutor(8) as pool:  # seeds that no verdict uses
            seeds = range(101, 101 + paths)
            found = list(pool.map(path, seeds, [drift] * paths))
        print(f"{name}: true Sharpe ratio per year after costs, from {paths} x {DAYS} days")
        for n in VALUES[::10]:
            each = [track(tries[n]).sharpe * math.sqrt(365) for tries, *_ in found]
            whole = track([x for tries, *_ in found for x in tries[n]]).sharpe * math.sqrt(365)
            print(f"  n = {n}: {whole:.2f}, single histories {min(each):.2f} to {max(each):.2f}")
        dsr, odds, good = ([f[i] for f in found] for i in (1, 2, 3))
        known = [x for x in odds if not math.isnan(x)]
        print(f"  DSR: median {median(dsr):.4f}, 0.95 or more in {sum(x >= 0.95 for x in dsr)}")
        print(f"  10 or more of the 30 configurations earned in {len(known)}")
        if known:
            low = sum(x <= 0.05 for x in known)
            print(f"  PBO: {min(known):.2f} to {max(known):.2f}, median {median(known):.2f}")
            print(f"  PBO of 0.05 or less in {low}; fewest earners {min(good)}")


if __name__ == "__main__":
    match sys.argv[1:]:
        case ["truth"]:
            truth()
        case ["data"]:
            for name, drift in DRIFT.items():
                print(name, make(ROOT / "build" / "planted" / name, drift).name)
        case [("strong" | "none") as name]:
            judge(name)
        case _:
            sys.exit(__doc__)
