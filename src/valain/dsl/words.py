"""A strategy in plain words, for the human who decides whether it may run (P10.27).

The words come from the parsed rules, never from whoever wrote them, so a rule can't be described
as something else. How that is checked, and where the words are simpler than the rule: README.md.
"""

from collections.abc import Iterator
from dataclasses import dataclass
from decimal import Decimal

from valain.dsl.parser import MINUTES, WINDOWS, Expr, Strategy

NOUNS = {
    "close": "price", "open": "opening price", "high": "high", "low": "low", "volume": "volume",
    "funding_rate": "funding rate", "hour": "hour of the day (UTC)",
    "weekday": "number of the weekday (Monday is 0)",
}  # fmt: skip
DAYS = ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday")
COMPARED = {">": "above", ">=": "at or above", "<": "below", "<=": "at or below"}
TURNED = {">": "<", ">=": "<=", "<": ">", "<=": ">="}  # the same with its sides swapped
SIDES = {"long": "Buy (long) when", "short": "Sell short when"}
HOURLY = " on 1-hour candles"

TERMS = {
    "price": "The price: the last price of the candle that has just closed.",
    "EMA": "EMA: an average in which newer candles count more.",
    "ATR": "ATR: how far the price usually moves within one candle.",
    "RSI": "RSI: 0 to 100. Near 100 the last moves went mostly up, near 0 mostly down.",
    "spread": "Usual spread: how far the values usually are from their average (standard "
    "deviation).",
    "crosses": "Crosses above: at or below it one candle earlier, and above it now. Crosses "
    "below: the other way round.",
    "funding": "Funding rate: what longs pay to shorts each time funding is settled. Below 0%, "
    "shorts pay longs.",
    "hourly": "On 1-hour candles: from the last 1-hour candle that has closed. It stays the same "
    "until the next one closes.",
    "crosses hourly": "A crossing on 1-hour candles stays true until the next 1-hour candle "
    "closes, so for twelve 5-minute candles.",
    "absolute": "Absolute value: the size of a number, without its plus or minus.",
    "zero": "If an ATR or another value that is meant as a yardstick here is 0, that rule isn't "
    "true.",
    "conflict": "If both sides want to open on the same candle, or a side wants to open and to "
    "close, nothing opens.",
}

SUM, PRODUCT, PHRASE, WORD = range(4)  # how tightly a text holds together


@dataclass(frozen=True)
class Line:
    text: str
    names: frozenset[str]  # the values of `let` that are in it


@dataclass(frozen=True)
class Part:
    key: str  # as in the language: "long", "exit long", "stoploss", …
    label: str
    how: str  # "all" or "any" of the lines, or "" if there is no more than one
    lines: tuple[Line, ...]
    there: bool = True  # whether the text says anything about it


def told(strategy: Strategy) -> tuple[tuple[Part, ...], tuple[str, ...]]:
    """The strategy part by part, and what its terms mean."""
    words = _Words(strategy)
    parts = tuple(words.parts())
    return parts, tuple(text for term, text in TERMS.items() if term in words.terms)


