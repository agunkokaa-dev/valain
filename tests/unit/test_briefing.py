"""P10.30, P10.31, P10.34: every number and sentence of the market briefing, worked out again.

Written from docs/spec/briefing.md alone, without reading briefing.mjs. If the two differ, the spec
decides which one is wrong. A question without an answer is None here. "shown": the numbers in the
other two texts, `more` and `saw`, in their order. The spec leaves the words around them open.
"""

import json
import math
import os
import random
import re
import shutil
import subprocess
from collections.abc import Callable, Iterator
from dataclasses import asdict, dataclass, field
from datetime import UTC, datetime
from fractions import Fraction
from pathlib import Path
from statistics import median, quantiles
from typing import Any

import polars as pl
import pytest
from dsl_reference import Reference

from valain.app import market
from valain.dsl.parser import parse

H, M5 = 3_600_000, 300_000
FRESH = int(datetime(2027, 1, 1, tzinfo=UTC).timestamp() * 1000)
QUESTIONS = ("trend", "mood", "crowd", "push", "jump")
CHECK = Path(__file__).with_name("briefing_check.mjs")
type Row = list[Any]
type Missing = float | None

pytestmark = pytest.mark.skipif(
    not shutil.which("node") and "CI" not in os.environ, reason="needs node"
)


@dataclass
class Case:
    """What Binance answered. now: when the page looks; c: the end of the last closed hour."""

    name: str
    now: int
    c: int
    coin: str = "BTC"
    klines: list[Row] = field(default_factory=list)
    funding: list[dict[str, Any]] = field(default_factory=list)
    five: list[Row] = field(default_factory=list)
    book: dict[str, Any] | None = None
    changes: list[dict[str, list[list[str]]]] = field(default_factory=list)
    lost: bool = False  # the feed has lost the thread of the book


# ---- What the spec says --------------------------------------------------------------------------


def sma(xs: list[Any], i: int, n: int) -> Any:
    part = xs[i - n + 1 : i + 1]
    if None in part:
        return None
    return (sum(part) if isinstance(part[0], Fraction) else math.fsum(part)) / n


def by_hour(case: Case, column: int) -> list[Missing]:
    """At the close of each hour from c - 1345 h to c; None for an hour that is missing."""
    known = {row[0] + H: float(row[column]) for row in case.klines[:-1]}
    return [known.get(case.c - k * H) for k in range(1345, -1, -1)]


def trend(case: Case) -> dict[str, Any] | None:
    closes = by_hour(case, 4)[-673:]
    if None in closes:
        return None
    mark = closes[0]
    line = [p / mark - 1 for p in closes]
    change = line[-1]
    size = "less than 0.1%" if abs(change) < 0.0005 else f"{abs(change):.1%}"
    way = "Higher" if change > 0 else "Lower"
    return {
        "change": change,
        "mark": mark,
        "line": line,
        "short": f"{way} by {size}" if change else "The same price",
        "say": f"{way} than 28 days ago, by {size}."
        if change
        else "At the same price as 28 days ago.",
        "rule": f"close {'>' if change > 0 else '<'} ago(close, 672)" if change else None,
        "shown": {
            "more": [28, mark, closes[-1]],
            "saw": [max(abs(change), 0.001), 28] if change else [28],
        },
    }


def mood(case: Case) -> dict[str, Any] | None:
    closes, volumes = by_hour(case, 4), by_hour(case, 5)
    m: list[Missing] = [None]
    for before, now in zip(closes, closes[1:], strict=False):
        m.append(None if before is None or now is None else abs(now / before - 1))

    def at(i: int) -> dict[str, float] | None:
        move, moves, trade, trades = (sma(x, i, n) for x in (m, volumes) for n in (24, 672))
        if None in (move, moves, trade, trades) or not moves or not trades:
            return None
        return {"moves": move / moves, "trading": trade / trades}

    line = [at(i) for i in range(673, 1346)]
    if (now := line[-1]) is None:
        return None
    wild, busy = now["moves"] >= 1, now["trading"] >= 1
    size = "abs(close / ago(close, 1) - 1)"
    return now | {
        "line": line,
        "short": f"{'Wild' if wild else 'Calm'} and {'busy' if busy else 'quiet'}",
        "say": f"{'Wild' if wild else 'Calm'} and {'busy' if busy else 'quiet'}.",
        "rule": f"sma({size}, 24) {'>=' if wild else '<'} sma({size}, 672)"
        f" and sma(volume, 24) {'>=' if busy else '<'} sma(volume, 672)",
        # What is below normal never shows as 1.00
        "shown": dict.fromkeys(
            ("more", "saw"), [24, *(0.99 if 0.99 < x < 1 else x for x in now.values())]
        ),
    }


