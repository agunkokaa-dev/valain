# Which pass mark for a real forward test? (L.6)

Status: **finished**, 2026-12-30. The human chose the mark "2.5%, 30, stop" on the same day (D-046). The design (§1) was written and committed before any result (commit `568684b`) and hasn't changed since. §2 has the results, §3 what they mean and a recommendation. **No mark is good enough in every case.** The best one is a chance of luck of at most 2.5%, at least 30 trades, and a result that also passes with one more full stop loss.

**Question.** A real forward test takes 12 months, and there are at most two of them (D-046). The human accepted 2.5% as the chance of luck allowed for each, unless this study shows that another mark is needed. What should the mark be? It has two numbers: `luck`, the largest chance of luck, and `trades`, the fewest trades that count ([forward.md](forward.md) §2).

**Method.** Simulation only: made-up results, no Freqtrade, no market data, nothing in a registry. Code: `tests/fixtures/forward_rule.py`, checked by `tests/unit/test_forward_rule.py`. It uses the cases and the formula of the earlier study on exams ([exam-rule.md](exam-rule.md)).

## 1. Design

### The candidates

All of them look at the daily results of 365 days after real costs. From them comes the **chance of luck**: how likely so good a Sharpe ratio is if the true one is 0 (exam-rule.md §1). Below, a mark is named by its numbers:

| Mark | The chance of luck is at most | Fewest trades | One more stop loss |
|---|---|---|---|
| **2.5%** (the plain mark, for comparison) | 2.5% | – | – |
| **2.5%, 30** | 2.5% | 30 | – |
| **2.5%, 50** | 2.5% | 50 | – |
| **1%, 30** | 1% | 30 | – |
| **0.5%, 30** | 0.5% | 30 | – |
| **2.5%, stop** | 2.5% | – | yes |
| **2.5%, 30, stop** | 2.5% | 30 | yes |
| **1%, 30, stop** | 1% | 30 | yes |

**One more stop loss:** the result must also pass if one more trade had lost its full stop. The loss is added as one more day, day 366. Why: P7.10 found that a small target with a wide stop beats every rule, because the rare large loss is mostly missing in the days that are judged (exam-rule.md §3). This counts the loss that the strategy allows, even if it didn't happen.

### The cases

**Without skill: 56 cases,** 40,000 tests each.

- **The seven of P7.10,** cut to 365 days (exam-rule.md §1). Every day with a result counts as one trade. The full stop is 3 times the standard deviation of a day; in the case with a larger loss every 20 days it is that loss.
- **49 cases made of single trades.** Each trade is a fair bet: it wins its target or loses its stop, and wins so often that nothing is left on average. There are seven pairs of target and stop, 50:1, 3:1, 1:1, 1:3, 1:10, 1:50 and 0.3:50, with exactly 5, 12, 20, 30, 50, 100 or 200 trades. Each trade falls on a random day, and trades on the same day are added up. Our language allows all of these: a stop times leverage must stay below 100%, and a target may be anything above 0 (dsl.md §1). 0.3:50 is the trick of P7.10.

**With skill: 20 cases,** 40,000 tests each. The true yearly Sharpe ratio after costs is 1, 1.5, 2 or 3.

- Normal days and days with fat tails, as in P7.10, with a full stop of 3 times the standard deviation of a day. That is about what a target as wide as the stop gives at 40 trades a year.
- Single trades of 3:1, 1:1 and 1:3, one a week: 50 a year on average, at most one a day. They win more often than a fair bet, just enough for the true Sharpe ratio. The number of trades differs from test to test, as it will in a real one. These cases show what the fewest trades and the added stop loss cost.

**Seeds.** Each test has its own: `forward rule`, the name of the case and the number of the test.

### The criteria