class _Words:
    def __init__(self, strategy: Strategy) -> None:
        self.s, self.lets = strategy, dict(strategy.lets)
        self.terms = {"conflict"}
        self.rates: set[str] = set()  # tunable values that are funding rates

    def parts(self) -> Iterator[Part]:
        s = self.s
        for side, label in SIDES.items():
            if side not in s.rules:
                yield _part(side, label, "Never.", there=False)
                continue
            yield self.rule(side, label)
            leave = f"exit {side}"
            if leave in s.rules:
                yield self.rule(leave, f"Close the {side} when")
            else:
                none = "No rule. The limits below close it."
                yield _part(leave, f"Close the {side} when", none, there=False)
        yield _part("stoploss", "Stop loss", f"The price moves {s.stoploss}% against the position.")
        profit = f"The price has moved {s.take_profit}% in favour, plus the fees."
        times = f"{s.leverage} times. If the price moves 1%, the money in it moves {s.leverage}%."
        for key, label, text, there in (
            ("take_profit", "Take profit", profit, s.take_profit is not None),
            ("max_hold", "Longest hold", f"{_time(s.max_hold or 0)}.", s.max_hold is not None),
            ("leverage", "Leverage", times, s.leverage > 1),
        ):
            yield _part(key, label, text if there else "None.", there)
        size = {"5m": "5 minutes", "1h": "1 hour"}[s.timeframe]
        when = "The rules are checked when one closes, and an order fills at the start of the next."
        yield _part("timeframe", "Candles", f"{size}. {when}")
        if tunes := [self.tuned(name, tree) for name, tree in s.lets if _is(tree, "??")]:
            yield Part("??", "Can be tuned", "", tuple(tunes))

    def tuned(self, name: str, tree: Expr) -> Line:
        rate = name in self.rates
        low, high, now = (_number(str(x), rate) for x in tree[1:])
        size = len(str(tree[1]).partition(".")[2])  # how many decimals: they set the step
        step = _number(str(Decimal(1).scaleb(-size)), rate)
        text = f"{name} is {now} here. A search would try {low} to {high}, in steps of {step}."
        return Line(text, frozenset({name}))

    def rule(self, key: str, label: str) -> Part:
        how, found = "", [(self.s.rules[key], frozenset[str]())]
        for op, word in (("and", "all"), ("or", "any")):
            if len(split := list(self.split(op, *found[0]))) > 1:
                how, found = word, split
                break
        lines = []
        for tree, names in found:
            text = self.condition(self.tidy(self.inlined(tree)))
            lines.append(Line(text[0].upper() + text[1:] + ".", names | self.used(tree)))
        return Part(key, label, how, tuple(lines))

    def split(
        self, op: str, tree: Expr, names: frozenset[str]
    ) -> Iterator[tuple[Expr, frozenset[str]]]:
        """The parts that this operator joins, also if some of them have a name."""
        if isinstance(tree, str) and tree in self.lets:
            inner = self.lets[tree]
            if _is(inner, op) or isinstance(inner, str):
                yield from self.split(op, inner, names | {tree})
                return
        if _is(tree, op):
            for part in tree[1:]:
                yield from self.split(op, part, names)
        else:
            yield tree, names

    def used(self, tree: Expr) -> frozenset[str]:
        if isinstance(tree, str):
            if tree not in self.lets:
                return frozenset()
            return self.used(self.lets[tree]) | {tree}
        if tree[0] == "??":
            return frozenset()
        return frozenset[str]().union(*(self.used(a) for a in tree[1:]))

    def inlined(self, tree: Expr) -> Expr:
        """Without names of values: only a tunable one keeps its own, as ("??", name, default)."""
        if isinstance(tree, str):
            if tree not in self.lets:
                return tree
            value = self.lets[tree]
            return ("??", tree, value[3]) if _is(value, "??") else self.inlined(value)
        return (tree[0], *(self.inlined(a) for a in tree[1:]))

    def tidy(self, tree: Expr) -> Expr:
        """The same condition, written as a human would say it. Only comparisons change:

        2 < x is x > 2; x / y > 2 is x > 2 * y, if y can't be below 0; x - y > 0 is x > y.
        If y is 0, x / y has no value and the rule isn't true. A term says so.
        """
        if isinstance(tree, str) or tree[0] == "??":
            return tree
        op, *args = (tree[0], *(self.tidy(a) for a in tree[1:]))
        if op not in COMPARED:
            return (op, *args)
        a, b = args
        if _literal(a) is not None and _literal(b) is None:
            op, a, b = TURNED[str(op)], b, a
        if _is(a, "/") and _literal(b) is not None:
            x, y = a[1], a[2]
            other: Expr = "0" if _zero(b) else _times(b, y)
            # Without y, "one candle earlier" could be another one.
            same = _candles((op, x, other)) == _candles((op, a, b))
            if _literal(y) is None and _never_negative(y) and same:
                self.terms |= set() if _data(y) == "close" else {"zero"}  # a price is never 0
                a, b = x, other
        if _is(b, "*") and _is(b[1], "-") and _literal(b[1]) is not None:  # -2 * y is -(2 * y)
            b = _times(b[1], b[2])
        if _difference(a) and _zero(b):
            a, b = a[1], a[2]
        return (op, a, b)

    # Conditions

    def condition(self, tree: Expr) -> str:
        assert isinstance(tree, tuple)  # no data is true or false by itself
        op, *args = tree
        if op in ("and", "or"):
            return f" {op} ".join(self.inner(a) for a in args)
        if op == "not":
            return f"it is not true that {self.inner(args[0], always=True)}"
        if op == "ago":
            clock = _candles(args[0]) or "base"
            return f"{self.inner(args[0], always=True)} {self.before(args[1], clock)}"
        a, b = args
        rate = _rate(a) or _rate(b)
        if op in ("crosses_above", "crosses_below"):
            self.terms.add("crosses")
            if (_candles(a) or _candles(b)) == "1h" and "base" not in (_candles(a), _candles(b)):
                self.terms.add("crosses hourly")
            how = str(op).replace("_", " ")
            return f"{self.value(a, rate)[0]} {how} {self.value(b, rate)[0]}"
        if (of := _data(a)) in ("hour", "weekday") and isinstance(b, str) and b[0].isdigit():
            return _clock(of, str(op), Decimal(b))
        if by := _distance(str(op), a, b):
            x, y = (self.held(t, rate, PRODUCT) for t in by[:2])
            m = self.step(by[2], rate, PRODUCT)
            way = "above" if op in (">", ">=") else "below"
            more = "more than" if op in ("<", ">") else "at least"
            return f"{x} is {way} {y} by {more} {m}"
        return f"{self.value(a, rate)[0]} is {COMPARED[str(op)]} {self.value(b, rate)[0]}"

    def inner(self, tree: Expr, always: bool = False) -> str:
        text = self.condition(tree)
        return f"({text})" if always or tree[0] in ("and", "or", "not") else text

    # Values. Each comes with how tightly its text holds together.

    def value(self, tree: Expr, rate: bool) -> tuple[str, int]:
        """rate: numbers beside it are funding rates, so they are said in percent."""
        if isinstance(tree, str):
            return (self.noun(tree, True), PHRASE) if tree in NOUNS else (_number(tree, rate), WORD)
        op, *args = tree
        if op == "??":
            if rate:
                self.rates.add(str(args[0]))
            return f"{_number(str(args[1]), rate)} ({args[0]})", WORD
        if op == "@1h":
            if isinstance(args[0], str):
                return self.noun(tree, True), PHRASE
            return self.indicator("atr", args[0][1], "1h") + HOURLY, PHRASE
        if op in WINDOWS:
            return self.window(str(op), args), PHRASE
        if op == "abs":
            if _difference(args[0]):
                a, b = (self.held(x, rate, PRODUCT) for x in args[0][1:])
                return f"the distance between {a} and {b}", PHRASE
            self.terms.add("absolute")
            return f"the absolute value of {self.held(args[0], rate, WORD)}", PHRASE
        if op in ("min", "max"):
            a, b = (self.held(x, rate, PRODUCT) for x in args)
            return f"the {'smaller' if op == 'min' else 'larger'} of {a} and {b}", PHRASE
        if op == "-" and len(args) == 1:
            if _literal(args[0]) is not None:
                return f"−{self.value(args[0], rate)[0]}", WORD
            return f"minus {self.held(args[0], rate, WORD)}", PRODUCT
        if op in ("+", "-"):
            a, b = self.held(args[0], rate, SUM), self.step(args[1], rate, PRODUCT)
            return f"{a} {'plus' if op == '+' else 'minus'} {b}", SUM
        if op == "/":
            a, b = (self.held(x, rate and _rate(x), PHRASE) for x in args)
            return f"{a} divided by {b}", PRODUCT
        first, second = args if _literal(args[1]) is None else args[::-1]  # the number first
        share = _literal(first) if isinstance(first, str) and _literal(second) is None else None
        if share is not None and 0 < share < 1:
            return f"{_percent(share)} of {self.held(second, rate, PHRASE)}", PRODUCT
        x, y = (self.held(t, rate and _rate(t), PHRASE) for t in (first, second))
        return f"{x} times {y}", PRODUCT

    def held(self, tree: Expr, rate: bool, least: int) -> str:
        """In brackets, unless the text holds together at least so tightly."""
        text, tight = self.value(tree, rate)
        return text if tight >= least else f"({text})"

    def step(self, tree: Expr, rate: bool, least: int) -> str:
        """Like held(), for what is added. 0.05% more could also mean 0.05% of the rate itself."""
        text = self.held(tree, rate, least)
        return text.replace("%", " percentage points", 1) if rate and _literal(tree) else text

    def noun(self, tree: Expr, the: bool = False) -> str:
        name, hourly = (tree, "") if isinstance(tree, str) else (str(tree[1]), HOURLY)
        self.terms |= {"price"} if name == "close" else set()
        self.terms |= {"funding"} if name == "funding_rate" else set()
        self.terms |= {"hourly"} if hourly else set()
        return f"{'the ' if the else ''}{NOUNS[name]}{hourly}"

    def window(self, op: str, args: list[Expr], before: bool = False) -> str:
        """before: as it was one candle earlier, so without the candle that has just closed."""
        if op == "atr":
            return self.indicator("atr", args[0], "base")
        x, n = args
        clock = _candles(x) or "base"
        if op == "ago":
            if _is(x, "sma", "stdev", "highest", "lowest") and n == "1":
                return self.window(str(x[0]), list(x[1:]), before=True)
            of = self.noun(x, True) if _data(x) else self.held(x, _rate(x), WORD)
            return f"{of} {self.before(n, clock)}"
        data = _data(x)
        if op in ("ema", "rsi"):
            of = self.noun(x, True) if data else self.held(x, _rate(x), WORD)
            return f"{self.indicator(op, n, clock)} of {of}"
        this = "the last closed 1-hour candle" if clock == "1h" else "this candle"
        span = f"the {self.long(n, clock)} before {this}" if before else self.last(n, clock)
        if op == "stdev":
            self.terms.add("spread")
            of = self.noun(x, True) if data else self.held(x, _rate(x), WORD)
            return f"the usual spread of {of} over {span}"
        if op == "sma":
            of = f"average {self.noun(x)}" if data else f"average of {self.held(x, _rate(x), WORD)}"
            return f"the {of} over {span}"
        noun = "closing price" + self.noun(x)[len("price") :] if data == "close" else ""
        of = noun or (self.noun(x) if data else f"value of {self.held(x, _rate(x), WORD)}")
        return f"the {op} {of} of {span}"

    def indicator(self, op: str, n: Expr, clock: str) -> str:
        """The three that traders know by their short names."""
        self.terms |= {op.upper()} | ({"hourly"} if clock == "1h" else set())
        number, name = _count(n)
        unit = "hour" if self.minutes(clock) == 60 else "candle"
        return f"the {number}-{unit} {op.upper()}{name}"

    # Times

    def minutes(self, clock: str) -> int:
        return 60 if clock == "1h" else {"5m": 5, "1h": 60}[self.s.timeframe]

    def long(self, n: Expr, clock: str) -> str:
        number, name = _count(n)
        each = self.minutes(clock)
        if name:  # in candles, so that it is the number that a search would change
            return f"{number} {'hours' if each == 60 else 'candles'}{name}"
        return _time(number * each)

    def last(self, n: Expr, clock: str) -> str:
        long = self.long(n, clock)
        return "the last hour" if long == "1 hour" else f"the last {long}"

    def before(self, n: Expr, clock: str) -> str:
        return f"{self.long(n, clock)} earlier"


