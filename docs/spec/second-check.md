# A better second check? (P7.6)

Status: **design**, written and committed on 2026-12-24 before any result, and corrected after a review that looked only at weights and at how often the DSR passes, never at a candidate's answers. The results come below it later. The verdict rule ([verdict-rule.md](verdict-rule.md)) doesn't change with this study.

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

**Interrupted once.** The second start (15:03, commit `b357016`) had finished and saved 16 of the 17 cases when the PC restarted at 21:01. Only the last one, skill of 3.5 in the middle, loosely related, was run again from its first history, with the same seeds and the same code; the program now takes finished cases from their files. The results of the first 14 cases had been looked at by then, to see which candidate leads.
