"""P7.12: 30 random strategies, to set beside the 30 that Claude thought up. No real data is read.

The design was committed before any of them ran: docs/spec/chance-check.md §1. Its numbers are here.
Usage: python tests/fixtures/random_rules.py        draw the texts again: random_rules.txt
       python tests/fixtures/random_rules.py table  how many of its 30 Claude needs
"""

import math
import random
import sys
from collections.abc import Callable
from datetime import UTC, datetime
from functools import cache
from math import comb
from pathlib import Path

import polars as pl
from dsl_reference import H, Reference, simulate

from valain.dsl.parser import Strategy, parse

SEED = "valain P7.12"
FILE = Path(__file__).with_name("random_rules.txt")
# The frame of each of Claude's 30 texts, in their order: sides, conditions to enter (a window of
# hours is one), conditions to exit, longest hold in hours (0: none), stop in percent, and how often
# it trades on coin(). Random text i gets frame i, so only the conditions differ.
FRAMES = (
    *(("LS", 1, 1, 0, 10, 36), ("LS", 2, 1, 72, 6, 8), ("L", 2, 1, 48, 8, 22)),
    *(("LS", 2, 1, 0, 5, 55), ("L", 3, 1, 120, 6, 4), ("LS", 2, 0, 48, 6, 24)),
    *(("LS", 2, 2, 0, 8, 8), ("LS", 2, 1, 72, 5, 123), ("LS", 2, 0, 24, 5, 37)),
    *(("LS", 2, 1, 72, 5, 39), ("LS", 2, 0, 8, 4, 137), ("LS", 2, 1, 96, 4, 79)),
    *(("LS", 1, 1, 0, 8, 37), ("L", 2, 1, 96, 7, 14), ("LS", 3, 0, 5, 4, 41)),
    *(("LS", 2, 1, 168, 8, 81), ("S", 3, 2, 120, 5, 54), ("LS", 3, 0, 6, 4, 43)),
    *(("LS", 2, 0, 48, 4, 4), ("LS", 2, 1, 72, 5, 115), ("LS", 2, 0, 96, 7, 28)),
    *(("LS", 2, 0, 120, 8, 27), ("L", 3, 0, 96, 6, 15), ("LS", 2, 0, 6, 4, 267)),
    *(("LS", 1, 1, 0, 10, 41), ("LS", 2, 1, 0, 8, 151), ("LS", 2, 0, 10, 4, 35)),
    *(("LS", 2, 2, 168, 8, 73), ("LS", 3, 0, 96, 5, 67), ("LS", 3, 0, 24, 5, 58)),
)
WINDOWS = (12, 24, 48, 72, 120, 168, 240)  # candles of 1h
WARMUP, YEAR = 2_494, 365 * 24  # candles: the most a text may need, and the year that is traded
LEAST = 5  # trades in that year on one coin: about 45 in three years on three coins
FEE = 0.0005

Pair = tuple[str, str]  # the condition for one side, and its mirror image for the other


def average(r: random.Random) -> Pair:
    n = r.choice(WINDOWS)
    return f"close > ema(close, {n})", f"close < ema(close, {n})"


def two_averages(r: random.Random) -> Pair:
    fast, slow = (f"ema(close, {n})" for n in sorted(r.sample(WINDOWS, 2)))
    return f"{fast} > {slow}", f"{fast} < {slow}"


def new_extreme(r: random.Random) -> Pair:
    n = r.choice(WINDOWS)
    return f"close > ago(highest(high, {n}), 1)", f"close < ago(lowest(low, {n}), 1)"


def change(r: random.Random) -> Pair:
    n = r.choice(WINDOWS)
    return f"close > ago(close, {n})", f"close < ago(close, {n})"


def stretch(r: random.Random) -> Pair:
    n, k = r.choice(WINDOWS), r.choice(("1.0", "1.5", "2.0"))
    far = f"(close - sma(close, {n})) / stdev(close, {n})"
    return f"{far} > {k}", f"{far} < -{k}"


def strength(r: random.Random) -> Pair:
    n, x = r.choice((14, 24)), r.choice((5, 10, 15, 20))
    return f"rsi(close, {n}) > {50 + x}", f"rsi(close, {n}) < {50 - x}"


def candle(r: random.Random) -> Pair:
    k = r.choice(("0.5", "1.0", "1.5"))
    return f"close - open > {k} * atr(24)", f"close - open < -{k} * atr(24)"


def funding(r: random.Random) -> Pair:
    """Mirrored at 0.0001, the usual rate."""
    high, low = r.choice((("0.00015", "0.00005"), ("0.0002", "0"), ("0.0003", "-0.0001")))
    return f"funding_rate > {high}", f"funding_rate < {low}"


def volume(r: random.Random) -> Pair:
    n, k = r.choice((24, 72, 168)), r.choice(("0.5", "1.0", "1.5", "2.0"))
    return f"volume > {k} * sma(volume, {n})", f"volume < {k} * sma(volume, {n})"