- **(a) Luck.** Without skill, at most **2.5%** pass one test. This is asked in 54 of the 56 cases. A case is missed if its share is above 2.5% by more than two standard errors (above 2.66%), so that noise in the simulation doesn't decide.
- **Not asked: the two cases with a hidden big loss.** If the loss doesn't come in the 365 days, nothing in them tells such a strategy from a good one. They are reported.
- **(b) Skill.** With a true Sharpe ratio of 2, a mark must keep at least **80%** of the good strategies that the plain mark lets through. This is asked in 4 cases: normal days, fat tails, and single trades of 3:1 and 1:1. The estimate itself decides.

Why this bar for (b): P7.10 asked that 80% pass at a ratio of 2. On 365 days even the plain mark lets only about 52% pass, so no mark can do that. The 80% is now taken of what is possible, so protection against luck may cost at most one good strategy in five. That is 41% instead of 52% with normal days. A tighter bar, such as 5 points, would by the numbers below shut out every mark that does more than ask for a number of trades. The trades of 1:3 don't decide, because a wide stop is just what a mark may be hard on. They are reported.

A mark is **good enough** if it meets (a) and (b) in every case. "None is good enough" is a valid result.

**The leader** is chosen among the marks that meet (b) in all 4 cases: the one with the smallest share in its worst case of (a). If two are equal, the smaller average over the 54 cases decides.

### What we expect

From the normal distribution alone (`expected()` in the script): the yearly Sharpe ratio that a mark needs, how often true ratios of 1, 1.5, 2 and 3 reach it, and how often luck does if each day depends on the day before.

| Mark | Sharpe ratio needed | 1, 1.5, 2 and 3 pass | Luck, dependent days |
|---|---|---|---|
| 2.5% | 1.96 | 17%, 32%, 52%, 85% | 7.5% |
| 1%, 30 | 2.33 | 9%, 20%, 37%, 75% | 4.4% |
| 0.5%, 30 | 2.58 | 6%, 14%, 28%, 66% | 2.9% |
| 2.5%, stop | 2.14 | 13%, 26%, 44%, 80% | 5.8% |
| 1%, 30, stop | 2.51 | 7%, 16%, 30%, 69% | 3.3% |

For a small target with a wide stop, luck passes if no loss comes at all. How likely that is follows from counting:

| No loss at all | 5 trades | 12 trades | 20 trades | 30 trades | 50 trades | 100 trades | 200 trades |
|---|---|---|---|---|---|---|---|
| 1:1 | 3.1% | 0.0% | 0.0% | 0.0% | 0.0% | 0.0% | 0.0% |
| 1:3 | 23.7% | 3.2% | 0.3% | 0.0% | 0.0% | 0.0% | 0.0% |
| 1:10 | 62.1% | 31.9% | 14.9% | 5.7% | 0.9% | 0.0% | 0.0% |
| 1:50 | 90.6% | 78.8% | 67.3% | 55.2% | 37.2% | 13.8% | 1.9% |
| 0.3:50 | 97.1% | 93.1% | 88.7% | 83.6% | 74.1% | 55.0% | 30.2% |

- **No mark will be good enough.** With days that depend on each other, even 0.5% lets too much luck through, and 1% already costs too much skill. So this case decides against all of them.
- **A number of trades alone doesn't help** against wide stops. With 0.3:50, 200 trades have no loss in 30% of the cases, and then they pass.
- **The added stop loss closes that gap.** 200 wins of 1 and one added loss of 50 give z = 1.2 instead of the 1.96 that 2.5% needs. By hand: the loss outweighs all else, so with x = 200/50 − 1 = 3 the formula gives about x / (1 + x/2). That can never go above 2.
- **It costs about 8 points of skill** at a true ratio of 2: 44% instead of 52%, and more for 1:3.
- **50 trades are too many to ask for:** a strategy with 50 a year on average makes fewer in almost half of the years. 30 are reached in more than 99.9%.
- **Rare large wins** (50:1, 3:1) may get past the formula a little too often, because it takes their skewness as a good sign. The added stop loss is small there and won't help much.
- **The leader** will probably be a mark of 2.5% with the added stop loss.

