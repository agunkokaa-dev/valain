# Plan: the redesign of the Backtest, Research and Ideas pages

- Status: **Accepted** by the human on 2026-12-28, with its six decisions (D-041)
- Date: 2026-12-28
- Design: the prototype "Valain redesign", https://claude.ai/artifact/V51NMoDyGfokxmoor3zg5k (version `1798439678-11f8`, made-up data)
- Checked against: the code at commit `852ceac`, and a copy of the real record (121 jobs, 119 saved results, 2,955 tries)

## Summary

| Order | Task | What you get | Size |
|---|---|---|---|
| 1 | **P10.18** Backtest: read the account | The answer on top. Account, fall and trades on one time axis. A click on a trade shows its candles beside it | L |
| 2 | **P10.19** Backtest: look into it | Where the money came from, whether it hangs on a few lucky trades, what costs did, and other starting months | M |
| 3 | **P10.20** Research: one strategy at a time | A short page instead of 121 rows, up to three runs laid over each other, and "do the neighbours of a good setting earn too?" | L |
| 4 | **P10.23** Settings in 3D | The tries of a verdict as a landscape you can turn: window by window, or two settings against each other | M |
| 5 | **P10.21** Against chance | The result of P7.12 as a picture, and its 90 random rules as a grey yardstick for new backtests | M |
| 6 | **P10.22** Ideas: the claim beside the result | "Wrong if" stands next to what the runs said | S |
| – | **P10.24** Building blocks of the ideas | Waits, see decision 2 | M |

No new tries, no new package, and no change to a check, a cost, the DSL or the registry. Only `src/valain/app/` changes, with its tests and docs.

## Review of the design

### What is good, and stays

- **Grey is what you'd get without skill.** This is the best idea in it, and it is what Valain is for.
- **The answer comes first.** Today it stands at the bottom of the page.
- **One time axis** for the account, its falls and its trades, and a trade opens beside the chart.
- **"Does it hang on a few lucky trades?"** and **"If you had begun in another month"** make a good result harder to believe. That is honest.
- **The six nearest settings**, with a plain sentence about them.
- It ranks nothing, names no best setting and can't start a run.

### What the real record shows

The prototype runs on invented data. The real record looks different:

| The prototype has | The real record has | So |
|---|---|---|
| 34 saved ideas, 30 of them by Claude | **None.** All 121 jobs name no idea. The log has no author and no title either, and only the human saves ideas | Ideas comes last. Research has to group runs by the name of their strategy |
| Up to about 180 trades per run | Half of the runs have 337 or more, the largest 3,468 | Trades are drawn as a few long paths, not as one element each |
| "Just holding" as a line, about +340 USDT | Only its total is saved, and it is **+53,337 USDT**. The runs lie between −8,384 and +13,695 | It is a number, not a line. A line would flatten everything else |
| Two tuned values in each verdict | The only verdict tuned **one** value, with 98 tries in each of 13 windows. There is no other search | In 3D it has the picture window by window. The landscape of two settings waits for a run that tunes two |
| "Fees, funding and impact aren't saved per trade" | True for backtests. For verdicts they **are** saved, in the report | Verdicts get the split now, backtests get one figure for all costs |
| P7.12 "while it runs" | It is finished: 9 of 30 against 34 of 90, and 18 were needed | That view and the "How many does Claude need?" chart are left out |

And three problems of today's app that the prototype doesn't mention:

- The Research page is **21,569 pixels** tall in a window 1,440 wide, because it lists all 121 runs. "What changed" compares runs that have nothing to do with each other.
- The Backtest page lists only the newest 100 runs, so the **only verdict** shows up as "4. older".
- "Runs without an idea" is the only choice there is, so `slow_breakout` can't be looked at by itself.

### What doesn't fit Valain yet, and how it changes

| In the prototype | Rule | Instead |
|---|---|---|
| A verdict on practice days is titled "Not proven" | D-033: its title is PRACTICE | **PRACTICE**, with the saved sentence that says which check decided |
| "Not better than chance" | chance-check.md §2: the check doesn't show that | "Claude's ideas did not beat chance" |
| "What nobody tried": a map of pairs that no idea uses | An idea begins with something seen in the market, not with a gap in a table | Left out |
| Results by weekday, one click from a new rule | P7.6: a rule read off the tested days gets past every check | Left out. Coin, side, how it ended and how long it was held stay, with the note "a rule you change because of this is a new try" |
| It shows the ceiling, but has no field to set it. The most tries of an idea are gone | D-039, P10.7, P10.16 | Both forms stay |
| No view for an exam, a failed or stopped run, a search, made-up data, or missing steps | D-034, and what the page does today | All of them stay. Two real runs have failed |
| Pages are written with `innerHTML` and `style="…"` | The app's own policy and `test_the_pages_need_nothing_that_the_policy_blocks` | The design is taken over, its code isn't: elements are built one by one, as in the app now |
| The answer appears 2.5 seconds after the page opens, once the dots have fallen | Nobody should wait for an answer | It is there at once. See "Movement" |
| Choosing a period mostly needs a mouse | Accessibility | Each year and each test window is a button too |

