"""P7.12: 90 random strategies, to set beside the 30 that Claude thought up. No real data is read.

The design was committed before any of them ran: docs/spec/chance-check.md §1. Its numbers are here.
Usage: python tests/fixtures/random_rules.py        draw the texts again: random_rules.txt
       python tests/fixtures/random_rules.py table  how many of its 30 Claude needs
       python tests/fixtures/random_rules.py luck   how many earn by luck alone, on made-up coins
"""

import math
import random
import sys
from collections.abc import Callable
from concurrent.futures import ProcessPoolExecutor
from datetime import UTC, datetime
from functools import cache
from itertools import count
from math import comb
from pathlib import Path

import polars as pl
from dsl_reference import H, Reference, simulate

from valain.dsl.parser import Strategy, parse

SEED = "valain P7.12"
TEXTS = 90
FILE = Path(__file__).with_name("random_rules.txt")
# The frame of each of Claude's 30 texts, in their order: sides, conditions to enter (a window of
# hours is one), conditions to exit, longest hold in hours (0: none), stop in percent, and how often
# it trades on coin(). Random text i gets frame i, and after 30 they begin anew (D-040), so only the
# conditions differ.
FRAMES = (
    *(("LS", 1, 1, 0, 10, 32), ("LS", 2, 1, 72, 6, 57), ("L", 2, 1, 48, 8, 21)),
    *(("LS", 2, 1, 0, 5, 52), ("L", 3, 1, 120, 6, 5), ("LS", 2, 0, 48, 6, 26)),
    *(("LS", 2, 2, 0, 8, 36), ("LS", 2, 1, 72, 5, 112), ("LS", 2, 0, 24, 5, 30)),
    *(("LS", 2, 1, 72, 5, 30), ("LS", 2, 0, 8, 4, 156), ("LS", 2, 1, 96, 4, 83)),
    *(("LS", 1, 1, 0, 8, 37), ("L", 2, 1, 96, 7, 9), ("LS", 3, 0, 5, 4, 42)),
    *(("LS", 2, 1, 168, 8, 42), ("S", 3, 2, 120, 5, 61), ("LS", 3, 0, 6, 4, 140)),
    *(("LS", 2, 0, 48, 4, 4), ("LS", 2, 1, 72, 5, 105), ("LS", 2, 0, 96, 7, 30)),
    *(("LS", 2, 0, 120, 8, 27), ("L", 3, 0, 96, 6, 13), ("LS", 2, 0, 6, 4, 277)),
    *(("LS", 1, 1, 0, 10, 51), ("LS", 2, 1, 0, 8, 154), ("LS", 2, 0, 10, 4, 40)),
    *(("LS", 2, 2, 168, 8, 32), ("LS", 3, 0, 96, 5, 63), ("LS", 3, 0, 24, 5, 47)),
)
WINDOWS = (12, 24, 48, 72, 120, 168, 240)  # candles of 1h
WARMUP, YEAR = 2_494, 365 * 24  # candles: the most a text may need, and the year that is traded
LEAST = 5  # trades in that year on one coin: about 45 in three years on three coins
FEE = 0.0005
LATE = (
    0.0025  # coin() jumps 12 times an hour, on average this far past a stop: else stops would gain
)
WORLDS, SHARES = 40, (0.2, 0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 0.9)  # for `luck`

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


def frame(i: int) -> tuple[str, int, int, int, int, int]:
    return FRAMES[(i - 1) % len(FRAMES)]


def draw(i: int, attempt: int) -> str:
    """One text. Each kind of condition at most once, and at least one that says which way."""
    r = random.Random(f"{SEED} {i} {attempt}")
    sides, entries, exits, hold, stop, _ = frame(i)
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
def coin(world: int = 0, number: int = 0, years: int = 1) -> tuple[pl.DataFrame, pl.DataFrame]:
    """A made-up coin without any pattern to earn from: on average the price stays where it is, and
    only quiet and wild times take turns. The coins of one world move together (0.6), as real ones.

    The funding rate follows Binance's formula: exactly 0.0001 while the premium is within 0.05% of
    it. The premium lasts for days and is higher after a rise. How much so is a guess."""
    market, own = (random.Random(f"{SEED} {world} {who}") for who in ("market", number))
    start = int(datetime(2020, 1, 1, tzinfo=UTC).timestamp() * 1000)
    rows, rates, price, mood, crowd = [], [], 100.0, 0.0, 0.0
    for i in range(WARMUP + years * YEAR):
        if i % 8 == 0:
            crowd = 0.85 * crowd + 0.527 * own.gauss(0, 1)
            rise = math.log(price / rows[-72][4]) / 0.085 if i >= 72 else 0.0
            premium = 0.0001 + 0.0007 * (0.5 * rise + 0.866 * crowd)
            rates.append(premium + min(max(0.0001 - premium, -0.0005), 0.0005))
        mood = 0.98 * mood + market.gauss(0, 0.1)
        swing = 0.008 * math.exp(mood) / math.sqrt(12)
        path = [price]
        for _ in range(12):
            step = swing * (0.775 * market.gauss(0, 1) + 0.632 * own.gauss(0, 1))
            path.append(path[-1] * math.exp(step - swing**2 / 2))
        size = 1000 * math.exp(mood + own.gauss(0, 0.5))
        rows.append((start + i * H, price, max(path), min(path), path[-1], size))
        price = path[-1]
    names = ["date", "open", "high", "low", "close", "volume"]
    funding = {"date": range(start, start + len(rows) * H, 8 * H), "funding_rate": rates}
    return pl.DataFrame(rows, schema=names, orient="row"), pl.DataFrame(funding)


