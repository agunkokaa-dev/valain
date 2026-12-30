# Verdict rule (L4)

Code: `src/valain/validation/`. It decides whether a strategy was found honestly, from the results after real costs (`cost-overlay.md`).

The parts: walk-forward windows (P7.1), the Deflated Sharpe Ratio (P7.2), the probability of overfitting (P7.3) and the decision (P7.4).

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
| Holdout | A period that reaches into it, or beyond it, is refused before anything runs |
| Lengths | 365 days of training and 90 days of test for all strategies (D-023). The run passes them in (P7.4) |

**Why there is no gap between training and test.** A gap is needed when a result from the training reaches into the test. Here none does: the engine closes every open trade at the open of the last candle of the training. Tried in the pinned Freqtrade: a training gives the same trades and scores whether or not the data after it exists (`test_training_is_the_same_without_the_days_after_it`). The test does load candles from before its start, to warm up its averages. That is the past, so it isn't a leak.

**What it can't stop:** someone who looks at the test results, changes the strategy and tries again. That is why every run counts as a trial.

**Limits**
- At the end of each window the open trade is closed, and the next window starts without one. A strategy that holds trades for weeks pays a few more fees than it would in reality.
- The engine refuses a window that ends before the data of one of its pairs starts. A pair whose data ends before the window is left out by the verdict and refused by the MCP server. When a pair joins and leaves is part of the decision (§4).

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
| `V` | The variance between the trials' Sharpe ratios. How it is measured: D-024, §4. It has no default |
| Daily changes | `daily_changes()`, from the equity curve after real costs (cost-overlay.md §5). For several test windows the lists of changes are joined, never the curves: each curve starts at the wallet again |

**One unit, one cost basis.** Every Sharpe ratio is per day and after real costs. If V is measured from trials, their ratios must come from `track(daily_changes(equity(...)))` too. Never use the engine's own figures for it, such as the `loss` of a hyperopt in the registry: that one is per year, takes a flat 0.05% more per trade instead of the real costs, and books a profit on the day the trade ends.

**Errors, never a guess:** fewer than 30 days, a part of a day, a change that is missing or not a number, the same change every day (for example no trades at all), no trials in the registry, and a variance that is zero, negative or not a number.

With one trial there was no choice, so SR0 is 0. The daily changes are in USDT. That gives the same ratios as percent of the starting balance, because the stake is a fixed amount.

**Checked:** skewness, kurtosis, SR0 and DSR equal those worked out with scipy for 300 random series (largest difference 3e-14). SR0 is an approximation: it is 8% too low for 2 trials and within 3% from 10 trials on.

**Limits**
- **A rare big loss that hasn't happened yet can't be seen.** A made-up strategy without skill, which wins 1 on 98% of the days and loses 49 on the others (plus noise with a standard deviation of 0.5), scores above 0.95 in 55% of the cases after 30 days, in 16% after 90 and in 0.6% after a year. Normal returns: about 5%, as it should be.
- The formula takes the days as independent. A strategy that holds trades for weeks has less information in its days than it seems.
- It takes the trials as independent too. Epochs of one hyperopt are alike, so counting all of them is too strict rather than too loose, unless V is measured from them (D-024).
- It says nothing about how much the strategy earns, and the limit for PASS is in §4.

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
- Adding hopeless trials lowers it. So does passing the steps of a guided search, such as a hyperopt, as if they were trials of their own. What goes in is in §4.
- It doesn't check the costs or the data. The other parts do that.

## 4. The decision (P7.4)

**Practice and exam** (P7.9, D-033). On real data there are two kinds of verdict:

| | Practice | Exam |
|---|---|---|
| How | `start_verdict`, the default | `start_verdict` with `open_exam` |
| Days | Up to 2023-12-31 | All, up to the holdout. 2024-01-01 to 2025-12-31 are the exam days |
| Title | PRACTICE, always. One sentence says what the checks found | PASS, NOT PROVEN or FAIL, and "not final" |
| Can it be a PASS? | Never | Yes, on the conditions below. They didn't change |
| How often | As often as you like. Every run still counts as a trial (D-024) | Every exam is counted, for all ideas together, and has a number |

