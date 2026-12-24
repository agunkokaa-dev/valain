# Cost overlay (L3)

Code: `src/valain/costs/`. It works out the costs that the engine leaves out, trade by trade, from the exported trades and the frozen snapshot. It never changes a trade or a signal.

The parts: market impact (P6.1), real funding (P6.2), liquidation (P6.3), fragile trades (P6.4) and the equity curve (P6.5).

## 1. Market impact (P6.1)

An order moves the price against itself: a buyer pays more than the last price, a seller gets less. The engine fills every order at the candle's own price, whatever its size.

```
impact = Y × volatility × sqrt(amount / volume)        Y = 1 (D-018)
```

`market_impact(trades, config)` returns one `Impact` per trade, in the same order: `open` and `close` (how much worse each price is, as a fraction of it) and `cost` (USDT, both together). It works the same for the trades at normal and at double fees.

**Example:** a coin trades 2,880 coins in 24 hours and has a volatility of 5%. An order of 28.8 coins is 1% of the volume, so its price is 5% × 0.1 = 0.5% worse. An order four times as big gets a price twice as bad.

| Part | Rule |
|---|---|
| `amount` | The whole position in the base coin, leverage included |
| `volume` | Base coins traded in the 24 hours up to the end of the candle in which the order fills |
| `volatility` | Square root of the sum of the squared log returns, close to close, over the same 24 hours |
| Candles | 5m from the snapshot, whatever the strategy's timeframe |
| Less than 24 hours of data | What there is. Volume and variance shrink together, so the result keeps its scale |
| Reversal | Closing one trade and opening the opposite one at the same time is one order of both amounts |
| No volume in the 24 hours | An error: nobody was there to trade with |

**Why the order's own candle counts.** A stop is often hit in the wildest hour of the day. In the 0.1% of hours with the largest moves, counting that hour makes the impact up to 2.5 times larger (BTC and SOL, 95th percentile; the median is 1.05 to 1.13 times). This isn't look-ahead: no signal sees it, it only sets a cost.

**Measured** on the research period of the snapshot `0446ba9e…`, entry and exit together, 2,000 made-up orders of $10,000 per pair at random times. No strategy and no backtest were involved.

| Pair | Median | 95% of orders below | Largest |
|---|---|---|---|
| BTC | 0.5 bp | 1.4 bp | 10 bp |
| SOL | 2.8 bp | 30 bp | 68 bp |
| WIF | 7.0 bp | 18 bp | 102 bp |

1 bp is 0.01%. For comparison, the fees are 10 bp for entry and exit together. $1,000 orders have 0.32 times these values, $100,000 orders 3.2 times. SOL's high values come from its first years, when little was traded.

