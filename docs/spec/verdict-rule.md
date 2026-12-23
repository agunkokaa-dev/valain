# Verdict rule (L4)

Code: `src/valain/validation/`. It decides whether a strategy was found honestly, from the results after real costs (`cost-overlay.md`).

The parts: walk-forward windows (P7.1), the Deflated Sharpe Ratio (P7.2), the probability of overfitting (P7.3) and the decision (P7.4). Only the first one exists yet.

## 1. Walk-forward windows (P7.1)

Parameters that were tuned on some days always look good on those days. So they are judged only on the days that follow: tune on the first window, trade the next days with what was found, move on, repeat.

`windows(period, train, test)` cuts a period into such pairs, oldest first. Each `Window` has two time ranges for the engine: `train` for a hyperopt, `test` for a backtest.

**Example:** 1 to 30 January, 14 days of training and 7 days of test:

| Window | Train | Test |
|---|---|---|
| 1 | 1 to 14 January | 15 to 21 January |
| 2 | 8 to 21 January | 22 to 28 January |
| 3 | 15 to 28 January | 29 and 30 January, what is left |

| Part | Rule |
|---|---|
| Test days | Each day after the first training is tested exactly once. Together the tests make one long result |
| Last test | Takes what is left, so it can be shorter. No day is dropped, least of all the latest ones |
| Training | Always the same length, and ends exactly where its test starts |
| Borders | Midnight UTC, whole days, as in the equity curve |
| Holdout | A period that reaches into it is refused before anything runs |
| Lengths | Not in the code. The human sets them once for all strategies: D-023 |

**Why there is no gap between training and test.** A gap is needed when a result from the training reaches into the test. Here none does: the engine closes every open trade at the open of the last candle of the training. Tried in the pinned Freqtrade: a training gives the same trades and scores whether or not the data after it exists (`test_training_is_the_same_without_the_days_after_it`). The test does load candles from before its start, to warm up its averages. That is the past, so it isn't a leak.

**What it can't stop:** someone who looks at the test results, changes the strategy and tries again. That is why every run counts as a trial.

**Limits**
- At the end of each window the open trade is closed, and the next window starts without one. A strategy that holds trades for weeks pays a few more fees than it would in reality.
- The engine refuses a window in which one of the pairs has no data at all. A period that starts before a pair was listed needs a rule for when the pair joins, which must keep pairs that are delisted later (Rule D4). Open: P7.4.