- `start_backtest` and `start_hyperopt` refuse the exam days of real data, and so does the engine interface for every run that belongs to no exam.
- **Closed for now (P10.16).** As long as D-034 stands, the MCP server refuses every exam on real data, before anything is counted or written. This is the constant `EXAMS_OPEN` in `mcp_server/server.py` and no setting: opening it takes a decision of the human and a pull request that they merge. What follows is how an exam works once it is open.
- The first call with `open_exam` starts nothing. It says that this shows the exam days, and how many exams all ideas took before. The same call again starts it.
- **What counts as an exam.** Every run and bias check of an exam carries its name in the registry (registry.md §3). So it counts from its first entry on, also if it crashes or is stopped. Runs from before D-033 carry no name: those that reach the exam days count as one exam as long as they follow each other as in a walk-forward. So the first verdict on real data is number 1.
- **Not final.** The full verdict joins practice days and exam days, and the practice days may have been fitted. No rule that judges the exam days alone is good enough (exam-rule.md), so every full verdict on real data says "not final". An exam can only turn an idea down. Only days that nobody has seen can make a result final (L.2), and no exam is taken for now (D-034).
- A coin without practice days, today WIF and AERGO, is refused in practice. Nothing is left out silently.
- Made-up data has neither: a verdict on it uses all days, as before, and `open_exam` is refused.

Code: `verdict()` and `report()` in `src/valain/validation/verdict.py`. One idea goes in, one of three answers comes out (D-031), or PRACTICE:

| Answer | When |
|---|---|
| **PASS** | All five checks below are met, on real data |
| **NOT PROVEN** | No PASS, but the joined test days earned money after real costs, the bias gates passed, at most 5% of the trades are flagged and nothing went wrong. Only the DSR, the PBO or both missed their limit |
| **FAIL** | Everything else, also if a number is missing or can't be calculated |

Under the title of the report, one sentence says which check decided. NOT PROVEN means that luck isn't ruled out. It is no weaker kind of PASS and no reason to trade: a result that was only lucky gets it as well. Made-up data can get NOT PROVEN or FAIL, never PASS (Rule I2). Reports from before D-031 know only PASS and FAIL and stay as they are.

**PASS needs all of these** (D-005):

| Check | Needed | From |
|---|---|---|
| Deflated Sharpe Ratio | 0.95 or more | The joined test days, after real costs (§2) |
| Probability of overfitting | 0.05 or less | 30 random configurations over the same days (§3 and below) |
| Trades flagged by the cost stress | 5% or less (D-021) | All trades of the tests (cost-overlay.md §4) |
| Bias gates | Every file that ran has passed (D-016) | One check per file, on training days only |
| Nothing went wrong | No problem | Whatever couldn't be run or calculated is listed in the report |

**What happens, in order:**
1. The idea is compiled and checked by the bias gates on the first training window.
2. For each window (§1): a hyperopt on the training days. Every combination is priced with the real costs, and the one with the best daily Sharpe ratio wins. The engine's own score isn't used.
3. The winner's values become the defaults of the strategy, which is compiled again. The new file passes the bias gates on the training days and then trades the test days, once.
4. 30 random configurations run over all tested days, for the PBO and the variance.
5. The trials in the registry are counted, and the checks decide.

| Part | Rule |
|---|---|
| Days | All whole days of the snapshot: up to the exam days in practice, up to the holdout in an exam. There is no other setting for a period. The coins do have an influence: without BTC, the first test starts in 2021 instead of 2020. The report shows the tested days and names every missing coin |
| Windows | 365 days of training, 90 of test (D-023). On real data other lengths are refused |
| A pair joins | With the first training that it covers from its first day. So a coin needs a year of data before it is traded |
| A pair leaves | When its data ends. If it is delisted during a training it is part of that training but not of the test; if during a test, it trades to its last candle, and what is open then is settled at the last price (Rule D4, dsl.md §2) |
| Number of trials | Every run in `registry/main/`, those of this verdict included (D-024) |
| Variance between trials | The larger of two (D-024): pure luck over the tested days, `1 / (T - 1)`, and the measured variance between the daily Sharpe ratios of the 30 configurations |
| Configurations in the PBO | Those of the 30 that earned something after real costs. With fewer than 10 there is no PBO, so FAIL (D-027, reviewed and kept with D-032) |
| Seed and epochs | On real data always seed 1 and 100 epochs (D-028). Whoever could try seeds would find a lucky one. One seed serves all searches, and the same seed gives the same result |
| Registry | On real data only the one of the project folder that holds the snapshot (D-028). The report says how many trials were there before, and since when |
| Nothing to tune | No PBO, so FAIL. Nothing runs |
| A technical problem | For example a coin that isn't in the market list. It is FAIL too, because a number is missing (D-005), and the report names it. After the cause is fixed, the same idea with the same settings may be judged again. The runs of both count. Too few trades, or too few configurations that earned something, is not a technical problem but a result, and stands |
| Test data | A run on made-up data says so and never passes (Rule I2) |

