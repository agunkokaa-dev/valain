"""Code generator (P4.3): a parsed strategy becomes one Freqtrade strategy file. See README.md.

The file stands alone: it holds the functions of dsl.md §4 (HELPERS) and one class. All values are
float arrays in which NaN means "missing" and conditions are 1, 0 or NaN, so that the rules of
dsl.md §5 hold everywhere.
"""

import json
import math
import re
from collections.abc import Mapping
from dataclasses import replace
from datetime import timedelta
from decimal import Decimal
from pathlib import Path

from valain.dsl.parser import MAX_WARMUP, WINDOWS, DslError, Expr, Strategy, parse

FUNDING_HOURS = 8  # the longest time between two funding events
CANDLES = ("open", "high", "low", "close", "volume")
MINUTES = {"5m": 5, "1h": 60}

HELPERS = '''\
def load(strategy, metadata, **kind):
    frame = strategy.dp.get_pair_dataframe(metadata["pair"], "1h", **kind)
    if frame.empty:
        raise ValueError(f"no 1h data for {metadata['pair']} {kind}")
    return frame


OPERATORS = {"<": np.less, "<=": np.less_equal, ">": np.greater, ">=": np.greater_equal}


def compare(x, op, y):
    return np.where(np.isnan(x) | np.isnan(y), np.nan, OPERATORS[op](x, y))


def both(a, b):
    return np.where(np.equal(a, 0) | np.equal(b, 0), 0.0, a * b)


def either(a, b):
    return np.where(np.equal(a, 1) | np.equal(b, 1), 1.0, a + b)


def div(x, y):
    return x / np.where(np.equal(y, 0), np.nan, y)


def ago(x, n):
    return Series(x).shift(n).to_numpy()


def crosses_above(x, y):
    return both(compare(x, ">", y), compare(ago(x, 1), "<=", ago(y, 1)))


def crosses_below(x, y):
    return crosses_above(y, x)


def sma(x, n):
    return Series(x).rolling(n).mean().to_numpy()


def stdev(x, n):
    return Series(x).rolling(n).std(ddof=0).to_numpy()


def highest(x, n):
    return Series(x).rolling(n).max().to_numpy()


def lowest(x, n):
    return Series(x).rolling(n).min().to_numpy()


def smooth(x, a, warmup):
    """Exponential average; missing until the last `warmup` values are all there."""
    x = Series(x)
    ready = x.notna().rolling(warmup).sum() == warmup
    return x.ewm(alpha=a, adjust=False, ignore_na=True).mean().where(ready).to_numpy()


def ema(x, n):
    return smooth(x, 2 / (n + 1), 5 * n)


def rsi(x, n):
    change = x - ago(x, 1)  # the first candle has none, hence 10n - 1
    rises = smooth(np.maximum(change, 0), 1 / n, 10 * n - 1)
    falls = smooth(np.maximum(-change, 0), 1 / n, 10 * n - 1)
    total = rises + falls
    return np.where(total == 0, 50.0, 100 * div(rises, total))


def atr(high, low, close, n):
    before = ago(close, 1)
    size = np.maximum(high - low, np.maximum(np.abs(high - before), np.abs(low - before)))
    return smooth(size, 1 / n, 10 * n - 1)


def held(x, known, closed, exact=True):
    """For each candle, the last x known when it closed; exact=False: known before it closed."""
    left = DataFrame({"t": closed.dt.as_unit("ms")})
    right = DataFrame({"t": known.dt.as_unit("ms"), "x": x})
    return merge_asof(left, right, on="t", allow_exact_matches=exact)["x"].to_numpy()


def signal(rule, *unless):
    """1 where the rule is true and none of the others is."""
    on = np.equal(rule, 1)
    for other in unless:
        on = on & np.not_equal(other, 1)
    return on.astype(int)
'''

LEVERAGE = """
    def leverage(self, pair, max_leverage, **kwargs):
        if max_leverage < {n}:  # Freqtrade would lower it, and the stop would move with it
            print(f"ERROR: {{pair}} allows only {{max_leverage}}x leverage, not {n}x", flush=True)
            raise SystemExit(1)  # any other exception would be logged and ignored
        return {n}.0
"""