def crowd(case: Case) -> dict[str, Any] | None:
    # Fractions of the texts, so that rates that cancel out are 0 and equal ones are the same.
    events = settled(case.funding)

    def held(x: int) -> tuple[int, Fraction] | None:
        """The last one settled before the candle that closes at x closed."""
        return max((e for e in events if e[0] < x), default=None)

    hours = [held(case.c - k * H) for k in range(695, -1, -1)]
    if None in hours[-672:]:
        return None
    times = sorted({e[0] for e in hours[-672:] if e})
    gaps = {b - a for a, b in zip(times, times[1:], strict=False)}
    if len(gaps) != 1 or case.c - times[-1] > min(gaps):
        return None
    rates = [e and e[1] for e in hours]
    line = [sma(rates, i, 24) if i >= 23 else None for i in range(23, 696)]
    rate, normal, before = line[-1], sma(rates, 695, 672), [line[-1 - 24 * k] for k in range(1, 28)]
    sign = 1 if rate > 0 else -1
    same = sum(abs(r - rate) <= 1e-12 for r in before)
    less = sum(sign * r < sign * rate - 1e-12 for r in before)
    low, mid, high = quantiles([r for r in line if r is not None], n=4, method="inclusive")
    every, who = gaps.pop() // H, "Longs pay shorts" if rate > 0 else "Shorts pay longs"
    answer = {
        "rate": rate,
        "every": every,
        "line": line,
        "usual": {"low": low, "mid": mid, "high": high},
        "rule": None
        if abs(rate - normal) <= 1e-12
        else f"sma(funding_rate, 24) {'>' if rate > normal else '<'} sma(funding_rate, 672)",
    }
    if not rate:
        return answer | {
            "short": "Neither side",
            "say": "Neither side pays the other.",
            "shown": dict.fromkeys(("more", "saw"), [28, normal]),
        }
    tie = f" and the same as on {same}" if same else ""
    size = "less than 0.0001%" if abs(rate) < 5e-7 else f"{float(abs(rate)) * 100:.4f}%"
    say = f"{who} {size} every {every} hour{'s' * (every > 1)}"
    say += f", more than on {less} of the 27 days before{tie}."
    facts = [max(abs(rate), 1e-6), every, less, 27, *([same] if same else [])]
    shown = {"more": [28, normal], "saw": [*facts, 28, normal]}
    short = "Longs pay" if rate > 0 else "Shorts pay"
    return answer | {"less": less, "same": same, "short": short, "say": say, "shown": shown}


def push(case: Case) -> dict[str, Any] | None:
    # Of each closed candle: when it closed, open, close, bought and sold in dollars
    rows = [
        (k[0] + M5, float(k[1]), float(k[4]), float(k[10]), float(k[7]) - float(k[10]))
        for k in case.five
        if k[0] + M5 <= case.now
    ][-288:]
    if len(rows) < 288 or rows[-1][0] - rows[0][0] != 287 * M5 or case.now - rows[-1][0] > 2 * M5:
        return None

    def net(block: list[Any]) -> float:
        bought, sold = (math.fsum(r[i] for r in block) for i in (3, 4))
        return (bought - sold) / (bought + sold) if bought + sold else 0.0

    blocks = [rows[i : i + 12] for i in range(0, 288, 12)]
    nets, moves = [net(b) for b in blocks], [b[-1][2] / b[0][1] - 1 for b in blocks]
    usual_net, usual_move = (median(abs(x) for x in xs[:-1]) for xs in (nets, moves))
    even, flat = abs(nets[-1]) <= usual_net / 2, abs(moves[-1]) <= usual_move / 2
    side = 0 if even else 1 if nets[-1] > 0 else -1
    way = 0 if flat else 1 if moves[-1] > 0 else -1
    line = [
        {"t": t, "move": close / rows[0][1] - 1, "bought": bought, "sold": sold}
        for t, _, close, bought, sold in rows
    ]
    who = {
        1: "More bought than sold",
        -1: "More sold than bought",
        0: "About as much bought as sold",
    }
    # "and" if the price does what the pushing side wants, or nothing if nobody pushes
    price = {0: "the price is flat", 1: "the price rose", -1: "the price fell"}[way]
    bought, sold = (math.fsum(r[i] for r in blocks[-1]) for i in (3, 4))
    return {
        "net": nets[-1],
        "move": moves[-1],
        "usualNet": usual_net,
        "usualMove": usual_move,
        "bought": bought,
        "sold": sold,
        "blocks": [
            {
                "from": b[0][0] - M5,
                "to": b[-1][0],
                "bought": math.fsum(r[3] for r in b),
                "sold": math.fsum(r[4] for r in b),
                "net": n,
                "move": m,
            }
            for b, n, m in zip(blocks, nets, moves, strict=True)
        ],
        "line": line,
        "short": {1: "Buyers", -1: "Sellers", 0: "Neither side"}[side],
        "say": f"{who[side]} in the last hour, {'and' if side == way else 'but'} {price}.",
        "rule": None,
        "shown": {"more": [bought, sold, moves[-1], usual_move], "saw": [bought, sold]},
    }