### Movement

**Changed on 2026-12-28 by D-042 (P10.25):** falling dots, running figures and growing bars are back. What follows is the first version.

Three movements stay: the lines draw themselves once when a run opens (at most one second, with all numbers there from the start), the last day of a running job beats, and the 3D picture glides when you press one of its buttons. Nothing moves if the PC asks for less motion. Falling dots, running figures, gliding rows and the 3D picture turning by itself are left out.

## Rules for all of it

- **Only `src/valain/app/`, `tests/` and `docs/` change.** `src/valain/validation`, `costs`, `registry`, `dsl`, `engine`, `data_guard`, `jobs` and `mcp_server` stay as they are, so no verdict can change (Rule I7).
- **For looking only.** Everything comes from saved results: no new run, no new try (Rule I1).
- **Nothing of an exam** but its number and window (D-034). Nothing reads `data/` (Rule D2), and candles come only from the saved practice page, which has no exam day in it.
- **No ranking, no best setting, no advice, no profit claim** (Rule S3). Lists go by time.
- **The app still can't start a run** (D-035).
- **What isn't known is said.** An older file without a number shows "not known", never 0.
- **No real trade goes into the repo.** Tests use made-up data (Rule D5).

---

## 1. P10.18: Backtest, read the account

**The server** gets two addresses that only read:

| Address | Gives | From |
|---|---|---|
| `/api/runs/N` | The trades. For a practice verdict also its scores, their limits, and fees, funding and impact of each trade | `reports/practice/NAME.json`, and the report that this file names |
| `/api/runs/N/candles?trade=I` | The candles around one trade | The numbers inside the saved page `reports/practice/NAME.html` |

- Both refuse an exam. The report of a verdict is read only if it says `practice: true` and `exam: null`.
- NAME comes from the job, never from the browser, and must fit the pattern that `practice_page()` checks today.
- If the saved page is gone, the card shows the trade without candles, and says so.

**The page**, from top to bottom:

1. **Which run:** all runs in groups (going on now, verdicts, searches, backtests, the random rules of P7.12), and buttons for the older and the newer one.
2. **The answer.** A verdict: PRACTICE, the saved sentence, and a bar with its limit for each of the three scores. A backtest: "Earned, but on days you know" or "Lost money after costs". While it runs: which window it is at, how many combinations are tried, "Hide results until the end" and "Stop this run".
3. **Figures:** after real costs, just holding, trades, won, largest fall, costs.
4. **The chart:** test windows, account, fall from the highest balance with your limit as an orange line, and each trade when it closed. Moving over it reads a day. Dragging, or a button for a year or a window, picks a period, and the figures follow.
5. **The chosen trade** beside it, with candles, entry, exit and stop, and buttons for the one before and after.
6. **The log** and "Watch it run again", folded.

**Good to know**

- In a chosen period, "after real costs" is what the account did on those days, but a trade counts where it closed. So the two can differ a little, and the page says so.
- "Just holding" is known for all days together only. In a chosen period it shows "–".
- Your limit keeps its place in the browser (`valain-loss`), 2% to 40%.

**Done when**

- [ ] The figures equal the saved result: profit, trades, and the largest fall against `worst_fall_share`.
- [ ] Both addresses give nothing for an exam, and nothing if a report says `exam` or doesn't say `practice` (a test for each).
- [ ] A made-up run with 3,500 trades is drawn with fewer than 1,000 elements in the chart, and a click finds the right trade.
- [ ] The candles beside a trade equal those in the saved page. A missing page is told.
- [ ] Tests cover: running, finished, failed, stopped, a search, an exam, made-up data, missing steps, a run without a saved result.
- [ ] On a copy of the real record, run 4 is in the list with its name, and its page says PRACTICE.

## 2. P10.19: Backtest, look into it

