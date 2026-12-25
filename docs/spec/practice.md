# Practice pages (P9.4, P9.5)

Code: `src/valain/validation/practice.py`, `practice.js` and `practice.css`; the price lines: `lines.py`; the numbers next to holding the coins: `honest.py`. A page is for a person who wants to see what a strategy did. **Nothing on it is a check, and nothing on it changes a result.**

## 1. What is saved, and when

`start_backtest` and every verdict that isn't an exam save two files in `reports/practice/` (local only, Rule D5):

| File | What it holds |
|---|---|
| `NAME.json` | The result: strategy, days, settings, hashes, costs, number of trials so far, and every trade |
| `NAME.html` | The page: the same trades on candles. It needs no server and no network, and its own policy forbids any. All text in it is escaped |

`index.html` in the same folder lists all of them (§6).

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

## 5. Honest numbers

They are on the practice page and on the page of every verdict, under "Next to simply holding the coins". **For information only: no check uses them**, and the same verdict without them has the same answer (`test_the_honest_numbers_are_for_information_only`).

| Number | How it is worked out |
|---|---|
| Simply holding | Each coin is bought at its first open and sold at its last close of the days in which the idea could trade it. Long, no leverage, in equal parts, after fees and real funding (cost-overlay.md §2) |
| The same money | The most the idea could have in its trades at the same time: the money per trade × the most trades that can be open at once. That is the smallest of the setting, the number of coins tested on the same days, and what 99% of the wallet can pay (Freqtrade keeps 1% back). With the whole wallet instead, the result grows in proportion; the page shows that too |
| The idea | Its profit after real costs, from the same trades as everywhere else |
| Losing trades in a row | The longest run of trades that lost money after real costs, in the order they ended |
| Deepest fall | The largest fall of the account from an earlier high, at the end of a day. Falls within a day can be deeper |
| All open stops hit | For every trade: the way from its entry to its stop, and both fees. The page shows the highest sum of the trades that were open at one time |

The page says plainly if the idea did worse than holding. Two warnings:

- **Fewer than 30 trades:** one lucky or unlucky trade can change the whole result.
- **A stop more than 5 times as far away as the take-profit:** many small wins can hide a large loss. Without a take-profit there is nothing to compare.

Every number is compared with a calculation by hand in `tests/unit/test_honest.py`.

**Example:** a coin costs 100 on the first day and 110 on the last, and the money is 300 USDT. That buys 3 coins. They gain 30 USDT. The fees are 3 × (100 + 110) × 0.05% = 0.315 USDT. Nine funding payments of 0.01%, five at a price of 100 and four at 110, cost another 0.282 USDT. So holding made 29.403 USDT.

A payment at the very end of the last day isn't counted. Its rate and price belong to the next day, and after the last practice day that is an exam day.

If any of these numbers can't be calculated, the page says why. The result itself is never lost for it.

## 6. The overview

`reports/practice/index.html` lists every result of the folder, newest first: idea, days, coins, trades, result, the result of holding, and how many trials there were by then. It is written anew after each result. It has no ranking and no way to sort by profit: of many attempts, one always looks good by luck.

## 7. Limits

- Holding is compared without market impact, which would make it a little worse. The idea pays it.
- "The same money" goes by the wallet at the start. An idea that has earned something may have room for one more trade later.
- A coin that was delisted and launched again is held as if it had traded on.
- A stop can be passed by a jump of the price, and the loss at all stops leaves out funding and market impact. So real losses can be larger, also those of single trades in the list.
- The page of an exam shows what holding made too, with the first and last price of each coin.
- The chart shows the last prices, not the mark prices that decide about a liquidation.
- Stops and targets can be hit inside a candle. The page shows them at that candle, as the engine reports them.
- A line that lies further from the candles than the visible range is high is cut off, so that the candles stay readable. The same goes for a stop: it is then named at the edge.