def jump(case: Case) -> dict[str, Any] | None:
    if case.book is None or case.lost:
        return None
    sides = [{float(p): float(q) for p, q in case.book[s]} for s in ("bids", "asks")]
    if not all(sides):
        return None
    # As feed.mjs: with fewer than 1,000 prices the book is complete
    lo = min(sides[0]) if len(case.book["bids"]) == 1000 else 0
    hi = max(sides[1]) if len(case.book["asks"]) == 1000 else math.inf
    then = (max(sides[0]) + min(sides[1])) / 2
    for change in case.changes:
        for side, rows in zip(sides, (change["b"], change["a"]), strict=True):
            for p, q in rows:
                side[float(p)] = float(q)
    bids, asks = ({p: q for p, q in side.items() if q} for side in sides)
    reach = min(then - lo, hi - then) / then
    steps = [s for s in (0.0001, 0.0002, 0.0005, 0.001) if 10 * s <= reach / 2]
    if not steps:
        return None
    step, mid = steps[-1], (max(bids) + min(asks)) / 2
    if mid * (1 - 10 * step) < lo or mid * (1 + 10 * step) > hi:
        return None  # the price has moved to where the last steps aren't known

    def within(side: dict[float, float], k: int) -> float:
        if side is asks:
            return math.fsum(p * q for p, q in side.items() if p < mid * (1 + k * step))
        return math.fsum(p * q for p, q in side.items() if p > mid * (1 - k * step))

    above, below = ([within(s, k + 1) - within(s, k) for k in range(10)] for s in (asks, bids))
    usual, most = median(above + below), max(above + below)
    out, short = None, "No place stands out"
    say = f"No price stands out within {number(1000 * step)}% above and below."
    if most >= 3 * usual:
        side, orders, sums = ("above", "sell", above) if most in above else ("below", "buy", below)
        k = sums.index(most)
        out = {"side": side, "k": k}
        near, far = number(100 * step * k), number(100 * step * (k + 1))
        short = f"{f'{near}%' if k else 'Right'} {side}"
        say = f"Many {orders} orders wait {near}% to {far}% {side} the price."
    return {
        "step": step,
        "above": above,
        "below": below,
        "usual": usual,
        "out": out,
        "short": short,
        "say": say,
        "rule": None,
        "shown": {"more": [most, usual, step], "saw": [most]},
    }


def number(x: float) -> str:
    return f"{x:.2f}".rstrip("0").rstrip(".")