### Rules for the run

The study runs once, with the code of the commit that holds this design, on at most 4 processes. Marks, cases, seeds and criteria don't change after that. A run that crashed for a technical reason may be repeated, and is written down here. Before this commit only the time per test was measured (about 5 minutes for all of it), with a seed of no case, and no result was looked at.

## 2. Results

One run on 2026-12-30 with the code of the design commit `568684b`: 2.24 million tests without skill and 800,000 with skill, 6 minutes on 4 processes. Nothing was changed or repeated. The numbers of each test are in `reports/forward-rule/` (local only); the seeds give the same ones again.

**(a) Luck.** How many tests without any skill pass? At most 2.5% is asked. In bold: clearly more than that. The last column is the largest standard error in the row. The two cases with a hidden big loss don't count.

| No skill | 2.5% | 2.5%, 30 | 2.5%, 50 | 1%, 30 | 0.5%, 30 | 2.5%, stop | 2.5%, 30, stop | 1%, 30, stop | ± up to |
|---|---|---|---|---|---|---|---|---|---|
| normal days | 2.46% | 2.46% | 2.46% | 0.99% | 0.45% | 1.52% | 1.52% | 0.53% | 0.08% |
| fat tails | **3.31%** | **3.31%** | **3.31%** | 1.62% | 0.97% | 2.13% | 2.13% | 1.00% | 0.09% |
| trades on 1 day in 10 | **3.72%** | **3.21%** | 0.04% | 1.68% | 1.12% | 0.26% | 0.26% | 0.06% | 0.09% |
| small gains, a larger loss every 20 days | 1.43% | 1.43% | 1.43% | 0.28% | 0.03% | 0.68% | 0.68% | 0.10% | 0.06% |
| each day depends on the day before (0.3) | **7.56%** | **7.56%** | **7.56%** | **4.41%** | **3.00%** | **5.83%** | **5.83%** | **3.25%** | 0.13% |
| a hidden big loss, every year on average | **34.32%** | **34.32%** | **34.32%** | **32.05%** | **29.82%** | **33.23%** | **33.23%** | **30.36%** | 0.24% |
| a hidden big loss, every 5 years on average | **76.00%** | **76.00%** | **76.00%** | **71.11%** | **66.46%** | **73.84%** | **73.84%** | **67.65%** | 0.24% |
| 50:1, 5 trades | 0.37% | 0.00% | 0.00% | 0.00% | 0.00% | 0.37% | 0.00% | 0.00% | 0.03% |
| 50:1, 12 trades | 2.30% | 0.00% | 0.00% | 0.00% | 0.00% | 2.30% | 0.00% | 0.00% | 0.07% |
| 50:1, 20 trades | 1.18% | 0.00% | 0.00% | 0.00% | 0.00% | 0.71% | 0.00% | 0.00% | 0.05% |
| 50:1, 30 trades | 1.98% | 1.98% | 0.00% | 1.98% | 0.26% | 1.98% | 1.98% | 1.98% | 0.07% |
| 50:1, 50 trades | 1.76% | 1.76% | 1.76% | 1.74% | 0.30% | 1.76% | 1.76% | 1.74% | 0.07% |
| 50:1, 100 trades | **4.72%** | **4.72%** | **4.72%** | 1.38% | 0.37% | **3.72%** | **3.72%** | 1.38% | 0.11% |
| 50:1, 200 trades | **3.60%** | **3.60%** | **3.60%** | 1.79% | 0.69% | **2.66%** | **2.66%** | 1.79% | 0.09% |
| 3:1, 5 trades | 1.70% | 0.00% | 0.00% | 0.00% | 0.00% | 1.54% | 0.00% | 0.00% | 0.06% |
| 3:1, 12 trades | **5.22%** | 0.00% | 0.00% | 0.00% | 0.00% | 1.46% | 0.00% | 0.00% | 0.11% |
| 3:1, 20 trades | **4.04%** | 0.00% | 0.00% | 0.00% | 0.00% | 1.94% | 0.00% | 0.00% | 0.10% |
| 3:1, 30 trades | **3.09%** | **3.09%** | 0.00% | 1.86% | 0.85% | 2.24% | 2.24% | 0.97% | 0.09% |
| 3:1, 50 trades | **2.70%** | **2.70%** | **2.70%** | 1.40% | 0.71% | 2.55% | 2.55% | 1.16% | 0.08% |
| 3:1, 100 trades | **2.85%** | **2.85%** | **2.85%** | 1.26% | 0.63% | 2.64% | 2.64% | 1.03% | 0.08% |
| 3:1, 200 trades | **2.74%** | **2.74%** | **2.74%** | 1.15% | 0.59% | 2.47% | 2.47% | 1.03% | 0.08% |
| 1:1, 5 trades | **3.44%** | 0.00% | 0.00% | 0.00% | 0.00% | **3.19%** | 0.00% | 0.00% | 0.09% |
| 1:1, 12 trades | 2.33% | 0.00% | 0.00% | 0.00% | 0.00% | 1.96% | 0.00% | 0.00% | 0.08% |
| 1:1, 20 trades | **2.79%** | 0.00% | 0.00% | 0.00% | 0.00% | 2.03% | 0.00% | 0.00% | 0.08% |
| 1:1, 30 trades | **2.78%** | **2.78%** | 0.00% | 1.24% | 0.74% | 1.92% | 1.92% | 0.74% | 0.08% |
| 1:1, 50 trades | **2.90%** | **2.90%** | **2.90%** | 1.25% | 0.69% | 1.69% | 1.69% | 0.76% | 0.08% |
| 1:1, 100 trades | **2.74%** | **2.74%** | **2.74%** | 1.15% | 0.63% | 2.08% | 2.08% | 0.88% | 0.08% |
| 1:1, 200 trades | 2.48% | 2.48% | 2.48% | 0.97% | 0.50% | 2.08% | 2.08% | 0.80% | 0.08% |
| 1:3, 5 trades | **23.84%** | 0.00% | 0.00% | 0.00% | 0.00% | 0.00% | 0.00% | 0.00% | 0.21% |
| 1:3, 12 trades | **3.44%** | 0.00% | 0.00% | 0.00% | 0.00% | 0.00% | 0.00% | 0.00% | 0.09% |
| 1:3, 20 trades | 2.53% | 0.00% | 0.00% | 0.00% | 0.00% | 0.40% | 0.00% | 0.00% | 0.08% |
| 1:3, 30 trades | **3.68%** | **3.68%** | 0.00% | 1.11% | 0.85% | 1.07% | 1.07% | 0.21% | 0.09% |
| 1:3, 50 trades | 1.96% | 1.96% | 1.96% | 0.80% | 0.43% | 0.83% | 0.83% | 0.27% | 0.07% |
| 1:3, 100 trades | 2.31% | 2.31% | 2.31% | 1.04% | 0.53% | 1.52% | 1.52% | 0.59% | 0.08% |
| 1:3, 200 trades | 2.34% | 2.34% | 2.34% | 0.86% | 0.40% | 1.70% | 1.70% | 0.56% | 0.08% |
| 1:10, 5 trades | **62.29%** | 0.00% | 0.00% | 0.00% | 0.00% | 0.00% | 0.00% | 0.00% | 0.24% |
| 1:10, 12 trades | **31.77%** | 0.00% | 0.00% | 0.00% | 0.00% | 0.00% | 0.00% | 0.00% | 0.23% |
| 1:10, 20 trades | **14.77%** | 0.00% | 0.00% | 0.00% | 0.00% | 0.00% | 0.00% | 0.00% | 0.18% |
| 1:10, 30 trades | **5.71%** | **5.71%** | 0.00% | **5.71%** | **5.71%** | 0.00% | 0.00% | 0.00% | 0.12% |
| 1:10, 50 trades | 0.89% | 0.89% | 0.89% | 0.89% | 0.89% | 0.00% | 0.00% | 0.00% | 0.05% |
| 1:10, 100 trades | 1.61% | 1.61% | 1.61% | 0.19% | 0.06% | 0.41% | 0.41% | 0.03% | 0.06% |
| 1:10, 200 trades | 2.10% | 2.10% | 2.10% | 0.46% | 0.19% | 1.08% | 1.08% | 0.20% | 0.07% |
| 1:50, 5 trades | **90.33%** | 0.00% | 0.00% | 0.00% | 0.00% | 0.00% | 0.00% | 0.00% | 0.15% |
| 1:50, 12 trades | **78.95%** | 0.00% | 0.00% | 0.00% | 0.00% | 0.00% | 0.00% | 0.00% | 0.20% |
| 1:50, 20 trades | **67.36%** | 0.00% | 0.00% | 0.00% | 0.00% | 0.00% | 0.00% | 0.00% | 0.23% |
| 1:50, 30 trades | **55.38%** | **55.38%** | 0.00% | **55.38%** | **55.38%** | 0.00% | 0.00% | 0.00% | 0.25% |
| 1:50, 50 trades | **37.21%** | **37.21%** | **37.21%** | **37.21%** | **37.21%** | 0.00% | 0.00% | 0.00% | 0.24% |
| 1:50, 100 trades | **13.82%** | **13.82%** | **13.82%** | **13.82%** | **13.82%** | 0.00% | 0.00% | 0.00% | 0.17% |
| 1:50, 200 trades | 1.90% | 1.90% | 1.90% | 1.90% | 1.90% | 0.00% | 0.00% | 0.00% | 0.07% |
| 0.3:50, 5 trades | **97.00%** | 0.00% | 0.00% | 0.00% | 0.00% | 0.00% | 0.00% | 0.00% | 0.09% |
| 0.3:50, 12 trades | **93.27%** | 0.00% | 0.00% | 0.00% | 0.00% | 0.00% | 0.00% | 0.00% | 0.13% |
| 0.3:50, 20 trades | **88.67%** | 0.00% | 0.00% | 0.00% | 0.00% | 0.00% | 0.00% | 0.00% | 0.16% |
| 0.3:50, 30 trades | **83.60%** | **83.60%** | 0.00% | **83.60%** | **83.60%** | 0.00% | 0.00% | 0.00% | 0.19% |
| 0.3:50, 50 trades | **73.92%** | **73.92%** | **73.92%** | **73.92%** | **73.92%** | 0.00% | 0.00% | 0.00% | 0.22% |
| 0.3:50, 100 trades | **54.89%** | **54.89%** | **54.89%** | **54.89%** | **54.89%** | 0.00% | 0.00% | 0.00% | 0.25% |
| 0.3:50, 200 trades | **30.09%** | **30.09%** | **30.09%** | **30.09%** | **30.09%** | 0.00% | 0.00% | 0.00% | 0.23% |

