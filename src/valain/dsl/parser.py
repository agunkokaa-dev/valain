"""Parser and type checker for strategy language `dsl 1` (P4.2). Spec: docs/spec/dsl.md, frozen.

parse() is the only way in: it returns a checked Strategy or raises DslError with the place and
the reason. Nothing that needs a future candle can be written: windows end at the candle that
just closed, and every shift goes back by at least one candle.
"""

import hashlib
import json
import re
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from decimal import Decimal
from typing import NoReturn

SCHEME = "valain-dsl-v1"
MAX_WARMUP = 2494  # candles per timeframe: Freqtrade's limit for Binance futures
MAX_DEPTH = 100
MAX_DIGITS = 15  # a float keeps this many exactly

# A name, a number as it was written, or (function or operator, argument, ...)
type Expr = str | tuple[Expr, ...]

DATA = {
    "open": "price", "high": "price", "low": "price", "close": "price", "volume": "volume",
    "funding_rate": "number", "hour": "number", "weekday": "number",
}  # fmt: skip
HOURLY = {"open", "high", "low", "close", "volume", "atr"}  # what @1h may follow
# Functions with a window: smallest n, and warm-up in candles per n
WINDOWS = {
    "ago": (1, 1), "sma": (2, 1), "ema": (2, 5), "stdev": (2, 1), "highest": (2, 1),
    "lowest": (2, 1), "rsi": (2, 10), "atr": (2, 10),
}  # fmt: skip
PLAIN = {"abs": 1, "min": 2, "max": 2, "crosses_above": 2, "crosses_below": 2}  # argument count
WORDS = {
    "dsl", "strategy", "timeframe", "let", "default", "long", "short", "exit", "when",
    "stoploss", "take_profit", "max_hold", "leverage", "and", "or", "not",
}  # fmt: skip
RESERVED = WORDS | DATA.keys() | WINDOWS.keys() | PLAIN.keys()
MINUTES = {"m": 1, "h": 60, "d": 1440}

_NUM = r"(?:0|[1-9][0-9]*)(?:\.[0-9]+)?"
_TOKEN = re.compile(
    rf"""(?P<skip>[ \t\r]+|\#[^\n]*)
    |(?P<line>\n)
    |(?P<percent>{_NUM}%)
    |(?P<duration>[0-9]+[mhd]\b)
    |(?P<number>{_NUM})(?!\w)
    |(?P<name>[a-z][a-z0-9_]*)(?!\w)
    |(?P<op>@[a-z0-9]*|\?\?|\.\.|<=|>=|[-+*/<>=(),])""",
    re.VERBOSE | re.ASCII,
)


class DslError(ValueError):
    """The text is not a valid strategy. The message is meant for whoever wrote it."""


