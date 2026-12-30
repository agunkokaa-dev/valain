"""P10.27: a strategy in plain words says what the strategy does, and nothing else."""

import random
from itertools import pairwise
from pathlib import Path

import polars as pl
import pytest
from dsl_reference import Reference
from test_dsl_parser import EXAMPLES, strategy

from valain.dsl.parser import DslError, Expr, Strategy, parse
from valain.dsl.words import _Words, told

H = 3_600_000
RANDOM = Path(__file__).parents[1] / "fixtures" / "random_rules.txt"


def rules(source: str) -> dict[str, list[str]]:
    parts, _ = told(parse(source))
    said = {p.key: [f"{p.how}:"] * bool(p.how) + [x.text for x in p.lines] for p in parts}
    return {k: v for k, v in said.items() if k not in ("timeframe", "leverage")}


def test_every_example_reads_correctly() -> None:
    """Checked by hand against the text of each example (the plan's first proof of the page)."""
    assert {name: rules(text) for name, text in EXAMPLES.items()} == {
        "ema_cross": {
            "long": ["The 9-hour EMA (n) of the price crosses above the 50-hour EMA of the price."],
            "exit long": [
                "The 9-hour EMA (n) of the price crosses below the 50-hour EMA of the price."
            ],
            "short": [
                "The 9-hour EMA (n) of the price crosses below the 50-hour EMA of the price."
            ],
            "exit short": [
                "The 9-hour EMA (n) of the price crosses above the 50-hour EMA of the price."
            ],
            "stoploss": ["The price moves 5% against the position."],
            "take_profit": ["None."],
            "max_hold": ["None."],
            "??": ["n is 9 here. A search would try 5 to 20, in steps of 1."],
        },
        "trend_pullback": {
            "long": [
                "all:",
                "The price is above the 50-hour EMA of the price on 1-hour candles.",
                "The 14-candle RSI of the price crosses above 30 (dip).",
            ],
            "exit long": [
                "any:",
                "The 14-candle RSI of the price is above 65.",
                "The price is below the 50-hour EMA of the price on 1-hour candles.",
            ],
            "short": ["Never."],
            "stoploss": ["The price moves 3% against the position."],
            "take_profit": ["None."],
            "max_hold": ["12 hours."],
            "??": ["dip is 30 here. A search would try 20 to 40, in steps of 1."],
        },
        "channel_breakout": {
            "long": [
                "all:",
                "The price is above the highest high of the 55 hours (n) before this candle.",
                "The volume is above 1.5 times the average volume over the last 24 hours.",
            ],
            "exit long": ["The price is below the lowest low of the 20 hours before this candle."],
            "short": [
                "all:",
                "The price is below the lowest low of the 55 hours (n) before this candle.",
                "The volume is above 1.5 times the average volume over the last 24 hours.",
            ],
            "exit short": [
                "The price is above the highest high of the 20 hours before this candle."
            ],
            "stoploss": ["The price moves 8% against the position."],
            "take_profit": ["None."],
            "max_hold": ["None."],
            "??": ["n is 55 here. A search would try 20 to 100, in steps of 1."],
        },
        "funding_fade": {
            "long": ["Never."],
            "short": [
                "all:",
                "The funding rate is above 0.05% (limit).",
                "The price is above the average price over the last 48 hours by more than 2 times "
                "the 24-hour ATR.",
            ],
            "exit short": [
                "any:",
                "The funding rate is at or below 0%.",
                "The price is below the average price over the last 48 hours.",
            ],
            "stoploss": ["The price moves 6% against the position."],
            "take_profit": ["The price has moved 6% in favour, plus the fees."],
            "max_hold": ["3 days."],
            "??": ["limit is 0.05% here. A search would try 0.02% to 0.20%, in steps of 0.01%."],
        },
        "quiet_reversion": {
            "long": [
                "all:",
                "The 14-hour ATR on 1-hour candles is below 1% of the price.",
                "The candle closes on Monday to Friday (UTC).",
                "The price is below the average price over the last 4 hours by more than 2.0 (k) "
                "times the usual spread of the price over the last 4 hours.",
            ],
            "exit long": ["The price is at or above the average price over the last 4 hours."],
            "short": [
                "all:",
                "The 14-hour ATR on 1-hour candles is below 1% of the price.",
                "The candle closes on Monday to Friday (UTC).",
                "The price is above the average price over the last 4 hours by more than 2.0 (k) "
                "times the usual spread of the price over the last 4 hours.",
            ],
            "exit short": ["The price is at or below the average price over the last 4 hours."],
            "stoploss": ["The price moves 1.5% against the position."],
            "take_profit": ["None."],
            "max_hold": ["8 hours."],
            "??": ["k is 2.0 here. A search would try 1.5 to 3.0, in steps of 0.1."],
        },
    }