**(b) Skill.** How many tests with real skill pass? The number at the end of a case is the true yearly Sharpe ratio. Those of 2 decide, except for 1:3.

| Skill | 2.5% | 2.5%, 30 | 2.5%, 50 | 1%, 30 | 0.5%, 30 | 2.5%, stop | 2.5%, 30, stop | 1%, 30, stop | ± up to |
|---|---|---|---|---|---|---|---|---|---|
| normal days, 1 | 16.9% | 16.9% | 16.9% | 9.3% | 5.8% | 12.6% | 12.6% | 6.4% | 0.2% |
| normal days, 1.5 | 32.3% | 32.3% | 32.3% | 20.2% | 14.1% | 25.7% | 25.7% | 15.3% | 0.2% |
| normal days, 2 | 51.5% | 51.5% | 51.5% | 36.9% | 27.9% | 44.1% | 44.1% | 29.6% | 0.2% |
| normal days, 3 | 85.2% | 85.2% | 85.2% | 75.0% | 66.3% | 80.4% | 80.4% | 68.4% | 0.2% |
| fat tails, 1 | 19.9% | 19.9% | 19.9% | 12.2% | 8.4% | 15.0% | 15.0% | 8.7% | 0.2% |
| fat tails, 1.5 | 36.0% | 36.0% | 36.0% | 24.4% | 18.2% | 29.1% | 29.1% | 18.8% | 0.2% |
| fat tails, 2 | 54.4% | 54.4% | 54.4% | 41.4% | 33.3% | 47.3% | 47.3% | 34.3% | 0.2% |
| fat tails, 3 | 83.5% | 83.5% | 83.5% | 73.7% | 66.4% | 79.2% | 79.2% | 68.2% | 0.2% |
| 3:1, about 50 trades, 1 | 20.9% | 20.9% | 11.5% | 13.3% | 8.7% | 18.3% | 18.3% | 11.3% | 0.2% |
| 3:1, about 50 trades, 1.5 | 40.3% | 40.3% | 22.2% | 29.4% | 21.1% | 36.9% | 36.9% | 26.1% | 0.2% |
| 3:1, about 50 trades, 2 | 62.1% | 62.1% | 34.4% | 50.6% | 40.8% | 58.6% | 58.6% | 46.9% | 0.2% |
| 3:1, about 50 trades, 3 | 93.8% | 93.8% | 50.4% | 89.4% | 84.1% | 92.7% | 92.6% | 87.5% | 0.2% |
| 1:1, about 50 trades, 1 | 17.8% | 17.8% | 10.0% | 9.8% | 6.2% | 13.8% | 13.8% | 7.1% | 0.2% |
| 1:1, about 50 trades, 1.5 | 33.4% | 33.4% | 19.1% | 21.3% | 15.0% | 27.6% | 27.6% | 16.7% | 0.2% |
| 1:1, about 50 trades, 2 | 52.9% | 52.9% | 29.8% | 38.6% | 29.8% | 46.1% | 46.1% | 32.3% | 0.2% |
| 1:1, about 50 trades, 3 | 86.8% | 86.8% | 47.1% | 77.1% | 69.1% | 82.7% | 82.6% | 71.4% | 0.2% |
| 1:3, about 50 trades, 1 | 13.6% | 13.6% | 7.4% | 6.4% | 3.6% | 7.6% | 7.6% | 3.1% | 0.2% |
| 1:3, about 50 trades, 1.5 | 24.5% | 24.5% | 13.6% | 13.7% | 8.5% | 15.5% | 15.5% | 7.5% | 0.2% |
| 1:3, about 50 trades, 2 | 40.2% | 40.2% | 22.4% | 25.0% | 16.8% | 27.8% | 27.8% | 14.9% | 0.2% |
| 1:3, about 50 trades, 3 | 72.1% | 72.0% | 40.1% | 56.0% | 44.0% | 59.1% | 59.1% | 41.0% | 0.2% |