def _part(key: str, label: str, text: str, there: bool = True) -> Part:
    return Part(key, label, "", (Line(text, frozenset()),), there)


def _is(tree: Expr, *ops: str) -> bool:
    return isinstance(tree, tuple) and tree[0] in ops


def _zero(tree: Expr) -> bool:
    """A written 0. A tunable value that is 0 in this run keeps its name in the words."""
    return isinstance(tree, str) and _literal(tree) == 0


def _difference(tree: Expr) -> bool:
    """x - y. A minus sign before one value is the same operator with one part."""
    return _is(tree, "-") and len(tree) == 3


def _literal(tree: Expr) -> Decimal | None:
    """The value of a number, of a tunable one its default."""
    if isinstance(tree, str):
        return Decimal(tree) if tree[0].isdigit() else None
    if tree[0] == "??":
        return Decimal(str(tree[2]))
    if tree[0] == "-" and len(tree) == 2:
        inner = _literal(tree[1])
        return None if inner is None else -inner
    return None


def _data(tree: Expr) -> str | None:
    """The name of the data, if it is nothing else."""
    name = tree[1] if _is(tree, "@1h") else tree
    return name if isinstance(name, str) and name in NOUNS else None


def _candles(tree: Expr) -> str:
    """The candles it is worked out on: "base", "1h", or "" for a number."""
    if isinstance(tree, str):
        return "base" if tree in NOUNS else ""
    if tree[0] in ("@1h", "??", "atr"):
        return {"@1h": "1h", "??": "", "atr": "base"}[str(tree[0])]
    args = tree[1:2] if tree[0] in WINDOWS else tree[1:]
    found = {_candles(a) for a in args}
    return "base" if "base" in found or tree[0] in WINDOWS and found == {""} else max(found)