**Why random configurations.** The PBO needs trials that nobody picked by their results. Freqtrade's search draws its first 30 at random and only then learns from what it saw. Tried in the pinned version: with the same seed, two searches over different days draw the same 30 (`test_an_idea_gets_a_verdict`).

**Missing coins.** They are another reason for "not final". The report compares the tested pairs with the universe (data-guard.md §12). If a coin that traded in those days is missing, the verdict says so and names it. Since P2.8 the engine can trade delisted coins, once a human has added them to the market list (data-guard.md §13).

**Hand-picked coins.** The universe is five hand-picked coins, not a fair sample of all Binance perps: they were chosen by hand in 2026, when it was known what had become of them. So even a verdict without "not final" can carry selection bias. Every report on real data written after the first verdict says so.

**The report** (`reports/verdicts/`, local only) has all that Rule I5 asks for: trial count, snapshot, DSL hash, config hash, engine version, seed, DSR, PBO and cost stress. It also has the hash of the margin table, the last hash of the registry, every window with the values found, and the strategy itself. The result at double fees is in the report but isn't a check of its own (D-005).

**The results as JSON** (P7.7). Next to each report is a file with the same name and `.json`. It holds what the report was worked out from, so that anybody who has it can check the numbers without a new run. The DSR, the PBO, the variance and the Sharpe ratios come out the same to the last digit, and the results in USDT except for rounding (`test_the_saved_results_give_the_same_verdict_again`). Of the run at double fees it has the days, not the single trades. Written since v0.2; older reports have none.

| Key | What it holds |
|---|---|
| `format` | 2. It goes up if a key changes its meaning. In format 1, `final` meant only that no coin is missing; since D-033 it is never true on real data |
| `practice`, `exam` | Since P7.9: whether only practice days were used, and the number of the exam or `null`. Older files have neither key |
| `answer`, `reason`, `final`, `made_up`, `problems`, `missing` | As in the report. `answer` can also be `PRACTICE`. `reason` is the sentence that says which check decided. `missing`: each coin with its delisting day, if it has one |
| `checks`, `scores`, `limits` | The checks as in the report, and the three scores and their limits as numbers |
| `hashes`, `engine`, `settings`, `strategy` | Snapshot, DSL, config, margin table and last hash of the registry. `engine` has its version and the hashes of its image and market list. `strategy` has the name and the text |
| `trials` | How many were counted, how many of them came before, since when, and the variances (§2) |
| `days` | For each tested day what the account won or lost, in USDT: at normal and at double fees. A walk-forward that broke off has fewer days, and `double` is `null` if only that run is missing |
| `windows`, `costs` | The tables of the report |
| `trades` | Every trade of the tests at normal fees. `before_costs` - `fees` + `funding` - `impact` + `liquidation` = `profit`, in USDT. `flag` says why the cost stress flagged it. If it was liquidated, `closed` is that moment, the other figures are those of the exit that the engine reported, and `liquidation` is the difference |
| `configurations` | The random ones: values, result, and what each won or lost on each tested day |
| `coins` | First and last candle, and every gap in the four candle files. The gaps are for information. No check uses them |

It is local only, like the report: it holds single prices from the snapshot (Rule D5).