def test_each_line_names_the_values_that_are_in_it() -> None:
    """An agent marks what it added by the name of a value, or of a whole part."""
    parts, _ = told(parse(EXAMPLES["quiet_reversion"]))
    long = next(p for p in parts if p.key == "long")
    assert [sorted(x.names) for x in long.lines] == [["quiet"], ["quiet"], ["band", "k", "mid"]]
    source = strategy("a and close > open", "let b = volume > 0\nlet a = b and hour > 7")
    (long, *_), _ = told(parse(source))
    assert [sorted(x.names) for x in long.lines] == [["a", "b"], ["a"], []]
    assert [p.key for p in parts] == [
        *("long", "exit long", "short", "exit short"),
        *("stoploss", "take_profit", "max_hold", "leverage", "timeframe", "??"),
    ]


@pytest.mark.parametrize(
    ("rule", "words"),
    [
        ("close > ago(close, 12)", "The price is above the price 12 hours earlier."),
        ("2 < rsi(close, 14)", "The 14-hour RSI of the price is above 2."),
        ("hour >= 8", "The candle closes from 08:00 to 23:59 UTC."),
        ("weekday > 4", "The candle closes on Saturday or Sunday (UTC)."),
        ("weekday > 6", "The candle closes at any time (this is never true)."),
        ("funding_rate < -0.0001", "The funding rate is below −0.01%."),
        (
            "funding_rate - sma(funding_rate, 168) > 0.00005",
            "The funding rate is above the average funding rate over the last 7 days by more than "
            "0.005 percentage points.",
        ),
        (
            "(close - sma(close, 72)) / stdev(close, 72) < -1.0",
            "The price is below the average price over the last 3 days by more than 1.0 times the "
            "usual spread of the price over the last 3 days.",
        ),
        (
            "ema(close, 12) - ema(close, 26) > 0",
            "The 12-hour EMA of the price is above the 26-hour EMA of the price.",
        ),
        (
            "not (close > open or volume > 0) and ago(close > open, 1)",
            "It is not true that (the price is above the opening price or the volume is above 0). "
            "(the price is above the opening price) 1 hour earlier.",
        ),
        (
            "sma(close - open, 5) * 2 <= abs(close - open)",
            "2 times the average of (the price minus the opening price) over the last 5 hours is "
            "at or below the distance between the price and the opening price.",
        ),
        (
            "highest(close, 3) - (close - open) * rsi(close, 2) > max(atr(3), close - open)",
            "The highest closing price of the last 3 hours is above (the price minus the opening "
            "price) times the 2-hour RSI of the price by more than the larger of the 3-hour ATR "
            "and (the price minus the opening price).",
        ),
    ],
)
def test_other_rules_in_plain_words(rule: str, words: str) -> None:
    assert " ".join(x for x in rules(strategy(rule))["long"] if x != "all:") == words


@pytest.mark.parametrize(
    ("rule", "words", "term"),
    [
        (  # the last closed hour is left out, not the 5 minutes that have just closed
            "close > ago(highest(high@1h, 3), 1)",
            "The price is above the highest high on 1-hour candles of the 3 hours before the last "
            "closed 1-hour candle.",
            "On 1-hour candles: from the last 1-hour candle that has closed.",
        ),
        (  # 5 minutes earlier, because the price of the 5-minute candle is in it
            "ago((ema(close@1h, 2) - ema(close@1h, 4)) / close > 0, 1)",
            "((the 2-hour EMA of the price on 1-hour candles minus the 4-hour EMA of the price on "
            "1-hour candles) divided by the price is above 0) 5 minutes earlier.",
            "If both sides want to open on the same candle",
        ),
        (
            "ago(close@1h > open@1h, 2)",
            "(the price on 1-hour candles is above the opening price on 1-hour candles) 2 hours "
            "earlier.",
            "nothing opens",
        ),
        (
            "crosses_above(ema(close@1h, 2), ema(close@1h, 4))",
            "The 2-hour EMA of the price on 1-hour candles crosses above the 4-hour EMA of the "
            "price on 1-hour candles.",
            "stays true until the next 1-hour candle closes",
        ),
        (
            "atr(14)@1h / close < 0.01 and close > ago(close, 12)",
            "The 14-hour ATR on 1-hour candles is below 1% of the price. The price is above the "
            "price 1 hour earlier.",
            "ATR: how far",
        ),
    ],
)
def test_1_hour_candles_in_a_5_minute_strategy(rule: str, words: str, term: str) -> None:
    parts, terms = told(parse(strategy(rule, tf="5m")))
    assert " ".join(x.text for x in parts[0].lines) == words
    assert any(term in t for t in terms), terms