def _rate(tree: Expr) -> bool:
    """Whether it is measured like a funding rate."""
    if isinstance(tree, str):
        return tree == "funding_rate"
    op, *args = tree
    if op in ("rsi", "atr", "??", "@1h"):
        return False
    if op in WINDOWS:
        return _rate(args[0])
    if op == "/":
        return _rate(args[0]) and not _rate(args[1])
    if op == "*":
        return _rate(args[0]) != _rate(args[1])
    return op in ("+", "-", "min", "max", "abs") and any(_rate(a) for a in args)


def _never_negative(tree: Expr) -> bool:
    if (value := _literal(tree)) is not None:
        return value >= 0
    if isinstance(tree, str):
        return tree != "funding_rate"
    op, *args = tree
    if op in ("atr", "stdev", "rsi", "abs", "@1h"):
        return True
    if op in WINDOWS:
        return _never_negative(args[0])
    if op == "max":
        return any(_never_negative(a) for a in args)
    return op in ("+", "*", "/", "min") and all(_never_negative(a) for a in args)


def _times(number: Expr, tree: Expr) -> Expr:
    return ("-", _times(number[1], tree)) if _is(number, "-") else ("*", number, tree)


def _distance(op: str, a: Expr, b: Expr) -> tuple[Expr, Expr, Expr] | None:
    """x, y and m, if the comparison says that x is above (or below) y by more than m."""
    up = op in (">", ">=")
    if _difference(a):  # x - y > m, and x - y < -m
        m = b if up else b[1] if _is(b, "-") and not _difference(b) else None
        if m is not None and _never_negative(m) and not _zero(m):
            return a[1], a[2], m
    elif up and _is(b, "+"):  # x > y + m
        y, m = (b[2], b[1]) if _span(b[1]) and not _span(b[2]) else (b[1], b[2])
        if _never_negative(m) and _span(m):
            return a, y, m
    elif not up and _difference(b) and _never_negative(b[2]) and _span(b[2]):  # x < y - m
        return a, b[1], b[2]
    return None


