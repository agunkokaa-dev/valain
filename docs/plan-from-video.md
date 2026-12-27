# Plan: what Valain can borrow from the ThatOneQuant video

- Status: **Accepted** (human, 2026-12-26), with its three decisions: D-038
- Date: 2026-12-26, second version. The first one was checked against the code at commit `f6bc790`, and this one has the corrections.
- Based on: the video "How I Properly Backtest" (its captions and on-screen charts)

## Summary

| Order | Task | What you get | Size | New tries | Changes a verdict? |
|---|---|---|---|---|---|
| 1 | **P9.6** Account survival | "Started in 32 different months, how often would I have hit my limit?" | M | 0 | No |
| 2 | **P10.12** Survival on the Research page | The same answer, following your own loss slider. It also corrects a wrong "Yes" on that page | S | 0 | No |
| 3 | **P10.13** Settings map | See whether the good settings form a wide area or one lucky spike | M | 0 | No |
| 4 | **P9.7** Did the pick stay on top? | How each window's winner ranked on the days after it was picked | S | 0 | No |
| – | **P7.11** Reality Check study | Whether a resampling test is a better second check than the PBO | L | 0 | On hold |

All four show what Valain has already worked out. **There are no saved runs on this PC yet**, so they stay empty until the first real idea has run. Until then they are tested on made-up data.

### What the check of the first version changed

| First version | Now | Why |
|---|---|---|
| P10.11 and P10.12 | P10.12 and P10.13 | P10.11 is the live candles, done and merged on 2026-12-26 |
| P9.8 Stage strip | Dropped | The verdict page already has a table with ✓ and ✕ for each check. A practice page saves no checks, and "Data" would be ✗ for BTC and SOL, because SXP is missing |
| Falls "like today's `deepest_fall_share`" | The largest fall **in percent** | That number belongs to the largest fall in USDT, so it can be too low (P9.6) |
| Survival inside `numbers()` | The same, but left out for an exam | `numbers()` runs for exams too |
| `dots()` keeps the settings as well | A function of its own | The page works out the best try from the numbers of `dots()`. With objects in it, the page says "NaN" |
| 13 windows, 0.34 to 0.66 | Only windows of 30 days or more | The last window of BTC has 24 days, and Valain gives no Sharpe ratio for fewer than 30 |

## Rules for all of it

- **For information only.** No check, limit or answer of the verdict changes (Rule I7). A test shows that the same verdict comes out with and without each new part, as in P9.5.
- **No new runs.** Everything comes from saved results, so the trial count stays the same (Rule I1).
- **Practice days and made-up data only.** Nothing new is worked out or shown for an exam, and nothing reads the holdout (Rule D2, D-033). The page of an exam stays as built.
- **No ranking and no advice.** No "best setting" label, no sorting by profit, no profit claims (Rule S3).
- **No new package, DSL change or registry change.**
- **Old files still open.** A saved result without the new keys shows "not known" or leaves the part out. The new keys change the meaning of no old one, so `format` stays 2.
- **An error in a new number never costs a result**, as with the other honest numbers (`test_no_error_costs_a_result`).

---

## 1. P9.6: Account survival

**From the video:** he starts a simulated account every month. 20 of 24 passed on the days he tuned on, and 14 of 24 blew up on the days after.

**Why Valain needs it:** today you see one deepest fall, for somebody who started on day one. Someone who started in a worse month had another experience.

**First, a fall in percent.** `deepest_fall()` finds the largest fall in USDT. An account that goes 1,000 → 750 → 2,000 → 1,700 gets 300 USDT, or 15%, but it was down 25% before that. So `honest` gets a new key, `worst_fall_share`: the largest fall as a share of the highest balance before it, over all tested days, at the end of a day. `deepest_fall` and `deepest_fall_share` stay as they are, because old files have them. The page shows the new number next to the old one.

**How survival works**

1. Take the daily results after real costs.
2. Start a fresh account with the full wallet on the first tested day, and on the first day of every month after it.
3. Watch each one for exactly **180 days**. A start with fewer days left isn't counted, so every start gets the same chance.
4. It hits the limit on the first day on which its fall from its own highest balance is **that share or more**, at the end of the day. Compare `share >= limit / 100`. With `share * 100 >= limit`, 29% goes wrong by rounding.
5. Do this for every whole percent from 2% to 40%, the range of the slider.