def test_a_tunable_value_keeps_its_name_also_if_it_is_0() -> None:
    lets = "let k = ??(-2..2, default 0)\nlet f = ??(0.0000..0.0010, default 0.0000)"
    said = rules(strategy("(close - open) / atr(24) > k and funding_rate > f", lets))
    assert said["long"] == [
        "all:",
        "The price is above the opening price by more than 0 (k) times the 24-hour ATR.",
        "The funding rate is above 0.00% (f).",
    ]
    assert said["??"][1] == "f is 0.00% here. A search would try 0.00% to 0.10%, in steps of 0.01%."


# The words against the meaning, on random rules


class Made:
    """Random rules, and small changes of them."""

    def __init__(self, seed: int, hourly: bool) -> None:
        """hourly: for a 5-minute strategy that reads 1-hour candles too."""
        self.rng, self.hourly = random.Random(seed), hourly

    def value(self, kind: str, deep: int) -> Expr:
        pick, r = self.rng.choice, self.rng.random()
        if kind == "number" and (deep <= 0 or r < 0.3):
            plain = ["0.5", "1.5", "2", "70", "funding_rate", "hour", "weekday", ("-", "2")]
            return pick([*plain, "k", "z"])  # the last two can be tuned
        if deep <= 0 or r < 0.2:
            data = pick(["close", "open", "high", "low"]) if kind == "price" else "volume"
            return ("@1h", data) if self.hourly and self.rng.random() < 0.5 else data
        x = self.value(kind, deep - 1)
        n = pick(["1", "2", "3", "4"])
        if r < 0.5:
            f = pick(["ago", "sma", "ema", "stdev", "highest", "lowest"])
            return (f, x, n if f == "ago" else pick(["2", "3", "4"]))
        if r < 0.6 and kind == "price":
            atr = ("atr", pick(["2", "3"]))
            return ("@1h", atr) if self.hourly and self.rng.random() < 0.5 else atr
        if r < 0.7 and kind == "number":
            return pick(
                [
                    ("rsi", self.value("price", deep - 1), pick(["2", "3"])),
                    ("/", self.value("price", deep - 1), self.value("price", deep - 1)),
                ]
            )
        if r < 0.8:
            return ("*", self.value("number", 0), x)
        return (pick(["+", "-", "min", "max"]), x, self.value(kind, deep - 1))

    def rule(self, deep: int) -> Expr:
        pick, r = self.rng.choice, self.rng.random()
        if deep > 1 and r < 0.3:
            return (pick(["and", "or"]), self.rule(deep - 1), self.rule(deep - 1))
        if r < 0.36:
            return ("not", self.rule(deep - 1))
        if r < 0.45:
            return ("ago", self.rule(deep - 1), pick(["1", "2"]))
        kind = pick(["price", "price", "number", "volume"])
        a, b = self.value(kind, deep), self.value(kind, deep)
        if r > 0.85:
            return (pick(["crosses_above", "crosses_below"]), a, b)
        if kind == "price" and r > 0.7:
            c = ("/", ("-", a, b), self.value("price", 1))
            return (pick(["<", "<=", ">", ">="]), c, pick(["0", "1.5", ("-", "1.5"), "k", "z"]))
        return (pick(["<", "<=", ">", ">="]), a, pick([b, "0"]))

    def changed(self, tree: Expr) -> Expr:
        """One place of it is something else that fits there too."""
        if isinstance(tree, str):
            other = {"close": "open", "open": "high", "high": "low", "low": "close"}
            other |= {"k": "z", "z": "0"}
            other |= {"hour": "weekday", "weekday": "funding_rate", "funding_rate": "hour"}
            return other.get(tree) or {"0": "0", "volume": "volume"}.get(tree, "3")
        op, *args = tree
        if op == "@1h" and self.rng.random() < 0.4:
            return args[0]
        groups = (("<", "<=", ">", ">="), ("and", "or"), ("min", "max", "+"), ("sma", "ema"))
        groups += (("stdev", "highest", "lowest"), ("crosses_above", "crosses_below"))
        for group in groups:
            if op in group and self.rng.random() < 0.4:
                return (self.rng.choice(group), *args)
        if op == "-" and len(args) == 2 and self.rng.random() < 0.5:
            return ("-", args[1], args[0])
        at = self.rng.randrange(len(args))
        return (op, *(self.changed(a) if i == at else a for i, a in enumerate(args)))