**The page** (P9.3). The third file of a verdict has the same name and `.html`: one page to open in a browser, made from the JSON alone. It needs no server and no network, and its own policy forbids any. It shows the answer and the reason, each check against its limit, the balance with its deepest fall, the windows, whether their picks stayed on top (not for an exam), the result by coin, by long and short and by kind of cost, the attempts, the gaps in the data, the missing coins and all hashes. Made-up data is labelled at the top and in the title. Text from a strategy is escaped, so it can't change the page. An example with made-up prices: [example-report.html](../example-report.html) (download it and open it). To make the page of a verdict again, delete the old one and run `python -m uv run python -m valain.validation.page reports/verdicts/NAME.json`.

**Next to holding the coins** (P9.5). The page and the JSON (key `honest`) also have the result of simply holding the same coins on the tested days, and the risk in the trades. They are for information: the checks above don't use them (practice.md §5). Files from before P9.5 don't have the key, and their page leaves this part out. Since P9.6 the key also holds the largest fall in percent (`worst_fall_share`) and how accounts that start in different months would have done (`survival`), but not for an exam. No other key changed, so `format` stays 2.

**Did the pick stay on top?** (P9.7). Each window picks a winner on its training days. The page compares it with the fixed settings of the verdict on the test days after them, by Sharpe ratio after real costs. For information only: no check uses it, and nothing of it is saved. It comes from `days`, `windows` and `configurations` of the JSON (`src/valain/validation/picks.py`).

- **The place** goes from 0 (behind all) to 1 (ahead of all): the share of the other settings that did worse. A tie counts half. **Example:** the winner has 0.10, the others 0.05, 0.10, 0.20 and -0.10. Two did worse and one is a tie, so its place is 2.5 / 4 = 0.625.
- **Not against itself.** A search draws the same fixed settings first, so the winner is often one of them. That one is left out.
- **Equal trades are a tie.** Both Sharpe ratios are rounded to 9 digits first. Every window begins with the whole wallet, so adding up its account rounds a little differently from a fixed setting that goes through all days.
- **Only windows of 30 days or more**, because Valain gives no Sharpe ratio for fewer (`MIN_DAYS`). With BTC that is 12 of 13 in practice. A window in which a setting has the same result every day has none either. The page says how many were left out. A setting without a trade in these days has a Sharpe ratio of 0, as everywhere in the verdict.
- **The average** of the places: about 0.5 means that picking the winner was no better than picking at random, clearly above 0.5 that it helped on later days. With fewer than 5 windows there is no average.
- **What luck alone gives:** in 95% of the cases 0.5 ± 1.96 × √((m + 2) / (12 × m × n)), for n windows and m other settings. For 12 windows and 30 others that is 0.33 to 0.67. If m differs between the windows, their variances (m + 2) / (12 × m) are added up. It takes the windows as independent, so it is only a rough guide.
- **Limits:** 90 days is short, so single windows jump around. An idea that works with every value lands near 0.5 too, and that is no fault. The fixed settings run through all windows without a fresh start.
- **New coins move the place.** The fixed settings trade a coin from its first day, the pick only after a whole training. If such a coin loses, all fixed settings lose, and the pick gets ahead without any skill; if it earns, the pick falls behind. The luck range doesn't cover that. The page marks these windows with a star. With BTC and SOL they are the first 3 of the 12.
- An exam shows nothing of it, and neither does a file on real data from before P7.9: both can hold exam days. If the test broke off at any point, also during the fixed settings, the page says so and shows no place.

**Limits**
- A verdict on real data takes hours and can't be resumed. After an interruption it starts again, and the runs so far stay in the count.
- A crash of the engine gives no verdict at all, because it says nothing about the strategy. Its runs stay in the count.
- The trial count is only as good as the registry. A second computer or a new clone starts an empty one, and the report then says that it was empty.
- A comment inside `??( ... )` is allowed in the language, but such a strategy can't be judged. It is refused before anything runs.
- The 30 configurations trade a new coin from its first day on, the walk-forward only after its first year of data.
- Whoever fits a rule to the prices of the tested days, without any run, can get past the DSR and the PBO. In a simulation without any skill it worked in 22% of the cases, and in 98% if the range was shaped for it ([second-check.md](second-check.md) §3). The registry can't see it.
- Whoever sees a verdict and changes the idea has used the test days. The trial count makes the next verdict stricter, but only a little (D-024). The practice days, the counted exams and the holdout (L.1) are there for that.
- The count of exams sees only what went through Valain. The files in `data/snapshots/` hold the prices of the exam days, and the saved results of an exam in `reports/verdicts/` hold its trades there. Whoever opens them, or knows these years from elsewhere, has seen them without a trace.
- Python code that calls the engine itself gives each exam its name. Several runs under one name count as one exam. And two exams that start at the same moment can show the same number, though both are counted. Neither can happen through the MCP server.
- An exam can crash before it has shown anything, for example because Docker isn't running. It counts all the same: a rule about which crashes count could be used.

