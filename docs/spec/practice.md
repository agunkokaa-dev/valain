# Practice pages (P9.4 to P9.6)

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
| Deepest fall | The largest fall of the account from an earlier high, in USDT and as a share of that high, at the end of a day. Falls within a day can be deeper |
| Largest fall in percent | The largest fall as a share of the highest balance before it (`worst_fall_share`). It can be another fall than the deepest one in USDT: 1,000 → 750 → 2,000 → 1,700 has a deepest fall of 300 USDT or 15%, but was down 25% before |
| Account survival | How many of the accounts that start in different months fall as far as a limit. See below |
| All open stops hit | For every trade: the way from its entry to its stop, and both fees. The page shows the highest sum of the trades that were open at one time |

The page says plainly if the idea did worse than holding. Two warnings:

- **Fewer than 30 trades:** one lucky or unlucky trade can change the whole result.
- **A stop more than 5 times as far away as the take-profit:** many small wins can hide a large loss. Without a take-profit there is nothing to compare.

Every number is compared with a calculation by hand in `tests/unit/test_honest.py`.

**Example:** a coin costs 100 on the first day and 110 on the last, and the money is 300 USDT. That buys 3 coins. They gain 30 USDT. The fees are 3 × (100 + 110) × 0.05% = 0.315 USDT. Nine funding payments of 0.01%, five at a price of 100 and four at 110, cost another 0.282 USDT. So holding made 29.403 USDT.

A payment at the very end of the last day isn't counted. Its rate and price belong to the next day, and after the last practice day that is an exam day.

If any of these numbers can't be calculated, the page says why. The result itself is never lost for it.

### Account survival (P9.6, D-038)

The deepest fall is that of somebody who started on the first day. Who started in a worse month had another experience.

1. A fresh account with the full wallet starts on the first tested day, and one on the first day of every month after it. Each gets the daily results after real costs.
2. Each is watched for exactly 180 days. A start with fewer days left isn't counted, so that all have the same chance. The number of starts comes from the data: with BTC the practice tests begin on 2020-12-23, and there are 32.
3. It hits a limit on the first day on which it is that share **or more** below its own highest balance so far, at the end of the day.
4. This is done for every whole percent from 2% to 40%. The JSON file has all of them, the page shows every fifth.

**Example:** wallet 1,000, daily results +100, -50, -200, +100, +150, +300, a start on each day, watched for 3 days. Four starts have enough days. Their largest falls are 22.7%, 25%, 20% and 0%. So 3 of 4 hit a limit of 20%, the quickest after 1 day, and 1 of 4 hits a limit of 25%, after 2 days (`test_survival_as_in_the_plan`).

| Key in `honest` | What it holds |
|---|---|
| `worst_fall_share` | The largest fall in percent, as a share |
| `survival` | `watched` (180), `tested` (days), `wallet` and `stake` (USDT), `starts`, `limits` (for each: `limit` in percent, `hit`, and `quickest` in days or `null`), and `worst`: the day and the largest fall of the worst start. `double` has `starts`, `limits` and `worst` at double fees. It is `null` for a backtest, and if that run broke off or has a day without a number |

An exam has neither key, and its page shows nothing of this. With fewer than 180 tested days there are no starts, and the page says so. Files from before P9.6 have neither key, and their page leaves this part out.

**It describes pain, not skill.** The starts overlap, so 32 starts are not 32 separate proofs. In 2,000 made-up histories of three years, with 31 starts, daily swings of 1% and a limit of 20%:

| True yearly Sharpe ratio | Typical starts that hit the limit | 8 in 10 histories |
|---|---|---|
| 0 (no skill) | 5 to 6 of 31 | 0 to 12 |
| 1 | 1 of 31 | 0 to 6 |
| 2 | 0 of 31 | 0 to 3 |

So even an idea without skill can show 0.

### The days in another order (P10.29, D-044)

This is a Monte Carlo test of the account. A backtest is one order of its days. With the same days in another order the largest fall can be much deeper. Only the Backtest page of the app shows it, under "Could you live with it?": it isn't saved, and no report has it. The code is `orders.mjs`.

1. An account starts with the full wallet and gets as many days as the run has, after real costs. The days come in **pieces of 10** that begin at any day by chance, so bad days that came together stay together. Some pieces come twice, others never. After the last day of the run comes the first, so every day has the same chance.
2. What a day won or lost stays the same in USDT, because the money per trade is fixed. An account that has lost everything stays at 0.
3. This is done 500 times. For each account the page takes the largest fall from its own highest balance, at the end of a day, by the rule of `worst_fall_share`. Exactly at the limit counts as hit.
4. "The middle account" is the median. "1 in 20 fell about X or more" is the 95th percentile.

**Always the same:** a run opens with mix number 1, which always gives the same 500 accounts. "Mix again" goes to the next number. Then the 1 in 20 moves by about 2 points, so the page shows whole percents. The number of accounts that hit the limit moves by about 10, and seldom by more than 20: over 300 mixes of one run it was 212 ± 10, and 210 ± 11 with the random numbers of the browser.

**When it isn't there:** with fewer than 180 tested days the page says that this is too little to mix. A run that failed, was stopped or has a missing step gets none, nor does a replay. Nothing is worked out for an exam.

**Is 10 days a good length?** Checked on the 117 saved practice runs with 30 trades or more. The question: how often was the fall that really happened deeper than that of half the mixed accounts? If the mixing is fair, in about half of the runs.

| Days that stay together | Real fall deeper than half of the accounts | Deeper than 95% of them | 1 in 20 against the real fall |
|---|---|---|---|
| 1 | 50% of the runs | none | 1.83 times |
| 10 | 53% | none | 1.78 times |
| 30 | 50% | none | 1.78 times |
| 90 | 56% | none | 1.75 times |

So the length hardly matters here. The runs share the same coins and years, so they are not 117 separate proofs.

**What it can't say:**

- **Whether the strategy works.** The mixed accounts have the same days as the backtest. If it was lucky, all of them are lucky too. That is why the page never says how many of them earned money.
- What days would do that the run never had, such as a crash that is worse than any in it.
- Bad stretches that last much longer than 10 days are taken apart. For a strategy whose losses come in months in a row, the falls can look too small.

## 6. The overview

`reports/practice/index.html` lists every result of the folder, newest first: idea, days, coins, trades, result, the result of holding, and how many trials there were by then. It is written anew after each result. It has no ranking and no way to sort by profit: of many attempts, one always looks good by luck.

## 7. Limits

- Holding is compared without market impact, which would make it a little worse. The idea pays it.
- "The same money" goes by the wallet at the start. An idea that has earned something may have room for one more trade later.
- A coin that was delisted and launched again is held as if it had traded on.
- Account survival and the days in another order don't see falls within a day, so the real number of starts that hit a limit can be higher.
- It goes by the wallet and the stake of the run. With a larger wallet and the same stake every fall looks smaller. A larger stake can't simply be multiplied, because market impact doesn't grow in proportion.
- A trade that is open when an account starts counts in it from that day on. Its fees, market impact and funding count on the day it ends, also what it paid before the start ([cost-overlay.md](cost-overlay.md) §5).
- A stop can be passed by a jump of the price, and the loss at all stops leaves out funding and market impact. So real losses can be larger, also those of single trades in the list.
- The page of an exam shows what holding made too, with the first and last price of each coin.
- The chart shows the last prices, not the mark prices that decide about a liquidation.
- Stops and targets can be hit inside a candle. The page shows them at that candle, as the engine reports them.
- A line that lies further from the candles than the visible range is high is cut off, so that the candles stay readable. The same goes for a stop: it is then named at the edge.
