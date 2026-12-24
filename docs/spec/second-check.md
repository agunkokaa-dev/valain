# A better second check? (P7.6)

Status: **done**. The design (§1) was written and committed on 2026-12-24 before any result, and corrected after a review that looked only at weights and at how often the DSR passes, never at a candidate's answers. The results (§2) and the attempt to trick the leading candidate (§3) were added on the same day. The verdict rule ([verdict-rule.md](verdict-rule.md)) doesn't change with this study.

**Question.** A PASS needs the Deflated Sharpe Ratio (DSR) and a second check, today the PBO. What does a second check add once the DSR has passed?

**Method.** Simulation only: made-up daily results, no Freqtrade, no market data, nothing in a registry. Code: `tests/fixtures/second_check.py`. `tests/unit/test_second_check.py` checks it against brute force and against the real `pbo()`.

## 1. Design

### The candidates

At most four, with fixed limits. All of them look at the 30 random configurations that every verdict runs over all tested days, and all come after the DSR of the walk-forward (0.95 or more, D-005 and D-024).

| Candidate | Accepts if |
|---|---|
| **PBO** | Today's rule: 0.05 or less over the configurations that earned something, at least 10 of them (D-027) |
| **Loss** | The probability of loss is 0.05 or less over all 30 (D-030, option B) |
| **DSR alone** | Always. There is no second check |
| **Mix** (ours) | The average of all 30 configurations, day by day, has a DSR of 0.95 or more too, counted as if 100 times as many runs had been made. Variance: luck over the tested days |

Why the mix: nobody picked it, so no choice can flatter it. If the idea is good and not only its best value, the average of random values earns too. The 100 is a margin: by the formula, 0.17% of the luck that gets past the bar of N runs also gets past that of 100 × N. For the 1% of criterion (a) 27 would do, but only if the formula were exact.

### The made-up walk-forward

| Part | Value |
|---|---|
| Days | 365 for the first training, then 1,835 tested days in 21 windows of 90, as in the first verdict on real data |
| Configurations | 81 in a row. Neighbours are correlated: 0.997 (**closely** related: on average 0.92 between any two, as in the runs of P7.5) or 0.92 (**loosely** related: 0.24 on average, as in D-027 and D-030) |
| Walk-forward | Each training picks the configuration with the best Sharpe ratio of the 81, and that one trades the next window |
| Runs in the registry | 1,752: 21 × (81 + 1) + 30. One verdict in an empty registry. It takes a yearly Sharpe ratio of about 2.3; earlier runs raise that only a little (D-024) |
| Variance for the DSR | As in a verdict: the larger one of luck and the 30 configurations (D-024) |
| Daily results | Normal, with standard deviation 1, unless the case says otherwise. Sharpe ratios are per year, after costs |

### The cases

**Without skill (criterion a).** Nobody can wait for these: by theory about 1 in 5 million gets past the DSR. So lucky histories are drawn on purpose, and weighed by how rarely that luck comes up by itself. Everything else about them is drawn as it would be, given that luck.

| Case | What it is |
|---|---|
| Closely related, loosely related | No configuration has skill |
| Nearly the same, other costs | Neighbours 0.999. They differ only in what they lose to costs: 0 to -1.0. The known weak spot of the PBO (D-027, D-030) |
| Fat tails | Student's t with 3 degrees of freedom; wild days are wild for all configurations |
| A big loss every year, every 5 years on average | Earns with a Sharpe ratio of 3.5 until a loss takes all of it. The loss is as large as the average gain between two losses, so nothing is left in the long run. It hits all configurations on the same day, at random |
| Half of the range hopeless, 9 in 10 hopeless | These have a true Sharpe ratio of -1, the others 0. Closely related. Not -3 as in D-030: that much lifts the DSR's own bar to about 6, which luck never reaches |
| Best of 1,000,000 hidden ideas | Somebody tried a million ideas outside the registry, each with its own walk-forward over the same days, and brings only the one that did best |