**Sources.**
- [Donier & Bonart](https://arxiv.org/abs/1412.4503), over a million orders on the Bitcoin exchange MtGox: exponent about 0.5, Y ≈ 0.9. More than half of the orders were single trades.
- [Sato & Kanazawa](https://arxiv.org/abs/2411.13965), all liquid stocks in Tokyo: exponent 0.489, Y = 0.842 on average. Their volatility is the day's highest minus lowest price, which is about 1.6 times ours (for a random walk), so in our terms Y ≈ 1.3.
- [Cho, Norman & Nunes](https://arxiv.org/abs/2305.07559), BTC futures on Binance: exponent 0.59, but for the net flow of 5 seconds, not for single orders.

**Why Y = 1.** Both studies measure how far the price has moved when the order ends. The order itself pays the average price along the way, which is two thirds of that move for a square root: about 0.6 (Bitcoin) and 0.9 (Tokyo). Y = 1 is a little more than either.

**What it doesn't cover.**
- **The bid-ask spread.** The snapshot has no order book. In the Bitcoin study, the spread and the fees cost more than the impact. Half a price step is the least an order loses to it: at the median price 0.01 bp for BTC, 0.6 bp for SOL and 0.5 bp for WIF, with today's price steps. For $1,000 orders in SOL and WIF that is about as much as the impact.
- **Y isn't fitted per pair.** Only the volume and the volatility differ. We found no measurement for small coins, and a thin order book in a crash can be worse than the formula says.
- **Very large orders.** The Bitcoin study reports that impact grows faster than the square root when an order is nearly all of the volume. The formula is too low there, and it doesn't say whether the order would have filled at all.
- **What would have changed.** A worse entry price also moves the stop and the take-profit. The overlay doesn't replay that; P6.4 flags such trades (Rule I6).

## 2. Real funding (P6.2)

`real_funding(trades, config)` returns the funding of each trade in USDT, in the same order: received is positive, paid is negative. It comes from the funding events of the snapshot (`events()`, data-guard.md §8), never from a flat rate (Rule D4).

```
payment of one event = amount × rate × mark price at that moment        longs pay positive rates, shorts receive them
```

**Example:** a long of 2 coins from 07:00 to 17:00. At 08:00 the rate is 0.002 and the mark price 208: it pays 0.832. At 16:00 the rate is −0.001 and the mark price 216: it receives 0.432. Together −0.40 USDT.

| Case | Rule |
|---|---|
| Event while the trade is open | Counts |
| Event at the exact open or close | Counts if the trade pays, not if it receives (D-019) |
| No mark candle at the event | The close of the mark candle before it, as Freqtrade does |
| Event before the first mark price | An error. A frozen snapshot has none |
| Missing event (data-guard.md §8) | Nothing: Binance skipped it, so nobody paid |

**The engine is checked too.** The sum of all events, those at the open and the close included, must equal the funding the engine charged that trade. If not, there is a mistake in the data or in the engine, and `real_funding()` raises an error.

**Why income at the open or close doesn't count.** A backtest fills its orders at the exact second at which funding is settled. A real order arrives a moment later. [Binance](https://www.binance.com/en/support/faq/360033525031) says the settlement can be 15 seconds off, so an order at 08:00:05 may or may not be part of it. [Bybit](https://www.bybit.com/en/help-center/article/Funding-fee-calculation) says the same for 5 seconds before and after. A strategy could aim at that second: in the research period, one payment was more than the fees of a whole trade (0.10%) 92 times in BTC, 218 times in SOL and 60 times in WIF, and up to 2% in SOL.

**Checked on the real snapshot** without any strategy or backtest: 4,500 random holding periods of 0 to 300 hours in BTC, SOL and WIF. The sum of all events equals what Freqtrade's own function charges, every time. The rule for the open and the close lowered the result by 0.003% of the position on average.

**What it doesn't cover.** A trade that is stopped in the same candle in which funding is settled was probably still open at that second. It gets no income for it either, because the export doesn't say when in the candle the stop was hit.

## 3. Liquidation (P6.3)

`liquidations(trades, config, margin_tiers)` returns one entry per trade, in the same order: `None`, or the `time`, the mark `price` that triggers it and the `profit` that replaces the trade's own. `margin_tiers` is Binance's table of maintenance margins, saved once by `make margin-tiers`.

A position is liquidated when its margin, with the open profit or loss at the **mark price**, falls to the maintenance margin:

```
maintenance margin = value × rate − deduction                     rate and deduction by size of the position
long:   price = (value at entry − margin − deduction) / (amount × (1 − rate))
short:  price = (value at entry + margin + deduction) / (amount × (1 + rate))
```

**Example:** 100 coins bought at 100 USDT with 10x leverage have 1,000 USDT of margin. At a rate of 1%, the position is liquidated at a mark price of 9,000 / 99 = 90.91. Binance's own example ([ETH 1,153.26 and BTC 26,316.89](https://www.binance.com/en/support/faq/b3c689c1f50a44cabb3a84e663b81d93)) is a unit test.

| Case | Rule |
|---|---|
| Loss | The whole margin and the entry fee (D-020) |
| Funding | What the trade paid comes out of the margin, all of it from the start. What it received doesn't add to it |
| Hours in which the trade was open all the time | The low (long) or high (short) of the 1h mark candle decides |
| First and last hour, only partly in the trade | The traded price must have got there too, in that hour and while the trade was open |
| Settled at a delisting (`exit_reason` is `delisted`) | It was open until the end of its last candle, so that candle counts too |
| The engine liquidated it (`exit_reason` is `liquidation`) | Counts, also if the mark price never got there |
| An hour without a mark price, a pair without a margin table | An error |

**What Freqtrade does differently.** All read from the source of the pinned version, and seen in `test_freqtrades_liquidations_are_reproduced`:
- It watches the traded price. That can run far ahead of the mark price: on 2020-03-12, in the hour from 10:00, BTC traded at 5,199 while the lowest mark price was 5,621.
- It closes 5% of the way before the liquidation price and leaves the rest of the margin in the account. It charges no liquidation fee.
- It looks up the rate with the stake, not with the size of the position. So large positions look safer than they are: for 100,000 USDT of WIF at 10x it expects the liquidation after a fall of 8.2%, but the table says 6.8%.
- If one candle passes both the stop and the liquidation price, it reports the stop, even if the liquidation price comes first. The overlay counts a liquidation.

**Why the whole margin is lost.** What is left at that point is the maintenance margin: for small positions 0.4% (BTC), 0.5% (SOL) or 1% (WIF) of the position. Binance's liquidation fee is higher: 1.25% for BTC, 1.5% for SOL and WIF (`liquidationFee` in the market list). An isolated position can't lose more than its margin.

**Checked on the real snapshot** without any strategy or backtest: 4,500 made-up positions of 1,000 to 100,000 USDT in BTC, SOL and WIF, held for up to a week with 1x to 10x leverage. The result equals that of a second calculation that goes hour by hour and picks the margin rate from the current value. 246 of them were liquidated.

**What it doesn't cover.**
- **Today's margin table is used for the whole history.** Binance changes it now and then, and gives it only to holders of an API key, so we take the copy that comes with the pinned Freqtrade.
- **Large positions** are liquidated in steps on Binance and may keep a part of the margin. Here they lose all of it.
- **A take-profit in the same candle** in which the mark price got to the liquidation price: the candles don't show which came first. It stays a take-profit.
- **What would have come after.** A liquidated trade frees the pair at another time, so later trades could differ. P6.4 flags these trades (Rule I6).

## 4. Fragile trades (P6.4)

`reprice(trades, strategy, config, margin_tiers)` puts §1 to §3 together. It returns one entry per trade, in the same order: the `profit` after real costs, and in `change` how the trade would have ended another way. A trade with a `change` is flagged.

```
profit = the engine's profit − its funding + real funding − impact         or the loss of §3 if liquidated
score  = flagged trades / all trades
```

`score()` gives the fragility score, and `report()` a Markdown table of the flagged trades. A strategy with a score above 5% is **cost-fragile = FAIL** (Rule I6, D-021). P7.4 applies the limit.

**Why trades end another way.** The entry price is worse by the impact, and the stop, the take-profit and the liquidation price are all counted from the entry price. **Example:** a long at 100 with a stop of 5% and an impact of 1% really gets in at 101. Its stop is at 95.95 instead of 95. If the price went down to 95.5 and came back, the backtest shows a win that never happened.

| `change` | Rule |
|---|---|
| `liquidated` | §3, with the real entry price. Counts also if the engine liquidated the trade itself, because it does so at another price |
| `stop would have been hit` | The price reached the moved stop while the trade was open, and the engine reports another exit |
| `take-profit would have been missed` | The candle of the take-profit doesn't reach the moved one |
| `win turned into a loss` | None of the above, but the profit is above zero in the backtest and not after real costs |

- The first rule that fits counts, so no trade is flagged twice.
- The candles are those of the strategy's timeframe, as in the backtest. If one candle reaches both the stop and the take-profit, the stop counts, as in the engine.
- An exit rule, `max_hold` and the end of the backtest close a trade at the open of a candle. The rest of that candle doesn't count.
- A delisting settles a trade at the close of its last candle, so that whole candle counts. It also counts if an exit rule closed the trade at the open of the last candle, because the engine reports that as `delisted` too. This can only flag more trades, never fewer. It pays the fee and the impact of an ordinary exit, although Binance fills no order for it.
- A trade that was stopped anyway isn't flagged: the moved stop costs the same share of the position, perhaps a little earlier.

**A flagged trade keeps the profit of its own exit,** minus the costs, unless it was liquidated. The overlay doesn't guess how it would have gone on. That is why too many of them make the whole result unreliable.

**Checked** on the real snapshot without any strategy or backtest: 45,000 made-up trades with random entries, 1,000 for each pair, size and kind of trade below. A second calculation that replays each trade candle by candle at the real entry price finds exactly the same trades that would have been stopped or missed their take-profit. None of these trades was liquidated. Share of flagged trades for positions of 1,000 / 10,000 / 100,000 USDT:

| Stop / take-profit / longest time | BTC | SOL | WIF |
|---|---|---|---|
| 5m: 0.5% / 0.5% / 2 hours | 0.1 / 0.7 / 2.6% | 2.1 / 5.2 / 12.5% | 3.4 / 9.3 / 23.7% |
| 5m: 2% / 0.4% / 12 hours | 0.9 / 1.8 / 4.7% | 2.6 / 8.9 / 22.5% | 3.6 / 11.3 / 30.3% |
| 5m: 1% / 2% / 12 hours | 0.5 / 0.7 / 1.5% | 0.8 / 3.0 / 7.8% | 1.1 / 4.5 / 12.6% |
| 1h: 3% / 6% / 3 days | 0.0 / 0.1 / 0.1% | 0.3 / 0.5 / 2.7% | 0.8 / 1.9 / 5.1% |
| 1h: 5% / none / 5 days | 0.1 / 0.2 / 0.4% | 0.0 / 0.0 / 0.1% | 0.0 / 0.0 / 0.6% |

The same replay also gives the profit each trade would really have made. Averaged over the 1,000 trades of a cell, the overlay is never too generous by more than chance, and up to 0.06% of the position too strict: it charges the impact at the entry although the stop and the take-profit moved with it. This holds for random entries. A strategy whose wins depend on exact prices can be much worse, and the score is there to find it.

**What it doesn't cover.**
- **What comes after.** A trade that ends another way also frees the pair at another time, so later trades could differ.
- **Small changes.** A win that shrinks but stays a win isn't flagged. The adjusted profit shows it.
- **The bid-ask spread** (§1), which moves the entry price too.

## 5. Equity curve (P6.5)

`equity(trades, config, timerange)` takes all trades from `reprice()` and returns what the account is worth: a table with `time` (ms) and `equity` (USDT) at the start, at every midnight UTC after it and at the end. The verdict (P7.2 to P7.4) works with this curve, never with the engine's own figures.

```
equity = starting wallet + profits after real costs of the trades that have ended
                         + amount × (mark price − entry price) of the open trades        minus that for shorts
```

**Example:** a wallet of 1,000 USDT and a long of 2 coins, bought at 100. At midnight the mark price is 90: the account is worth 980. The next day the trade ends at 110 with a profit of 17 after costs: 1,017.

| Case | Rule |
|---|---|
| Open trades | Count every day at the mark price (D-022), so a loss shows while it grows, not only when the trade ends |
| A day without trades | Counts, with no change. Leaving it out would raise the Sharpe ratio |
| An order at midnight sharp | Belongs to the new day. At the very end of the curve everything has ended |
| A liquidated trade | Ends when it was liquidated, not when the engine closed it |
| A trade outside the timerange | An error |

**Checked.** With the engine's own profits instead of those after real costs, the curve ends at Freqtrade's own final balance (`test_trades_follow_the_spec`, two runs with more than 900 trades). On the real snapshot, without any strategy or backtest, 150 curves of one year from made-up trades equal a second, slower calculation at every point.

**What it doesn't cover.**
- **Costs of open trades.** Fees, impact and funding count on the day the trade ends. The total is exact, but a trade that stays open for weeks shows its funding late.
- **Falls within a day.** The deepest point can lie between two midnights.
- **An empty wallet.** If real costs use up the wallet, the engine still opened the later trades. The curve then goes on, even below zero.
