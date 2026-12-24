# Verdict rule (L4)

Code: `src/valain/validation/`. It decides whether a strategy was found honestly, from the results after real costs (`cost-overlay.md`).

The parts: walk-forward windows (P7.1), the Deflated Sharpe Ratio (P7.2), the probability of overfitting (P7.3) and the decision (P7.4). The first three exist so far.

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
| Lengths | 365 days of training and 90 days of test for all strategies (D-023). The run passes them in (P7.4) |

**Why there is no gap between training and test.** A gap is needed when a result from the training reaches into the test. Here none does: the engine closes every open trade at the open of the last candle of the training. Tried in the pinned Freqtrade: a training gives the same trades and scores whether or not the data after it exists (`test_training_is_the_same_without_the_days_after_it`). The test does load candles from before its start, to warm up its averages. That is the past, so it isn't a leak.

**What it can't stop:** someone who looks at the test results, changes the strategy and tries again. That is why every run counts as a trial.

**Limits**
- At the end of each window the open trade is closed, and the next window starts without one. A strategy that holds trades for weeks pays a few more fees than it would in reality.
- The engine refuses a window in which one of the pairs has no data at all. A period that starts before a pair was listed needs a rule for when the pair joins, which must keep pairs that are delisted later (Rule D4). Open: P7.4.

## 2. Deflated Sharpe Ratio (P7.2)

Try enough strategies and one of them looks good by luck. The Deflated Sharpe Ratio (DSR) is the probability, from 0 to 1, that the true Sharpe ratio of the chosen one is above zero, after taking into account how many were tried.

```
DSR = Z[ (SR - SR0) × sqrt(T - 1) / sqrt(1 - skewness × SR + (kurtosis - 1) / 4 × SR²) ]
SR0 = sqrt(V) × ( (1 - γ) × Z⁻¹[1 - 1/N] + γ × Z⁻¹[1 - 1/(N × e)] )
```

`Z` is the normal distribution and γ = 0.5772 (Euler-Mascheroni). Source: Bailey and López de Prado (2014), "The Deflated Sharpe Ratio", equation 2, [the authors' version](https://www.davidhbailey.com/dhbpapers/deflated-sharpe.pdf).

**The paper's example** (pages 9 and 10, `test_the_papers_numerical_example`): a yearly Sharpe ratio of 2.5 over T = 1,250 days, N = 100 trials, V = 1/2 per year, skewness -3, kurtosis 10. With 250 days per year, SR0 = 0.1132 per day and DSR = 0.9004. After only 46 trials it would be 0.9505.

| Part | Where it comes from |
|---|---|
| `SR`, skewness, kurtosis | `track()`, from the daily changes of the account |
| `T` | The days of the result, days without trades included. Below 30 it is an error |
| `N` | `count_trials()`: every `start` line of `registry/main/trials.jsonl`, failed and aborted runs included |
| `V` | The variance between the trials' Sharpe ratios. How it is measured: D-024, open. It has no default |
| Daily changes | `daily_changes()`, from the equity curve after real costs (cost-overlay.md §5). For several test windows the lists of changes are joined, never the curves: each curve starts at the wallet again |

**One unit, one cost basis.** Every Sharpe ratio is per day and after real costs. If V is measured from trials, their ratios must come from `track(daily_changes(equity(...)))` too. Never use the engine's own figures for it, such as the `loss` of a hyperopt in the registry: that one is per year, takes a flat 0.05% more per trade instead of the real costs, and books a profit on the day the trade ends.

**Errors, never a guess:** fewer than 30 days, a part of a day, a change that is missing or not a number, the same change every day (for example no trades at all), no trials in the registry, and a variance that is zero, negative or not a number.

With one trial there was no choice, so SR0 is 0. The daily changes are in USDT. That gives the same ratios as percent of the starting balance, because the stake is a fixed amount.

**Checked:** skewness, kurtosis, SR0 and DSR equal those worked out with scipy for 300 random series (largest difference 3e-14). SR0 is an approximation: it is 8% too low for 2 trials and within 3% from 10 trials on.

**Limits**
- **A rare big loss that hasn't happened yet can't be seen.** A made-up strategy without skill, which wins 1 on 98% of the days and loses 49 on the others (plus noise with a standard deviation of 0.5), scores above 0.95 in 55% of the cases after 30 days, in 16% after 90 and in 0.6% after a year. Normal returns: about 5%, as it should be.
- The formula takes the days as independent. A strategy that holds trades for weeks has less information in its days than it seems.
- It takes the trials as independent too. Epochs of one hyperopt are alike, so counting all of them is too strict rather than too loose, unless V is measured from them (D-024).
- It says nothing about how much the strategy earns, and there is no limit for PASS here: D-005.

## 3. Probability of backtest overfitting (P7.3)

The PBO asks another question than the DSR: is picking the best of many tries worth anything? If the winner of one half of the days is only average in the other half, the choice was luck.

`pbo(trials, blocks=16)` takes the daily changes of each trial after real costs, all over the same days, and returns a share from 0 (the winner stays on top) to 1. Pure luck gives about 0.5 on average; a single set of trials without skill can give anything from about 0.15 to 0.9, and in about 1% of cases 0.05 or less.

1. Cut the days into 16 blocks of the same length. If that doesn't work out, some blocks are one day longer; no day is dropped.
2. Take 8 blocks as the first half and the other 8 as the second, in all 12,870 ways.
3. Each time, find the trial with the best Sharpe ratio in the first half, and its rank among all trials in the second.
4. PBO is the share of the ways in which that rank isn't above the middle.

Source: Bailey, Borwein, López de Prado and Zhu, "The Probability of Backtest Overfitting", algorithm 2.3 and section 3.1, [the authors' version](https://www.davidhbailey.com/dhbpapers/backtest-prob.pdf). 16 blocks is their advice.

| Case | Rule |
|---|---|
| The winner is exactly in the middle | Counts as overfit, as in the paper |
| Several trials share the first place | The one that does worst in the second half counts |
| Several trials share a rank | The lowest one counts |
| A trial that never trades in a half | Its Sharpe ratio is 0: better than losing, worse than winning |
| Fewer than two trials, other days per trial, blocks under 2 days, a change that isn't a number | An error |

**Checked:** the same values as the R package `pbo` 1.3.5 from CRAN on three small examples with 8 blocks (`test_same_as_the_r_package`, the data and the R script are in `tests/fixtures/pbo/`). For an odd number of trials the package differs: it divides the rank by N instead of N + 1, so the exact middle isn't overfit there. We follow the paper, which is stricter. With equal trials the package takes the first winner and the average rank, and we take the worst case.

**Limits**
- With few trials the PBO is coarse. The paper wants far more than 10 trials to tell values under 0.1 apart.
- Many equally good trials give a high PBO, even if all of them are good.
- Adding hopeless trials lowers it. So does passing the steps of a guided search, such as a hyperopt, as if they were trials of their own. What goes in is part of the verdict rule (P7.4).
- It doesn't check the costs or the data. The other parts do that.