**With skill (criterion b).** Eight cases: the best configuration has a true Sharpe ratio of **2.5** (as in D-027 and D-030, and just above the bar of the DSR) or **3.5**; the skill is the same **everywhere**, or full in the **middle** and falling to nothing at both ends (as in D-030); closely or loosely related.

**Histories.** Because of the weights, a thousand histories say less than a thousand plain ones. So each case gets more of them, 2,000 at a time, until they are worth **1,000** of equal weight (400 for the cases with skill, whose criterion is less fine), or until there are 200,000. Only the weights and the DSR decide that, never a candidate's answer. A case that stays below is **undecided** and counts as not met. Seed of history n: the name of the case and n. The table shows the standard errors, and for a share of 0 the upper limit (3 divided by the effective number).

### The criteria

- **(a)** Without skill, the DSR plus the candidate let through at most **1%**, in each of the nine cases.
- **(b)** With skill, the candidate accepts at least **80%** of the results that the DSR accepts, in each of the eight cases.

The estimate itself decides. A candidate is **good enough** if it meets both in all cases. "None is good enough" is a valid result.

**Criterion (a) can be read in two ways, and the choice decides a lot.** So both are worked out, and both are reported:

| Reading | At most 1% of | What it asks |
|---|---|---|
| **After the DSR** | the results without skill that have got past the DSR | What does the second check add? "DSR alone" fails this by definition |
| **Together** | all results without skill | Are the two enough as a pair? The DSR alone stops nearly all luck, so nearly every candidate meets it, "DSR alone" too |

**(a) after the DSR and (b) contradict each other in one point.** A strategy that will lose everything one day, but didn't in the tested days, has exactly the results of one with real skill of 3.5. No check on those days can refuse 99% of the first and accept 80% of the second. So the count is also given without the two cases of big losses.

**The leading candidate.** For each candidate take the share of the nine cases in which it meets (a) after the DSR, and the share of the eight in which it meets (b). The smaller of the two counts, so that neither refusing everything nor accepting everything helps. If two are equal, the larger one decides. If "together" gives another leader, it is named too, but the attempt to trick a candidate goes against the first.

### What we expect

Worked out before any run, from the formulas alone:

- **No candidate will be good enough.** A big loss that hasn't happened yet leaves no trace in the tested days. About 37% of the strategies that lose everything every 5 years show none, whatever the check.
- **For closely related variants there is a ceiling.** Their results say nearly the same as the walk-forward itself. The best possible check that lets through 1% of the luck would then keep 56% of the edges with a Sharpe ratio of 2.5, 84% of those with 3.0 and 98% of those with 3.5. So (b) can't be met there at 2.5 together with (a).
- **Hidden attempts matter only in huge numbers.** With a thousand hidden ideas, luck gets past the DSR in 0.02% of the cases, with a million in 19%.
- **PBO:** stops most luck, and most real edges too. **Loss:** accepts nearly every result that has got past the DSR, real or not. **Mix:** meets (a) except for the big losses, and (b) at 3.5 but not at 2.5 for closely related variants.
- **Skill in the middle hardly ever passes the DSR,** at any realistic size: the more the configurations differ, the higher the variance, and the DSR's bar rises with it (D-024).

### Rules for the run

The study runs once, with the code of the commit that holds this design. Candidates, limits, cases and criteria don't change after that. A run that crashed for a technical reason may be repeated, and is written down here. Then somebody who didn't write this, a new subagent, tries to trick the leading candidate: to get ideas without skill past the DSR and the candidate. What worked is written down here too. The result goes into a D-entry as a proposal; only the human can change the rule.

**Restarted once.** The first start (14:35, commit `4f1ac84`) was stopped after 24 minutes, because the calculation of the 12,870 splits was so slow that the study would have taken more than ten hours. No case was finished by then, and the program had printed and saved nothing, so nobody had seen a result. Only that calculation was made faster: old and new gave exactly the same numbers in 40 of 40 comparisons on made-up results that belong to no case. Seeds, cases, candidates, limits and criteria are the same.