TAKE_PROFIT = """
    use_custom_roi = True

    def custom_roi(self, trade, **kwargs):
        # The target is a price (dsl.md §1). Freqtrade counts funding as profit: cancel that out.
        return {n} * ({share} + trade.funding_fees / trade.open_trade_value)
"""

# Freqtrade can reverse a position inside the candle that closed it, at that candle's open.
REVERSAL = '''
    def confirm_trade_entry(self, pair, current_time, **kwargs):
        """After a stop or take-profit inside this candle, its open is in the past (dsl.md §2)."""
        closed = reversed(Trade.get_trades_proxy(is_open=False))  # the last one first
        now = takewhile(lambda t: t.close_date_utc >= current_time, closed)
        return self.at_open.get(pair, False) or all(t.pair != pair for t in now)
'''

# How trades end: at a delisting, at the end of the time range, and in the candle of their exit.
# Freqtrade knows no delistings. The engine gives their times; without any, nothing is settled.
ENDS = '''
    last_candles = {{}}  # before each delisting
    ends = {{}}  # the last candle of each pair in this run
    candles = {{}}  # all of them
    at_open = {{}}  # for each pair with an exit in this candle: whether that is at the open

    def populate_exit_trend(self, df, metadata):
        """A delisting (dsl.md §2): what is open in the last candle ends there."""
        pair = metadata["pair"]
        self.ends[pair] = tuple(df[["date", "open"]].iloc[-1])
        self.candles[pair] = df[["date", "open", "low", "high"]].set_index("date")
        filled = df["date"] + Timedelta(minutes={minutes})  # when Freqtrade acts on a signal
        for times in self.config.get("delistings", {{}}).get(pair, []):
            last, back = (Timestamp(t, unit="ms", tz="UTC") for t in times)
            # Launched again, it needs a new warm-up first: before that, values span the pause.
            off = (filled >= last) & (filled < back + Timedelta(minutes={warmup}))
            for column in {{"enter_long", "enter_short"}} & {{*df.columns}}:
                df.loc[off, column] = 0
            for column in {{"exit_long", "exit_short"}} - {{*df.columns}}:
                df[column] = 0
            at = filled == last
            rules = ("rule_exit_long", "rule_exit_short")
            own = [r in df and bool(np.equal(df.loc[at, r], 1).any()) for r in rules]
            for candle in df.loc[df["date"] == last, ["low", "high", "close"]].to_numpy().tolist():
                self.last_candles[pair, last] = (*candle, *own)
            # Also if the data ends before the last candle: the bias check cuts it and compares.
            df.loc[at, ["exit_long", "exit_short"]] = 1
            df.loc[at, "exit_tag"] = "delisted"
        return df

    def fit(self, pair, price, now):
        """Freqtrade rounds an exit to the tick size of the month of the entry. If that misses the
        candle, the trade goes on, or is never reported at the end. So then it isn't rounded."""
        first, low, high = self.candles[pair].loc[now]
        self.at_open[pair] = isclose(price, first)  # before rounding, which can move it on or off
        for trade in Trade.get_trades_proxy(pair=pair, is_open=True):
            tick, mode = trade.price_precision, trade.precision_mode_price
            if not low <= price_to_precision(price, tick, mode) <= high:
                trade.price_precision = None

    def bot_loop_start(self, current_time, **kwargs):
        """The exits that Freqtrade doesn't pass to confirm_trade_exit."""
        self.at_open.clear()
        for pair, last in self.last_candles:  # a settlement is no order: it has no tick size
            if last == current_time:
                for trade in Trade.get_trades_proxy(pair=pair, is_open=True):
                    trade.price_precision = None
        for pair, (last, price) in self.ends.items():  # what is open ends at the open
            if last == current_time:
                self.fit(pair, price, last)
        for trade in Trade.get_trades_proxy(is_open=True):
            limit, end = trade.stoploss_or_liquidation, self.ends[trade.pair][0]
            if limit != trade.stop_loss and current_time <= end:  # liquidated before the stop
                price = self.candles[trade.pair].at[current_time, "open"]
                if price >= limit if trade.is_short else price <= limit:  # the price jumped past it
                    _, low, high = self.candles[trade.pair].loc[current_time]
                    back = low <= limit <= high  # and came back: Freqtrade takes the limit then
                    self.fit(trade.pair, limit if back else price, current_time)

    def confirm_trade_exit(self, pair, trade, rate, exit_reason, current_time, **kwargs):
        """What ended the trade earlier in the last candle comes first."""
        if exit_reason != "delisted":
            self.fit(pair, rate, current_time)  # not on `trade`, which is only a copy
            return True
        low, high, _, *own = self.last_candles[pair, current_time]
        worst, best = (high, low) if trade.is_short else (low, high)
        stop = trade.stoploss_or_liquidation
        stopped = worst >= stop if trade.is_short else worst <= stop
        ended = self.min_roi_reached(trade, trade.calc_profit_ratio(best), current_time)
        return own[trade.is_short] or not (stopped or ended)

    def custom_exit_price(self, pair, trade, current_time, proposed_rate, exit_tag, **kwargs):
        """The exchange settles at the last price. An exit rule still gets the open."""
        if exit_tag != "delisted":
            return proposed_rate
        _, _, close, *own = self.last_candles[pair, current_time]
        return proposed_rate if own[trade.is_short] else close
'''


