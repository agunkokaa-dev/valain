import hashlib
import json
import re
from pathlib import Path

import pytest

from valain.dsl.parser import DslError, parse

SPEC = Path(__file__).parents[2] / "docs" / "spec" / "dsl.md"
BLOCKS = re.findall(r"```\n(.*?)```", SPEC.read_text("utf-8"), re.S)
EXAMPLES = {b.split()[3]: b for b in BLOCKS if b.startswith("dsl 1")}


def strategy(rule: str, lets: str = "", tf: str = "1h", end: str = "max_hold 5h") -> str:
    return f"dsl 1\nstrategy t\ntimeframe {tf}\n{lets}\nlong when {rule}\nstoploss 5%\n{end}\n"


def test_every_example_in_the_spec_is_valid() -> None:
    assert len(EXAMPLES) == 5
    warmup = {name: parse(text).warmup for name, text in EXAMPLES.items()}
    assert warmup == {
        "ema_cross": {"1h": 251},  # 5 * 50, and 1 for the cross
        "trend_pullback": {"5m": 141, "1h": 250},
        "channel_breakout": {"1h": 101},  # the largest n that ?? allows, and ago
        "funding_fade": {"1h": 240},
        "quiet_reversion": {"5m": 48, "1h": 140},
    }


def test_parsed_strategy() -> None:
    s = parse(EXAMPLES["quiet_reversion"])
    assert (s.name, s.timeframe, s.stoploss, s.take_profit) == (
        "quiet_reversion",
        "5m",
        "1.5",
        None,
    )
    assert (s.max_hold, s.leverage) == (480, 1)
    assert s.lets[0] == ("k", ("??", "1.5", "3.0", "2.0"))
    assert s.lets[3][1] == (
        "and",
        ("<", ("/", ("@1h", ("atr", "14")), "close"), "0.01"),
        ("<", "weekday", "5"),
    )
    assert s.rules["long"] == ("and", "quiet", ("<", "close", ("-", "mid", "band")))


@pytest.mark.parametrize(
    ("rule", "tree"),
    [
        ("not hour < 3 or hour > 5 and hour > 6",
         ("or", ("not", ("<", "hour", "3")), ("and", (">", "hour", "5"), (">", "hour", "6")))),
        ("hour - 1 - 2 * -3 > 0",
         (">", ("-", ("-", "hour", "1"), ("*", "2", ("-", "3"))), "0")),
        ("close > ago(\n highest(high, 20), # a comment\n\n 1)",
         (">", "close", ("ago", ("highest", "high", "20"), "1"))),
        ("ago(close > open, 1)", ("ago", (">", "close", "open"), "1")),
    ],
)  # fmt: skip
def test_precedence_and_line_breaks(rule: str, tree: object) -> None:
    assert parse(strategy(rule)).rules["long"] == tree


@pytest.mark.parametrize(
    ("source", "message"),
    [
        (strategy("ago(close, -1) > close"), "n of ago can be -1.*would look ahead"),
        (strategy("ago(close, 0) > close"), "n of ago can be 0.*would look ahead"),
        (strategy("ago(close, n) > close", "let n = ??(-5..5, default 1)"), "can be -5"),
        (strategy("ago(close, -n) > close", "let n = ??(1..5, default 1)"), "can be -5"),
        (strategy("ago(close, m) > close", "let n = -3\nlet m = n"), "can be -3"),
        (strategy("ago(close, 1 - 2) > close"), "must be a whole number"),
        (strategy("ago(close, hour) > close"), "must be a whole number"),
        (strategy("highest(high) > close"), "could reach into the future"),
        (strategy("atr(close, 14) > 0"), r"write atr\(n\)"),
        (strategy("close@1h > open"), "only in a 5m strategy"),
        (strategy("close@4h > open", tf="5m"), "only @1h exists"),
        (strategy("close@1d > open", tf="5m"), "only @1h exists"),
        (strategy("rsi(close, 14)@1h > 5", tf="5m"), "only on candle data and atr"),
        (strategy("x@1h > open", "let x = close", tf="5m"), "only on candle data and atr"),
        (strategy("date > 5"), "'date' is not defined"),
        (strategy("shift(close, 1) > close"), "'shift' is not defined"),
        (strategy("profit > 0"), "'profit' is not defined"),
        (strategy("close(1) > close"), r"use ago\(x, n\)"),
        (strategy("close.shift(-1) > close"), "line 5, column 16: can't read '.shift"),
        (strategy("close[1] > close"), "can't read"),
    ],
)
def test_looking_ahead_is_rejected(source: str, message: str) -> None:
    with pytest.raises(DslError, match=message):
        parse(source)