**Interrupted once.** The second start (15:03, commit `b357016`) had finished and saved 16 of the 17 cases when the PC restarted at 21:01. Only the last one, skill of 3.5 in the middle, loosely related, was run again from its first history, with the same seeds and the same code; the program now takes finished cases from their files. The results had been looked at while the study was still running: after 14 cases, to see which candidate leads. No remaining case could change that, so the attempt to trick it started then.

## 2. Results

**No candidate is good enough.** Of the results that had got past the DSR, the candidate accepts:

| Case | PBO | Loss | DSR alone | Mix | Past the DSR | Effective histories |
|---|---|---|---|---|---|---|
| no skill, variants closely related | 11.5% ± 0.9% | 100.0% ± 0.0% | 100.0% ± 0.0% | 0.2% ± 0.0% | 2.3e-07 | 1,237 |
| no skill, variants loosely related | 0.8% ± 0.2% | 18.7% ± 1.1% | 100.0% ± 0.0% | 0.0% ± 0.0% | 4.1e-08 | 1,027 |
| no skill, variants nearly the same, other costs | 99.8% ± 0.1% | 100.0% ± 0.0% | 100.0% ± 0.0% | 0.0% ± 0.0% | 1.1e-07 | 1,025 |
| no skill, fat tails | 10.0% ± 0.6% | 100.0% ± 0.0% | 100.0% ± 0.0% | 0.1% ± 0.0% | 2.6e-07 | 1,046 |
| no skill, a big loss every year on average | 3.3% ± 0.4% | 100.0% ± 0.0% | 100.0% ± 0.0% | 98.5% ± 0.3% | 0.0064 | 1,975 |
| no skill, a big loss every 5 years on average | 2.1% ± 0.5% | 100.0% ± 0.0% | 100.0% ± 0.0% | 96.7% ± 0.6% | 0.38 | 1,029 |
| no skill, half of the range is hopeless | 80.6% ± 1.2% | 100.0% ± 0.0% | 100.0% ± 0.0% | 0.0% ± 0.0% | 2.1e-08 | 1,004 |
| no skill, 9 in 10 are hopeless | 97.9% ± 0.5% | 99.8% ± 0.2% | 100.0% ± 0.0% | 0.0% ± 0.0% | 1.3e-07 | 1,056 |
| no skill, best of 1,000,000 hidden ideas | 11.6% ± 0.9% | 100.0% ± 0.0% | 100.0% ± 0.0% | 0.2% ± 0.0% | 0.2 | 1,122 |
| skill of 2.5 everywhere, closely related | 3.2% ± 0.5% | 100.0% ± 0.0% | 100.0% ± 0.0% | 51.1% ± 1.3% | 0.7 | 1,393 |
| skill of 2.5 everywhere, loosely related | 0.6% ± 0.2% | 100.0% ± 0.0% | 100.0% ± 0.0% | 100.0% ± 0.0% | 0.66 | 1,320 |
| skill of 3.5 everywhere, closely related | 2.5% ± 0.3% | 100.0% ± 0.0% | 100.0% ± 0.0% | 98.1% ± 0.3% | 1 | 1,993 |
| skill of 3.5 everywhere, loosely related | 0.9% ± 0.2% | 100.0% ± 0.0% | 100.0% ± 0.0% | 100.0% ± 0.0% | 0.99 | 1,990 |
| skill of 2.5 in the middle, closely related | 100.0% ± 0.0% | 100.0% ± 0.0% | 100.0% ± 0.0% | 2.0% ± 0.1% | 0.035 | 475 |
| skill of 2.5 in the middle, loosely related | 33.7% ± 2.9% | 99.9% ± 0.1% | 100.0% ± 0.0% | 54.1% ± 3.7% | 0.00093 | 196 |
| skill of 3.5 in the middle, closely related | 100.0% ± 0.0% | 100.0% ± 0.0% | 100.0% ± 0.0% | 27.3% ± 1.4% | 0.052 | 409 |
| skill of 3.5 in the middle, loosely related | 84.2% ± 4.6% | 100.0% ± 0.0% | 100.0% ± 0.0% | 93.9% ± 2.7% | 0.0026 | 67 |