def swings(r: random.Random) -> Pair:
    k = r.choice(("0.8", "1.0", "1.2"))
    return f"atr(24) > {k} * atr(168)", f"atr(24) < {k} * atr(168)"


def hours(r: random.Random) -> Pair:
    long = r.choice((1, 4, 8))
    first = r.randrange(25 - long)
    window = f"hour >= {first} and hour < {first + long}"
    return window, window


def days(_: random.Random) -> Pair:
    return "weekday < 5", "weekday >= 5"


SIDED = (average, two_averages, new_extreme, change, stretch, strength, candle, funding)
SIDELESS = (volume, swings, hours, days)  # say when, not which way: the same for both sides
Kind = Callable[[random.Random], Pair]


def draw(i: int, attempt: int) -> str:
    """One text. Each kind of condition at most once, and at least one that says which way."""
    r = random.Random(f"{SEED} {i} {attempt}")
    sides, entries, exits, hold, stop, _ = FRAMES[i - 1]
    first = r.choice(SIDED)
    entry: list[Kind] = [first, *r.sample([k for k in SIDED + SIDELESS if k != first], entries - 1)]
    leave: list[Kind] = r.sample([k for k in SIDED if k not in entry], exits)

    def drawn(kinds: list[Kind]) -> list[Pair]:
        out = []
        for kind in kinds:
            pair = kind(r)
            pair = pair if r.random() < 0.5 else pair[::-1]  # either way, with the same chance
            out.append(pair if kind in SIDED else (pair[0], pair[0]))
        return out

    ways = [(way, s) for s, way in enumerate(("long", "short")) if "LS"[s] in sides]
    into, out = drawn(entry), drawn(leave)
    lines = ["dsl 1", f"strategy random_{i:02}", "timeframe 1h", ""]
    lines += [f"{way} when {' and '.join(p[s] for p in into)}" for way, s in ways]
    lines += [f"exit {way} when {' or '.join(p[s] for p in out)}" for way, s in ways if out]
    lines += ["", f"stoploss {stop}%", *([f"max_hold {hold}h"] if hold else [])]
    return "\n".join(lines) + "\n"


@cache
def coin() -> tuple[pl.DataFrame, pl.DataFrame]:
    """A made-up coin without any pattern to earn from: only quiet and wild times take turns."""
    r = random.Random(f"{SEED} coin")
    start = int(datetime(2020, 1, 1, tzinfo=UTC).timestamp() * 1000)
    rows, price, mood = [], 100.0, 0.0
    for i in range(WARMUP + YEAR):
        mood = 0.98 * mood + r.gauss(0, 0.1)
        path = [price]
        for _ in range(12):
            path.append(path[-1] * math.exp(r.gauss(0, 0.008 * math.exp(mood) / math.sqrt(12))))
        size = 1000 * math.exp(mood + r.gauss(0, 0.5))
        rows.append((start + i * H, price, max(path), min(path), path[-1], size))
        price = path[-1]
    names = ["date", "open", "high", "low", "close", "volume"]
    times = range(start, start + len(rows) * H, 8 * H)
    rates = {"date": times, "funding_rate": [r.gauss(0.0001, 0.00015) for _ in times]}
    return pl.DataFrame(rows, schema=names, orient="row"), pl.DataFrame(rates)


def trades(s: Strategy) -> int:
    candles, rates = coin()
    return len(simulate(s, Reference(s, candles, candles, rates), WARMUP, FEE))


def texts() -> list[str]:
    """The 30. One that trades less than half or more than twice as often as Claude's on the made-up
    coin is drawn again: else the costs of trading more would decide, and not the conditions."""
    out = []
    for i, (*_, often) in enumerate(FRAMES, 1):
        attempt = 1
        while not max(LEAST, often / 2) <= trades(parse(text := draw(i, attempt))) <= 2 * often:
            attempt += 1
        out.append(text)
    return out


def saved() -> list[str]:
    return ["dsl 1" + t.rstrip("\n") + "\n" for t in FILE.read_text("utf-8").split("dsl 1")[1:]]


def needed(chance: int, n: int = 30) -> int | None:
    """How many of n ideas by Claude have to earn if `chance` of n random ones did: Fisher's exact
    test, one-sided, 5%. None: not even all of them would do."""
    for claude in range(n + 1):
        both = claude + chance
        as_good = sum(comb(n, k) * comb(n, both - k) for k in range(claude, min(n, both) + 1))
        if as_good / comb(2 * n, both) <= 0.05:
            return claude
    return None


if __name__ == "__main__":
    if sys.argv[1:] == ["table"]:
        print(*(f"{c} {needed(c)}" for c in range(31)), sep="\n")
    else:
        FILE.write_text("\n".join(texts()), "utf-8", newline="\n")