def class_name(s: Strategy) -> str:
    """Also the file name. Holds a part of the DSL hash, so two strategies can't share a file."""
    return f"{s.name}_{s.hash()[:12]}"


def tuned(s: Strategy, params: Mapping[str, float]) -> Strategy:
    """The same strategy with these defaults, named as a hyperopt names them: p_NAME."""
    text, lets = s.source, []
    for name, tree in s.lets:
        if isinstance(tree, tuple) and tree[0] == "??":
            low, high = map(str, tree[1:3])
            value = f"{params[f'p_{name}']:.{len(low.partition('.')[2])}f}"
            default = rf"(?m)^(\s*let\s+{name}\s*=\s*\?\?[^)#]*default\s*)-?\s*[\d.]+"
            text = re.sub(default, rf"\g<1>{value}", text, count=1)
            tree = ("??", low, high, value)
        lets.append((name, tree))
    result = parse(text)
    if result != replace(s, lets=tuple(lets)):  # nothing else in the text may have changed
        raise ValueError(f"can't set the tunable values of {s.name} to {dict(params)}")
    return result


def write(s: Strategy, folder: Path) -> Path:
    """Write the generated file into folder (build/strategies) and return its path."""
    path = folder / f"{class_name(s)}.py"
    path.write_text(generate(s), encoding="utf-8", newline="\n")
    return path


def is_compiled(path: Path) -> bool:
    """Whether a file is exactly what write() makes of the source in it (Rules I3, I4)."""
    text = path.read_bytes().decode("utf-8", errors="replace")
    source = re.search(r"^# Source: (.*)$", text, re.M)
    try:
        s = parse(str(json.loads(source[1]))) if source else None
        return s is not None and path.stem == class_name(s) and text == generate(s)
    except ValueError:  # no JSON, or a DslError
        return False


def lead(s: Strategy) -> timedelta:
    """How long before its first day a strategy needs candles: for the engine, for its own values
    as in ENDS, and for the market impact, which looks at the 24 hours before a trade (P6.1)."""
    code, _ = _translated(s)
    candle = timedelta(minutes=MINUTES[s.timeframe])
    return max(
        candle * _startup(s, code),
        candle * s.warmup[s.timeframe] + timedelta(hours=_slow(s, code)),
        timedelta(hours=24),
    )


def _translated(s: Strategy) -> tuple[_Code, list[str]]:
    """The values and rules in Python, and the lines of the tunable parameters."""
    code, params = _Code(s), []
    for name, tree in s.lets:
        if isinstance(tree, tuple) and tree[0] == "??":
            low, high, default = map(str, tree[1:])
            decimals = len(low.partition(".")[2])
            kind, extra = ("DecimalParameter", f"decimals={decimals}, ") if decimals else (
                "IntParameter", "")  # fmt: skip
            params.append(
                f'    p_{name} = {kind}({low}, {high}, default={default}, {extra}space="buy")'
            )
            code.lines.append(f"v_{name} = self.p_{name}.value")
            code.clocks[name] = ""
        elif _is_whole(tree):  # may be the n of a function, so it stays a whole number
            code.lines.append(f"v_{name} = {_whole(tree)}")
            code.clocks[name] = ""
        else:
            text, code.clocks[name] = code.value(tree)
            code.lines.append(f"v_{name} = {text}")
    for rule, tree in s.rules.items():
        text = code.on_base(*code.value(tree))
        code.lines.append(f"{_column(rule)} = {text}")
    return code, params