| Part | How |
|---|---|
| **Where the money came from** | Bars for coin, side, how it ended, how long it was held. A press shows only those trades on the whole page |
| **Does it hang on a few lucky trades?** | The result without the best 1 to 10 trades |
| **What costs did to it** | Verdict: price move, fees, funding, impact, liquidation. Backtest: one figure, the price move less the result. Double fees come from the saved run at double fees |
| **Could you live with it?** | Moves here from Research. Below it a box for each starting month, orange if it hit your limit within 180 days |
| **All trades as a table** | Folded, 60 at a time |

- With a filter on, the daily value of the account isn't known, only what each trade made. So the line goes in steps, and the largest fall, double fees and just holding show "–".
- The months are worked out from the daily results by the rule in practice.md §5: the first tested day and each first of a month, 180 days each, exactly at the limit counts.

**Done when**

- [ ] Each group of bars adds up to the result.
- [ ] The number of orange months equals the saved table at **every** limit from 2% to 40%.
- [ ] The price move of a trade, worked out from its prices, equals `before_costs` in a verdict's report.
- [ ] "Without the best N" matches a calculation by hand, also with fewer than N trades.
- [ ] With a filter on, nothing is shown that isn't known.

## 3. P10.20: Research, one strategy at a time

- **What you choose:** saved ideas first, then each strategy whose runs name no idea, by its name. The 90 random rules are one entry. So `slow_breakout` shows its two runs.
- **Every version, newest first:** what changed, marked in the text of the rules, with tries and result. Tick up to three to lay them over each other.
- **Is it a wide hill or a lone peak?** The settings map of today, and new: lines to the six nearest settings and how many of them earned, and all tries in a row by Sharpe ratio with the luck line.
- **Window by window:** one row for each test window, each try at its value, and the value that was chosen marked. It shows whether the good values stayed in one place. It works with any number of tuned values.
- **Every try raises the bar:** a bar with the tries used and your ceiling, and what a backtest, a search or a verdict would add. Both forms stay.
- **What stays:** practice, exam and locked days; the picture with the luck line; the notes about missing files.

"Nearest" goes by the distance between the values, each divided by its range in the rules. Fewer than seven settings: all others count as neighbours.

**Done when**

- [ ] On a copy of the real record, the page of `slow_breakout` has runs 1 and 4 and is less than 5,000 pixels tall in a window 1,440 wide.
- [ ] No run is lost: the entries together have all 121 runs, each once.
- [ ] The six nearest match an example worked out by hand, with one, two and three tuned values.
- [ ] The chosen value in each window equals the saved step.
- [ ] Setting a limit and the ceiling works as before, and an exam shows only that it was taken.

## 4. P10.23: Settings in 3D

The human wants it now (decision 1). It was tried with the saved tries of run 4 on 2026-12-28: all 13 windows are readable, one repaint takes about 5 ms, and one sees at once that the chosen `n` jumped between 100 and 400.

**The rule: 3D is offered only where every height is the saved Sharpe ratio of one try.** Nothing is averaged or smoothed.

| Tuned values | In 3D | Flat (P10.20) |
|---|---|---|
| 1 | **Window by window:** one ridge for each test window, in the order of time, with the chosen value marked. Violet if the unseen days after it earned, white if they lost | yes |
| 2 | **Landscape:** the two values are the ground, the Sharpe ratio is the height. For the 30 fixed settings, or for the search of one window | yes |
| 3 or more | No: several tries would stand in one place at different heights | yes |

- **It opens in 3D** where there is something to turn. "Flat" is one press away, and the page says that heights are easier to compare there.
- **The ground is 0.** Tries above it are violet, those below hang under it in white.
- **The skin of the landscape** joins only settings that lie close together. Where nothing was tried, it stays open. The page says that between two tries nothing is known.
- **The grey sheet "best by luck alone"** is there only for the 30 fixed settings of a verdict that has a luck line. Tries of a search saw fewer days, so they get none.
- **Turning:** drag, the arrow keys, or buttons (left, right, from the side, from above, start view). The slider goes through the tries or windows. The words beside the picture say the same in 3D and flat.
- **Built without a package:** the geometry in a file of its own without a page (`scene.mjs`), so that node can test it, and a canvas that only paints. Each ridge is one shape per side of 0, not one per try: the prototype's 3,834 shapes leave fine seams.
- **No setting is called the best**, and the note stays: changing the range after looking here is a new try on days you have already seen.

**Done when**