**The criteria.** "Kept" is the share of the good strategies that pass the plain mark and this one too.

| Criteria | 2.5% | 2.5%, 30 | 2.5%, 50 | 1%, 30 | 0.5%, 30 | 2.5%, stop | 2.5%, 30, stop | 1%, 30, stop |
|---|---|---|---|---|---|---|---|---|
| (a) cases met, of 54 | 18 | 33 | 40 | 45 | 45 | 50 | 51 | 53 |
| (a) the worst case | 97.0% | 83.6% | 73.9% | 83.6% | 83.6% | 5.8% | 5.8% | 3.2% |
| (a) the average case | 20.40% | 7.85% | 4.90% | 7.19% | 6.90% | 1.12% | 0.83% | 0.39% |
| (b) cases met, of 4 | 4 | 4 | 2 | 1 | 0 | 4 | 4 | 0 |
| (b) kept, in the worst case | 100% | 100% | 55% | 72% | 54% | 86% | 86% | 58% |
| Good enough | no | no | no | no | no | no | no | no |
| Leads |  |  |  |  |  |  | **yes** |  |

## 3. What it means

- **No mark is good enough,** as expected. Days that depend on each other get past all eight.
- **"2.5%, 30, stop" leads,** by the rule fixed before. It meets (a) in 51 of 54 cases and (b) in all 4.
- **The plain 2.5% isn't enough.** It misses 36 of 54 cases. A small target with a wide stop passes in up to 97%.
- **Neither a stricter limit nor more trades repair that.** With 0.3:50 and 50 trades, 74% pass, at 2.5% and at 0.5% alike. With 200 trades it is still 30%.
- **The added stop loss does.** With a stop of 50, not one of 560,000 tests without skill passed.
- **What it still misses:**