**What it saves**, for each limit: how many starts hit it, and after how many days the quickest one did. Also the number of starts, and the worst starting month with its fall. A verdict has it at double fees as well.

**The number of starts comes from the data.** With BTC the tests begin on 2020-12-23, so there are 32 starts: that day, and the first of each month from January 2021 to July 2023.

**Example to check by hand:** wallet 1,000, daily results +100, -50, -200, +100, +150, +300, a start on each day, watched for 3 days. Four starts have enough days. Their largest falls are 22.7%, 25%, 20% and 0%.

| Limit | Starts that hit it | Quickest |
|---|---|---|
| 18% | 3 of 4 | 1 day |
| 20% | 3 of 4 | 1 day |
| 22% | 2 of 4 | 2 days |
| 23% | 1 of 4 | 2 days |
| 25% | 1 of 4 | 2 days |
| 26% | 0 of 4 | – |

**Where**
- `validation/honest.py`: a pure function that gets the daily results, the starts, the wallet and the number of days, so that the example can be tested as it is. `numbers()` calls it.
- `verdict()` in `validation/verdict.py` knows whether it is an exam and tells `numbers()`. For an exam both new keys are missing. Nothing else changes in that file.
- `honest()` in `validation/page.py` shows it on the practice page and the verdict page.
- `docs/spec/practice.md` §5 and §7, and the `honest` part of `docs/spec/verdict-rule.md` §4.

**The page says next to the number**
- The starts overlap, so 32 starts are not 32 separate proofs. In 2,000 made-up histories of three years, with 31 starts, daily swings of 1% and a limit of 20%:

  | True yearly Sharpe ratio | Typical starts that hit the limit | 8 in 10 histories |
  |---|---|---|
  | 0 (no skill) | 5 to 6 of 31 | 0 to 12 |
  | 1 | 1 of 31 | 0 to 6 |
  | 2 | 0 of 31 | 0 to 3 |

  So even an idea without skill can show 0. It describes pain, not skill. (The page needs only these two sentences. The table goes into `practice.md`.)
- The wallet and the stake of the run. With a larger wallet and the same stake every fall looks smaller.

**Limits, for `practice.md` §7:** falls within a day aren't seen, so the real number can be higher. The stake stays as tested; a larger one can't simply be multiplied, because market impact doesn't grow in proportion. A trade that is open when an account starts counts in it from that day on.

**Done when**
- The example above comes out exactly, all six limits and both columns.
- 1,000 → 750 → 2,000 → 1,700 gives a `worst_fall_share` of 25%, and `deepest_fall_share` still 15%.
- A higher limit never gives more hits (tested on random results).
- Fewer than 180 tested days gives a clear sentence instead of a number.
- An exam has neither new key, in the JSON and on the page.
- The verdict is the same with and without them, and an error in them costs no result.

## 2. P10.12: Survival in "Could you live with it?"

**Depends on:** P9.6

**First, correct the answer.** `live()` compares your limit with `deepest_fall_share`, so today it can say "Yes, it stayed within your limit" when it didn't. In 2,000 made-up histories (three years, a yearly Sharpe ratio of 1.5, daily swings of 1%) the percentage was too low in about 1 of 4, typically by 1.6 points. The answer was a wrong "Yes" in 7% of them at a limit of 10%, where the slider starts, and in 0.3% at 20%. It takes `worst_fall_share` instead, and so does the column "Deepest fall" of the table. An older run without that number says "not known", not "Yes".

**Then one sentence** that follows the slider, for example:

> Of 32 starting months, 2 would have hit your limit of 20% within 180 days. The quickest took 41 days.

*(The numbers in this sentence are invented.)*

**Both answers can differ, and the page explains it.** The first is about the whole period, the second about fresh accounts. In 22% of the made-up histories that stayed within 20% over the whole period, at least one start still hit it. So the first answer names its period ("Over all tested days ..."), and below the sentence stands: "Each start begins with a fresh wallet, so the same loss weighs more than after the account has grown."

**Where**
- `_drawn()` in `jobs/work.py` writes `worst_fall_share` and the table at normal fees into the `end` step, next to `fall_share`.
- `live()` in `app/static/tries.mjs` looks up the row of the slider. There is no second calculation in the browser. It uses the same comparison as P9.6: exactly at the limit counts as hit.
- `you()` and `table()` in `app/static/research.js`.
- `jobs/README.md` (the `end` step) and `app/README.md`.
- `tests/unit/test_research.py` compares `run["honest"]` with exactly three numbers. It has to learn the new ones. `tests/unit/tries_check.mjs` as well.