- [ ] Each height and place equals its saved step, for one and for two tuned values. Three show the flat map only.
- [ ] The marked value of each window equals the saved step, on made-up data and for all 13 windows of run 4 on the copy.
- [ ] The skin matches an example worked out by hand, and no piece of it is longer than the limit that the page names.
- [ ] The luck sheet is at the height of the luck line, and a search has none.
- [ ] A click finds the right try after turning, and 3D and flat say the same words about it.
- [ ] It works with the keyboard alone. With less motion asked for, nothing glides.
- [ ] One repaint of 13 windows takes less than 16 ms on this PC. An exam shows nothing.

## 5. P10.21: Against chance

- **The picture of P7.12:** one dot for each of the 120 texts, random ones above, Claude's below, placed by result. Hollow: fewer than 30 trades, so it can't count. The two without a result are named in words. The sentence: "Claude's ideas did not beat chance: 9 of 30 earned, 34 of 90 random rules did, and 18 were needed."
- **An idea and its three random twins:** the four results, and their accounts if the runs are on this PC.
- **The grey yardstick, new:** on the Backtest page, a single backtest with the same coins, days, candle length and money is shown among the 90 random rules: "On these coins and days 34 of 90 random rules earned money, too." Next to it: "The more ideas you try, the easier it is to be above most of them." A verdict and a search get none.

The 120 numbers are in chance-check.md §2 already. They go into a small file of the app, so the picture also works without the job files.

**Done when**

- [ ] A test compares the file with the table in chance-check.md, line by line, and counts 9, 34 and 18 again.
- [ ] Texts 44 and 74 are hollow, and 65 and 88 are named as without a result.
- [ ] A backtest with other coins, days, candles or money gets no yardstick.
- [ ] The words "better than chance" or "beats chance" are used for no single run.

## 6. P10.22: Ideas, the claim beside the result

- The reason is shown in its parts (saw, who acts, should happen, wrong if, data needed). The labels are those of the form (`FIELDS` in `words.mjs`).
- Next to it: each run of the idea with its result, and a link to it. Then: "Only you can say if this fits 'Wrong if'."
- The six steps of "How far it got" go: they look the same for almost every idea.
- Today the page is empty, so its first sentence says how an idea gets there.

**Done when**

- [ ] A text written by the form comes back in its parts, letter for letter.
- [ ] An older free text is shown whole. A label in the middle of a line isn't taken for a new part.
- [ ] The empty page, an idea without a run, and one with an exam have a test each.

---

## Decisions

The human accepts these by starting the `/goal`. The first task writes them down as D-041.

| # | Question | Answer | Why |
|---|---|---|---|
| 1 | Settings in 3D now? | **Yes (P10.23)**, but only where every height is one saved try | Chosen by the human on 2026-12-28. The first version of this plan wanted to wait. Window by window already works with the real verdict; the landscape waits for a run with two tuned values |
| 2 | The table of building blocks on the Ideas page now? | **Later (P10.24)**, with 10 saved ideas that have runs | There are none. It also needs a block for `rsi`, which 26 of the 121 runs use |
| 3 | "What nobody tried" and results by weekday? | **Left out** | They invite rules that are read off days one has already seen |
| 4 | A layout for phones? | **Left out** | The app answers only this PC (D-035). Narrow windows still work |
| 5 | The page bar at the top, as in the prototype? | **It stays at the right** | One bar for all pages, and Live market keeps its look |
| 6 | May the app read the report of a **practice** verdict? | **Yes**, read only, never one of an exam | The three scores and the costs per trade are only there |

To build 2 now, say so in the goal: "Build P10.24 too, against decision 2".

## How it is carried out

1. **Start from the newest `main` on GitHub** (`git fetch`, then branch from `origin/main`). This file goes into the first branch.
2. **One branch and one pull request per task**, each from the branch before it. The human merges them in order.
3. **Checks without `make`:** `uv run ruff check .`, `uv run ruff format --check .`, `uv run mypy`, `uv run pytest`. The CI runs them too.
4. **Known before we start:** `test_a_run_that_was_killed_shows_as_stopped_and_counts` fails inside the Claude app (`jobs/README.md`, Limits). It has to pass in the CI.
5. **To look at it:** `make_home(folder, days=900)` in `tests/fixtures/make_demo.py`, and a **copy** of the real record in a temporary folder: `registry/main`, `registry/dev`, `registry/limits.json`, `reports/practice`, `build/jobs`, and the one report of the practice verdict that `slow_breakout` names. Leave `registry/backup.json` out, so that nothing is copied to the backup. Start it with `--home` and another `--port`. Only the pages are looked at; the copy is deleted afterwards.
6. **A review** of each task by a fresh agent, before its pull request is called done.

