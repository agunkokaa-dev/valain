# Which rule for an exam? (P7.10)

Status: **design**, written and committed on 2026-12-25 before any result. The results (§2), the attempt to beat the leading candidate (§3) and what it all can't see (§4) follow. The verdict rule ([verdict-rule.md](verdict-rule.md)) doesn't change with this study.

**Question.** Ideas are improved on practice days, as often as one likes, and judged in an exam on 2024 and 2025 (D-033). All ideas share the same exam days, so each new exam is another chance for luck. Which rule on the exam days alone tells skill from luck, if each new exam raises the bar?

**Method.** Simulation only: made-up daily results, no Freqtrade, no market data, nothing in a registry. Code: `tests/fixtures/exam_rule.py`, checked by `tests/unit/test_exam_rule.py`.

## 1. Design

### The candidates

All three look at the same thing: the daily results of the 731 exam days after real costs. From them comes the **chance of luck**: how likely so good a Sharpe ratio is if the true one is 0. It is a one-sided test with the formula of the DSR for a single trial (verdict-rule.md §2), so skewness and fat tails are allowed for. The candidates differ only in how small that chance must be at exam number k:

| Candidate | The chance of luck must be at most | Idea |
|---|---|---|
| **Divided** | 5% / k | The one-sided 5% test, divided by the exam number |
| **Spent** | 5% / (k × (k + 1)) | 2.5%, 0.83%, 0.42%, … add up to 5%, however many exams there will ever be |
| **Deflated** | What a DSR of 0.95 with k trials asks for | The formula that we already use, with exams instead of runs |

Practice trials don't count here: they never saw the exam days.

### The cases

**Without skill (criterion a).** 10,000 groups of 20 exams for each case: somebody brings 20 ideas without any skill, one after the other. The ideas have nothing in common, which gives luck the most chances.

| Case | What it is |
|---|---|
| Normal days | Daily results with standard deviation 1 and mean 0 |
| Fat tails | Student's t with 3 degrees of freedom |
| Trades on 1 day in 10 | All other days are exactly 0 |
| Small gains, a larger loss every 20 days | Wins 1 on 95% of the days, loses 19 on the others, plus noise |
| Each day depends on the day before | Correlation 0.3. The formula takes days as independent |
| A hidden big loss, every year or every 5 years on average | Earns with a Sharpe ratio of 3.5 until a loss takes all of it. Nothing is left in the long run (as in second-check.md §1) |

**With skill (criterion b).** True yearly Sharpe ratios of 1, 1.5, 2 and 2.5 after costs, with normal days and with fat tails, 40,000 exams each. How often they pass is worked out for each exam number from 1 to 20. The first case above is the true Sharpe ratio of 0.

**Seeds.** Each group of 20 exams has its own: `exam rule`, the name of the case and the number of the group.

### The criteria

- **(a) Luck.** Of the people who take 20 exams without skill, at most **5%** pass at least one. In each of the 7 cases. 5% is what the limit of the DSR, 0.95, already allows for all attempts together (D-005).
- **(b) Skill.** An idea with a true Sharpe ratio of 2 or 2.5 passes in at least **80%**, at exam number 2, 5 and 10, with normal days and with fat tails: 12 numbers. Number 1 was the first real verdict, so number 2 is the next one.

The estimate itself decides. A candidate is **good enough** if it meets both everywhere. "None is good enough" is a valid result. How often a single exam without skill is passed is reported too, but decides nothing.

**The leading candidate**: for each one, take the share of the 7 cases in which it meets (a) and the share of the 12 numbers in which it meets (b). The smaller of the two counts. If two are equal, the larger one decides, and after that the smaller chance for luck with normal days.

### What we expect

From the normal distribution alone (`expected()` in the script). In each cell: how small the chance of luck must be, the yearly Sharpe ratio that takes, and how often true ratios of 1, 1.5, 2 and 2.5 reach it.

| Exam | divided | spent | deflated |
|---|---|---|---|
| 1 | 5.00%, 1.2: 41%, 68%, 88%, 97% | 2.50%, 1.4: 29%, 56%, 81%, 94% | 5.00%, 1.2: 41%, 68%, 88%, 97% |
| 2 | 2.50%, 1.4: 29%, 56%, 81%, 94% | 0.83%, 1.7: 16%, 39%, 67%, 87% | 1.52%, 1.5: 23%, 48%, 75%, 91% |
| 3 | 1.67%, 1.5: 24%, 50%, 76%, 92% | 0.42%, 1.9: 11%, 30%, 58%, 82% | 0.63%, 1.8: 14%, 35%, 63%, 85% |
| 5 | 1.00%, 1.6: 18%, 42%, 69%, 89% | 0.17%, 2.1: 6%, 21%, 46%, 73% | 0.23%, 2.0: 8%, 24%, 50%, 76% |
| 10 | 0.50%, 1.8: 12%, 32%, 60%, 83% | 0.05%, 2.3: 3%, 12%, 31%, 59% | 0.06%, 2.3: 4%, 14%, 35%, 62% |
| 20 | 0.25%, 2.0: 8%, 25%, 51%, 77% | 0.01%, 2.6: 1%, 6%, 20%, 44% | 0.02%, 2.5: 2%, 8%, 24%, 50% |
| all of 1 to 5, by luck | 11.0% | 4.1% | 7.6% |
| all of 1 to 20, by luck | 16.6% | 4.7% | 8.3% |

- **No candidate will be good enough.** Two years are short. At exam number 5, none of them recognises a true Sharpe ratio of 2 in 80% of the cases.
- **Dividing by the exam number isn't enough** to keep luck at 5% over many exams: 5% + 2.5% + 1.67% + … never stops growing. Only "spent" adds up to 5%, and it pays for that with skill. So it will probably lead.
- **A hidden big loss gets past all of them.** Two thirds of the strategies that lose everything every 5 years show no loss in 731 days, and then they look like a true Sharpe ratio of 3.5.
- **Days that depend on the day before** make results look surer than they are, so all candidates will let through too much.

### Rules for the run

The study runs once, with the code of the commit that holds this design. Candidates, limits, cases, seeds and criteria don't change after that. A run that crashed for a technical reason may be repeated, and is written down here. Before this commit only the time per exam was measured, with a seed of no case, and no result was looked at. Study and attack together get at most 2 hours of computing time.

**The attack.** Then a new subagent who has written none of this tries to beat the leading candidate. It repeats the strongest trick of P7.6, a table read off the prices (second-check.md §3), but fitted on the practice days only, and then tries whatever else it can think of. The leader is **beaten** if ideas without any skill pass exam number 2 clearly more often than the rule says, by whatever way that doesn't look at the exam days. What worked is written down in §3.