def text(tree: Expr) -> str:
    if isinstance(tree, str):
        return tree
    if tree[0] == "@1h":
        return f"{text(tree[1])}@1h"
    op, *args = (tree[0], *(text(a) for a in tree[1:]))
    if str(op)[0].isalpha() and op not in ("and", "or", "not"):
        return f"{op}({', '.join(args)})"
    return f"({op} {args[0]})" if len(args) == 1 else f"({args[0]} {op} {args[1]})"


def market(rows: int, step: int) -> pl.DataFrame:
    """Prices with many equal values, so that > and >= differ."""
    rng, price, candles = random.Random(5), 20.0, []
    for i in range(rows):
        o = price
        price = max(8.0, price + rng.choice([-2.0, -1.0, 0.0, 0.0, 1.0, 2.0]))
        high, low = max(o, price) + rng.randint(0, 2), min(o, price) - rng.randint(0, 2)
        candles.append((i * step, o, float(high), float(low), price, float(rng.randint(1, 5))))
    return pl.DataFrame(candles, ["date", "open", "high", "low", "close", "volume"], orient="row")


def funding(hours: int) -> pl.DataFrame:
    """Above and below 0."""
    rng = random.Random(6)
    rates = [rng.choice([-3, -1, 0, 1, 2, 80]) / 100 for _ in range(hours)]
    return pl.DataFrame({"date": [i * H for i in range(hours)], "funding_rate": rates})


def signals(s: Strategy, tree: Expr, data: tuple[pl.DataFrame, ...]) -> list[bool | None]:
    """On every candle. None: a value is missing, and a rule that ends up so isn't true."""
    return list(Reference(s, *data).on(tree, "base"))


TUNED = "let k = ??(-3..3, default 1)\nlet z = ??(-2..2, default 0)"


@pytest.mark.parametrize(("tf", "seed"), [("1h", 3), ("1h", 4), ("5m", 5), ("5m", 6)])
def test_the_words_say_what_the_rules_do(tf: str, seed: int) -> None:
    """Two rules with the same words give the same signals on every candle. And the tidied form of
    a comparison, which the words are written from, is true exactly when the rule is."""
    hourly = tf == "5m"
    base = market(420, H // 12) if hourly else market(160, H)
    data = (base, market(36, H) if hourly else base, funding(160))
    made, same, known, zero = Made(seed, hourly), 0, 0, 0
    for _ in range(300):
        tree = made.rule(2)
        found = []
        for form in (tree, *(made.changed(tree) for _ in range(4))):
            # So that it is one line, and that both tunable values are used
            source = strategy(f"not not ({text(form)}) or (k + z) * close > 9 * close", TUNED, tf)
            try:
                s = parse(source)
            except DslError as e:  # a name in the place of a number of candles
                assert "crosses" in str(e) or "mixes" in str(e) or "meaning" in str(e), e
                continue
            words = _Words(s)
            rule = s.rules["long"][1]
            whole = words.inlined(rule)
            said, tidy = words.condition(words.tidy(whole)), words.tidy(whole)
            want, got = signals(s, rule, data), signals(s, plain(tidy), data)
            if "zero" in words.terms:  # a division is gone, and a term says when that matters
                zero += got != want
                got = [w if w is None else g for g, w in zip(got, want, strict=True)]
            assert got == want, (text(form), said)
            found.append((said, want))
            known += any(want) and not all(want)
        for (a, x), (b, y) in pairwise(sorted(found, key=lambda f: f[0])):
            if a == b:
                same += 1
                both = [(v, w) for v, w in zip(x, y, strict=True) if None not in (v, w)]
                assert all(v == w for v, w in both), a
    assert same > 20 and known > 500 and zero > 1, (same, known, zero)  # it was put to the test


def plain(tree: Expr) -> Expr:
    """A tunable value as its default, for the second implementation of the language."""
    if isinstance(tree, str):
        return tree
    if tree[0] == "??":
        return ("??", tree[2], tree[2], tree[2])
    return (tree[0], *(plain(a) for a in tree[1:]))


def test_the_random_rules_of_the_chance_check_all_have_words() -> None:
    texts = ["dsl 1" + t for t in RANDOM.read_text("utf-8").split("dsl 1")[1:]]
    said = [told(parse(t)) for t in texts]
    assert len(said) == 90
    every = [x.text for parts, _ in said for p in parts for x in p.lines]
    assert not [x for x in every if " minus " in x or "divided" in x or "not true" in x]
    assert all(x[0] == x[0].upper() and x.endswith(".") and "  " not in x for x in every)