### Starting it

In Claude Code, in this project folder, with auto mode on. `/goal` alone shows how far it is, and `/goal clear` stops it. After each task there is a finished pull request, so it can be stopped between two tasks.

```text
/goal Build the six tasks of docs/plan-redesign.md in this order: P10.18, P10.19, P10.20, P10.23, P10.21, P10.22. First read CLAUDE.md and that plan, and follow both. I accept the plan and its six decisions; record them as D-041. The look comes from the prototype https://claude.ai/artifact/V51NMoDyGfokxmoor3zg5k, changed as the plan says; don't copy its code. DONE means that this conversation shows all of the following as command output, not as a claim: (1) `gh pr list --state all` with one open or merged pull request into main for each of the six tasks; (2) `gh pr checks` with every check green on the newest commit of each; (3) for each task, every line of its "Done when" next to the test or the browser check that proves it, and those tests passing; (4) `git diff --stat origin/main -- src/valain/validation src/valain/costs src/valain/registry src/valain/dsl src/valain/engine src/valain/data_guard src/valain/jobs src/valain/mcp_server pyproject.toml uv.lock` on the last branch, empty; (5) the SHA-256 of every file in registry/main and of registry/limits.json, the same before the first task and after the last one; (6) for each task, a screenshot of the page on the copy of the real record that the plan describes, and no error in the browser's console; (7) a fresh subagent has reviewed the diff of each task, and its real findings are fixed; (8) docs/TASKS.md on the last branch says Done for the six and Blocked for P10.24, docs/PROGRESS.md has an entry for each, and src/valain/app/README.md describes the pages as they are now. RULES: one branch per task, the first from origin/main and each next one from the branch before it. Claim a task on its branch, not on main. I merge: never merge a pull request, never push to main, never force-push. Start no backtest, hyperopt, verdict or exam. Never open data/holdout, data/raw or data/snapshots, and in reports/verdicts only the one practice report that the plan names. No real trade or price goes into the repo. No new package. Never weaken, skip or delete a test to get it green; a test of a page that is replaced is replaced by one that checks at least as much. Stage files by name, and leave my other untracked files alone. test_a_run_that_was_killed_shows_as_stopped_and_counts may fail on this PC inside the Claude app, as long as it passes in the CI. The goal also ends, as blocked, if something in CLAUDE.md section 9 needs my answer or a task can't meet its "Done when": then set that task to Blocked with the reason, push what is finished, tell me, and stop. Also stop after 70 turns, and say what is left.
```

The checker of `/goal` only reads the conversation, never the files. That is why the goal asks for command output.

### Rows for `docs/TASKS.md`

```markdown
| P10.18 | Backtest page: the answer on top, and account, falls and trades on one time axis, with the candles of a chosen trade beside it | To do | | — | P10.6, D-041 | The figures equal the saved result; an exam gives nothing at the new addresses; 3,500 trades are drawn and picked correctly | — | docs/plan-redesign.md §1 |
| P10.19 | Backtest page: where the money came from, lucky trades, costs, and other starting months | To do | | — | P10.18 | Each group adds up to the result; the months equal the saved table at every limit from 2% to 40% | — | docs/plan-redesign.md §2. No split by weekday |
| P10.20 | Research page: one strategy at a time, runs laid over each other, nearest settings, window by window | To do | | — | P10.19 | Each run is in one entry; the six nearest match a calculation by hand; the forms for the limits work as before | — | docs/plan-redesign.md §3 |
| P10.21 | Against chance: the result of P7.12 as a picture, and its random rules as a yardstick for backtests | To do | | — | P10.23, P7.12 | The numbers equal the table in chance-check.md; only the same coins, days, candles and money get the yardstick | — | For information only |
| P10.22 | Ideas page: the claim in its parts, beside what the runs said | To do | | — | P10.21 | A text of the form comes back in its parts, letter for letter; an older free text is shown whole | — | docs/plan-redesign.md §6 |
| P10.23 | Research page: the tries in 3D, window by window or as a landscape of two settings | To do | | — | P10.20 | Each height equals its saved step; 3D and flat say the same words; it works with the keyboard alone | — | docs/plan-redesign.md §4. Only where every height is one saved try (D-041) |
| P10.24 | Ideas page: which building blocks each idea uses | Blocked | | — | P10.22 | To be written when it starts | — | Waits for 10 saved ideas with runs (D-041) |
```
