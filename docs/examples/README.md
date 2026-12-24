# Example strategies

They show how to write an idea in the [strategy language](../spec/dsl.md). They are not trading advice, and nothing is claimed about their results.

| File | Idea | Candles | Combinations to tune |
|---|---|---|---|
| [ema_cross](ema_cross.dsl) | Follow the trend when a fast average crosses a slow one, both sides | 1h | 16 |
| [channel_breakout](channel_breakout.dsl) | Follow a break out of the last n candles, only with high volume, both sides | 1h | 81 |
| [trend_pullback](trend_pullback.dsl) | Buy a dip in a rising 1-hour trend | 5m | 21 |
| [funding_fade](funding_fade.dsl) | Short when longs pay a lot of funding and the price is stretched | 1h | 19 |
| [quiet_reversion](quiet_reversion.dsl) | Bet on the return to the average, in quiet markets on weekdays | 5m | 16 |

**How to use one.** Ask your [connected agent](../../src/valain/mcp_server/README.md) to compile it, or to start a verdict on it. Pick the idea before you see any result. Every run counts as a trial, and trying all five until one passes is what the verdict is built to catch.

**Enough to tune.** A verdict compares up to 30 different combinations and needs at least 10 of them to earn something. With few combinations, that is hard to reach, and the answer is FAIL.