@pytest.mark.parametrize(
    ("source", "message"),
    [
        (strategy("close > 100"), "mixes a price with a number"),
        (strategy("close > volume"), "mixes a price with a volume"),
        (strategy("close + 1 > open"), "mixes a price with a number"),
        (strategy("close * volume > 0"), "no meaning"),
        (strategy("1 / close > 0"), "no meaning"),
        (strategy("(close > open) * 2 > 0"), "no meaning"),
        (strategy("(close > open) > (open > low)"), "not a condition"),
        (strategy("sma(close > open, 5) > 0"), "not a condition"),
        (strategy("abs(close > open) > 0"), "not a condition"),
        (strategy("-(close > open)"), "not a condition"),
        (strategy("close"), "must be true or false"),
        (strategy("not close"), "joins conditions"),
        (strategy("close > open and 1"), "joins conditions"),
        (strategy("close < open < high"), "chained"),
        (strategy("close == open"), "no equality test"),
        (strategy("sma(close, 2.5) > close"), "whole number"),
        (strategy("sma(close, 1) > close"), "at least 2"),
        (strategy("hour > 03"), "can't read '03'"),
        (strategy("hour > 1234567890123456"), "at most 15 digits"),
        (strategy("hour >\u00a05"), "can't read"),
        (strategy("hour > ??(1..5, default 2)"), "need their own 'let"),
        (strategy("(close > open"), r"expected '\)'"),
        (strategy("min(close) > open"), "takes 2"),
        (strategy("ema(close, 499) > close"), "needs 2495 candles"),
        (strategy("ema(close, n) > close", "let n = ??(9..499, default 9)"), "needs 2495"),
        (strategy("sma(ema(close@1h, 498), 5) > 0", tf="5m"), "needs 2495"),
        (strategy("crosses_above(highest(high, 2494), low)"), "needs 2495"),
        (strategy("close > open", "let x = 5"), "line 4, column 5: 'x' is never used"),
        (strategy("close > open", "let ema = 5"), "word of the language"),
        (strategy("n > n", "let n = 5\nlet n = 6"), "already defined"),
        (strategy("n > hour", "let n = m\nlet m = 6"), "'m' is not defined"),
        (strategy("n > 0", "let n = ??(1..3.0, default 2.0)"), "same number of decimals"),
        (strategy("n > 0", "let n = ??(5..5, default 5)"), "from low to high"),
        (strategy("n > 0", "let n = ??(5..9, default 10)"), "inside its range"),
        (strategy("close > open", end=""), "needs an 'exit long' rule or a max_hold"),
        (strategy("close > open", end="max_hold 90m"), "multiple of 1h"),
        (strategy("close > open", end="max_hold 0h"), "above 0"),
        (strategy("close > open", end="max_hold 5h\nleverage 11"), "from 1 to 10"),
        (strategy("close > open", end="max_hold 5h\nleverage 2.0"), "from 1 to 10"),
        (strategy("close > open", end="leverage 2\nmax_hold 5h"), "fixed order"),
        (strategy("close > open").replace("5%", "0%"), "above 0"),
        (strategy("close > open").replace("5%", "50%") + "leverage 2", "below 100%"),
        (strategy("close > open").replace("stoploss 5%\n", ""), "expected 'stoploss'"),
        (strategy("close > open").replace("dsl 1", "dsl 2"), "version 1"),
        (strategy("close > open\nlong when close < open"), "already a rule"),
        (strategy("close > open\nexit short when close < open"), "without a 'short' rule"),
        (strategy("close > open", tf="4h"), "expected 5m or 1h"),
        (strategy("(" * 5000 + "close"), "nested too deeply"),
        (strategy("hour" + " + 1" * 5000 + " > 0"), "nested too deeply"),
        ("", "expected 'dsl'"),
    ],
)  # fmt: skip
def test_bad_strategies_are_rejected(source: str, message: str) -> None:
    with pytest.raises(DslError, match=message):
        parse(source)


def test_hash_follows_the_written_rule() -> None:
    """The JSON is written out by hand, as dsl.md §9 describes it."""
    doc = {
        "scheme": "valain-dsl-v1",
        "strategy": "ema_cross",
        "timeframe": "1h",
        "lets": [
            ["n", ["??", "5", "20", "9"]],
            ["fast", ["ema", "close", "n"]],
            ["slow", ["ema", "close", "50"]],
        ],
        "rules": {
            "long": ["crosses_above", "fast", "slow"],
            "short": ["crosses_below", "fast", "slow"],
            "exit long": ["crosses_below", "fast", "slow"],
            "exit short": ["crosses_above", "fast", "slow"],
        },
        "stoploss": "5",
        "take_profit": None,
        "max_hold": None,
        "leverage": 2,
    }
    text = json.dumps(doc, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    expected = hashlib.sha256(text.encode("utf-8")).hexdigest()
    assert parse(EXAMPLES["ema_cross"]).hash() == expected


def test_only_changes_of_content_change_the_hash() -> None:
    text = EXAMPLES["ema_cross"]
    same = text.replace("ema(close, n)", "( ema( (close),n ) )  # note").replace("\n", "\r\n\r\n")
    assert parse(same).hash() == parse(text).hash()
    for old, new in [
        ("ema_cross", "other"), ("1h", "5m"), ("5..20", "5..21"), ("default 9", "default 8"),
        ("50", "51"), ("fast", "quick"), ("leverage 2", "leverage 3"), ("5%", "6%"),
        ("leverage 2", "max_hold 5h\nleverage 2"), ("leverage 2", "take_profit 5%\nleverage 2"),
    ]:  # fmt: skip
        assert parse(text.replace(old, new)).hash() != parse(text).hash(), old


def test_python_is_refused_by_name() -> None:
    with pytest.raises(DslError, match="looks like Python"):
        parse("from freqtrade.strategy import IStrategy\nclass A(IStrategy):\n    pass\n")