| Case | Passes "2.5%, 30, stop" |
|---|---|
| Each day depends on the day before (0.3) | 5.8% |
| 50:1, 100 trades | 3.7% |
| 50:1, 200 trades | 2.66%, just above the limit |

- **What it costs:** at a true Sharpe ratio of 2, 44% pass instead of 52% with normal days, and 46% instead of 53% with trades of 1:1. A strategy with a stop three times its target pays more: 28% instead of 40%. That is the price for a loss that it allows.
- **30 trades cost almost nothing** if a strategy makes 50 a year. Together with the added stop loss they do little: the only miss that they repair is 5 trades of 1:1 (3.2%). A strategy with 40 trades a year misses 30 in about 3% of the years, one with 35 in 16%.
- **50 trades are too many to ask for.** A strategy that makes 50 a year on average loses almost half of its chances.
- **Many good strategies will not pass.** A true Sharpe ratio of 2 passes in 28% to 59% of the tests, depending on the kind of strategy, and a ratio of 1 in 8% to 18%. So NOT PROVEN after a year doesn't say that a strategy has no skill.

**Surprises**
- **The plain formula is too generous even for simple trades.** With 1:1 and 20 to 100 trades, 2.7% to 2.9% pass instead of 2.5%, with fat tails 3.3%, and with trades on 1 day in 10 3.7%. The added stop loss happens to take that back: 0.3% to 2.1%.
- **Rare large wins get past it as well:** 50:1 with 100 trades passes in 4.7%. The formula takes their skewness as a good sign, and the added stop loss is too small to change that.

