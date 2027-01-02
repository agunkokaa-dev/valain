"""P4.3 without Freqtrade; what the generated code does is tested in tests/integration."""

import ast
import re
from datetime import timedelta
from pathlib import Path

import pytest
from test_dsl_parser import EXAMPLES, strategy

from valain.dsl.codegen import class_name, generate, is_compiled, lead, write
from valain.dsl.parser import MAX_DEPTH, DslError, parse


def attributes(code: str) -> dict[str, str]:
    """The class attributes of the generated strategy, as text."""
    (cls,) = [node for node in ast.parse(code).body if isinstance(node, ast.ClassDef)]
    return {
        ast.unparse(node.targets[0]): ast.unparse(node.value)
        for node in cls.body
        if isinstance(node, ast.Assign)
    }


def test_settings_of_the_strategy() -> None:
    a = attributes(generate(parse(EXAMPLES["funding_fade"])))
    assert (a["timeframe"], a["can_short"], a["stoploss"]) == ("'1h'", "True", "-0.06")
    assert (a["minimal_roi"], a["use_custom_roi"]) == ("{'4320': -1}", "True")
    a = attributes(generate(parse(EXAMPLES["ema_cross"])))
    assert a["stoploss"] == "-0.1"  # 5% of the price is 10% of the stake at 2x
    assert a["minimal_roi"] == "{}" and "use_custom_roi" not in a


def test_every_tunable_value_becomes_a_hyperopt_parameter() -> None:
    a = {name: attributes(generate(parse(text))) for name, text in EXAMPLES.items()}
    assert a["ema_cross"]["p_n"] == "IntParameter(5, 20, default=9, space='buy')"
    assert ast.literal_eval(a["funding_fade"]["p_limit"].partition("default=")[2][:6]) == 0.0005
    assert "decimals=4" in a["funding_fade"]["p_limit"]
    assert sum(k.startswith("p_") for x in a.values() for k in x) == sum(
        text.count("??") for text in EXAMPLES.values()
    )


def test_after_a_second_launch_all_values_warm_up_again() -> None:
    """In minutes: 100 candles of 5m, and 202 hours until the 1h average is there (dsl.md §2)."""
    for source, minutes in (
        (strategy("close > sma(close, 100) and funding_rate > 0"), 108 * 60),
        (strategy("close > sma(close, 100)", tf="5m"), 100 * 5),
        (strategy("sma(close, 100) > sma(close@1h, 200)", tf="5m"), 100 * 5 + 202 * 60),
    ):
        assert f"filled < back + Timedelta(minutes={minutes})" in generate(parse(source))


@pytest.mark.parametrize(
    ("source", "candles"),
    [
        (strategy("close > open"), 1),  # the warm-up check refuses 0
        (strategy("close > sma(close, 100)"), 100),
        (strategy("close > sma(close, 100) and funding_rate > 0"), 108),
        (strategy("close > sma(close, 100)", tf="5m"), 100),
        # 1h: 100 candles of 5m are 9 hours, 200 for the average, 2 for the delay
        (strategy("sma(close, 100) > sma(close@1h, 200)", tf="5m"), 211),
        (strategy("sma(close, 1200) > close@1h", tf="5m"), 1200),
        (strategy("close > open and funding_rate > 0", tf="5m"), 8),
        (strategy("close > sma(close, 2494)"), 2494),
    ],
)
def test_warm_up_covers_the_1h_candles_and_funding(source: str, candles: int) -> None:
    assert attributes(generate(parse(source)))["startup_candle_count"] == str(candles)


def test_how_long_before_its_first_day_a_strategy_needs_candles() -> None:
    """For a forward test (L.2). In hours; the market impact always needs a day."""
    for source, hours in (
        (strategy("close > open"), 24),
        (strategy("close > sma(close, 100)"), 100),
        (strategy("close > sma(close, 100) and funding_rate > 0"), 108),
        (strategy("close > sma(close, 100)", tf="5m"), 24),
        (strategy("close > sma(close, 1200)", tf="5m"), 100),
        # As after a second launch: 100 candles of 5m, 200 hours for the average, 2 for the delay
        (strategy("sma(close, 120) > sma(close@1h, 200)", tf="5m"), 10 + 202),
        (strategy("close@1h > sma(close, 300) and funding_rate > 0", tf="5m"), 25 + 8),
    ):
        assert lead(parse(source)) == timedelta(hours=hours)


@pytest.mark.parametrize(
    "source",
    [
        strategy("close > sma(close, 2490) and funding_rate > 0"),
        strategy("close > sma(close@1h, 2493)", tf="5m"),
    ],
)
def test_more_warm_up_than_freqtrade_loads_is_refused(source: str) -> None:
    with pytest.raises(DslError, match="limit is 2494"):
        generate(parse(source))


