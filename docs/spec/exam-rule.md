# Which rule for an exam? (P7.10)

Status: **finished**, 2026-12-25. The design (§1) was written and committed before any result (commit `2d2960b`) and hasn't changed since. §2 has the results, §3 the attempt to beat the leading candidate, §4 what no rule on the exam days can see. **None of the three candidates is good enough.** So the human accepted no rule: no exam is taken for now, and only days that nobody has seen can make a result final (D-034). The verdict rule ([verdict-rule.md](verdict-rule.md)) doesn't change with this study.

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

## 2. Results

One run on 2026-12-25 with the code of the design commit `2d2960b`: 1.4 million exams without skill, 320,000 with skill, 5 minutes on 6 processes. Nothing was changed or repeated. The numbers of each exam are in `reports/exam-rule/` (local only); the seeds give the same ones again.

**(a) Luck.** Of the people who take 20 exams without any skill, how many pass at least one? At most 5% is good enough (in bold). Of plain luck alone, the formula expected 16.6%, 4.7% and 8.3%.

| Without skill | Divided | Spent | Deflated |
|---|---|---|---|
| Normal days | 16.7% ± 0.4% | **4.3%** ± 0.2% | 8.2% ± 0.3% |
| Fat tails | 22.0% ± 0.4% | 7.2% ± 0.3% | 11.1% ± 0.3% |
| Trades on 1 day in 10 | 22.4% ± 0.4% | 7.2% ± 0.3% | 11.4% ± 0.3% |
| Small gains, a larger loss every 20 days | 10.9% ± 0.3% | **2.4%** ± 0.2% | 5.7% ± 0.2% |
| Each day depends on the day before (0.3) | 53.3% ± 0.5% | 23.9% ± 0.4% | 30.9% ± 0.5% |
| A hidden big loss, every year on average | 94.2% ± 0.2% | 93.4% ± 0.2% | 93.6% ± 0.2% |
| A hidden big loss, every 5 years on average | 100.0% | 100.0% | 100.0% |

**(b) Skill.** How often does an idea with real skill pass one exam? At least 80% is good enough (in bold). Exam number 2 is the next one. The estimates are uncertain by up to 0.3 points.

| True Sharpe ratio | Exam | Divided | Spent | Deflated |
|---|---|---|---|---|
| 1, normal days | 2 | 29.3% | 16.4% | 22.7% |
| | 5 | 18.2% | 6.5% | 7.7% |
| | 10 | 12.4% | 2.8% | 3.5% |
| 1.5, normal days | 2 | 56.8% | 39.7% | 48.7% |
| | 5 | 42.2% | 20.8% | 23.7% |
| | 10 | 32.8% | 11.7% | 13.7% |
| 2, normal days | 2 | **81.1%** | 66.9% | 75.0% |
| | 5 | 69.4% | 45.6% | 49.5% |
| | 10 | 60.0% | 30.9% | 34.5% |
| 2.5, normal days | 2 | **94.3%** | **87.2%** | **91.5%** |
| | 5 | **88.5%** | 72.7% | 75.7% |
| | 10 | **82.9%** | 58.5% | 62.2% |
| 2, fat tails | 2 | **80.1%** | 67.8% | 74.7% |
| | 5 | 69.9% | 48.8% | 52.4% |
| | 10 | 61.6% | 36.1% | 39.3% |
| 2.5, fat tails | 2 | **92.2%** | **85.0%** | **89.3%** |
| | 5 | **86.2%** | 71.2% | 74.1% |
| | 10 | **80.8%** | 59.5% | 62.6% |

Ratios of 1 and 1.5 with fat tails pass a little more often than with normal days (at most 5 points).

| Criteria met | Divided | Spent | Deflated |
|---|---|---|---|
| (a) luck, of 7 cases | 0 | 2 | 0 |
| (b) skill, of 12 numbers | 8 | 2 | 2 |
| The smaller share | 0% | **17%** | 0% |