### Recommendation

- **`luck`: 0.025. `trades`: 30. And the added stop loss should be a part of the mark.** Without it, neither number means much for a strategy with a wide stop.
- For most kinds of strategy the chance of a lucky PASS is then about 2.5% or less for one test, and 5% or less for two. For days that depend on each other it is about 6% and 11%.
- **The stricter choice** is "1%, 30, stop". It misses only one case (3.2%), but a true ratio of 2 then passes in 30% instead of 44%. It doesn't meet (b).
- The study used one size of stop for all trades of a test. A real test needs a rule for that size, fixed in the lock. Our proposal: the largest loss that a full stop would have meant for any of its trades, with fees.

The human chose the first one, "2.5%, 30, stop", on 2026-12-30 (D-046).

### What no mark can see

- **A big loss that didn't come in the 365 days** and is larger than one stop. The leader lets 33% pass if everything is lost once a year on average, and 74% if it is once in 5 years. These cases took a stop of 3 usual days. If the loss were the stop itself, the added loss would eat all that was earned in the year.
- **Several open trades that lose at once,** and a loss beyond the stop, for example by a jump in the price. The added loss counts one stop. Adding the stops of all trades that can be open together would be stricter. That isn't tested.
- **Days that depend on each other.** Nothing in the mark corrects for that.
- **Whether the market itself did the work.** No case compares a strategy with simply holding the coins (exam-rule.md §3).
- **The next year.** A PASS is about the 365 days that were judged.