def generate(s: Strategy) -> str:
    code, params = _translated(s)
    signals = []
    for side, other in (("long", "short"), ("short", "long")):
        if side in s.rules:
            unless = [_column(r) for r in (other, f"exit {side}") if r in s.rules]
            signals.append(f'df["enter_{side}"] = signal({", ".join([_column(side), *unless])})')
        if f"exit {side}" in s.rules:
            signals.append(f'df["exit_{side}"] = signal({_column(f"exit {side}")})')

    minutes = MINUTES[s.timeframe]
    data = [f'{c} = df["{c}"].to_numpy(float)' for c in CANDLES]
    data += [f'closed = df["date"] + Timedelta(minutes={minutes})']
    data += ["hour = closed.dt.hour.to_numpy(float)"]
    data += ["weekday = closed.dt.day_of_week.to_numpy(float)"]
    if code.hourly:
        data += ["df_1h = load(self, metadata)", 'closed_1h = df_1h["date"] + Timedelta(hours=1)']
        data += [f'{c}_1h = df_1h["{c}"].to_numpy(float)' for c in CANDLES]
    if code.funding:
        data += ['events = load(self, metadata, candle_type="funding_rate")']
        data += ['funding_rate = held(events["funding_rate"], events["date"], closed, exact=False)']

    methods = LEVERAGE.format(n=s.leverage)
    if s.take_profit is not None:
        methods += TAKE_PROFIT.format(n=s.leverage, share=Decimal(s.take_profit) / 100)
    if {"long", "short"} <= s.rules.keys():
        methods += REVERSAL
    slow = _slow(s, code)
    methods += ENDS.format(minutes=minutes, warmup=s.warmup[s.timeframe] * minutes + 60 * slow)
    return "\n".join(
        [
            "# Generated by valain/dsl/codegen.py. Never edit it (Rule I4).",
            f"# Strategy: {s.name}",
            f"# DSL hash: {s.hash()}",
            f"# Source: {json.dumps(s.source)}",  # escaped, so it can't break out of the comment
            "from itertools import takewhile",
            "from math import isclose",
            "",
            "import numpy as np",
            "from freqtrade.exchange import price_to_precision",
            "from freqtrade.persistence import Trade",
            "from freqtrade.strategy import DecimalParameter, IntParameter, IStrategy",
            "from pandas import DataFrame, Series, Timedelta, Timestamp, merge_asof",
            "",
            HELPERS,
            "",
            f"class {class_name(s)}(IStrategy):",
            "    INTERFACE_VERSION = 3",
            f'    timeframe = "{s.timeframe}"',
            f"    can_short = {'short' in s.rules}",
            f"    stoploss = -{Decimal(s.stoploss) * s.leverage / 100}",  # of the stake
            f"    minimal_roi = {'{}' if s.max_hold is None else {str(s.max_hold): -1}}",
            f"    startup_candle_count = {_startup(s, code)}",
            *params,
            methods,
            "    def populate_indicators(self, df, metadata):",
            *(f"        {line}" for line in [*data, *code.lines]),
            "        return df",
            "",
            "    def populate_entry_trend(self, df, metadata):",
            "        # Again: a hyperopt runs it only once, before it sets the values to try.",
            "        df = self.populate_indicators(df, metadata)",
            *(f"        {line}" for line in signals),
            "        return df",
            "",
        ]
    )


def _column(rule: str) -> str:
    return f'df["rule_{rule.replace(" ", "_")}"]'


def _is_whole(tree: Expr) -> bool:
    return (
        tree.isdigit()
        if isinstance(tree, str)
        else tree[0] == "-" and len(tree) == 2 and _is_whole(tree[1])
    )


def _slow(s: Strategy, code: _Code) -> int:
    """Hours until the 1h values and the funding rate are there."""
    # The last closed 1h candle opened up to two hours before a 5m candle closes.
    return max(
        s.warmup.get("1h", 0) + 2 if code.hourly else 0, FUNDING_HOURS if code.funding else 0
    )