def test_every_value_that_looks_back_has_a_column() -> None:
    """The bias gates compare columns, so a value without one would never be checked (P5.1)."""
    lets = "let n = ??(2..9, default 4)\nlet a = ema(sma(close, n), 3) + atr(5)"
    code = generate(
        parse(strategy("a > sma(close, n) and rsi(close@1h, n) > ago(hour, 1)", lets, tf="5m"))
    )
    body = code[code.index("def populate_indicators") : code.index("def populate_entry_trend")]
    assert dict(re.findall(r"^ +(i\d) = (.*)$", body, re.M)) == {
        "i1": "sma(close, v_n)",  # used twice, calculated once
        "i2": "ema(i1, 3)",
        "i3": "atr(high, low, close, 5)",
        "i4": "rsi(close_1h, v_n)",
        "i5": "ago(hour, 1)",
    }
    assert dict(re.findall(r'^ +df\["(\w+)"\] = (.*)$', body, re.M)) == {
        "i1": "i1", "i2": "i2", "i3": "i3", "i4": "held(i4, closed_1h, closed)", "i5": "i5",
        "rule_long": 'both(compare(v_a, ">", i1), compare(held(i4, closed_1h, closed), ">", i5))',
    }  # fmt: skip


def test_names_cannot_break_or_change_the_code() -> None:
    """Python words and names that the file itself uses are fine as names of values."""
    names = [
        "class",
        "lambda",
        "self",
        "df",
        "np",
        "signal",
        "held",
        "none",
        "startup",
        "i1",
        "p_x",
    ]
    lets = "\n".join(f"let {n} = ??(1..9, default 5)" for n in names)
    code = generate(parse(strategy(f"hour > {' + '.join(names)}", lets)))
    compile(code, "generated", "exec")
    assert {f"p_{n}" for n in names} <= attributes(code).keys()


def test_the_deepest_expression_still_compiles() -> None:
    n = MAX_DEPTH - 3  # the comparison, the "or" and the innermost value take one each
    for rule in (
        "not " * n + "a",
        f"a or hour > {'abs(' * n}hour{')' * n}",
        f"a or hour > {'-' * n}hour",
        f"a or hour > {'hour + ' * n}hour",
        "a or crosses_above(hour, " + "sma(" * n + "hour" + ", 2)" * n + ")",
    ):
        code = generate(parse(strategy(rule, "let a = hour > 1")))
        compile(code, "generated", "exec")


def test_only_the_compilers_own_files_count_as_compiled(tmp_path: Path) -> None:
    for text in EXAMPLES.values():
        assert is_compiled(write(parse(text), tmp_path))
    path = write(parse(EXAMPLES["trend_pullback"]), tmp_path)
    text = path.read_text("utf-8")
    (tmp_path / "renamed.py").write_text(text, encoding="utf-8")
    assert not is_compiled(tmp_path / "renamed.py")
    early = 'df_1h["date"] + Timedelta(hours=1)'
    assert early in text
    for edited in (
        text.replace(early, 'df_1h["date"] + Timedelta(minutes=5)'),  # passes the bias gates
        text + "\n",
        text.replace("rsi(close, 14) > 65", "rsi(close, 14) > 60"),  # the source only
        re.sub("# Source: .*", "# Source: 5", text),
        re.sub("# Source: .*", "# Source: dsl 1", text),
        re.sub("# Source: .*\n", "", text),
    ):
        assert edited != text
        path.write_text(edited, encoding="utf-8", newline="\n")
        assert not is_compiled(path)


def test_the_source_cannot_put_code_in_the_file(tmp_path: Path) -> None:
    """Python ends a line at \r and \f too, and the language allows any character in a comment."""
    text = EXAMPLES["ema_cross"] + "# a \r import os \f import os \u2028 import os \x85 import os"
    path = write(parse(text), tmp_path)
    assert is_compiled(path)
    code = ast.parse(path.read_bytes())
    assert "os" not in {
        a.name for n in ast.walk(code) if isinstance(n, ast.Import) for a in n.names
    }


def test_file_is_named_after_the_strategy_and_its_hash(tmp_path: Path) -> None:
    s = parse(EXAMPLES["ema_cross"])
    path = write(s, tmp_path)
    assert path.name == f"ema_cross_{s.hash()[:12]}.py"
    text = path.read_bytes().decode("utf-8")
    assert re.search(rf"^class {class_name(s)}\(IStrategy\):$", text, re.M)
    assert f"# DSL hash: {s.hash()}\n" in text and "\r" not in text
    assert write(s, tmp_path).read_bytes().decode("utf-8") == text