def settled(funding: list[dict[str, Any]]) -> list[tuple[int, Fraction]]:
    """Rounded to the full hour"""
    return [((e["fundingTime"] + H // 2) // H * H, Fraction(e["fundingRate"])) for e in funding]


# ---- The cases -----------------------------------------------------------------------------------


def hourly(c: int, closes: list[str], volumes: list[str], *missing: int) -> list[Row]:
    """The hours up to c, without those that closed `missing` hours before it, and the one that is
    still running. What no question may use is far off, so that using it shows."""
    start = c - len(closes) * H
    rows = [
        [start + i * H, "7", "9", "5", p, v, start + i * H + H - 1, "3", 1, "2", "1", "0"]
        for i, (p, v) in enumerate(zip([*closes, "1"], [*volumes, "9999999"], strict=True))
    ]
    return [row for row in rows if (c - row[0]) // H - 1 not in missing]


def walk(rng: random.Random, hours: int, price: float, places: int, day: float = 1) -> list[str]:
    """Closes. day: how much wilder than usual the last one is."""
    out = []
    for left in range(hours, 0, -1):
        price *= math.exp(rng.gauss(0, 0.006 * (day if left <= 24 else 1)))
        out.append(f"{price:.{places}f}")
    return out


def amounts(rng: random.Random, hours: int, day: float = 1) -> list[str]:
    return [
        f"{rng.lognormvariate(6, 0.6) * (day if left <= 24 else 1):.3f}"
        for left in range(hours, 0, -1)
    ]


def paid(
    rng: random.Random, c: int, rate: Callable[[int], float], every: Callable[[int], int]
) -> list[dict[str, Any]]:
    """The payments of the last 720 hours. Both functions get how many hours before c it was. The
    one at c itself doesn't count yet, so it is far off."""
    return [
        {
            "symbol": "BTCUSDT",
            "fundingTime": c - ago * H + rng.randint(-5, 15),
            "fundingRate": f"{rate(ago) if ago else 0.03:.8f}",
        }
        for ago in range(720, -1, -1)
        if (c // H - ago) % every(ago) == 0
    ]


def markets(rng: random.Random) -> Iterator[Case]:
    """Questions 1 to 3"""

    def case(
        name: str,
        closes: list[str],
        volumes: list[str],
        *missing: int,
        c: int = 0,
        rate: Callable[[int], float] = lambda _: rng.gauss(0.00005, 0.0001),
        every: Callable[[int], int] = lambda _: 8,
        coin: str = "BTC",
    ) -> Case:
        c = c or FRESH + rng.randrange(1500, 3000) * H
        rows = hourly(c, closes, volumes, *missing)
        return Case(name, c + rng.randrange(H), c, coin, rows, paid(rng, c, rate, every))

    def any_case(name: str, *missing: int, hours: int = 1400, **more: Any) -> Case:
        return case(name, walk(rng, hours, 90_000, 2), amounts(rng, hours), *missing, **more)

    coins = {"BTC": (90_000, 2), "ETH": (3_000, 2), "SOL": (150, 3), "WIF": (0.5, 5)}
    for i in range(8):
        coin, (price, places) = [*coins.items()][i % 4]
        yield case(
            f"random {i}",
            walk(rng, 1400, price, places, rng.uniform(0.3, 2)),
            amounts(rng, 1400, rng.uniform(0.3, 2)),
            coin=coin,
        )
    for day in (0.3, 3):
        for busy in (0.3, 3):
            closes, volumes = walk(rng, 1400, 90_000, 2, day), amounts(rng, 1400, busy)
            yield case(f"moves x{day}, volume x{busy}", closes, volumes)
    for change in (0.0003, -0.0003, 0.0006, -0.0006, 0.3, -0.3, 0):
        closes = walk(rng, 1400, 90_000, 2)
        closes[-673] = f"{float(closes[-1]) / (1 + change):.2f}"
        yield case(f"change {change}", closes, amounts(rng, 1400))

    for hours in (672, 673, 674, 100, 1, 0):
        yield any_case(f"{hours} closed hours", hours=hours)
    yield Case("nothing yet", FRESH - 24 * H, FRESH - 24 * H)
    yield Case("empty answers", FRESH + 2000 * H + 5, FRESH + 2000 * H)
    for ago in (1, 23, 24, 300, 671, 672, 673, 674, 1000, 1344, 1345):
        yield any_case(f"the hour {ago} before c is missing", ago)

    still, none = ["64000.0"], ["0.000"]
    yield case("no volume", walk(rng, 1400, 90_000, 2), none * 1400)
    yield case("no volume on the last day", walk(rng, 1400, 90_000, 2), ["5.1"] * 1376 + none * 24)
    yield case("no movement", still * 1400, amounts(rng, 1400))
    yield case(
        "no movement on the last day", ["64000.1", "64000.0"] * 688 + still * 24, ["5"] * 1400
    )
    yield case("as always, to the last digit", ["64", "128"] * 700, ["5"] * 1400)
    # 0.998 times normal is calm and quiet, and may not show as 1.00
    steps = ["64", "128"] * 688 + ["64", "127.7"] * 12
    yield case("just under normal", steps, ["5"] * 1376 + ["4.99"] * 24)
    # Between two lively times nothing happens for more than 28 days
    parts = [walk(rng, n, 64_000, 2) for n in (200, 300)]
    lively = [amounts(rng, n) for n in (200, 300)]
    yield case(
        "frozen, then awake", parts[0] + still * 900 + parts[1], lively[0] + none * 900 + lively[1]
    )
    yield case("awake, then frozen", parts[0] + still * 900, lively[0] + none * 900)

    for hour in range(8):  # of the day; at 0 the last payment falls on c, and at 1 an hour before
        c = FRESH + (2400 + hour) * H
        yield any_case(f"c at {hour}:00", c=c, rate=lambda _: rng.uniform(0.00002, 0.0003))
        yield any_case(f"c at {hour}:00, shorts", c=c, rate=lambda _: -rng.uniform(0.00002, 0.0003))
    capped = lambda _: rng.choice([0.0001, 0.0001, 0.00005, -0.0001])  # noqa: E731
    yield any_case("many days the same", rate=lambda a: 0.0001 if a < 40 else capped(a))
    yield any_case("many days the same, shorts", rate=lambda a: -0.0001 if a < 40 else capped(a))
    yield any_case("always the same", rate=lambda _: 0.0001)
    yield any_case("always the same, shorts", rate=lambda _: -0.0001)
    yield any_case("never a payment", rate=lambda _: 0)
    yield any_case("nothing paid today", rate=lambda a: 0 if a < 40 else 0.0001)
    cancels = lambda a: (0.0003, -0.0001, -0.0002)[a // 8 % 3]  # noqa: E731
    yield any_case("payments that cancel out", rate=cancels)
    yield any_case("they cancel out today", rate=lambda a: cancels(a) if a < 40 else 0.0001)
    yield any_case("the smallest rate", rate=lambda a: 1e-8 if a < 40 else 0)
    yield any_case("more than ever", rate=lambda a: 0.002 if a < 40 else 0.0001)
    wild = lambda a: 0.0001 if a < 40 else 0.02 if 100 < a < 130 else 0.00005  # noqa: E731
    yield any_case("one wild day", rate=wild)
    yield any_case("less than ever", rate=lambda a: 0.00001 if a < 40 else 0.0001)
    for n in (4, 1):
        yield any_case(f"every {n} hours", every=lambda _, n=n: n)
    yield any_case("from 8 to 4 hours, in between", every=lambda a: 8 if a > 300 else 4)
    yield any_case("from 8 to 4 hours, before", every=lambda a: 8 if a > 700 else 4)
    late = any_case("a payment is missing")
    del late.funding[40]
    yield late
    newest = any_case("the newest payment is missing")
    newest.funding = [e for e in newest.funding if e["fundingTime"] < newest.c - 9 * H]
    yield newest
    # The first payment is that of FRESH, and it counts from the candle after it on.
    for hours in (671, 672, 673, 680, 694, 695, 696, 704):
        first = any_case(f"{hours} hours after the start", hours=hours, c=FRESH + hours * H)
        first.funding = [e for e in first.funding if e["fundingTime"] >= FRESH - 5]
        yield first


type Block = tuple[float, float]


def fives(rng: random.Random, blocks: list[Block], end: int, spare: int = 11) -> list[Row]:
    """5-minute candles up to `end`: `spare`, 12 for each (net, move), and a running one."""
    price, rows = 150.0, []

    def add(net: float, close: float) -> None:
        nonlocal price
        quote = rng.lognormvariate(12, 0.5)
        start = price * (1 + rng.gauss(0, 0.00002))
        bought = quote * (1 + net) / 2
        rows.append([0, f"{start:.4f}", "999", "1", f"{close:.4f}", "7", 0, f"{quote:.4f}", 9, "3"])
        rows[-1] += [f"{bought:.4f}", "0"]
        price = close

    for _ in range(spare):
        add(rng.uniform(-0.9, 0.9), price * (1 + rng.gauss(0, 0.05)))
    for net, move in blocks:
        first = price
        for i in range(1, 13):
            noise = rng.gauss(0, 0.001) if i < 12 else 0
            add(net, first * (1 + move * i / 12 + noise))
    add(1, price * 2)
    for i, row in enumerate(rows):
        row[0] = end - (len(rows) - 1 - i) * M5
        row[6] = row[0] + M5 - 1
    return rows


def pushes(rng: random.Random) -> Iterator[Case]:
    """Question 4"""

    def usual(n: int = 23) -> list[Block]:
        return [
            (
                rng.choice((-1, 1)) * rng.uniform(0.05, 0.3),
                rng.choice((-1, 1)) * rng.uniform(0.003, 0.012),
            )
            for _ in range(n)
        ]

    def case(name: str, blocks: list[Block], later: int = 0, **more: Any) -> Case:
        end = FRESH + rng.randrange(1000, 40_000) * M5
        now = end + (later or rng.randrange(M5))
        return Case(name, now, now // H * H, "SOL", five=fives(rng, blocks, end, **more))

    for net in (0.4, -0.4, 0.01, -0.01):
        for move in (0.02, -0.02, 0.0004, -0.0004):
            yield case(f"net {net}, move {move}", [*usual(), (net, move)])
    for i in range(8):
        yield case(f"any day {i}", usual(24))
    short = case("287 closed candles", usual(24), spare=0)
    del short.five[0]
    yield short
    yield case("exactly 288 candles", usual(24), spare=0)
    yield case("the newest closed 10 minutes ago", usual(24)[:-1] + [(0.4, 0.02)], later=2 * M5)
    yield case("the newest closed longer ago", usual(24), later=2 * M5 + 1)
    for name, at in (("inside", 150), ("inside, the first", 12), ("outside", 5)):
        gap = case(f"a missing candle {name}", usual(24))
        del gap.five[at]
        yield gap
    # The last row has just ended, and the next one hasn't arrived
    yield case("the last one just closed", usual(24), later=M5)
    yield case("no trade in the last hour", quiet := [*usual(), (0, 0.02)])
    last = case("nothing traded in the last hour", quiet)
    nothing = case("nothing traded at all", usual(24))
    for row in [*last.five[-13:-1], *nothing.five]:
        row[7] = row[10] = "0"
    yield last
    yield nothing
    # Every block 100 to 150 with 3 to 1 dollars, the last one 100 to 125 with 5 to 3: half of usual
    exact = case("exactly half of a usual hour", usual(24))
    for i, row in enumerate(exact.five[-289:-1]):
        final = i >= 276
        row[1], row[4] = "100", "125" if final else "150"
        row[7], row[10] = ("8", "5") if final else ("4", "3")
    yield exact


type Levels = list[tuple[float, float]]


def books(rng: random.Random) -> Iterator[Case]:
    """Question 5"""

    def case(name: str, bids: Levels, asks: Levels, coin: str = "BTC", **more: Any) -> Case:
        rows = [[[f"{p:.9f}", f"{q:.6f}"] for p, q in side] for side in (bids, asks)]
        now = FRESH + rng.randrange(9 * 10**9)
        book = {"lastUpdateId": 7, "bids": rows[0], "asks": rows[1]}
        return Case(name, now, now // H * H, coin, book=book, **more)

    def side(mid: float, far: float, heavy: float = 0.1, rows: int = 1000) -> Levels:
        """Prices up to `far` away from mid, the nearest first. far < 0: below."""
        at = sorted(rng.uniform(1e-6, abs(far)) for _ in range(rows - 1))
        at = [math.copysign(x, far) for x in [*at, abs(far)]]
        return [(mid * (1 + x), rng.lognormvariate(0, heavy) * 1e5 / mid) for x in at]

    def wall(levels: Levels, mid: float, step: float, k: int, times: float) -> Levels:
        """times: how much stands in step k, against what stands there now"""
        inside = [
            i for i, (p, _) in enumerate(levels) if k * step < abs(p / mid - 1) < (k + 1) * step
        ]
        there, i = math.fsum(levels[i][1] for i in inside), inside[len(inside) // 2]
        return [*levels[:i], (levels[i][0], levels[i][1] + there * (times - 1)), *levels[i + 1 :]]

    for step, far in ((0.001, 0.024), (0.0005, 0.013), (0.0002, 0.006), (0.0001, 0.003)):
        for coin, mid in (("BTC", 90_000.0), ("WIF", 0.5)):
            yield case(f"even, {far} known, {coin}", side(mid, -far), side(mid, far), coin)
        k = rng.randrange(10)
        bids, asks = side(90_000, -far), side(90_000, far)
        yield case(f"a wall above, {far} known", bids, wall(asks, 90_000, step, k, 5))
        yield case(f"a wall below, {far} known", wall(bids, 90_000, step, k, 5), asks)
    for k in (0, 9):
        yield case(f"a wall at step {k}", side(500, -0.03), wall(side(500, 0.03), 500, 0.001, k, 6))
    for i in range(6):
        yield case(f"uneven {i}", side(150, -0.025, 1.8), side(150, 0.022, 1.8), "SOL")
    yield case("known too little", side(90_000, -0.0015), side(90_000, 0.0015))
    yield case("known too little below", side(90_000, -0.0015), side(90_000, 0.03))
    yield case("known less above", side(90_000, -0.03), side(90_000, 0.006))
    yield case(
        "a small book is known to its end", side(9, -0.004, rows=200), side(9, 0.004, rows=200)
    )
    yield case("no sell orders", side(9, -0.03), [])
    yield case("no buy orders", [], side(9, 0.03))
    yield case("no order book", [], [])
    yield case("the book lost its thread", side(9, -0.03), side(9, 0.03), lost=True)

    # The price moves: what it passes is gone from one side and stands on the other
    for name, moved in (
        ("a bit", 0.004),
        ("a bit down", -0.004),
        ("too far", 0.018),
        ("too far down", -0.018),
    ):
        yield (shifted := case(f"the price went {name}", side(90_000, -0.024), side(90_000, 0.024)))
        passed, met = ("asks", "b") if moved > 0 else ("bids", "a")
        new = 90_000 * (1 + moved)
        gone = [p for p, _ in shifted.book[passed] if (float(p) < new) == (moved > 0)]
        change = {"b": [], "a": []} | {met: [[p, "1.5"] for p in gone]}
        shifted.changes = [change | {"a" if moved > 0 else "b": [[p, "0"] for p in gone]}]

    # An order at the end of a step belongs to the next one
    ends = [((1000 - d, 1.0), (1000 + d, 1.0)) for d in (0.5, *range(1, 11))]
    yield case("orders at the ends of the steps", *map(list, zip(*ends, strict=True)))
    # 6,147 dollars nearest above; the two in the middle are 2,047 and 2,051, so that is three times
    # the median. The other sums: nine smaller ones, and eight between it and the largest.
    small = [(1024 * (1 - (k + 0.5) / 1000), 1.0) for k in range(1, 10)]
    large = [(1024 * (1 + (k + 0.5) / 1000), 4.0) for k in range(2, 10)]
    for name, q in (("exactly", 6.0), ("a little under", 5.99)):
        near = ((1023.5, 2.0), (1024.5, q), (1025.5, 2.0))
        yield case(f"{name} three times the median", [near[0], *small], [*near[1:], *large])


def cases() -> list[Case]:
    kinds = (markets, pushes, books)
    return [case for i, kind in enumerate(kinds) for case in kind(random.Random(1030 + i))]


CASES = cases()


@pytest.fixture(scope="module")
def told(tmp_path_factory: pytest.TempPathFactory) -> list[dict[str, Any]]:
    """What briefing.mjs makes of each case"""
    file = tmp_path_factory.mktemp("briefing") / "cases.json"
    file.write_text(json.dumps([asdict(c) for c in CASES]), "utf-8")
    ran = subprocess.run(
        ["node", str(CHECK), str(Path(market.__file__).parent / "static"), str(file)],
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=60,
    )
    assert ran.returncode == 0, ran.stderr
    return json.loads(ran.stdout)


@pytest.fixture(scope="module")
def right() -> list[dict[str, dict[str, Any] | None]]:
    """What the spec makes of each case"""
    ask = (trend, mood, crowd, push, jump)
    return [{q: f(c) for q, f in zip(QUESTIONS, ask, strict=True)} for c in CASES]


# ---- The checks ----------------------------------------------------------------------------------


UNITS = {"": 1, "%": 0.01, "K": 1e3, "M": 1e6, "B": 1e9}


def shows(text: str, facts: list[Any]) -> bool:
    """The numbers in the text are these, in this order, each to its last digit. 0 has no sign."""
    text = text.split("As a rule on 1-hour candles: ")[0].replace("\N{MINUS SIGN}", "-")
    text = text.replace("Below 0 shorts pay longs.", "")  # always true, and no number of the market
    found = re.findall(r"([-+]?)\$?(\d[\d,]*(?:\.(\d+))?)([KMB%]?)", text)
    return len(found) == len(facts) and all(
        abs(float(sign + digits.replace(",", "")) * UNITS[unit] - fact)
        <= 0.5000001 * 10 ** -len(places) * UNITS[unit]
        and (fact or not sign)
        for (sign, digits, places, unit), fact in zip(found, facts, strict=True)
    )


def differences(at: str, mine: Any, its: Any) -> list[str]:
    if isinstance(mine, dict) and isinstance(its, dict):
        return [d for k, v in mine.items() for d in differences(f"{at}.{k}", v, its.get(k, "-"))]
    if isinstance(mine, list) and isinstance(its, list) and len(mine) == len(its):
        both = enumerate(zip(mine, its, strict=True))
        return [d for i, (a, b) in both for d in differences(f"{at}[{i}]", a, b)]
    if isinstance(mine, int | float | Fraction) and isinstance(its, int | float):
        same = math.isclose(mine, its, rel_tol=1e-9, abs_tol=1e-15)
    else:
        same = type(mine) is type(its) and mine == its
    return [] if same else [f"{at}: the spec says {mine!r:.200}, the page {its!r:.200}"]


def test_the_rows_of_binance_are_read_without_the_running_one(told: list[dict[str, Any]]) -> None:
    wrong = []
    for case, its in zip(CASES, told, strict=True):
        rows = [{"t": r[0], "c": float(r[4]), "v": float(r[5])} for r in case.klines[:-1]]
        rates = [{"t": t, "r": float(r)} for t, r in settled(case.funding)]
        mine = {"hours": rows, "rates": rates, "end": case.c if rows else None}
        wrong += differences(case.name, mine, its)
    assert not wrong, "\n".join(wrong[:20])


def test_it_asks_for_enough_hours_and_for_none_that_is_held_back(
    told: list[dict[str, Any]],
) -> None:
    for case, its in zip(CASES, told, strict=True):
        # At most this many hours back, and as many as the 673 places of `line` need
        for name, most, needed in (("from", 1400, 1345), ("paidFrom", 721, 703)):
            first = max(FRESH, (case.now // H - most) * H)
            assert first <= its[name] <= max(FRESH, case.c - needed * H)


@pytest.mark.parametrize("question", QUESTIONS)
def test_every_number_and_sentence_is_what_the_spec_says(
    question: str, told: list[dict[str, Any]], right: list[dict[str, Any]]
) -> None:
    wrong = []
    for case, its, mine in zip(CASES, told, right, strict=True):
        at, answer, expected = f"{case.name}: {question}", its[question], mine[question]
        if expected is None:
            why = answer.get("none")
            if set(answer) != {"none"} or not re.fullmatch(r"[A-Z].* .*\.", str(why)):
                wrong.append(f"{at}: the spec has no answer, the page {str(answer)[:200]}")
        else:
            shown = expected["shown"]
            wrong += differences(at, {k: v for k, v in expected.items() if k != "shown"}, answer)
            wrong += [
                f"{at}: {answer[text]!r}, but the numbers are {[*map(float, facts)]}"
                for text, facts in shown.items()
                if not shows(answer[text], facts)
            ]
    assert not wrong, f"{len(wrong)} differences\n" + "\n".join(wrong[:40])


def test_the_days_until_the_first_answers(told: list[dict[str, Any]]) -> None:
    """How many of the 28 days are over, and in how many days the answers can come"""
    day = 24 * H
    first = FRESH + 673 * H  # 673 closed hours of 2027
    for case, its in zip(CASES, told, strict=True):
        over = min(28, max(0, (case.now - FRESH) // day))
        left = max(0, math.ceil((first - case.now) / day))
        assert its["opens"] == {"over": over, "left": left}, case.name


def test_the_reason_for_no_answer_is_true(told: list[dict[str, Any]]) -> None:
    """From 29 January 2027 on, it can't be that 2027 is too young."""
    wrong = {
        (question, why)
        for case, its in zip(CASES, told, strict=True)
        for question in QUESTIONS[:3]
        if case.c >= FRESH + 673 * H and "January" in (why := its[question].get("none", ""))
    }
    assert not wrong


def test_the_cases_cover_every_row_of_every_table(right: list[dict[str, Any]]) -> None:
    said = {q: {r[q]["say"] for r in right if r[q]} for q in QUESTIONS}
    assert all(any(r[q] is None for r in right) for q in QUESTIONS)
    ways = {(s.split()[0], "less than" in s) for s in said["trend"]}
    assert ways == {(w, b) for w in ("Higher", "Lower") for b in (True, False)} | {("At", False)}
    assert len(said["mood"]) == 4 and len(said["push"]) == 9
    pays = {(s.split()[0], "the same as on" in s) for s in said["crowd"]}
    assert pays == {(w, b) for w in ("Longs", "Shorts") for b in (True, False)} | {
        ("Neither", False)
    }
    signs = {(r["crowd"]["rate"] > 0, r["crowd"]["rule"]) for r in right if r["crowd"]}
    assert len(signs) == 6  # above, below and as normal, for each side
    steps = {(r["jump"]["step"], (r["jump"]["out"] or {}).get("side")) for r in right if r["jump"]}
    assert len(steps) == 12


def test_the_rule_is_true_at_the_hour_of_its_sentence(told: list[dict[str, Any]]) -> None:
    checked = 0
    for case, its in zip(CASES, told, strict=True):
        closes, volumes = by_hour(case, 4)[-700:], by_hour(case, 5)[-700:]
        # Before the window an hour may be missing. No rule reaches back to there.
        base = pl.DataFrame(
            {"date": [case.c - k * H for k in range(700, 0, -1)]}
            | dict.fromkeys(("open", "high", "low"), 1.0)
            | {"close": [p or 1.0 for p in closes], "volume": [v or 0.0 for v in volumes]}
        )
        events = settled(case.funding)
        funding = pl.DataFrame(
            {"date": [t for t, _ in events], "funding_rate": [float(r) for _, r in events]},
            {"date": pl.Int64, "funding_rate": pl.Float64},
        )
        for question in QUESTIONS:
            if rule := its[question].get("rule"):
                s = parse(
                    f"dsl 1\nstrategy x\ntimeframe 1h\nlong when {rule}\nstoploss 5%\nmax_hold 1d\n"
                )
                assert Reference(s, base, base, funding).rule("long")[-1], (case.name, rule)
                checked += 1
    assert checked > 150


def test_the_text_for_the_form_says_what_its_rule_says(told: list[dict[str, Any]]) -> None:
    """Question 3 ranks days, and its rule compares with the average. One day can part the two."""
    words = {">": "above", "<": "below"}
    parted = 0
    for case, its in zip(CASES, told, strict=True):
        if "less" in (a := its["crowd"]):
            way = words[a["rule"].split()[2]] if a["rule"] else "the same as"
            assert f"The rate is {way} its average of 28 days" in a["saw"], (case.name, a["saw"])
            parted += a["less"] >= 24 and way == "below"
    assert parted  # more than on nearly every day, and still below the average


def test_the_form_gets_the_sentence_the_rule_and_the_data(told: list[dict[str, Any]]) -> None:
    names = {"close": "candles", "volume": "volume", "funding_rate": "funding"}
    for case, its in zip(CASES, told, strict=True):
        for question in QUESTIONS:
            if (a := its[question]).get("none"):
                continue
            saw = a["saw"]
            assert (
                case.coin in saw
                and len(saw.splitlines()) == 1
                and ("As a rule on 1-hour candles: " in saw) == bool(a["rule"])
            ), saw
            if a["rule"]:  # without one the button is off
                assert a["rule"] in saw and re.search(r"\d", saw)
                used = {
                    data for name, data in names.items() if re.search(rf"\b{name}\b", a["rule"])
                }
                assert set(a["data"]) == used, (case.name, question)
    assert all("buyers minus sellers" in t["push"]["data"] for t in told if "say" in t["push"])
    assert all("waiting orders" in t["jump"]["data"] for t in told if "say" in t["jump"])


def test_what_a_state_means_fits_its_name(told: list[dict[str, Any]]) -> None:
    means = {
        "Calm and quiet": "Smaller moves and less trading ",
        "Calm and busy": "More is traded than normal, but the price moves less",
        "Wild and quiet": "Bigger moves than normal with less trading",
        "Wild and busy": "Bigger moves and more trading ",
    }
    said = {(t["mood"]["name"], t["mood"]["text"]) for t in told if "name" in t["mood"]}
    assert len(said) == 4 and all(text.startswith(means[name]) for name, text in said)


def test_waiting_orders_add_up_to_those_of_the_live_page(told: list[dict[str, Any]]) -> None:
    seen = set()
    for case, its in zip(CASES, told, strict=True):
        if "step" in (a := its["jump"]):
            steps = round(0.001 / a["step"])
            sums = [math.fsum(a[side][:steps]) for side in ("below", "above")]
            assert not differences(case.name, sums, its["near"])
            seen.add(steps)
    assert seen == {1, 2, 5, 10}


def texts(answer: Any) -> Iterator[str]:
    if isinstance(answer, str):
        yield answer
    elif isinstance(answer, dict | list):
        for part in answer.values() if isinstance(answer, dict) else answer:
            yield from texts(part)


def test_no_text_gives_advice_or_promises_anything(told: list[dict[str, Any]]) -> None:
    advice = re.compile(
        r"\b(buy|sell)\b(?! orders?\b)|\b(buy|sell)(s|ing)\b|signal|profit|bullish|bearish|should",
        re.IGNORECASE,
    )
    said = {t for its in told for q in QUESTIONS for t in texts(its[q])}
    assert not [t for t in said if advice.search(t)]
