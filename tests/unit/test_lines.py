"""P9.4: the price lines of the practice page, against the second implementation of dsl.md."""

import polars as pl
import pytest
from dsl_reference import Reference
from futures_data import lively, read
from test_dsl_parser import EXAMPLES, strategy

from valain.dsl.parser import parse
from valain.validation.lines import lines, text, values

LINES = {
    "ema_cross": ["fast", "slow"],
    "trend_pullback": ["trend"],
    "channel_breakout": [
        *("ago(highest(high, n), 1)", "ago(lowest(low, n), 1)"),
        *("ago(lowest(low, 20), 1)", "ago(highest(high, 20), 1)"),
    ],
    "funding_fade": ["sma(close, 48)"],
    "quiet_reversion": ["mid - band", "mid + band", "mid"],
}
# Everything that a line may contain and the examples don't.
ODD = (
    strategy(
        "close > max(ema(close, 5), sma(open, 4)) - 0.5 * atr(3)@1h",
        tf="5m",
        end="exit long when close < -(-min(low, ago(high, 2)) * 1.01) / 1",
    ).replace("stoploss 5%\nexit long", "exit long")
    + "stoploss 5%\n"
)


@pytest.fixture(scope="module")
def candles(tmp_path_factory: pytest.TempPathFactory) -> dict[str, pl.DataFrame]:
    folder = tmp_path_factory.mktemp("prices")
    lively(folder, "BTC_USDT_USDT", 25, 20_250 * 86_400_000)
    files = {"5m": "5m-futures", "1h": "1h-futures", "funding": "1h-funding_rate"}
    return {k: read(folder / f"BTC_USDT_USDT-{file}.feather") for k, file in files.items()}


def test_the_prices_in_the_rules_become_lines() -> None:
    assert {k: [text(t) for t in lines(parse(EXAMPLES[k]))] for k in EXAMPLES} == LINES
    for rule in (
        "close > open",  # the candles show it
        "ema(close, 12) - ema(close, 26) > 0",  # around zero, but each average is a line
        "volume > sma(volume, 5)",
        "rsi(close, 14) > 50 and atr(14) / close < 0.01",
        "close * (volume / sma(volume, 9)) > close",  # its scale isn't known
        "3 * sma(close, 5) > close",  # far away from the candles
    ):
        found = [text(t) for t in lines(parse(strategy(rule)))]
        assert found == {
            "ema(close, 12) - ema(close, 26) > 0": ["ema(close, 12)", "ema(close, 26)"],
            "3 * sma(close, 5) > close": ["sma(close, 5)"],
        }.get(rule, [])


@pytest.mark.parametrize(
    "line",
    [
        "sma(close, 9) - (atr(5) - atr(7)) * 2",
        "(sma(close, 9) + sma(open, 9)) / 2",
        "sma(close, 9) - atr(5) - atr(7)",
        "sma(close@1h, 9) + 2 * stdev(close@1h, 9)",
        "-sma(-close, 9)",
    ],
)
def test_a_line_reads_like_the_rule(line: str) -> None:
    (tree,) = lines(parse(strategy(f"close > {line}", tf="5m")))
    assert text(tree) == line


@pytest.mark.parametrize("source", [*EXAMPLES.values(), ODD], ids=[*EXAMPLES, "odd"])
def test_each_line_is_what_the_rules_see(source: str, candles: dict[str, pl.DataFrame]) -> None:
    s = parse(source)
    base, hour = candles[s.timeframe], candles["1h"]
    reference = Reference(s, base, hour, candles["funding"])
    frames = [df.rename({"date": "time"}) for df in (base, hour)]
    found = lines(s)
    assert found
    for tree, line in zip(found, values(found, s, *frames), strict=True):
        want = reference.on(tree, "base")
        got = line.to_list()
        assert [x is None for x in got] == [x is None for x in want] and None in want
        assert [x for x in got if x] == pytest.approx([x for x in want if x], rel=1e-9)
        assert len(want) > 2 * want.count(None)