**Done when**
- The sentence equals the saved table at 2%, 20% and 40%.
- A run that fell 25% early and 15% later says "No" at a limit of 20%.
- Older runs without the new numbers say "not known".
- Budget and limit still stay in the browser.
- Looked at in a browser with made-up data, 1440 and 390 px wide.

## 3. P10.13: Settings map

**From the video:** the 3D landscape of all settings. A wide plateau means the exact value hardly matters. A lone spike is probably luck.

Every try of a search or verdict is written into `build/jobs/` with its settings, trades, profit and Sharpe ratio. So it needs no extra run.

| Tunable values in the idea | Picture |
|---|---|
| 1 | Dots: the value across, the Sharpe ratio up |
| 2 | A flat map: one value on each axis, colour for the Sharpe ratio, with 0 in the middle of the colours |
| 3 or more | The same map, and you choose which two values to see |

- **Flat, not 3D.** In 3D, tall bars hide the ones behind them, and values are hard to read.
- **Start with the 30 fixed settings** of a verdict. They were drawn at random and cover all tested days, so they are the fair picture, and they compare with the luck line.
- **Then each window's search** as a second view. After its first 30 tries the search goes where results were good, so many dots in one place don't mean that the place is good.
- **Empty places stay empty.** Nothing is filled in between dots.
- **Not by colour alone.** A dot above 0 is filled, one below 0 is hollow, and its numbers can be read with the mouse and the keyboard.

**The risk:** a map makes it easy to narrow the `??` range around the good area. Our own study shows what that can do: a rule without skill, with its range shaped on purpose, got past the DSR and the PBO in 98% of the histories ([second-check.md](spec/second-check.md) §3). So the page says: "Changing the range after looking at this is a new try on days you have already seen."

**Where**
- A **new** function in `app/static/tries.mjs` gives the settings and the Sharpe ratio of each try, by window and for the 30 fixed ones. `dots()` keeps its lists of plain numbers: `compared()`, the picture and `tries_check.mjs` count on them.
- The drawing is in `app/static/research.js`, `research.html` and `app.css`.
- `app/README.md`.

**Done when**
- Each dot equals its saved step.
- Ideas with 1, 2 and 3 values work, and rules with fewer than 30 possible settings too.
- The text and numbers of the luck line are the same as before.
- Exams show nothing, and a missing job file gives a clear sentence.
- Looked at in a browser with made-up data, 1440 and 390 px wide, and without telling colours apart.

## 4. P9.7: Did the pick stay on top?

**From the video:** his number 1 of 100,000 fell behind more than 24,000 others on the locked days.

**How it works:** each walk-forward window picks a winner on its training days. Compare it with the fixed settings of the verdict on the **test days after them**, by Sharpe ratio. Its place goes from 0 (behind all) to 1 (ahead of all): the share of the others that did worse, and a tie counts half. The verdict page shows one mark per window and the average.

- **Not against itself.** A search draws the same 30 settings first, so the winner is often one of them. That one is left out.
- **Only windows of 30 days or more** (`MIN_DAYS` in `dsr.py`). With BTC that is 12 of 13, because the last one has 24 days. The page says how many were left out.
- **A setting without a trade in these days** has a Sharpe ratio of 0, as in the verdict.

| Average place | What it means |
|---|---|
| About 0.5 | Picking the winner was no better than picking at random |
| Clearly above 0.5 | Picking helped on later days |

**What luck alone gives** must be next to it: in 95% of the cases 0.5 ± 1.96 × √((m + 2) / (12 × m × n)), for n windows and m other settings. For 12 windows and 30 others that is 0.33 to 0.67. It takes the windows as independent, so it is only a rough guide. With fewer than 5 windows the page shows the places, but no average and no range.

**Example to check by hand:** the winner has 0.10, the others 0.05, 0.10, 0.20 and -0.10. Two did worse and one is a tie, so its place is 2.5 / 4 = 0.625.

**Limits:** 90 days is short, so single windows jump around. An idea that works with every value lands near 0.5 too, and that is no fault. The fixed settings also trade a new coin earlier than the walk-forward does ([verdict-rule.md](spec/verdict-rule.md) §4), and they run through all windows without a fresh start.