def trades(s: Strategy, *which: int) -> list[tuple]:
    candles, rates = coin(*which)
    return simulate(s, Reference(s, candles, candles, rates), WARMUP, FEE)


def texts() -> list[str]:
    """All 90. One is drawn again if on the made-up coin it trades less than half or more than twice
    as often as Claude's: else the costs of trading more would decide, and not the conditions. And
    if an earlier one enters by the same conditions."""
    out, known = [], set()
    for i in range(1, TEXTS + 1):
        often = frame(i)[-1]
        for attempt in count(1):
            text = draw(i, attempt)
            if (rule := entry_rule(text)) in known:
                continue
            if max(LEAST, often / 2) <= len(trades(parse(text))) <= 2 * often:
                break
        known.add(rule)
        out.append(text)
    return out


def entry_rule(text: str) -> frozenset[str]:
    way, _, rule = text.split("\n")[4].partition(" when ")
    return frozenset((way, *rule.split(" and ")))


def lucky(world: int, some: list[str] | None = None) -> int:
    """How many of the texts earn in a world where only luck can earn: three coins, three years,
    0.11% costs per trade. What is paid for funding is left out."""
    earned = 0
    for s in map(parse, some or saved()):
        gains = []
        for number in range(3):
            candles = coin(world, number, 3)[0]
            opened = dict(zip(candles["date"], candles["open"], strict=True))
            for begin, _, short, why, price in trades(s, world, number, 3):
                costs = 0.0011 + (LATE if why == "stop_loss" else 0)
                gains.append((-1 if short else 1) * (price / opened[begin] - 1) - costs)
        earned += len(gains) >= 30 and sum(gains) > 0
    return earned


def saved() -> list[str]:
    return ["dsl 1" + t.rstrip("\n") + "\n" for t in FILE.read_text("utf-8").split("dsl 1")[1:]]


def needed(chance: int, n: int = len(FRAMES), m: int = TEXTS) -> int | None:
    """How many of n ideas by Claude have to earn if `chance` of m random ones did: Fisher's exact
    test, one-sided, 5%. None: not even all of them would do."""
    for claude in range(n + 1):
        both = claude + chance
        as_good = sum(comb(n, k) * comb(m, both - k) for k in range(claude, min(n, both) + 1))
        if as_good / comb(n + m, both) <= 0.05:
            return claude
    return None


def noticed(claude: float, chance: float, n: int = len(FRAMES), m: int = TEXTS) -> float:
    """How often the check notices it if in truth these shares of the ideas earn."""

    def exactly(k: int, of: int, share: float) -> float:
        return comb(of, k) * share**k * (1 - share) ** (of - k)

    return sum(
        exactly(c, m, chance) * sum(exactly(k, n, claude) for k in range(least, n + 1))
        for c in range(m + 1)
        if (least := needed(c, n, m)) is not None
    )


if __name__ == "__main__":
    if sys.argv[1:] == ["table"]:
        print(*(f"{c} {needed(c)}" for c in range(TEXTS + 1)), sep="\n")
    elif sys.argv[1:] == ["luck"]:
        with ProcessPoolExecutor(4) as pool:
            found = list(pool.map(lucky, range(1, WORLDS + 1)))
        print(sorted(found), f"on average {sum(found) / WORLDS:.1f} of {TEXTS}")
        for chance in (0.1, 0.2, 0.3, 1 / 3, 0.4, 0.5):
            told = (f"{share:.0%}: {noticed(share, chance):.0%}" for share in SHARES)
            print(f"random {chance:.0%}, noticed if Claude's is", ", ".join(told))
    else:
        FILE.write_text("\n".join(texts()), "utf-8", newline="\n")