"Past the DSR" is how often a history gets past the DSR at all. "Effective" is what the histories are worth, see above. The two cases with skill in the middle and loosely related variants are **undecided**: 200,000 histories weren't enough, because so few get past the DSR.

In how many cases each candidate meets its criterion:

| | (a) after the DSR, of 9 | (b), of 8 | (a) together with the DSR, of 9 |
|---|---|---|---|
| PBO | 1 | 2 | 8 |
| Loss | 0 | 6 | 7 |
| DSR alone | 0 | 6 | 7 |
| Mix | **7** | 3 | 8 |

Without the two cases of big losses, the mix meets (a) in all 7 that are left, the PBO in 1, the others in none. Together with the DSR it is 7 for the mix and 6 for each of the others. Column (b) stays the same, so even then nobody is good enough.

**What this says:**

- **The PBO is weaker than we thought, and it stops the wrong things.** Of the luck that gets past the DSR it accepts about 1 in 9 if the variants are closely related (0.8% if loosely, the one case where it meets (a)), and nearly all if somebody adds hopeless values to a range or if the variants differ only in their costs. D-027 had measured 0% for hopeless values, but over all histories. Those that get past the DSR are special: luck then lifts all values at once, so the hopeless ones earn something too, and they stay the worst in every half. That is all the PBO asks for. And of real edges that work with every value it accepts 1% to 3%. So today's second check mostly asks whether some values of the range are much worse than others. That can be true for luck and false for skill.
- **The probability of loss adds nothing** for closely related variants: it accepts all that the DSR accepts, real or not.
- **The mix stops luck best:** at most 0.2% in the seven cases without big losses. It keeps all loosely related edges that work everywhere, and 51% (2.5) and 98% (3.5) of the closely related ones. But of the closely related ideas that only work in the middle of their range it keeps 2% (2.5) and 27% (3.5), because their average is weak.
- **A big loss that hasn't happened yet gets past everything except the PBO,** and the PBO stops it for the wrong reason: it rejects real edges of the same kind just as often (section 1).
- **The DSR does most of the work.** By itself it lets through 1 in 4 million to 1 in 50 million results of plain luck. Its two weak spots are a million hidden attempts (20%) and strategies that hide a big loss (38% of those that lose everything every 5 years).

**The leading candidate** is the mix: 7 of 9 and 3 of 8, so the smaller share is 38%. The PBO has 11%, the others 0%. Read "together", the probability of loss and the DSR alone lead, both with 7 of 9 and 6 of 8, because the DSR does the work there and they let everything else through.

**What we had expected** was right in the main point; for the probability of loss, except that it stops 81% of the luck of loosely related variants; and for the mix, except that it also misses (b) at 3.5 if the skill is only in the middle. It was wrong for the PBO: we thought that it stops most luck, and didn't foresee the 81% to 100% in three of the cases. The ceiling of 56% in §1 is too low as well: it holds for a check that sees only the walk-forward. By the reviewer's calculation, one that uses all configurations over the tested days could keep about 74%. That is still below the 80%.

## 3. The attempt to trick the leading candidate

A new subagent, who had written none of this, tried to get ideas without any skill past the DSR and the mix. Its scripts and their outputs are in `tests/fixtures/second_check_attacks/`, only formatted since; each says how its seeds are made. All numbers are simulations, and nothing here ran in Freqtrade: not the bias gates, the cost stress or a compiled strategy.

**It worked, and not only with the rare big loss.**