**Where**
- A new file `validation/picks.py` with pure functions. It works from `days`, `windows` and `configurations` of the verdict's JSON, so nothing new is saved.
- `page()` in `validation/page.py` shows it. Only if the file says `practice` or `made_up`. An exam, and an old file with neither key, may hold exam days: they show nothing.
- `sharpe()` moves from `verdict.py` to `dsr.py`, or the imports would go round in a circle. `verdict.py` and `jobs/work.py` import it from there. Its result doesn't change.
- `docs/spec/verdict-rule.md` §4.
- At the end `docs/example-report.html` and `docs/example-practice.html` are made again on made-up data, with the final code. That needs Docker. If it isn't running, the pull request says so.

**Done when**
- The example above comes out, and a small verdict matches a calculation by hand.
- Ties count half, and the winner is never compared with itself.
- Made-up settings that are all luck average 0.5.
- An exam, and a file from before P7.9, show nothing.
- A walk-forward that broke off gives a clear sentence.

---

## On hold: P7.11, Reality Check study

**From the video:** he takes the edge out of the results, redraws the days 1,000 times, and checks how often luck alone beats his winner. The method is White's Reality Check (2000).

**Why it is interesting:** the PBO turns down most real edges that work with every value. It accepts only 1% to 3% of them (D-032). The Reality Check doesn't ask whether one setting is better than the others, so it may not have that weakness. P7.6 didn't test it.

**Why it waits**
- D-034 allows no new study of rules until an idea has earned money in practice after real costs.
- His strategy **passed** this test and then faded, so it can't stand alone.
- It sees only the 30 fixed settings, not the thousands of tries in the registry. The DSR has to go on counting those.
- A rule read off the tested days will probably fool it too, as it did every other check of daily results.
- Replacing the PBO could loosen the verdict (Rule I7). That is the human's decision only.

**When it starts**
1. Write and commit the design before any result, as in P7.6: statistic, block length, number of redraws, seeds, limits.
2. Redraw **blocks of days**, the same days for all 30 settings, so that links between days and between settings stay.
3. Use the same 17 cases and the same criteria as `second-check.md`: at most 1% of luck, at least 80% of real edges.
4. Include Hansen's SPA test (2005) as a second candidate. It was made to improve on White's.
5. Check the code against an independent implementation.
6. Let a fresh agent try to trick the leader.
7. Write a D-entry as a proposal. "None is good enough" is a valid result.

No trial of it was run, so that no result can influence the design.

## What not to borrow

- **His settings.** They failed his own tests, and they are for Nasdaq futures.
- **100,000 combinations.** Every one would raise the bar of the DSR.
- **Unlocking the held-back days to see what happens.** The 2024–25 days are already used once, and the holdout opens once, at the end.
- **One split into two halves of time.** The walk-forward tests more periods.
- **Prop-firm rules,** for now. They differ by firm and change. If interviews (V.2) show that applicants want them, add a profit target and a fixed loss limit to P9.6.

## Decisions

The human accepts these three by starting the `/goal`. The first task writes them down as D-038, before any real result is shown, so that nobody picks the value that looks best.

| # | Question | Answer |
|---|---|---|
| 1 | How long is each start watched? | 180 days. With 365, BTC gives only 26 starts instead of 32 |
| 2 | Is the limit counted from the highest balance or from the start? | From the highest, in percent |
| 3 | Does the Reality Check study wait? | Yes, as D-034 says |

## How it is carried out

1. **Start from the newest `main` on GitHub** (`git fetch`, then branch from `origin/main`). It has P10.11 since pull request 64. The local `main` on this PC is older. This file goes into the first branch.
2. **One branch and one pull request per task.** Each branch starts from the one before, because P10.12 needs P9.6 and all of them touch `docs/TASKS.md`. All pull requests go into `main`. The human merges them in this order: P9.6, P10.12, P10.13, P9.7.
3. **Claiming** happens on the branch of the task, as it was done so far: `main` only gets merges.
4. **Checks.** There is no `make` on this PC. The same steps by hand: `uv run ruff check .`, `uv run ruff format --check .`, `uv run mypy`, `uv run pytest`. The CI of the pull request runs them too, and the integration tests with Freqtrade.
5. **Known before we start:** `test_a_run_that_was_killed_shows_as_stopped_and_counts` fails inside the Claude app, because the app ends a run together with its session (`jobs/README.md`, Limits). It has to pass in the CI.
6. **Made-up data to look at.** `make_home(folder, days=900)` in `tests/fixtures/make_demo.py` gives a verdict 535 tested days. The normal demo has 115, which is too few for P9.6 and shows the sentence for that case.
7. **A review** of each task by a fresh agent, before its pull request is called done.