**What this says**
- **None of the three is good enough.** Two years of daily results are too short to keep luck out over many exams and to recognise a good idea at the same time.
- **"Spent" leads,** by the rule fixed before. It is the only one that keeps luck below 5% over 20 exams with normal days, but it misses that limit in 5 of the 7 cases. The price: an idea with a true Sharpe ratio of 2 passes exam number 2 in 67% of the cases, and number 10 in 31%.
- **No rule can meet both criteria on 731 days,** not only these three. An idea with a true ratio of 2 passes in 80% of the cases only if the chance of luck may be as high as 2.3%. A bar that rises with each exam would then have to stay at 2.3% or more up to exam number 10, and over ten exams luck passes at least one in 21%. (From the normal distribution, with days that don't depend on each other.) So something has to give: accept that good ideas fail more often, take fewer exams, or judge more days. With "spent", a true ratio of 2 would reach 86% at exam number 2 with 3 years of exam days, and 88% at number 10 with 5 years.
- **Each exam costs something for all later ideas.** After ten exams, two of three ideas with a true ratio of 2 are turned away. So the number of exams is the thing to save.
- **With fat tails or few trades the formula is too generous.** Far out in the tail it says 0.83% where 1.2% or 1.3% pass, and 0.17% where 0.3% or 0.4% do.
- **Days that depend on each other fool all three,** as expected. Strategies that hold their trades over midnight aren't such a case by themselves: their daily results still follow the price, day by day.
- **A hidden big loss gets past every rule** that looks at 731 days without the loss in them.

## 3. The attack

A new subagent who had written none of this tried to beat "spent", with a table fitted on the practice days and with ideas of its own. Its scripts and their results are in `tests/fixtures/exam_rule_attacks/`. Everything ran on made-up prices. Where nothing else is said, they give no idea an edge, and the results are after costs.

**"Spent" is beaten, and so are the other two.** Exam number 2 should let luck through in 0.83% of the cases:

| Idea | Passes exam number 2 under "spent" | Beaten? |
|---|---|---|
| A table read off the **practice days**, 54 / 144 / 300 groups of hours (`b1`) | 0.22% / 0.08% / 0.05% | No |
| The same table read off the exam days, to check the test itself | 100% | It has seen the answers |
| **Few small wins:** buy a fall, take 0.3%, stop at 50%, about 5 trades in two years (`b3`) | **24.7% ± 1.4%** | **Yes** |
| 20 such ideas in a row: at least one passes (`b7`; 5% allowed) | **46.5% ± 1.6%** | **Yes** |
| Buy once and hold, when the market has no drift (`b6`) | 0.28% | No |
| Sell once and hold, when the market has no drift (`b6`) | 1.5% ± 0.1%; 1.0% ± 0.1% if opened anew every 90 days, as a verdict does | Yes, by a little |
| Stop for good as soon as the result would pass (`b6`; the DSL can't write that) | 15.7% ± 0.4% | Only outside our language |

Three more got through, but they show another weakness than luck:

| Idea | Passes exam number 2 under "spent" | Why it isn't luck |
|---|---|---|
| The best of the 30 configurations that an earlier exam's report shows, or its mirror (`b5`) | 0.4% to 3.2% | It has seen results of the exam days |
| Buy once and hold, when the market itself has a true Sharpe ratio of 1 (`b6`) | 4.5% | The market really rises, but the idea adds nothing |
| Go the way in which the practice days went, when each market has a lasting drift (`b6`) | 10.0% | The same |

- **The trick that beat every other check now fails.** A table that is fitted on other days than those that judge it earns nothing there: before costs -0.010 to +0.012 per USDT of stake, ± 0.011. That is what the split into practice and exam is for.
- **Few trades are the weak spot.** Two equal wins give a "chance of luck" of 0.24%, and four give 0.003%, although a coin does that one time in 4 and 16. A small target with a wide stop nearly always wins, and with a handful of trades the rare large loss is mostly missing. The study didn't show this, because even its rarest case has about 73 days with trades. A calculation by hand says the same: five trades of a fair bet that wins 2% or loses 20% are all won in (20/22)⁵ = 62% of the cases, and then they pass.
- **A minimum number of trades isn't enough.** The trick still passed in 6.7% of the cases with 61 trades on average (`b3`). With a target of 1% and a stop of 50%, 80 trades pass in 17% and 150 in 3.6% (`b2`). The wider the stop, the more trades it takes.
- **The other checks stop the plain version, but not a patient attacker.** Of 3,600 settings of the plain idea none passed the DSR on the practice days (`b4b`). With up to 50 hours looked up in the practice prices in its rules as well, the idea satisfied the gate, the DSR, the PBO and "spent" in 16.1% ± 1.8% of the cases in which it was handed in (`b4`). Freqtrade and the cost stress weren't part of that.
- **An exam's report helps the next exam.** Its JSON file holds the daily results of 30 configurations on the exam days. Knowing only whether the first exam earned or lost money didn't help.
- **"Earned money" isn't "better than holding the coin".** No check compares an idea with the market.

Study and attack together took about 27 minutes on the clock, with 4 to 6 processes at once. Added up over the processes, that is roughly 2 hours.

## 4. What no rule on the exam days can see

- **Somebody who saw the exam days elsewhere:** in a chart, in another tool, in another clone of this project, or in the report of an earlier exam. Then the exam days are practice days, and the answer is worth nothing.
- **An AI model that was trained on those years.** It may know how the coins moved in 2024 and 2025, and nobody can check what it knows. The agents that propose ideas here are such models.
- **A big loss that didn't happen in those two years.** Two thirds of the ideas that lose everything every 5 years pass exam number 2, under each of the rules.
- **Days that depend on each other** make every rule here too generous.
- **Exams that weren't counted:** those taken in another project folder.

Only days that nobody has seen help against the first two: the holdout, as far as it is still unseen, and a forward test (L.1, L.2).

**What a better rule needs.** None of this is tested, and none of it changes the limit of §2: with 731 days it can keep luck out better, but it can't let more good ideas pass.
- A minimum number of trades, or of days with trades. That alone isn't enough (§3).
- A result that counts a large loss that a wide stop allows, even if it didn't happen.
- A comparison with simply holding the same coins.
- Exam reports that don't show the results of single configurations.
