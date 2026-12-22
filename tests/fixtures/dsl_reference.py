"""A second, slow implementation of dsl.md, to check the generated code against.

Written from the text of the spec, candle by candle, without pandas or the code generator.
Reference gives the values and rules (§3-§5), simulate() the trades (§2). A missing value is None.
"""

import math
from bisect import bisect_left, bisect_right
from datetime import UTC, datetime

import polars as pl

from valain.dsl.parser import WINDOWS, Strategy

M, H = 60_000, 3_600_000
Values = list  # one value per candle


class Reference:
    def __init__(self, s: Strategy, base: pl.DataFrame, hour: pl.DataFrame, funding: pl.DataFrame):
        self.lets = dict(s.lets)
        self.rules = s.rules
        self.candles = {"base": base.to_dict(as_series=False), "1h": hour.to_dict(as_series=False)}
        step = 5 * M if s.timeframe == "5m" else H
        closed = [t + step for t in self.candles["base"]["date"]]
        # The last 1h candle that has closed; the last rate settled before the close.
        hours = [t + H for t in self.candles["1h"]["date"]]
        self.hour_at = [bisect_right(hours, t) - 1 for t in closed]
        events, rates = funding["date"].to_list(), funding["funding_rate"].to_list()
        at = [bisect_left(events, t) - 1 for t in closed]
        times = [datetime.fromtimestamp(t / 1000, UTC) for t in closed]
        self.candles["base"] |= {
            "funding_rate": [rates[k] if k >= 0 else None for k in at],
            "hour": [float(t.hour) for t in times],
            "weekday": [float(t.weekday()) for t in times],
        }
        self.known: dict = {}

    def rule(self, name: str) -> list[bool]:
        """A rule that ends up missing counts as false."""
        return [v is True for v in self.on(self.rules[name], "base")]

    def own(self, tree) -> set[str]:
        """The candles that an expression reads."""
        if isinstance(tree, str):
            if tree in self.lets:
                return self.own(self.lets[tree])
            return set() if tree[0].isdigit() else {"base"}
        if tree[0] in ("@1h", "??"):
            return {"1h"} if tree[0] == "@1h" else set()
        if tree[0] == "atr":
            return {"base"}
        if tree[0] in WINDOWS:  # of a constant: on the strategy's own candles
            return self.own(tree[1]) or {"base"}
        return set().union(*(self.own(a) for a in tree[1:]))

    def number(self, tree) -> int:
        if isinstance(tree, str):
            return int(tree) if tree.isdigit() else self.number(self.lets[tree])
        return int(tree[3]) if tree[0] == "??" else -self.number(tree[1])

    def on(self, tree, clock: str) -> Values:
        if (tree, clock) not in self.known:
            if clock == "base" and self.own(tree) == {"1h"}:
                xs = self.on(tree, "1h")
                self.known[tree, clock] = [xs[k] if k >= 0 else None for k in self.hour_at]
            else:
                self.known[tree, clock] = self.calculate(tree, clock)
        return self.known[tree, clock]

    def calculate(self, tree, clock: str) -> Values:
        rows = len(self.candles[clock]["date"])
        if isinstance(tree, str):
            if tree[0].isdigit():
                return [float(tree)] * rows
            if tree in self.lets:
                return self.on(self.lets[tree], clock)
            return self.candles[clock][tree]
        op, *args = tree
        if op == "@1h":
            return self.calculate(args[0], "1h")
        if op == "??":
            return [float(args[2])] * rows
        if op == "atr":
            c = self.candles[clock]
            size = [None]
            for i in range(1, rows):
                high, low, before = c["high"][i], c["low"][i], c["close"][i - 1]
                size.append(max(high - low, abs(high - before), abs(low - before)))
            n = self.number(args[0])
            return average(size, 1 / n, 10 * n - 1)
        x = self.on(args[0], clock)
        if op in ("sma", "stdev", "highest", "lowest"):
            n = self.number(args[1])
            return [window(op, x[max(0, i - n + 1) : i + 1], n) for i in range(rows)]
        if op == "ago":
            n = self.number(args[1])
            return [x[i - n] if i >= n else None for i in range(rows)]
        if op == "ema":
            n = self.number(args[1])
            return average(x, 2 / (n + 1), 5 * n)
        if op == "rsi":
            n = self.number(args[1])
            change = [None] + [
                None if None in (a, b) else b - a for a, b in zip(x, x[1:], strict=False)
            ]
            rises = average([d and max(d, 0.0) for d in change], 1 / n, 10 * n - 1)
            falls = average([d and max(-d, 0.0) for d in change], 1 / n, 10 * n - 1)
            return [strength(g, f) for g, f in zip(rises, falls, strict=True)]
        y = self.on(args[1], clock) if len(args) > 1 else [0.0] * rows
        if op in ("crosses_above", "crosses_below"):
            sign = 1 if op == "crosses_above" else -1
            above = [
                None if None in p else sign * p[0] > sign * p[1] for p in zip(x, y, strict=True)
            ]
            before = [None, *above[:-1]]
            return [logic("and", a, inverse(b)) for a, b in zip(above, before, strict=True)]
        if op == "not":
            return [inverse(a) for a in x]
        if op in ("and", "or"):
            return [logic(op, a, b) for a, b in zip(x, y, strict=True)]
        if op == "-" and len(args) == 1:
            x, y = y, x
        return [None if None in p else OPERATIONS[op](*p) for p in zip(x, y, strict=True)]


