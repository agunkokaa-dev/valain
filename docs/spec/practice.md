# Practice pages (P9.4)

Code: `src/valain/validation/practice.py`, `practice.js` and `practice.css`; the price lines: `lines.py`. A page is for a person who wants to see what a strategy did. **Nothing on it is a check, and nothing on it changes a result.**

## 1. What is saved, and when

`start_backtest` and every verdict that isn't an exam save two files in `reports/practice/` (local only, Rule D5):

| File | What it holds |
|---|---|
| `NAME.json` | The result: strategy, days, settings, hashes, costs, number of trials so far, and every trade |
| `NAME.html` | The page: the same trades on candles. It needs no server and no network, and its own policy forbids any. All text in it is escaped |

A hyperopt gets none: it shows many combinations, and the page would be about one of them. If the page can't be saved, the result says so and is told anyway.

## 2. No exam day, no holdout

- `chart()` refuses real data from 2024-01-01 on, before it reads a price, and a trade that ends after the days it is given (`test_no_exam_day_of_real_data_is_ever_drawn`). That covers the exam days and the holdout.
- An exam gets no candle page. Its report stays as it was.
- Made-up data has neither kind of day, so all of it may be drawn.

## 3. What the page shows

- **Candles** of each coin, in the size of the strategy. Zoomed out, several are joined into one, so that a candle is never narrower than 4 pixels. The line above the chart says how long one candle is.
- **Trades:** entry (▲ long, ▽ short), exit (✕), and dashed lines for the stop and the take-profit. With more than 300 trades in view they are only marked at the bottom.
- **The list of trades** has the same in text, with what ended each trade and its profit after real costs. A click jumps to it.

| Part | Rule |
|---|---|
| Times and prices | As the engine traded. The profit is after real costs (cost-overlay.md) |
| Stop, take-profit | As in dsl.md §1, from the entry price. The engine rounds them to the tick size, the page doesn't |
| Ended by | `exit rule`, `stop`, `take-profit`, `longest time` (`max_hold`), `delisted`, `liquidated`, or `end of the period`: it was still open at the end of the days, or of the test window of a verdict |
| At real costs | If the trade would have ended another way, how (cost-overlay.md §4). The chart still shows the trade as the engine made it |
| Lines | Every value in the rules that is a price: averages, highs, lows, bands. Not volumes, `rsi`, `atr` or differences of prices, as they lie on another scale. A price times more than 2 or less than 0.5 isn't drawn either, only the price in it. At most 6 |
| Values in a verdict | Each test window has its own, so the lines jump where a new window starts. The dotted upright lines show where |

The lines are worked out again for the page, in `lines.py`, and compared with a second implementation of the language (`tests/unit/test_lines.py`). The engine uses its own values. If the data has a pause, the engine fills it with candles at the last price, and so do the lines. The chart shows the pause.

## 4. Size

A page is never larger than 10 MB. Four years of 5m candles for three coins would be, so then:

1. Between the trades there are larger candles only: 1 hour, or 4 hours or a day if that is still too much.
2. The candles of the strategy's own size are there around each entry and exit: 60, 30 or 10 before and after, as many as fit. If 10 are too many as well, the last trades only have the larger ones.
3. The page lists the first 20,000 trades. The JSON file has all.

Under "Left out" the page says which of these happened, with numbers. Measured with four years, three coins and 6,066 trades on made-up prices: 7.6 MB, made in 8 seconds with 370 MB of memory.

## 5. Limits

- The chart shows the last prices, not the mark prices that decide about a liquidation.
- Stops and targets can be hit inside a candle. The page shows them at that candle, as the engine reports them.
- A line that lies further from the candles than the visible range is high is cut off, so that the candles stay readable. The same goes for a stop: it is then named at the edge.