def _startup(s: Strategy, code: _Code) -> int:
    """Freqtrade loads this many candles before the start: of 5m, and as many of 1h."""
    base, slow = s.warmup[s.timeframe], _slow(s, code)
    if s.timeframe == "1h":
        needed = base + slow
    else:  # The 1h values must already be there on the first 5m candle of the warm-up.
        needed = max(base, math.ceil(base / 12) + slow) if slow else base
    if needed > MAX_WARMUP:
        raise DslError(
            f"needs {needed} candles of warm-up, with the 1h candles and funding rates under it; "
            f"the limit is {MAX_WARMUP}"
        )
    return max(needed, 1)  # the warm-up check (P5.1) refuses 0


class _Code:
    """Turns expressions into Python. A value lives on the candles of its clock (dsl.md §3)."""

    def __init__(self, s: Strategy) -> None:
        self.clocks: dict[str, str] = {}  # of the named values: "base", "1h", "" for a constant
        self.hourly = self.funding = False
        self.lines: list[str] = []
        self.columns: dict[str, str] = {}  # the name of each calculation that looks back

    def on_base(self, text: str, clock: str) -> str:
        return f"held({text}, closed_1h, closed)" if clock == "1h" else text

    def column(self, text: str, clock: str) -> tuple[str, str]:
        """Give a value that looks back a column, because the bias gates compare columns (P5.1)."""
        if text not in self.columns:
            self.columns[text] = name = f"i{len(self.columns) + 1}"
            self.lines += [f"{name} = {text}", f'df["{name}"] = {self.on_base(name, clock)}']
        return self.columns[text], clock

    def value(self, tree: Expr) -> tuple[str, str]:
        """The Python text of an expression, and its clock."""
        if isinstance(tree, str):
            if tree[0].isdigit():
                return repr(float(tree)), ""
            if tree in self.clocks:
                return f"v_{tree}", self.clocks[tree]
            self.funding |= tree == "funding_rate"
            return tree, "base"
        op, *args = tree
        if op == "@1h":
            self.hourly = True
            if isinstance(args[0], str):
                return f"{args[0]}_1h", "1h"
            return self.column(f"atr(high_1h, low_1h, close_1h, {_whole(args[0][1])})", "1h")
        if op == "atr":
            return self.column(f"atr(high, low, close, {_whole(args[0])})", "base")
        if op in WINDOWS:
            x, clock = self.value(args[0])
            text = f"{op}({x if clock else _full(x)}, {_whole(args[1])})"
            return self.column(text, clock or "base")

        values = [self.value(a) for a in args]
        clocks = {clock for _, clock in values}
        clock = "base" if "base" in clocks else "1h" if "1h" in clocks else ""
        if op in ("crosses_above", "crosses_below"):
            if not clock:
                return "0.0", ""  # constants never cross
            rows = "df_1h" if clock == "1h" else "df"
            values = [(x, c) if c else (_full(x, rows), clock) for x, c in values]
        x, *rest = [self.on_base(*v) if clock == "base" else v[0] for v in values]
        y = rest[0] if rest else ""
        if op == "not":
            text = f"(1 - {x})"
        elif op == "-" and not rest:
            text = f"(-{x})"
        elif op in ("+", "-", "*"):
            text = f"({x} {op} {y})"
        elif op in ("<", "<=", ">", ">="):
            text = f'compare({x}, "{op}", {y})'
        else:
            name = {
                "/": "div", "and": "both", "or": "either",
                "abs": "np.abs", "min": "np.minimum", "max": "np.maximum",
            }.get(str(op), op)  # fmt: skip
            text = f"{name}({', '.join([x, *rest])})"
        return text, clock


def _full(x: str, rows: str = "df") -> str:
    """A constant as a column, for the functions that look back."""
    return f"np.full(len({rows}), {x}, float)"


def _whole(tree: Expr) -> str:
    """The n of a function: a whole number, a name for one, or minus either."""
    if isinstance(tree, str):
        return tree if tree.isdigit() else f"v_{tree}"
    return f"-{_whole(tree[1])}"
