# Which pass mark for a real forward test? (L.6)

Status: **designed**, 2026-12-30. The design (§1) is committed before any result.

**Question.** A real forward test takes 12 months, and there are at most two of them (D-044). The human accepted 2.5% as the chance of luck allowed for each, unless this study shows that another mark is needed. What should the mark be? It has two numbers: `luck`, the largest chance of luck, and `trades`, the fewest trades that count ([forward.md](forward.md) §2).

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