OPERATIONS = {
    "+": lambda a, b: a + b,
    "-": lambda a, b: a - b,
    "*": lambda a, b: a * b,
    "/": lambda a, b: a / b if b else None,
    "<": lambda a, b: a < b,
    "<=": lambda a, b: a <= b,
    ">": lambda a, b: a > b,
    ">=": lambda a, b: a >= b,
    "min": min,
    "max": max,
    "abs": lambda a, _: abs(a),
}


def inverse(a):
    return None if a is None else not a


def logic(op: str, a, b):
    """A missing part only matters if it could change the result."""
    decides = op == "or"
    if a is decides or b is decides:
        return decides
    return None if None in (a, b) else not decides


def window(op: str, xs: Values, n: int):
    if len(xs) < n or None in xs:
        return None
    if op in ("highest", "lowest"):
        return max(xs) if op == "highest" else min(xs)
    mean = math.fsum(xs) / n
    return mean if op == "sma" else math.sqrt(math.fsum((x - mean) ** 2 for x in xs) / n)


def average(xs: Values, a: float, warmup: int) -> Values:
    """e = a*x + (1-a)*e_before; missing until the last `warmup` values are all there."""
    out, e, there = [], None, 0
    for x in xs:
        there = 0 if x is None else there + 1
        if x is not None:
            e = x if e is None else a * x + (1 - a) * e
        out.append(e if there >= warmup else None)
    return out


def strength(rises, falls):
    if rises is None or falls is None:
        return None
    return 100 * rises / (rises + falls) if rises + falls else 50.0


def simulate(s: Strategy, ref: Reference, first: int, fee: float) -> list[tuple]:
    """The trades as (opened, closed, is_short, reason, close price), from candle `first` on.

    One pair, always enough money. The reasons are Freqtrade's; "roi" is take_profit or max_hold.
    """
    c = ref.candles["base"]
    names = ("long", "short", "exit long", "exit short")
    rules = [ref.rule(r) if r in s.rules else [False] * len(c["date"]) for r in names]
    hold = math.inf if s.max_hold is None else s.max_hold * M
    trades, last = [], len(c["date"]) - 1
    side = opened = stop = target = 0  # side: 1 long, -1 short, 0 no position
    for i in range(first, last + 1):
        t, o, high, low = (c[k][i] for k in ("date", "open", "high", "low"))
        long, short, exit_long, exit_short = (rule[i - 1] for rule in rules)  # at the last close
        closed = 0
        if side:
            done = exit_long if side == 1 else exit_short
            if done or (t - opened >= hold and not hit(side, stop, high, low)):
                trades.append((opened, t, side == -1, "exit_signal" if done else "roi", o))
                closed, side = side, 0
        wants = (long and not short and not exit_long) - (short and not long and not exit_short)
        if not side and wants not in (0, closed) and i < last:
            side, opened = wants, t
            stop = o * (1 - side * float(s.stoploss) / 100)
            target = o * (1 + side * float(s.take_profit or "inf") / 100)
            target *= (1 + side * fee) / (1 - side * fee)
        if side:
            for reason, price, way in (("stop_loss", stop, side), ("roi", target, -side)):
                if side and hit(way, price, high, low):
                    trades.append((opened, t, side == -1, reason, price))
                    side = 0
    if side:
        trades.append((opened, t, side == -1, "force_exit", o))
    return trades


def hit(way: int, price: float, high: float, low: float) -> bool:
    """way 1: did the price fall to this level; -1: did it rise to it."""
    return low <= price if way == 1 else high >= price
