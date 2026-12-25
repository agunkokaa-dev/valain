# dsl

From strategy text to a Freqtrade strategy file. The language is described in `docs/spec/dsl.md`.

```python
from valain.dsl import codegen
from valain.dsl.parser import parse

path = codegen.write(parse(text), Path("build/strategies"))  # raises DslError
result, double_fees = engine.run(path, config, timerange, registry)
```

- `parser.py` (P4.2): checks the text and returns a `Strategy`, or raises `DslError` with the place and the reason.
- `codegen.py` (P4.3): writes the strategy file. Never edit such a file; fix the generator (Rule I4).

## The generated file

- **Name:** `<strategy>_<first 12 characters of the DSL hash>.py`, with a class of the same name. The full hash is in the header.
- **It can be checked:** the strategy text is in the header too, and `codegen.is_compiled(path)` compiles it again and compares every byte. The engine demands this on real data. So a file from an older compiler, or one with a changed comment in the strategy text, counts as a new file: write it again and check it for bias again.
- **It stands alone.** The functions of dsl.md §4 are copied into it, because the engine gives Freqtrade only this one file.
- **Tunable values:** `let n = ??(…)` becomes the hyperopt parameter `p_n`, in the space `buy`, also when only an exit rule uses it.
- **Values** are float arrays: NaN is a missing value, and a condition is 1, 0 or NaN.

## Where Freqtrade works differently from the language

The generated file corrects these. All were seen in the pinned version. `tests/integration/test_codegen.py` covers them, unless another test is named, and except the leverage one, which was checked by hand.

| Freqtrade | What the file does |
|---|---|
| Runs `populate_indicators` only once in a hyperopt, so the tunable values used there never change | Calls it again in `populate_entry_trend` |
| Its bias checks compare only the columns of the table | Gives every rule and every value that looks back a column: `rule_long`, `i1`, `i2`, … |
| Ignores an exit signal while the entry signal of the same side is on | Clears the entry signal when the exit rule is true |
| Can reverse a position in the candle where the stop or take-profit was hit, at that candle's open, which is already in the past | `confirm_trade_entry` refuses it |
| Counts funding as profit for the take-profit | `custom_roi` takes it out, so the target is a price. Costs about 1 s per 17,000 candles in a position |
| Knows no delistings: it fills a pause with flat candles, and keeps a trade open after a pair's data has ended | Settles what is open at the close of the last candle, and allows no entries until a new warm-up after a second launch is over. The adapter puts the times into the setting `delistings` (dsl.md §2) |
| Rounds an exit to the tick size of the month in which the trade was opened. If the tick got finer since, that price can lie outside the candle. Then the order waits, and the trade ends hours or days later with another result. In the last candle of the time range it even vanishes from the results without a word | Doesn't round an exit that would miss its candle, so the trade ends there, at the price the rules say: exit rule, `max_hold`, take-profit, a stop or liquidation that the price jumped past, and the end of the range (P3.6, P3.7; `tests/integration/test_range_end.py` and `test_exit_candle.py`). Every exit that fits its candle is still rounded |
| Silently lowers the leverage to the exchange's maximum, which would move the stop | Stops the run with an error |
| Loads as many 1h candles as 5m candles before the start | Asks for enough for both (`startup_candle_count`), or refuses above 2,494 |

Three differences are left. The last two need a pair whose tick size got finer while the trade was open:

- If the stop is hit inside the very candle in which `max_hold` ends, Freqtrade books the stop, not the open of that candle.
- An exit that fits its candle is still rounded to the old tick size, so its price can be off by up to half an old tick. And if it isn't exactly the open any more, the other side doesn't open in that candle, as dsl.md §2 says. It opens at the earliest one candle later, if its rule is still true then. With a crossing rule it **never opens**, because a crossing is true on one candle only (P3.8).
- In the last candle of the range, a take-profit isn't rounded either if the rounded open would miss that candle. The same goes for every exit in the last candle before a delisting. That is a difference of less than one old tick.

**Backtests and hyperopt only.** In dry-run or live mode Freqtrade would need the 1h candles and funding rates to be listed in `informative_pairs`.

**Not with `--timeframe-detail`.** The file looks up the lowest and highest price of the whole candle in which an exit happens. With smaller candles inside it these are the wrong ones, or the lookup fails, and Freqtrade only logs that and rounds as before. The adapter never uses this option.

**Memory.** The file keeps the open, low and high of every candle of the run for this. For ten pairs of 5m candles over four years that is about 250 MB (measured in the review of P3.7).
