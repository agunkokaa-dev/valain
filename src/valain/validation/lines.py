"""The price lines of a strategy, for the practice page (P9.4).

Which values in its rules are prices, and how much they are at each candle. Only for a person to
look at: the engine works out its own values (dsl/codegen.py), and nothing here reaches a result.
"""

import operator
from collections.abc import Mapping

import polars as pl

from valain.dsl.parser import WINDOWS, Expr, Strategy

M, H = 60_000, 3_600_000
PRICES = {"open", "high", "low", "close"}
AVERAGES = {"sma", "ema", "highest", "lowest", "ago"}  # of prices, they are prices themselves
SUMS = {"+": operator.add, "-": operator.sub, "*": operator.mul, "/": operator.truediv}
LEVEL = {"+": 1, "-": 1, "*": 2, "/": 2}  # how tightly an operator binds


def lines(s: Strategy) -> tuple[Expr, ...]:
    """The values in the rules that lie on the price scale, each as large as possible.

    So `close > mid + 2 * stdev(close, 20)` gives one line. A plain price gives none, as the candles
    show it. Neither does what isn't on that scale: volumes, rsi, atr, differences of prices.
    """
    lets, found = dict(s.lets), dict[Expr, None]()

    def visit(tree: Expr) -> None:
        kind, weight = _scale(tree, lets)
        # shortcut: a price times 0.5 to 2 is drawn. It needs a scale of its own if somebody wants
        # to see one that is further away from the candles.
        if kind == "price" and 0.5 <= weight <= 2 and _looks_back(tree, lets):
            found[tree] = None
        elif isinstance(tree, tuple):
            for part in tree[1:]:
                visit(part)
        elif tree in lets:
            visit(lets[tree])

    for rule in s.rules.values():
        visit(rule)
    return tuple(found)


def text(tree: Expr) -> str:
    """As in the language."""
    if isinstance(tree, str):
        return tree
    op, args = str(tree[0]), tree[1:]
    if op == "@1h":
        return f"{text(args[0])}@1h"
    if op not in LEVEL:
        return f"{op}({', '.join(map(text, args))})"

    def part(x: Expr, least: int) -> str:
        inner = LEVEL.get(str(x[0]), 3) if isinstance(x, tuple) else 3
        return text(x) if inner >= least else f"({text(x)})"

    if len(args) == 1:
        return f"-{part(args[0], 3)}"
    return f"{part(args[0], LEVEL[op])} {op} {part(args[1], LEVEL[op] + 1)}"


def values(
    trees: tuple[Expr, ...], s: Strategy, base: pl.DataFrame, hour: pl.DataFrame
) -> list[pl.Series]:
    """Each line at every candle of base, when it closes; null while it is missing (dsl.md §5).

    base, hour: time (ms), open, high, low, close, from the warm-up on. hour is for `@1h`.
    """
    sums = _Sums(dict(s.lets), {"base": base, "1h": hour}, 5 * M if s.timeframe == "5m" else H)
    return [sums.on(tree, "base") for tree in trees]