| Attack | Past the DSR | Past the DSR and the mix | Past the DSR and today's PBO rule |
|---|---|---|---|
| **A table read off the tested days**, 300 cells, range shaped on purpose | 100% (over 98.5%) | 100% (over 98.5%) | **98.0% ± 1.0%** |
| The same, 300 cells, plain range | 100% (over 98.5%) | 100% (over 98.5%) | 21.5% ± 2.9% |
| The same, 144 cells, plain range | 99.0% ± 0.7% | 87.0% ± 2.4% | 8% |
| **200 hidden ideas, the good ones traded together** | 99.8% | 99.5% ± 0.3% | 9% |
| 300 hidden ideas, range shaped on purpose | 81.0% | 81.0% ± 2.3% | 80% |
| **One change at a time, kept if the result got better** (each touches 5% of the days) | half of the tries after 75 changes | half after 110 changes | not simulated |
| A loss of everything every 20 years | 73.8% ± 2.2% | 72.0% ± 2.2% | 2% |
| Results that depend on the day before (correlation 0.8) | 4.8% | 2.1% | not simulated |

200 to 600 histories per row, 1,000 for the changes, 8,000 weighted ones for the last row. We repeated three rows with other seeds (numbers from 5000 on): the first (40 histories), the 200 hidden ideas (60) and the 300 (40). 100%, 100% and 88% got past the DSR and the mix, 98%, 8% and 88% past the DSR and today's rule. **So today's PBO rule stops most of these attacks as long as nobody shapes the range, and the mix doesn't.**

What matters most:

1. **The table.** Somebody sorts the past hours into groups, such as "price above its average of 200 hours, and calm". For each group they look up where the price went, and write that down as long, short or nothing. The made-up prices have no pattern at all, so such a rule earns nothing on other days: on the 365 days before, its yearly Sharpe ratio was below 0. It takes one look at the prices and one verdict in an honest registry, because looking at prices is no run. If half of the table works only for some values of the range, the PBO is fooled as well.
2. **Adding up luck.** Our case "best of a million hidden ideas" was too kind to the check. Whoever trades the good ones of 100 hidden ideas together gets past both checks half of the time.
3. **Honest-looking work.** Even if every change is a full verdict in one registry, and nothing is hidden, half of the tries get past both after 149 changes. The trial count rises far too slowly to stop somebody who learns from each verdict (D-024 says why). For this one the attacker took all configurations as the same, which the PBO refuses.

Weaker, but more than 1% of what gets past the DSR: days that depend on the day before (the mix accepts 3% at a correlation of 0.3, 11% at 0.5, 45% at 0.8; the attacker knows no way to build that without predictable prices), and many small gains against rare larger losses (1.4% at a skewness of -4, 6% at -9, 30% at -20).

What didn't work: one idea at a time (more than a billion for an even chance), volatility that comes in clusters, other trading periods, doubling after a loss, a small target with a wide stop, losses on different days for each configuration. A rising market helps only if it is very strong: with a yearly Sharpe ratio of the market itself of 2, it still takes 60,000 ideas.

Also noted by reading the code: the 30 configurations are drawn with a fixed seed, so everybody can know them before a verdict; and a candidate that needs 30 configurations needs a rule for ranges with fewer values.

To repeat it: put `src` and `tests/fixtures` on the `PYTHONPATH` and start `a1_combine.py 600`, `a2_market.py 200`, `a3_tweaks.py 1000`, `a4_best.py 1000`, `a5_days.py 8000`, `a6_loss.py 400` and `a7_drift.py`. The number is that of the histories per row (half of it in `a1` above 200 ideas). The study itself: `python tests/fixtures/second_check.py`, several hours.

**What it means.** On the days it was fitted to, such an idea looks exactly like real skill. So no check of the daily results alone can tell them apart, neither ours nor a better one. A check of the strategy's text could catch the crude ones: this table has 28,000 characters. For the others it takes days that nobody has looked at: the holdout (L.1) or a forward test (L.2). The two checks protect somebody who wants to know the truth against their own luck. They don't protect a reader against somebody who has looked at the tested days first, with or without a bad intention. That holds for v0.1.0 too.