### Starting it

In Claude Code, in this project folder, with auto mode on so that it doesn't ask before every step. `/goal` alone shows how far it is, and `/goal clear` stops it. After each task there is a finished pull request, so it can be stopped between two tasks.

```text
/goal Build the four tasks of docs/plan-from-video.md in this order: P9.6, P10.12, P10.13, P9.7. First read CLAUDE.md and that plan, and follow both. I accept the plan and its three decisions; record them as D-038. DONE means that this conversation shows all of the following as command output, not as a claim: (1) `gh pr list --state all` with one open or merged pull request into main for each of the four tasks; (2) `gh pr checks` with every check green on the newest commit of each of them; wait for the CI yourself; (3) for each task, every line of its "Done when" next to the test or the browser check that proves it, and those tests passing; (4) `git diff origin/main -- src/valain/validation/verdict.py` on the last branch, with no change to a limit, to checks(), to _judged() or to decision(); (5) the SHA-256 of every file in registry/main, the same before the first task and after the last one; (6) a fresh subagent has reviewed the diff of each task, and its real findings are fixed; (7) docs/TASKS.md on the last branch says Done for the four, and docs/PROGRESS.md has an entry for each. RULES: one branch per task, the first from origin/main and each next one from the branch before it. Claim a task on its branch, not on main. I merge: never merge a pull request, never push to main, never force-push. Made-up data only: start no run on a real snapshot, take no exam, and never open data/holdout, data/raw, data/snapshots or reports/verdicts. No new package, and no change to the DSL, the registry format or the pinned Freqtrade. Never weaken, skip or delete a test to get it green; the plan names the ones that have to learn new numbers. Stage files by name, and leave my other untracked files alone. test_a_run_that_was_killed_shows_as_stopped_and_counts may fail on this PC inside the Claude app, as long as it passes in the CI. The goal also ends, as blocked, if something in CLAUDE.md section 9 needs my answer or a task can't meet its "Done when": then set that task to Blocked with the reason, push what is finished, tell me, and stop. Also stop after 40 turns, and say what is left.
```

The checker of `/goal` only reads the conversation, never the files. That is why the goal asks for command output.

### Rows for `docs/TASKS.md`

```markdown
| P7.11 | Study: is a Reality Check or SPA test a better second check than the PBO? Simulation only | Blocked | | — | P7.6 | Design committed before any result; results table; a fresh subagent tried to trick the leader; a D-entry (Proposed) | L4 | Waits for the human: D-034 |
| P9.6 | Account survival: a start every month, watched for 180 days, for loss limits of 2% to 40%; and the largest fall in percent | To do | | — | P9.5 | The example in docs/plan-from-video.md comes out; a higher limit never gives more hits; no answer of a verdict changes | L4 | For information only. Not for exams. D-038 |
| P9.7 | Did the pick stay on top? The place of each window's winner among the fixed settings on the test days | To do | | — | P7.7 | Matches a calculation by hand; pure luck averages 0.5 | L4 | For information only. Not for exams |
| P10.12 | Account survival in "Could you live with it?", and its answer goes by the largest fall in percent | To do | | — | P9.6 | The sentence equals the saved table at 2%, 20% and 40%; a fall of 25% is never "within" a limit of 20% | — | Budget and limit stay in the browser |
| P10.13 | Settings map on the Research page, from the saved tries | To do | | — | P10.7 | Each dot equals its saved step; works with 1, 2 and 3 values; exams show nothing | — | No best setting is named |
```

## Sources

- Video: https://www.tiktok.com/@thatonequant/video/7722025792066063630 (its numbers can't be checked from outside)
- White (2000), "A Reality Check for Data Snooping", Econometrica 68(5): https://doi.org/10.1111/1468-0262.00152
- Hansen (2005), "A Test for Superior Predictive Ability", Journal of Business & Economic Statistics: https://doi.org/10.1198/073500105000000063
- Valain: [DECISIONS.md](DECISIONS.md) (D-024, D-032 to D-034), [second-check.md](spec/second-check.md), [verdict-rule.md](spec/verdict-rule.md), [practice.md](spec/practice.md)