class _Sums:
    def __init__(self, lets: Mapping[str, Expr], candles: Mapping[str, pl.DataFrame], step: int):
        self.lets, self.candles = lets, candles
        closed = pl.DataFrame({"time": candles["base"]["time"] + step})
        rows = pl.DataFrame({"time": candles["1h"]["time"] + H}).with_row_index("row")
        self.hour_at = closed.join_asof(rows, on="time")["row"]  # the last one that has closed

    def on(self, tree: Expr, clock: str) -> pl.Series:
        if clock == "base" and self.clocks(tree) == {"1h"}:
            return self.on(tree, "1h").gather(self.hour_at)
        if isinstance(tree, str):
            return (
                self.on(self.lets[tree], clock)
                if tree in self.lets
                else self.candles[clock][tree]
                if tree in PRICES
                else pl.repeat(float(tree), len(self.candles[clock]), eager=True)
            )
        op, args = str(tree[0]), tree[1:]
        if op == "@1h":
            return self.on(args[0], "1h")
        if op == "??":
            return self.on(args[2], clock)
        if op == "atr":
            c = self.candles[clock]
            before = c["close"].shift(1)
            sizes = [c["high"] - c["low"], (c["high"] - before).abs(), (c["low"] - before).abs()]
            n = self.number(args[0])
            return _smooth(_larger(_larger(*sizes[:2]), sizes[2]), 1 / n, 10 * n - 1)
        x = self.on(args[0], clock)
        if op in WINDOWS:
            n = self.number(args[1])
            if op == "ago":
                return x.shift(n)
            if op == "ema":
                return _smooth(x, 2 / (n + 1), 5 * n)
            return {
                "sma": lambda: x.rolling_mean(n),
                "stdev": lambda: x.rolling_std(n, ddof=0),
                "highest": lambda: x.rolling_max(n),
                "lowest": lambda: x.rolling_min(n),
            }[op]()
        if op == "abs":
            return x.abs()
        if len(args) == 1:
            return -x
        y = self.on(args[1], clock)
        if op in ("min", "max"):
            return _larger(x, y) if op == "max" else -_larger(-x, -y)
        return SUMS[op](x, y)  # type: ignore[no-any-return]

    def clocks(self, tree: Expr) -> set[str]:
        """The candles that a value is made of."""
        if isinstance(tree, str):
            if tree in self.lets:
                return self.clocks(self.lets[tree])
            return {"base"} if tree in PRICES else set()
        if tree[0] in ("@1h", "atr", "??"):
            return {"@1h": {"1h"}, "atr": {"base"}, "??": set[str]()}[str(tree[0])]
        return set().union(*map(self.clocks, tree[1:]))

    def number(self, tree: Expr) -> int:
        if isinstance(tree, str):
            return self.number(self.lets[tree]) if tree in self.lets else int(tree)
        return int(str(tree[3]))


def _scale(tree: Expr, lets: Mapping[str, Expr]) -> tuple[str, float]:
    """("number", its value), or ("price", by how much it rises if every price rises by 1): 1 for an
    average, 0 for a distance such as atr. ("", 0) for all else, and what changes with it."""
    other = ("", 0.0)
    if isinstance(tree, str):
        if tree in lets:
            return _scale(lets[tree], lets)
        if tree in PRICES:
            return "price", 1.0
        return ("number", float(tree)) if tree[0].isdigit() else other
    op, args = str(tree[0]), tree[1:]
    if op == "??":
        return "number", float(str(args[2]))
    if op == "atr":
        return "price", 0.0
    scales = [_scale(a, lets) for a in args[: 1 if op in WINDOWS else None]]
    kinds, (x, *rest) = [k for k, _ in scales], [v for _, v in scales]
    if op == "@1h":
        return scales[0]
    if op in AVERAGES or op == "stdev":
        return ("price", x if op != "stdev" else 0.0) if kinds == ["price"] else other
    if op not in LEVEL and op not in ("abs", "min", "max") or "" in kinds:
        return other
    if not rest:  # abs, or a minus sign
        return kinds[0], abs(x) if op == "abs" else -x
    y = rest[0]
    if kinds == ["number", "number"]:
        if op == "/" and not y:
            return other
        return "number", (SUMS | {"min": min, "max": max})[op](x, y)
    if op == "*":
        return ("price", x * y) if "number" in kinds else other
    if op == "/":
        return ("price", x / y) if kinds[1] == "number" and y else other
    # The only number that may meet a price here is 0, and it has no scale (dsl.md §5).
    x, y = (0.0 if k == "number" else v for k, v in scales)
    if op in ("min", "max"):
        return ("price", max(x, y)) if x == y or "number" in kinds else other
    return "price", x + y if op == "+" else x - y


def _looks_back(tree: Expr, lets: Mapping[str, Expr]) -> bool:
    if isinstance(tree, str):
        return tree in lets and _looks_back(lets[tree], lets)
    return tree[0] in WINDOWS or any(_looks_back(a, lets) for a in tree[1:])


def _larger(x: pl.Series, y: pl.Series) -> pl.Series:
    """Missing if one of them is, unlike pl.max_horizontal."""
    both = x.is_not_null() & y.is_not_null()
    return pl.select(x=pl.when(both).then(pl.max_horizontal(x, y)))["x"]


def _smooth(x: pl.Series, share: float, needed: int) -> pl.Series:
    """e = share * x + (1 - share) * e_before, missing until its start has faded."""
    smooth = x.ewm_mean(alpha=share, adjust=False, ignore_nulls=True)
    enough = x.is_not_null().cum_sum() >= needed
    return pl.select(x=pl.when(enough).then(smooth))["x"]