### The first verdict

Written down on 2026-12-23, before anybody saw a result of this strategy on real data. Only the bias checks had run, on the older snapshot with three coins:

- Strategy: [`docs/examples/channel_breakout.dsl`](../examples/channel_breakout.dsl), exactly the example of dsl.md §10. Chosen because it is simple, trades both sides, runs on 1h candles, and is the only 1h example with enough combinations to tune (81) for 30 different configurations.
- Coins: all of the universe that Freqtrade can trade: BTC, SOL and WIF. SXP and AERGO are missing, so the verdict is not final.
- Money: wallet 10,000 USDT, 1,000 USDT per trade, one trade per coin (3).
- Search: 100 epochs per window, seed 1. Only 81 combinations exist, and Freqtrade doesn't repeat one, so it tries about 70 of them per window and 29 or 30 for the PBO.
- Snapshot: `e54bb92606af25c02d7115c5172adf8719054db153a54f94b01b2fb70ae51f06`.
- Market list: `binance-2026-12-23.json`, SHA-256 `192c3f228f49f357d85f639e65443afd0c70e1bd9c2c7d96a95fcd5f57e797d9`. Margin table: SHA-256 `85df37ceebf026a315aa70d419d4df8a3f8785fd788ad89dbe24b3dcf63cfba9`.
- Where: in the project folder that holds the snapshot and `registry/main/`, with the code of this task after its last review.

It runs once, and its result stands whatever it is.

**Result, 2026-12-24: FAIL, not final.** It took 2 hours and 5 minutes.

| Check | Result | Needed for PASS | |
|---|---|---|---|
| Deflated Sharpe Ratio | 0.000027 | 0.95 or more | FAIL |
| Probability of overfitting | 0.400466 | 0.05 or less | FAIL |
| Trades flagged by the cost stress | 0.0000% | 5% or less | ok |
| Bias gates | 14 files passed | every file that ran | ok |
| Nothing went wrong | no problems | no problems | ok |

- 21 windows, 1,835 tested days (2020-12-23 to 2025-12-31), 920 trades. After real costs they lost 3,543.28 USDT (Sharpe ratio per year -0.32), at double fees 5,375.36 USDT.
- 1,520 trials, all of them from this verdict: the registry was empty before. Its last hash was then `fdd9e4a4889ba6bc65ef8606f41b9e4a4e640f1f6d68d6ef876f2b846219d7fc`.
- Not final, because SXP and AERGO traded in these days and are missing (D-026).
- It was exam number 1: it used all days, the exam days of D-033 included.
- What it shows: the whole path works on real data, and picking the value that was best in the last year didn't help in the next 90 days. It says nothing about other strategies, or about the future.
- The full report is in `reports/verdicts/` of the project folder. It isn't in the repo.
- **A trade may be missing in it** (found on 2026-12-25, P3.6). Until then the engine dropped a trade that was open at the end of a training or test window if the last candle missed its rounded price. That takes three things: the trade was opened in an earlier month, the coin's prices had got more decimals since that month, and the last candle opened so close to its lowest or highest price (less than half an old price step) that the rounded price lay outside of it. A wide candle can do that as well as a narrow one. The strategy has no longest holding time, so a trade could be open at each of the 21 window ends, for each coin: at most 63 trades in the tests. **Whether it happened can't be known from the documents and the code.** It takes the prices or a new run. So the numbers above may be off a little, in either direction, and so may the values picked in a training. The bias gates weren't misled: the bug could only make them block a file, and all 14 passed.
- **An exit in it may have happened too late** (found on 2026-12-25, P3.7). This verdict was made before P3.7. Until then an exit whose rounded price lay outside its candle wasn't filled there. The trade ran on, for hours or days, and ended with another result than the rules say. Later trades of that coin can be different then too, because a new one can only open when the old one is over, and so can the values picked in a training. It takes the same three things as above, only at the candle of the exit instead of the last one. One more thing could have happened, because this verdict was made before P3.8 too: the strategy trades both sides, and if a rounded exit fitted its candle but wasn't exactly its open any more, the trade of the other side that belongs there opened later or never. The other mistake that P3.8 repaired, a trade that opened before a take-profit was hit, can't be in it: the strategy has no take-profit. **Whether any of this happened can't be known from the documents and the code** either. The result stands as it is and isn't run again.