def _span(tree: Expr) -> bool:
    """Whether it is a distance, like an ATR or two of them, and no level."""
    if _is(tree, "*"):
        a, b = _span(tree[1]), _span(tree[2])
        return a and b
    return _is(tree, "atr", "stdev", "abs") or _literal(tree) is not None


def _count(n: Expr) -> tuple[int, str]:
    """A number of candles, and the name in brackets if it can be tuned."""
    value = _literal(n)
    assert value is not None  # the parser allows no other
    return int(value), f" ({n[1]})" if _is(n, "??") else ""


def _number(text: str, rate: bool) -> str:
    return _percent(Decimal(text)) if rate else text.replace("-", "−")


def _percent(share: Decimal) -> str:
    return f"{share.scaleb(2):f}%".replace("-", "−")  # moves the point and rounds nothing


def _time(minutes: int) -> str:
    """3 days from there on, else hours and minutes."""
    if minutes >= 3 * MINUTES["d"] and minutes % MINUTES["d"] == 0:
        return f"{minutes // MINUTES['d']} days"
    hours, rest = divmod(minutes, MINUTES["h"])
    parts = [(hours, "hour"), (rest, "minute")]
    return " ".join(f"{n} {unit}{'s' * (n > 1)}" for n, unit in parts if n)


def _clock(of: str, op: str, number: Decimal) -> str:
    """A rule about the time of the week, as the days or hours on which it is true."""
    size = {"weekday": 7, "hour": 24}[of]
    inside = {">": number.__lt__, ">=": number.__le__, "<": number.__gt__, "<=": number.__ge__}[op]
    true = [i for i in range(size) if inside(Decimal(i))]
    if len(true) in (0, size):
        return f"the candle closes at any time (this is {'always' if true else 'never'} true)"
    if of == "hour":
        return f"the candle closes from {true[0]:02}:00 to {true[-1]:02}:59 UTC"
    days = [DAYS[i] for i in true]
    named = f"{days[0]} to {days[-1]}" if len(days) > 2 else " or ".join(days)
    return f"the candle closes on {named} (UTC)"