@dataclass(frozen=True)
class Strategy:
    name: str
    timeframe: str
    lets: tuple[tuple[str, Expr], ...]  # a tunable value is ("??", low, high, default)
    rules: Mapping[str, Expr]  # "long", "short", "exit long", "exit short"
    stoploss: str  # percent
    take_profit: str | None  # percent
    max_hold: int | None  # minutes
    leverage: int
    warmup: Mapping[str, int]  # candles needed per timeframe; follows from the rest
    source: str = field(compare=False, repr=False)  # the text as written; not in the hash

    def hash(self) -> str:
        """DSL hash (dsl.md §9)."""
        doc = {
            "scheme": SCHEME,
            "strategy": self.name,
            "timeframe": self.timeframe,
            "lets": self.lets,
            "rules": self.rules,
            "stoploss": self.stoploss,
            "take_profit": self.take_profit,
            "max_hold": self.max_hold,
            "leverage": self.leverage,
        }
        text = json.dumps(doc, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
        return hashlib.sha256(text.encode("utf-8")).hexdigest()


@dataclass(frozen=True)
class _Value:
    tree: Expr
    type: str  # price, volume, number, bool, or "0" for the literal that fits every type
    clock: str = ""  # candles it changes on: "base", "1h", or "" for a constant
    warmup: tuple[int, int] = (0, 0)  # candles of the strategy's timeframe, 1h candles
    whole: tuple[int, int] | None = None  # smallest and largest value of a whole number
    depth: int = 1


def parse(source: str) -> Strategy:
    try:
        return _Parser(source).strategy()
    except RecursionError:
        raise DslError("the expression is nested too deeply") from None
    except DslError as e:
        if re.search(r"^(from|import|class) \w", source, re.M):
            raise DslError(
                f"this looks like Python, which isn't accepted. A strategy starts with `dsl 1` "
                f"({e})"
            ) from None
        raise


class _Parser:
    def __init__(self, source: str) -> None:
        self.source = source
        self.tokens: list[tuple[str, str, int]] = []
        self.i = 0
        self.timeframe = ""
        self.names: dict[str, _Value] = {}
        self.unused: dict[str, int] = {}  # name -> where it was defined
        pos = parens = 0
        while pos < len(source):
            m = _TOKEN.match(source, pos)
            if m is None:
                self.fail(f"can't read {source[pos : pos + 10].partition('\n')[0]!r}", pos)
            kind, text = str(m.lastgroup), m[0]
            if text[0].isdigit() and sum(c.isdigit() for c in text) > MAX_DIGITS:
                self.fail(f"a number may have at most {MAX_DIGITS} digits", pos)
            parens = max(0, parens + (text == "(") - (text == ")"))
            blank = kind == "line" and (not self.tokens or self.tokens[-1][0] == "line")
            if kind != "skip" and not blank and not (kind == "line" and parens):
                self.tokens.append((kind, text, pos))
            pos = m.end()
        if self.tokens and self.tokens[-1][0] != "line":
            self.tokens.append(("line", "\n", pos))
        self.tokens.append(("end", "", pos))

    # Reading tokens

    def fail(self, message: str, pos: int | None = None) -> NoReturn:
        pos = self.tokens[self.i][2] if pos is None else pos
        line = self.source.count("\n", 0, pos) + 1
        column = pos - (self.source.rfind("\n", 0, pos) + 1) + 1
        raise DslError(f"line {line}, column {column}: {message}")

    @property
    def pos(self) -> int:
        return self.tokens[self.i][2]

    def at(self, *texts: str) -> bool:
        return self.tokens[self.i][1] in texts

    def skip(self, text: str) -> bool:
        found = self.at(text)
        self.i += found
        return found

    def expect(self, text: str) -> None:
        if not self.skip(text):
            self.unexpected(repr(text) if text != "\n" else "the end of the line")

    def take(self, kind: str, wanted: str) -> str:
        if self.tokens[self.i][0] != kind:
            self.unexpected(wanted)
        self.i += 1
        return self.tokens[self.i - 1][1]

    def unexpected(self, wanted: str) -> NoReturn:
        kind, text, _ = self.tokens[self.i]
        found = {"line": "the end of the line", "end": "the end of the text"}.get(kind, repr(text))
        self.fail(f"expected {wanted}, found {found}")

    # The file

    def strategy(self) -> Strategy:
        self.expect("dsl")
        if not self.skip("1"):
            self.unexpected("language version 1")
        self.expect("\n")
        self.expect("strategy")
        name = self.new_name()
        self.expect("\n")
        self.expect("timeframe")
        if not self.at("5m", "1h"):
            self.unexpected("5m or 1h")
        self.timeframe = self.take("duration", "5m or 1h")
        self.expect("\n")

        lets = []
        while self.skip("let"):
            pos = self.pos
            let = self.new_name()
            self.expect("=")
            value = self.tune() if self.at("??") else self.expr()
            self.expect("\n")
            lets.append((let, value.tree))
            self.names[let] = _Value(let, value.type, value.clock, value.warmup, value.whole)
            self.unused[let] = pos

        rules: dict[str, Expr] = {}
        warmup = (0, 0)
        while self.at("exit", "long", "short"):
            pos = self.pos
            prefix = "exit " if self.skip("exit") else ""
            if not self.at("long", "short"):
                self.unexpected("long or short")
            rule = prefix + self.take("name", "long or short")
            if rule in rules:
                self.fail(f"there is already a rule for {rule!r}; join them with 'or'", pos)
            self.expect("when")
            value = self.expr()
            if value.type != "bool":
                self.fail(f"a rule must be true or false, this is a {value.type}", pos)
            self.expect("\n")
            rules[rule] = value.tree
            warmup = _larger(warmup, value.warmup)
        if not rules.keys() & {"long", "short"}:
            self.unexpected("a 'long when' or 'short when' rule")

        self.expect("stoploss")
        stop_pos = self.pos
        stoploss = self.percent()
        take_profit = self.percent() if self.skip("take_profit") else None
        max_hold = self.duration() if self.skip("max_hold") else None
        leverage = 1
        if self.skip("leverage"):
            if not self.at(*map(str, range(1, 11))):
                self.unexpected("a whole number from 1 to 10")
            leverage = int(self.take("number", "a whole number from 1 to 10"))
            self.expect("\n")
        if self.tokens[self.i][0] != "end":
            self.unexpected("the end (lines have a fixed order, see dsl.md §1)")

        if Decimal(stoploss) * leverage >= 100:
            self.fail("stoploss times leverage must stay below 100%", stop_pos)
        for side in ("long", "short"):
            if side in rules and f"exit {side}" not in rules and max_hold is None:
                self.fail(f"{side} needs an 'exit {side}' rule or a max_hold")
            if f"exit {side}" in rules and side not in rules:
                self.fail(f"'exit {side}' without a '{side}' rule")
        for let, pos in self.unused.items():
            self.fail(f"{let!r} is never used", pos)
        needed = {self.timeframe: warmup[0]} | ({"1h": warmup[1]} if warmup[1] else {})
        return Strategy(
            name, self.timeframe, tuple(lets), rules, stoploss, take_profit, max_hold, leverage,
            needed, self.source,
        )  # fmt: skip

    def new_name(self) -> str:
        pos = self.pos
        name = self.take("name", "a name (lowercase letters, digits, _)")
        if name in RESERVED:
            self.fail(f"{name!r} is a word of the language", pos)
        if name in self.names:
            self.fail(f"{name!r} is already defined", pos)
        return name

    def percent(self) -> str:
        pos = self.pos
        text = self.take("percent", "a percentage such as 5%")[:-1]
        if Decimal(text) == 0:
            self.fail("the percentage must be above 0", pos)
        self.expect("\n")
        return text

    def duration(self) -> int:
        pos = self.pos
        text = self.take("duration", "a time such as 30m, 12h or 3d")
        minutes = int(text[:-1]) * MINUTES[text[-1]]
        if minutes == 0 or minutes % (5 if self.timeframe == "5m" else 60):
            self.fail(f"max_hold must be a multiple of {self.timeframe}, above 0", pos)
        self.expect("\n")
        return minutes

    def tune(self) -> _Value:
        pos = self.pos
        self.expect("??")
        self.expect("(")
        low = self.signed()
        self.expect("..")
        high = self.signed()
        self.expect(",")
        self.expect("default")
        default = self.signed()
        self.expect(")")
        if len({len(x.partition(".")[2]) for x in (low, high, default)}) > 1:
            self.fail("the three numbers of ?? need the same number of decimals", pos)
        if not Decimal(low) < Decimal(high):
            self.fail("the range of ?? must go from low to high", pos)
        if not Decimal(low) <= Decimal(default) <= Decimal(high):
            self.fail("the default of ?? must lie inside its range", pos)
        whole = None if "." in low else (int(low), int(high))
        return _Value(("??", low, high, default), "number", whole=whole)

    def signed(self) -> str:
        sign = "-" if self.skip("-") else ""
        return sign + self.take("number", "a number")

    # Expressions, weakest operator first

    def expr(self) -> _Value:
        return self.logic("or", lambda: self.logic("and", self.negation))

    def logic(self, op: str, part: Callable[[], _Value]) -> _Value:
        a = part()
        while self.at(op):
            pos = self.pos
            self.i += 1
            a = self.conditions(op, pos, a, part())
        return a

    def negation(self) -> _Value:
        pos = self.pos
        if self.skip("not"):
            return self.conditions("not", pos, self.negation())
        a = self.sum()
        if self.at("="):
            self.fail("there is no equality test; use <= or >=")
        if self.at("<", "<=", ">", ">="):
            op, pos = self.operator()
            b = self.sum()
            self.same(op, pos, a, b)
            a = self.join("bool", op, a, b)
            if self.at("<", "<=", ">", ">="):
                self.fail("comparisons can't be chained; join two with 'and'")
        return a

    def sum(self) -> _Value:
        a = self.product()
        while self.at("+", "-"):
            op, pos = self.operator()
            b = self.product()
            a = self.join(self.same(op, pos, a, b), op, a, b)
        return a

    def product(self) -> _Value:
        a = self.unary()
        while self.at("*", "/"):
            op, pos = self.operator()
            b = self.unary()
            x, y = ("number" if v.type == "0" else v.type for v in (a, b))
            if "bool" not in (x, y) and op == "*" and "number" in (x, y):
                kind = y if x == "number" else x
            elif "bool" not in (x, y) and op == "/" and (y == "number" or x == y):
                kind = "number" if x == y else x
            else:
                self.fail(f"{x} {op} {y} has no meaning here", pos)
            a = self.join(kind, op, a, b)
        return a

    def unary(self) -> _Value:
        pos = self.pos
        if not self.skip("-"):
            return self.primary()
        a = self.unary()
        self.not_bool("-", pos, a)
        whole = a.whole and (-a.whole[1], -a.whole[0])
        return self.join(a.type, "-", a, whole=whole)

    def primary(self) -> _Value:
        kind, text, pos = self.tokens[self.i]
        if self.skip("("):
            a = self.expr()
            self.expect(")")
            return a
        if kind == "number":
            self.i += 1
            whole = None if "." in text else (int(text), int(text))
            return _Value(text, "0" if Decimal(text) == 0 else "number", whole=whole)
        if kind != "name" or text in WORDS:
            what = "; tunable values need their own 'let NAME = ??(...)'" if text == "??" else ""
            self.unexpected("a value" + what)
        self.i += 1
        args = None
        if self.skip("("):
            args = [self.expr()]
            while self.skip(","):
                args.append(self.expr())
            self.expect(")")
        clock = "base"
        if self.tokens[self.i][1].startswith("@"):
            if not self.at("@1h"):
                self.fail("only @1h exists")
            if self.timeframe != "5m":
                self.fail("@1h works only in a 5m strategy; here every value is already 1h")
            if text not in HOURLY:
                self.fail("@1h works only on candle data and atr, e.g. ema(close@1h, 50)")
            self.i += 1
            clock = "1h"
        a = self.lookup(text, pos) if args is None else self.call(text, pos, args, clock)
        return _Value(("@1h", a.tree), a.type, "1h", a.warmup) if clock == "1h" else a

    def lookup(self, name: str, pos: int) -> _Value:
        if name in self.names:
            self.unused.pop(name, None)
            return self.names[name]
        if name in DATA:
            return _Value(name, DATA[name], "base")
        if name in RESERVED:
            self.fail(f"{name} is a function: write {name}(...)", pos)
        self.unknown(name, pos)

    def unknown(self, name: str, pos: int) -> NoReturn:
        self.fail(
            f"{name!r} is not defined. Rules see only closed candles, funding_rate, hour, "
            "weekday and the functions in section 4 of the language",
            pos,
        )

    def call(self, name: str, pos: int, args: list[_Value], clock: str) -> _Value:
        if name in WINDOWS:
            wanted = 1 if name == "atr" else 2
            if len(args) != wanted:
                form = "atr(n)" if name == "atr" else f"{name}(x, n)"
                self.fail(f"write {form}: without n, a window could reach into the future", pos)
            least, per_n = WINDOWS[name]
            n = args[-1].whole
            if n is None:
                self.fail(f"n of {name} must be a whole number or a name for one", pos)
            if n[0] < least:
                why = "; anything less would look ahead" if name == "ago" else ""
                self.fail(f"n of {name} can be {n[0]}, but must be at least {least}{why}", pos)
            x = args[0] if name != "atr" else _Value("", "price", clock)
            if name != "ago":
                self.not_bool(name, pos, x)
            base, hourly = x.warmup
            if x.clock == "1h":
                hourly += per_n * n[1]
            else:
                base += per_n * n[1]
            self.check_warmup(max(base, hourly), pos)
            a = self.join("number" if name == "rsi" else x.type, name, *args)
            return _Value(a.tree, a.type, x.clock or "base", (base, hourly), depth=a.depth)
        if name in PLAIN:
            if len(args) != PLAIN[name]:
                self.fail(f"{name} takes {PLAIN[name]} value(s), not {len(args)}", pos)
            if name == "abs":
                self.not_bool(name, pos, args[0])
                return self.join(args[0].type, name, *args)
            kind = self.same(name, pos, *args)
            if name in ("min", "max"):
                return self.join(kind, name, *args)
            a = self.join("bool", name, *args)
            base, hourly = a.warmup
            warmup = (base, hourly + 1) if a.clock == "1h" else (base + 1, hourly)
            self.check_warmup(max(warmup), pos)
            return _Value(a.tree, a.type, a.clock, warmup, depth=a.depth)
        if name in DATA or name in self.names:
            self.fail(f"{name} is a value, not a function; for an earlier one use ago(x, n)", pos)
        self.unknown(name, pos)

    # Checks shared by several operators

    def operator(self) -> tuple[str, int]:
        _, text, pos = self.tokens[self.i]
        self.i += 1
        return text, pos

    def join(
        self, kind: str, op: str, *args: _Value, whole: tuple[int, int] | None = None
    ) -> _Value:
        """The result of an operation on values of the same candle."""
        clocks = {a.clock for a in args}
        clock = "base" if "base" in clocks else "1h" if "1h" in clocks else ""
        warmup = _larger(*(a.warmup for a in args))
        depth = 1 + max(a.depth for a in args)
        if depth > MAX_DEPTH:
            self.fail("the expression is nested too deeply; split it with 'let'")
        return _Value((op, *(a.tree for a in args)), kind, clock, warmup, whole, depth)

    def conditions(self, op: str, pos: int, *args: _Value) -> _Value:
        for a in args:
            if a.type != "bool":
                self.fail(f"{op!r} joins conditions, but one side is a {a.type}", pos)
        return self.join("bool", op, *args)

    def not_bool(self, op: str, pos: int, a: _Value) -> None:
        if a.type == "bool":
            self.fail(f"{op!r} needs a value, not a condition", pos)

    def same(self, op: str, pos: int, a: _Value, b: _Value) -> str:
        self.not_bool(op, pos, a)
        self.not_bool(op, pos, b)
        if a.type != b.type and "0" not in (a.type, b.type):
            self.fail(
                f"{op!r} mixes a {a.type} with a {b.type}, which would mean something "
                "different for each coin",
                pos,
            )
        return b.type if a.type == "0" else a.type

    def check_warmup(self, candles: int, pos: int) -> None:
        if candles > MAX_WARMUP:
            self.fail(f"needs {candles} candles of warm-up; the limit is {MAX_WARMUP}", pos)


def _larger(*pairs: tuple[int, int]) -> tuple[int, int]:
    return max(p[0] for p in pairs), max(p[1] for p in pairs)