## 5. Can it recognise a real edge? (P7.5)

A test that says FAIL to everything would also catch every lucky strategy. So the verdict runs on two made-up coins: one with an edge that is really there, and the same one without it.

### Design

Written down and committed on 2026-12-24, before any run. Code: `tests/fixtures/planted_edge.py`.

| Part | Both coins |
|---|---|
| Prices | Random steps every minute, with a volatility of 3% per day. No other pattern |
| **The planted edge** | Trends, up and down in turn. Each lasts 10 days on average, and its length is random (exponential), so its end can't be foreseen. With the strong edge a trend moves the price by **1.75% per day** on top of the random steps, without one by **0%**. Nothing else differs: same random steps, same volume, same funding |
| Volume | 100 million USDT per day. One hour in six, by chance, has three times the volume of the others. It says nothing about the price |
| Funding | Every 8 hours, 0.01% on average, random. It says nothing about the price |
| Days | 2,200, from 2019-12-24 to 2025-12-31: 365 for the first training and 1,835 tested days in 21 windows, as many as in the first verdict on real data |
| Seed of the prices | 1 |
| Strategy | `docs/examples/channel_breakout.dsl`, unchanged: the one of the first verdict. It follows trends, so this is the edge it is made for. 81 values of `n` |
| Money | Wallet 10,000 USDT, 1,000 USDT per trade at leverage 2, as in the first verdict. One coin instead of three, so one trade at a time |
| Search | As on real data: windows of 365 and 90 days, 100 epochs, seed 1, 30 configurations for the PBO, the same limits |
| Market list and margin table | Made up too, with this one coin: `tests/fixtures/binance_markets.json` (SHA-256 `1842590cf0719ff9019a6f0247fdec52bf3c11b06b270bf8a87d090e2803b3d1`), and one margin rate of 0.4% (SHA-256 `00fc7683ec3d19effe888935d1d9bef56cf6fdd3548ca60ec1e1ee5bedb0ec18`) |
| Registry | `registry/dev/` of the project folder, empty before. First the strong edge, then none, one after the other. So the second one counts the trials of both |
| Snapshots | Strong: `709c3d93642626e74a2b5b832224df30c72d6c2bc4d130ad11dff279790b1bc9`. None: `7bffb4e04704539058899e7228402d2a14e3f543839664182fe364bd68de09fc` |

**What the edge is worth.** The true Sharpe ratio after costs can't be read off the numbers above, because it depends on how much of a trend the strategy catches. `planted_edge.py truth` works it out with a second, much simpler backtest of the strategy, without Freqtrade, on 40 other histories of 2,200 days (seeds 101 to 140), after fees, market impact and mean funding:

| | True Sharpe ratio per year, after costs |
|---|---|
| Strong edge | **4.6** (n = 40 to 100), 4.3 (n = 20). Single histories with n = 60: 3.6 to 6.0 |
| No edge | **-0.2** (-0.3 to -0.1 for all n): only the costs are left |

"Strong" means twice the 2.3 that one idea needs for a DSR of 0.95 (D-024). That goal was set first, and then the 1.75% was chosen to reach it.

**What counts as recognised.** Made-up data never gives a PASS (Rule I2), so the single checks are judged. The edge is recognised if the strong one gets "ok" in all five, and if the one without gets at least one FAIL.

**Expected**, from the same 40 histories and the rules of §4, with 1,520 trials. The second run will count about twice as many, which can only lower its DSR:

| Check | Strong edge | No edge |
|---|---|---|
| DSR | 1.000, **ok** (0.95 or more in 40 of 40) | 0.0001, FAIL (0 of 40) |
| PBO | about 0.5, **FAIL** (0.05 or less in 0 of 40) | FAIL (0.05 or less in 1 of 40). In 23 of 40 fewer than 10 of the 30 configurations earn anything. Then there is no PBO, which also counts as a problem |
| Trades flagged by the cost stress | ok, close to 0% | ok, close to 0% |
| Bias gates | ok | ok |
| Nothing went wrong | ok | ok, or FAIL if there is no PBO |

So we expect that the verdict does **not** recognise this edge, because of the PBO. The strategy earns nearly the same with every `n`, so the best one of a half is nowhere special in the other half. D-027 describes this case: the same skill everywhere. We saw it in the calculation before the first run, and kept the design all the same: the strategy and the kind of edge were chosen for being the natural ones, and changing them now would be shaping the test to its result.

**Rules for the runs.** Each runs once, and its result stands whatever it is. Only a run that crashed for a technical reason is repeated, and that is written down here.

### Result

Both runs were on 2026-12-24, with the code of `9586f9f`, which holds the design above. Each ran once, neither crashed, and nothing was changed in between.

| | Needed | Strong edge | No edge |
|---|---|---|---|
| Deflated Sharpe Ratio | 0.95 or more | 1.000000, ok | 0.000000, **FAIL** |
| Probability of overfitting | 0.05 or less | 0.354468, **FAIL** | Could not be calculated: 0 of 29 configurations earned anything. **FAIL** |
| Trades flagged by the cost stress | 5% or less | 0.0000%, ok | 0.5102%, ok |
| Bias gates | every file that ran | 16 files passed, ok | 18 files passed, ok |
| Nothing went wrong | no problems | no problems, ok | 1 problem (no PBO), **FAIL** |
| *For information:* | | | |
| Trades in the 21 tests | | 375 | 392 |
| Sharpe ratio per year after real costs | | 3.68 | -0.82 |
| Result after real costs, at double fees (USDT) | | 16,259.33, 15,508.91 | -2,835.63, -3,618.98 |
| Trials counted | | 1,520 | 3,040 |
| Time | | 56 minutes | 42 minutes |

Both reports say FAIL and "made-up data", as Rule I2 asks for. The results in USDT are on made-up prices and say nothing about any market. Last hash of `registry/dev/trials.jsonl`: `c71ee290f9d0e7aae3ada918bdc1a10e0963158cbbbe03773d4d62a4b5faa853`. The reports are in `reports/planted/`, local only.

**Answer: no, not this edge.** Without an edge the verdict says FAIL, as it should. With a strong one it also says FAIL, although four of the five checks are ok and the DSR is as high as it can be. The PBO is the only reason.

**Why the PBO fails.** It asks whether the best configuration of one half of the days is above the middle in the other half. Here all 29 configurations earned, and their Sharpe ratios over all tested days differ about as much as on the coin without an edge, where nearly every difference is luck (variance 0.000045 against 0.000043). So the ranking among them is largely chance, and the PBO reports that, correctly. But choosing badly costs nothing here, because every choice is good. The PBO can't tell "nothing to choose, all good" from "nothing to choose, all luck".

**What it means for a PASS.** At realistic strengths an idea will rarely pass unless some of the values it tunes are clearly better than the others. Usually one wants the opposite: an edge that doesn't depend on the exact values. A much stronger edge does help, as the simple backtest shows: with trends of 3.5% per day, a yearly Sharpe ratio of 11.5, the PBO is 0.05 or less in 18 of 40 histories. Nobody should expect such an edge in a real market. The human kept the rule for v0.1 (D-030). Whether a better second check exists is the question of P7.6.

**Checked afterwards.** The simple backtest behind the "true" figures, run on the prices of these two coins, gives a walk-forward Sharpe ratio of 3.69 and -0.92, against 3.68 and -0.82 in Freqtrade.

**With three answers.** These runs are from before D-031. By today's rule the strong edge gets NOT PROVEN, because of the PBO, and the coin without an edge still gets FAIL.

**Limits.** One history per coin, one strategy, one kind of edge. How often the checks are met for weaker and stronger edges was only calculated with the simple backtest (D-030).
