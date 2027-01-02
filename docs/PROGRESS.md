# PROGRESS

One entry per work session, **newest at the top**. Keep each entry short. It is how the next agent (or you, next week) picks up where the last one stopped.

**Template**

```
## YYYY-MM-DD: <task ID>: <short title> (<agent or person>)
- Did: what changed (files, modules)
- Proof: how "Done when" was shown (test name, command, report path)
- Status: Done | In progress | Blocked: <reason>
- Decisions: D-xxx added or changed, or none
- Next: the next step or task
```

---

## 2026-12-30: L.2 and L.6 to L.9, the forward test (Claude Code, with subagents)
- Did: goals 1 and 2 of the human's plan "Forward test plan (L.2)". The human said yes to its five questions (D-046). Three commands for the human, and a list: lock a strategy before its days exist, download the days when they are over, replay them once
  - L.6 `docs/spec/forward-rule.md`: the study of the pass mark. The design was committed (`568684b`) before the first result
  - L.7 `holdout.py`: the closed year ends on 2026-12-31. Later days are for forward tests only, and the engine takes them only for one
  - L.2 `registry/forward.py`, `docs/forward-tests.md`: lock, stop, list, and the public table of the fingerprints
  - L.8 `data_guard/new_days.py`, and the service `new-days` in the compose file
  - L.9 `validation/forward.py`: the replay, the answer and the report
  - `docs/forward-steps.md`: the steps for the human. `docs/spec/forward.md`: the contract
- Found by the study: **no mark is good enough in every case.** The plan's plain 2.5% lets a strategy with a small target and a wide stop pass by luck in up to 97 of 100 tests. The best one is 2.5%, at least 30 trades, and a result that also passes with one more full stop loss. It holds in 51 of 54 cases, and the worst is 5.8%
- Changed in the plan, to fit the rules of this project: listed in D-046
- Proof, for each "Done when":
  - L.2: `test_what_a_lock_is_refused_for`, `test_at_most_two_real_tests_start_in_2027`, `test_the_last_second_before_the_first_day`
  - L.7: `test_holdout.py`, `test_engine.py`, `test_mcp_server.py`, and `test_work.py` for the app
  - L.8: `test_new_days.py`. The engine's service mounts only the folder of the one test
  - L.9: `test_forward_answer.py` with a made-up engine, `tests/integration/test_forward.py` with the pinned Freqtrade: a planted edge meets every check, a strategy without skill doesn't, a second run gives the same answer, and the candles before the first day are enough
  - All together: `test_forward_whole.py`, from the lock to the answer through the human's own commands
  - On GitHub, for commit `0b7426d`: all 912 unit tests and all 86 integration tests pass, 2 skipped. Ruff and mypy are clean
- Review by two fresh agents: 18 points, all fixed. The worst: a test could be stopped after its result was seen; the replay didn't look whether the data had the locked days; files that lay in the download folder before would have been frozen; a missing line end refused a lock without saying so; a lock took a market list without the coins, which would have shown only after 12 months
- Found by the integration tests: on Linux Freqtrade couldn't open a snapshot of new days, because it kept the rights of a temporary folder. Every forward test on Linux or WSL would have failed at its replay. Fixed, and tested with the real Freqtrade
- Not checked: **a real download.** No Docker runs on this PC now, and the days don't exist yet. The rehearsal is the first true one
- Status: Done, all five. The human chose the mark the same day: 2.5%, at least 30 trades, and one more full stop loss (`test_the_mark_is_the_one_that_the_human_chose`)
- Decisions: D-046
- Next: the human follows `docs/forward-steps.md` before 2027-02-01: choose the one value of slow_breakout, run its practice backtest, lock the rehearsal and push its fingerprint. L.10 comes in March 2027. P10.8 and P10.32 no longer wait for L.7 and L.8

## 2026-12-30: P10.29, put together with P10.26 to P10.28 and the Market briefing (Claude, cloud)
- Did: took `main` into the branch of P10.29, with #80, #81 and #83 in it. Only PROGRESS, TASKS and DECISIONS clashed, because both sides had added their newest entry at the same place. All entries of both sides are kept, the decisions and tasks in the order of their numbers. No line of code was changed by hand
- Proof: on the result, ruff and mypy are clean and all unit tests pass: 700 passed, 1 skipped. Among them are the checks of the Backtest page of both sides
- Status: Done
- Decisions: none new. D-043, D-044 and D-045 are Proposed. D-044 stays with P10.29. If L.2 also uses that number in a branch on the PC, it takes the next free one, D-046
- Next: the human merges this one. What the entries below say about the order of merging is over then

## 2026-12-30: P10.34, the Market briefing at a glance (Claude, cloud)
- Did: the human found the first page hard to use and dull, and asked for a page that is good to look at and easy to use. What stood in the way: the first screen had no picture, three of its five equal cards said the same "not before 29 January", all five buttons were off, and the two answers that exist today stood far down
  - Each question has a short answer now, the largest thing on the page (`short`, worked out in `briefing.mjs`). Five cards became two groups of pictures, one over 28 days and one over 24 hours
  - Question 4: 24 bars push against the price, from below if more was bought and from above if more was sold (`blocks`). The picture opens into the waiting orders of question 5, because that is the same price much closer
  - Play for both groups, and the last 24 hours as towers in 3D that one can turn (`towers.mjs`, turned with `scene.mjs`). Trades of the moment fly to the price
  - Until 29 January the page opens with questions 4 and 5. One line at its end says for the other three how many days are left
  - In the app only `static/` changed: no new address, no package, no saved file. The days, the arithmetic and the sentences are as before; the line of question 1 with the two prices has other words
- Proof, for each part of "Done when":
  - Every new number a second time, from the contract alone: `test_briefing.py` (short answers, the 24 blocks, the days that are left)
  - Every point, bar and dot where its number says, and the dots that are counted: `briefing_page_check.mjs`. The towers, and that none is painted over one in front of it, with rays from 40 sides: `towers_check.mjs`
  - Playing goes through each of the 24 hours once, and the page is as it was afterwards: `briefing_page_check.mjs`
- Not checked: a real browser. The page was driven in the stand-in for the browser, and looked at as pictures at 1,440, 820 and 390 wide, before and after 29 January, on made-up data. So the movements and the flying trades were never seen moving
- Status: Done
- Decisions: none new. A note in D-045 (Proposed) names what differs from the plan. The human allowed 3D for the last 24 hours on this page (noted in D-041 and D-045). For results it still needs one saved try for every height
- Next: the human merges it. This entry stands below the newest one on purpose, so that it doesn't clash with the open pull request of L.2

## 2026-12-30: P10.30 and P10.31, the Market briefing (Claude Code)
- Did: goals 2 and 3 of the human's plan "Market briefing in Valain". One page, the first of the app, answers five questions about a coin: a sentence, a picture, and a button that opens the idea form with the sentence, its rule and its data filled in
  - `docs/spec/briefing.md` says what each sentence means. `static/briefing.mjs` works it out, `briefing.html` and `briefing.js` show it. Live market moved to `/live`
  - `market.py` lets two more questions through, 1-hour candles and settled funding rates, and only with a start from 2027-01-01 on
- Found by the review of the plan, and changed (D-045):
  - The last 28 days are held-back days. So the first three questions have no answer before 2027-01-29, and the page says why. The last two work at once
  - Question 2 stands on whole days against 28 days, not on the averages of the drawing. For BTC the order book is known to about 0.3%, not to 1%
  - Idea B of the plan turns around when the usual funding rate is below 0. A repair is in D-045. Neither idea was run: each run is a try that counts
- Proof, for each line of "Done when":
  - P10.30, every sentence matches numbers worked out separately: `test_briefing.py`. A second agent wrote the calculation again in Python from the contract alone, without the page's code, over 163 made-up markets. Its rules are evaluated with the reference of the language, and each is true at the hour of its sentence. It found four real differences at the edges, all fixed
  - P10.30, missing data: the same test (gaps, too few hours, no payment, a changed interval), and `briefing_page_check.mjs` (one source down, hours that are too old, a PC that slept, a late answer about another coin)
  - P10.30, no hour from before 2027: `test_market.py` with 19 forms of a wrong start for each question, and the running app, which refused one millisecond too early
  - P10.31, both match the Live market page: on the real live feed, for all four coins, the waiting orders within 0.1% and what was bought and sold in the last hour are the same as in the functions of that page. `test_waiting_orders_add_up_to_those_of_the_live_page`. The note about forced closes always stands there
  - In a browser at 1,440, 768 and 390 wide: nothing past the edge, no message in the console, and the button carried coin, sentence, rule and data into the form
  - All unit tests: 698 passed, 2 skipped. Ruff and mypy are clean. The integration tests weren't run here: nothing that Freqtrade runs has changed
- Review by a fresh agent: no hole in the fence, and 8 points, all fixed. The worst: the rule in the form didn't say that it is for 1-hour candles, and on 5-minute candles 672 of them are 56 hours; question 3 ranks days while its rule compares with an average, so "more than on 25 of 27 days" could stand beside a rule with "below"; with the clock of the PC two hours ahead the page answered for an hour still to come; after a crash with more than 2,000 forced closes it counted too few. Its other point: 15 planted faults went unnoticed, mostly in the pictures. Now 21 planted faults are caught, these among them
- Not checked: the first three answers with real days, because there are none before 2027. They were seen with made-up days and a clock set to February 2027
- Noticed: `test_a_run_that_was_killed_shows_as_stopped_and_counts` fails when the tests are started from Git Bash on Windows, also without this change. Git Bash doesn't let a program outlive its session, and the test expects that it does. From PowerShell it passes
- Status: Done
- Decisions: D-045 (Proposed): the four questions of the plan. Merging it is the answer yes
- Next: the human merges the pull request of P10.26 to P10.28 first, then this one. P10.8 and P10.32, the new test data, wait for L.7 and L.8. P10.9 and P10.33 wait for the human's word. Two other branches both use the number D-044 (L.2 and P10.29): one of them needs a new one

## 2026-12-30: P10.29, the days in another order (Monte Carlo) (Claude Code)
- Did: "Could you live with it?" on the Backtest page now also mixes the days of a run again, 500 times, and shows how far those accounts fell next to the human's limit. The arithmetic is in the new `orders.mjs`. In the app only `static/` changed: no new address, no package, no saved file
- Proof, for each part of "Done when":
  - The falls by hand, and the same accounts each time: `orders_check.mjs` takes 90 accounts apart into their days and works each fall out again
  - The backtest's own fall equals the saved one: `backtest_check.mjs`, and on all 119 saved practice runs
  - No run and no try: the page asks the app for nothing, also not while the accounts come one by one (`backtest_check.mjs`). An exam, a stopped run, a replay and one with a missing step show nothing of it
  - 12 deliberate faults: 11 were caught at once, the last after a test was made stricter
  - Chrome on a copy of the real record at 1,440 and 390 wide. Moving the slider takes 5 ms
- Is the idea right? Pieces of 1 to 90 days give nearly the same answer (practice.md §5). 1 in 20 accounts fell about 1.8 times as far as the backtest did
- On the way: the stand-in browser of the tests looks through a page faster now. The check of the Backtest page takes 10 seconds instead of 14, with more in it
- Not checked: `test_a_run_that_was_killed_shows_as_stopped_and_counts` fails when Claude Code's desktop app starts it, because a job can't outlive that program. Neither that test nor the job runner was changed
- Status: Done
- Decisions: D-044 (Proposed). P10.26 to P10.28 and D-043 are in the open pull request #81
- Next: the human merges #81 and this one. The second one needs its entries in PROGRESS, TASKS and DECISIONS put together by hand

## 2026-12-29: P10.26 to P10.28, the Run button, the Rules page and Claude Code in the app (Claude, cloud)
- Did: goals 1 to 3 of the human's plan "Claude Code and the Run button in Valain", one commit each. They are in one pull request, because each needs the one before
  - P10.26: the checks of a run moved out of the MCP server into `gate/`, first and with every test unchanged. Then the page "Work on an idea" with Run, watch and answer, for examples and the rules of earlier runs. It sends no rules, only where they are and their fingerprint
  - P10.27: `dsl/words.py` says any rules in plain words, written from the code. An agent hands rules in with the new tool `hand_in_draft`, and the page marks what the agent says it added
  - P10.28: `agent/`, the only place that starts Claude Code, with a lock test. The chat stays closed until that test has passed on the PC
- Proof, for each line of "Done when":
  - The same job for the same rules: `test_the_app_and_the_agent_start_the_same_job`. Refused: `test_exam_days_and_the_holdout_are_refused`, `test_one_run_at_a_time`, `test_two_presses_are_one_run`, `test_another_website_cannot_press_run`
  - Every example in plain words: `test_every_example_reads_correctly`. And 1,200 random rules, each with small changes: the same words always mean the same signals (`test_the_words_say_what_the_rules_do`). Unread: `test_changed_rules_cannot_be_run_unread`, `test_a_draft_that_was_replaced_cannot_be_run_unread`, `test_new_rules_also_replace_an_earlier_run_and_an_example`
  - The locks: all 9 checks held with the real Claude Code 2.1.358 on Linux, with a stand-in for the model. With the locks taken off the test noticed (`test_the_real_claude_code_is_locked_in`). A stand-in breaks one lock at a time (`test_the_lock_test_notices_every_open_lock`)
- Review by a fresh agent: 21 problems, all fixed or written down. The worst: two parts of the page had the same name, so a finished run broke the chat; after "Change one thing" a new draft wasn't noticed, so the old rules could still be run; with an API key a message could go out before it was stopped; and "1 hour earlier" was said where the rule means 5 minutes
- Not checked: a chat with a real login, Windows, and a look in a real browser. The page was driven in the stand-in for the browser, and its layout was looked at as pictures at 1,280 and 390 wide, on made-up data
- Status: Done
- Decisions: D-043 (Proposed): the four questions of the plan, built as the plan advises. One line of D-035 changes with it
- Next: the human answers D-043, presses "Test the locks" on the PC and tries the chat. Goal 4 of the plan, building rules without an agent, comes later

## 2026-12-28: no task: review of the agent panel plan, and a design system (Claude Code)
- Did: reviewed the plan to put Claude Code beside the backtest, and wrote the design system "Valain" from the app's own stylesheet and the human's sketch: https://claude.ai/artifact/G9J6gAnDkX9j1SCaMZeUKA (private). No code changed
- Proof: Claude Code 2.1.358, started with `--tools ""`, `--strict-mcp-config`, `--setting-sources ""` and only the reading tools allowed, had exactly the six reading tools of our server and nothing else. One short message, on the demo project. Not tested: a message that tries to break out, the chat inside the app, and going on with an old chat
- Found: the plan changes more than D-035. The checks before a run sit in `create()` of `mcp_server/server.py`, so a Run button needs them in a shared place. The chat also sends text off this PC (CLAUDE.md §9), and this repo is public
- Status: nothing decided or built
- Decisions: none. A new one (D-043) and tasks wait for the human
- Next: the human decides on the plan

## 2026-12-28: P10.25, movement, playing it again, and the way to 3D (Claude Code)
- Did: the human missed four things of the prototype. The account can be played again day by day beside the chart (before, a replay went through the five steps of a backtest in half a second). Research says at its top whether the strategy has a 3D picture, and goes to one. Figures, bars, dots, scores, test windows and the 3D hills move, in the new `motion.mjs`. Backtest says whether a run goes on now, and goes to it. In the app only `static/` changed: no new address and no package
- Proof, for each part of "Done when":
  - Every chosen day, and the page as it was afterwards: the P10.25 part of `backtest_check.mjs` (200 pictures from the first to the last day, also for one year; four ways to stop it; another run)
  - Less motion: `motion_check.mjs`, `scene_check.mjs`, and headless Chrome with that setting: no movement was started on Research and Backtest
  - The way to 3D from a strategy without it, also after "Flat", and if no run has it: `page_check.mjs`
  - Headless Chrome on a copy of the real record: 118 dots fell once and only when seen, no error in the console. The largest run (3,468 trades) played with 14 ms for the slowest picture. A saved verdict that was fed in step by step showed as live
- Found and fixed on the way: on Research the dots fell while the page was still loading, before anybody could see them
- Found and fixed in the review before the merge: a click while the 3D hills grew left them half grown, so their heights were wrong; and every run that was opened added one more fall of the same dots
- Not done: gliding rows on the Ideas page, because that list can't be sorted. At 390 pixels wide the run chooser of Backtest is 16 pixels too wide, as before
- Status: Done
- Decisions: D-042
- Next: P10.24 waits for 10 saved ideas with runs (D-041)

## 2026-12-28: P10.22, the claim beside the result (Claude Code)
- Did: the Ideas page shows the claim of an idea in the parts of the form, with "Wrong if" marked, beside each of its runs with result, just holding and a link. The six steps are gone. `parts()` in `words.mjs` takes a text apart, and `/api/research` sends the sentence of a verdict too
- Proof, for each line of "Done when":
  - A text of the form comes back in its parts, letter for letter: `test_a_text_made_by_the_form_comes_back_unchanged` (through the real server), `words_check.mjs`, and on the page `ideas_check.mjs`
  - An older free text is shown whole, and a label in the middle of a line begins no part: the same three
  - The empty page, an idea without a run, and one with an exam: one part each of `ideas_check.mjs`, run by `test_research.py`
  - Headless Chrome on a copy of the real record at 1,440 and 390 wide, no message in the console. The real record has no saved idea, so the empty page was looked at there, and three made-up ideas in a second copy
- Review by a fresh agent: 9 problems, all fixed and tested. The worst made evidence look better than it is: a verdict that was blocked showed "0.00 USDT" and not why, lost files of some runs weren't mentioned, and results on made-up data were offered as evidence
- Status: Done
- Decisions: none new
- Next: P10.24 waits for 10 saved ideas with runs (D-041). The human merges #74 to #79 in order

## 2026-12-28: P10.21, against chance (Claude Code)
- Did: `chance.mjs` with the 120 results of P7.12, "Against chance" on the Research page (all of them, and one idea beside its three random twins with their accounts) and "Among random rules" on the Backtest page. `bars()` and the drawing of accounts over each other are shared now instead of written twice
- Proof, for each line of "Done when":
  - The file equals the table in chance-check.md, line by line, and gives 9, 34 and 18 again: `test_the_app_has_the_numbers_of_the_check`
  - Texts 44 and 74 are hollow, 65 and 88 are named as without a result: `chance_check.mjs`, and on both pages `page_check.mjs` and `backtest_check.mjs`
  - Other coins, days, candles or money get no yardstick, nor does a verdict, a search or made-up data: `chance_check.mjs`, `backtest_check.mjs`
  - "Better than chance" or "beats chance" is said of no single run: the same test in `test_random_rules.py` searches all pages. The only such sentence is about all 30 ideas
  - Headless Chrome on a copy of the real record at 1,440, 768 and 390 wide, no message in the console. `slow_breakout` is 4,967 pixels tall at 1,440, still under the 5,000 of P10.20
- Review by a fresh agent: 3 real bugs and 4 small ones, all fixed. Dots hid each other, so "one dot for each text" wasn't what one saw; now each finds a free place, at any width. If the app was silent for a moment, the page said that files were missing. While accounts loaded, those of the idea before stood under the new one
- Status: Done
- Decisions: none new
- Next: P10.22

## 2026-12-28: P10.23, the tries in 3D (Claude Code)
- Did: `scene.mjs` (places, shapes, turning, all without a page), `turn.mjs` (one canvas, mouse, fingers, keys and buttons) and "3D" / "Flat" on the settings map. One tuned value: a ridge for each test window. Two: a landscape over the ground of the two values. Three or more: flat only
- Proof, for each line of "Done when":
  - Each height and place, and the marked value of each window, equals its saved step: `scene_check.mjs`, for one and for two values. On a copy of the real record all 1,274 tries of the 13 searches of run 4, and all 13 rings. Three values show the flat map only: `page_check.mjs`
  - The skin matches an example by hand, and no edge is longer than the limit that the page names (30% of the ranges): `scene_check.mjs`; a grid is covered once, without a hole
  - The luck sheet is at the height of the luck line, and a search has none: `scene_check.mjs`, from what is painted, and `page_check.mjs`
  - 3D and flat say the same words about the same try, and a click finds the right one: `page_check.mjs`, for every try
  - Keyboard alone, and no movement if the system asks for less: `scene_check.mjs`; the arrow keys in headless Chrome
  - Fluent: 1.3 ms for one repaint of all 13 windows, 8.5 ms per frame while turning. Headless Chrome at 1,440 and 390 wide, no message in the console. An exam shows nothing: `page_check.mjs`
- Review by a fresh agent: 11 findings, all fixed. The worst: a search of 1,000 tries with two values would have frozen the page for 38 seconds (now 0.2), and a window without a result yet had the ring for "lost". The stand-in canvas now writes down what is painted, so the tests see colours, places and order
- Status: Done
- Decisions: none new (D-041)
- Next: P10.21

## 2026-12-28: P10.20, Research shows one strategy at a time (Claude Code)
- Did: `entries()`, `marked()`, `nearest()`, `heaped()`, `rows()` and `added()` in `tries.mjs`, `together()` in `account.mjs`, and the page around them. You choose a saved idea or a strategy; the random rules are one entry
- Proof, for each line of "Done when":
  - On a copy of the real record `slow_breakout` has runs 4 and 1 and is about 4,000 pixels tall at 1,440: headless Chrome, no message in the console
  - No run is lost: `tries_check.mjs` by hand; on the copy the 31 entries have all 121 runs, each once
  - The six nearest by hand, with one, two and three tuned values: `tries_check.mjs`. The reviewer's own calculation gave the same for all 30 fixed settings of run 4
  - The chosen value in each window equals the saved step: `tries_check.mjs` and `page_check.mjs`; on the copy all 13 windows
  - Limit and ceiling work as before, an exam shows only that it was taken: `page_check.mjs`, `test_tries_of_a_run_that_died_and_nothing_of_an_exam`; saving in Chrome on a copy of its own
- Review by a fresh agent: 11 real bugs, all fixed. The worst: the page jumped to another strategy as soon as the agent began a new one, and two sentences about the windows weren't true ("went from 100 to 400" was the smallest and the largest value, and values that stay in one place prove little, because neighbouring searches share three quarters of their days)
- Status: Done
- Decisions: none new
- Next: P10.23, which the human wants before P10.21

## 2026-12-28: P10.19, the Backtest page shows where the money came from (Claude Code)
- Did: in `account.mjs` the groups, the result without the best trades, the costs and the starting months, all worked out in the browser from what P10.18 already sends. "Could you live with it?" moved here from Research, with a box for each starting month. All trades as a table
- Proof, for each line of "Done when":
  - Each group adds up to the result: `backtest_check.mjs` (by hand, and for each filter on the page). On the copy of the real record it holds for all 119 saved results, within 4e-11 USDT
  - The orange months equal the saved table at every limit from 2% to 40%: `test_the_page_shows_what_was_saved` judges five accounts with the core's own `honest.survival`. On the copy, 4,641 comparisons for all saved results, no difference
  - The price move equals `before_costs` of a verdict's report: `test_the_page_shows_what_was_saved`. On the copy the largest difference of 211 trades is 5e-9 USDT
  - "Without the best N" matches a calculation by hand, also with fewer than N trades: `backtest_check.mjs`
  - With a filter on, only what is known: `backtest_check.mjs` checks each filter; the fall, holding and the result at double fees show "–" or say that they aren't known
- Looked at in Chrome on the copy: run 4 and run 1, wide and 390 pixels narrow, no message in the console
- Review by a fresh agent: the arithmetic was right, 7 real bugs, all fixed. The worst: the table kept the rows of the run before. The others: a rounding error said that nothing-left was still something, buttons that did nothing when steps are missing, no slider in a replay, the keyboard's place lost in three spots, a wrong reason for missing costs, the wrong row in bold. The stand-in browser of the tests let everything take the focus; now it is as strict as a real one
- Status: Done
- Decisions: none new
- Next: P10.20

## 2026-12-28: P10.18, the Backtest page shows the answer, the account and every trade (Claude Code)
- Did: `app/saved.py` with two addresses that only read (`/api/runs/N`, `/api/runs/N/candles?trade=I`); a new `backtest.html` and `backtest.js`; the arithmetic in `account.mjs`, shared parts in `page.mjs`. The list holds every run, not only the newest 100: the one real verdict, run 4, was missing from it
- Proof, for each line of "Done when":
  - Figures equal the saved result: `test_the_page_shows_what_was_saved` (`backtest_check.mjs`) and `test_at_the_end_the_page_says_what_the_report_says`. On the copy of the real record run 4 shows +3,421.46 USDT, 211 trades and 17.03%, as saved
  - Nothing of an exam, nothing without the word practice: `test_nothing_of_an_exam_and_nothing_without_the_word_practice`
  - 3,500 trades with fewer than 1,000 elements, and a click finds the right one: `backtest_check.mjs`
  - Candles equal the saved page and the snapshot, a missing page is told: `test_the_candles_are_those_of_the_saved_page`, `test_what_is_gone_or_damaged_is_told`
  - Running, finished, failed, stopped, search, exam, made-up data, missing steps, no saved result: one case each in `backtest_check.mjs`
  - Run 4 is in the list with its name and says PRACTICE: looked at in Chrome on the copy, no message in the console
- Review by a fresh agent: 11 real bugs, all fixed. The worst: a click outside a chosen period opened another trade, a damaged report counted as one that is gone, and the new styles changed Research. It also found that 16 of its 22 deliberate faults passed the page test. The test now catches them, except one that a second check makes harmless
- Status: Done
- Decisions: D-041 (the redesign and its six decisions)
- Next: P10.19

## 2026-12-28: P7.12, the answer: Claude's ideas did not beat chance (Claude Code)
- **Not reached.** 9 of Claude's 30 ideas earned money after real costs with 30 trades or more, and 34 of the 90 random texts. The row "34 to 36" asks for 18. So the research loop stops for good (D-039, answer 5), and P10.17 is dropped
- Did: 117 backtests, jobs 5 to 121, in the order of the design. Result and all 120 numbers in docs/spec/chance-check.md §2. §1 is the same as before the first run
- Without ideas 1 to 3: 7 of 27 against 28 of 81. It decides nothing
- Two runs ended without a result: random texts 65 and 88 have too few trades for the bias gates, so they didn't earn. None failed because of the PC
- Tries: from 2,840 to 2,955. Those two never got to their backtest, so they aren't tries
- Proof: a script compared each of the 118 saved results with the design (text, coins, days, money, snapshot, one engine for all) and with the round files, and counted. A second count from the round files alone gave the same. `test_the_result_follows_from_its_own_table` counts the table in the document again
- Not reviewed by a second agent: the one review of this pull request was used for the design, before the first run
- Status: Done
- Decisions: none new
- Next: the human merges, and decides whether the forward test (L.2) begins: slow_breakout earned money in its practice verdict but missed the DSR and the PBO

## 2026-12-28: P7.12, second part: 90 random texts instead of 30, still before any run (Claude Code)
- Did: on the human's word the design compares Claude's 30 ideas with 90 random texts (D-040). Texts 1 to 30 are the same, byte for byte. Texts 31 to 90 come from the same program and seed, and each frame is used by three texts. The table is Fisher's exact test for 30 against 90. Everything else stays
- Why: if 60% of Claude's ideas earn in truth, against a third of the random ones, the check notices it in 76% of the cases instead of 56%. On the 40 made-up worlds 29.6 of the 90 earned by luck alone, 9.6 of Claude's 30, and the check gave no false "reached"
- Known: Claude begins with 2 of 3. That head start weighs more with 90 texts, see D-040
- No text ran, and no try was added: still 2,840
- Proof: `tests/unit/test_random_rules.py` (the same seed gives the same 90 texts, the design has the hashes of all 120, no two enter by the same conditions on either side, the table and the power table against the program, and Fisher's test for unequal sides against a count of every deal)
- Review by a fresh subagent: 0 critical, 0 high, 4 medium, 8 low. It worked the table out with two programs of its own: every cell is right. Medium, fixed: the plan still described the runs of the first design, D-039 pointed to the old table, D-040 played the head start down, and this entry was missing. The low ones are fixed too, except that no test pins texts 1 to 30 against `main` or the numbers of the head start
- Status: In progress
- Decisions: D-040
- Next: the 117 backtests, then the answer

## 2026-12-28: P7.12, first part: the design of "do Claude's ideas beat chance?" (Claude Code)
- Did: docs/spec/chance-check.md fixes everything before the first run: the hashes of 30 ideas by Claude and 30 random texts, how the random ones are drawn, the order of the 57 runs, what a failed run means, and the measure with its whole table. `tests/fixtures/random_rules.py` draws the texts, `random_rules.txt` has them. Random text i has the sides, the number of conditions, the stop, the longest hold and about the trade frequency of Claude's idea i. Only the conditions are chance
- **What the human should know before the merge:** unless Claude's advantage is large, the check will most likely say "not reached". The example in the plan, on which decision 5 was made, has 10% of the random ideas earning. On 40 made-up worlds where only luck can earn, 10.1 of 30 did (a third), and 9.6 of Claude's. Then Claude needs about 18 of 30, and a true share of 60% is noticed in 55% of the cases, one of 50% in 26%. The table and the decision stay as they were accepted. Whoever wants another measure has to say so before the first run
- No text ran, no real data was read, and no try was added: still 2,840
- Proof: `tests/unit/test_random_rules.py` (the same seed gives the same 30 texts, the design has their hashes, each has the frame of its idea, the table against a count of every deal, the power against the two numbers of the plan). `compile_strategy` of the MCP server gave the hash of the design for all 60
- Review by a fresh subagent: 0 critical, 1 high, 5 medium, 4 low. High, fixed: the design used the 10% example and didn't say how likely luck is. Medium, fixed: the made-up funding rate was unrealistic, so two random texts would hardly ever have traded (all 30 were drawn again); a fault of the PC could have counted against one side; two results by Claude are known already and both are wins, which the design now weighs; one wrong sentence about long trades; and nothing had checked the frames against Claude's texts. The low ones are fixed too, except that no test pins the settings table. It looked a second time at the corrected version: 0 critical, 0 high, 1 medium, 3 low. Medium, fixed: made-up prices jumped past the stops but trades were filled at the stop, so our first number for luck (12.2 of 30) was too high. Low, fixed: a repair of Valain's code between the runs, three kinds of failed runs that two people could have counted differently, and the guess in the funding rate
- Status: In progress
- Decisions: —
- Next: the human merges P10.15, P10.16 and this one in this order, sets the ceiling to 8,300, and starts a new session with the same goal

## 2026-12-28: P10.16: a ceiling for all tries, and no exam through the server (Claude Code)
- Did: on the Research page the human can set one number for all tries on real data together, with an idea or without. The MCP server refuses a run that would go past it, before its job is written. Without a ceiling all is as before. It is `"all"` in `registry/limits.json`, so the backup has it, now also if no idea was ever saved. If that file is damaged, no run on real data starts
- `start_verdict` with `open_exam` is refused on real data as long as D-034 stands. That is the constant `EXAMS_OPEN` in `mcp_server/server.py` and no setting: opening it takes a decision and a pull request. The texts for the agent say so
- No count, no check and no answer changes. It only holds back an agent that can't change files
- Proof: `test_the_ceiling_holds_back_every_run_on_real_data` (backtest, search and verdict, with and without an idea: one try too few is refused and nothing is written, just enough starts), `test_no_exam_is_started_however_often_it_is_asked_for`, `test_a_ceiling_is_copied_without_any_idea`, and the ceiling in `page_check.mjs`. All with made-up data and a made-up engine. The page was looked at in headless Chrome on an empty project
- Review by a fresh subagent: 0 critical, 0 high, 1 medium, 5 low. It found no way past the ceiling and no way to an exam. Medium, fixed: no test had an idea with a limit of its own under the ceiling. Low, fixed: two more gaps in that test, both forms of the page, and two sentences in the docs
- Not changed: `research-round.md` says to leave an idea out if a run is refused because of a limit. If the ceiling refuses it, the next ones are refused too, and the server says to ask the human
- Status: Done
- Decisions: D-039
- Next: the human merges P10.15 and this one, sets the ceiling, and starts a new session, because a server that is running keeps the old limits

## 2026-12-28: P10.15: the backup also copies the results (Claude Code)
- Did: the backup copies `reports/practice/*.json`, `reports/verdicts/*.json` and `*.md`, `reports/rounds/*.md` and `build/jobs/*.jsonl` too, into the same folders in `valain-backup/`. A saved result never changes, so its first copy is never replaced: if the two differ, both stay and the Backup page says so. The file of a job grows like a log. Of a round file the newest version counts, unless it is empty; if it is shorter, the older copy stays beside it. While a run is going the results wait, and its runner copies them at the end
- The page says that the folder has to be your own and not shared (Rule D5), how to put everything back, and what doesn't come back
- Also on this branch: D-039 with the five decisions about the research loop, the rows P7.12 and P10.15 to P10.17, and the three documents of the loop
- Proof: `test_a_restored_copy_shows_the_same_runs_and_results` (a backtest and a verdict with a made-up engine, restored into an empty folder: the Research page and the list of all results are equal), `test_the_results_are_copied_and_a_changed_one_never_replaces_its_copy`, `test_the_page_hears_of_a_result_and_of_one_that_waits`, `test_one_bad_file_does_not_keep_the_others_from_being_copied`
- Review by a fresh subagent: 0 critical, 1 high, 5 medium, 7 low. High, fixed: one unreadable file kept all later ones of its kind from being copied. Medium, fixed: a run that was going hid earlier problems; a new round file with an old number replaced a finished one without a word; the page promised more after a restore than it checks; and no test noticed if a problem didn't reach the page. The low ones are fixed too
- Known: `build/jobs/*.txt` isn't copied, because the plan leaves it out. For a search the agent's text is only there; its tries are in the job file. A result that a crash cut off is copied as it is. Not tried on a real USB stick or cloud folder
- Status: Done
- Decisions: D-039
- Next: the human merges P10.15, P10.16 and P7.12 in this order

## 2026-12-27: P10.14: a guided form for an idea, with a testability badge (Claude Code)
- Did: the one box on the Live market page is now a form: what I saw, who acts, what should happen, what would prove me wrong, two optional fields, and boxes for the data the idea needs. A badge says from the boxes and the coin whether that can be tested. The parts are joined into the same `reason`, a labelled line each (docs/spec/ideas.md §2.1). The logic is in `words.mjs` as pure functions; `live.js` only reads the fields and shows the answers
- `valain-ideas-v1`, the server, the MCP server and every rule stay as they were. The app still can't start a run
- In a wide window the panels beside the chart now scroll: the form is longer than the window, and the chart would have become as tall as the form. So "Right now" and "Trades" are below the form until one scrolls or hides it with the pencil
- Proof: `test_the_scripts_of_the_pages[words]` (`words_check.mjs`: each required field, the missing numbers, 2,000 and 2,001 letters, twelve kinds of line breaks, the badge for all 4 coins with all 128 sets of boxes, and that `live.html` has the same fields and boxes), `test_a_text_made_by_the_form_comes_back_unchanged` (made by the page's own code, saved, checked and read back, next to old free texts; page and server count letters the same way), `test_the_badge_knows_which_coins_have_practice_days` (against `universe.json` and `EXAM_START`)
- Looked at in Chrome with live prices and made-up data (`--home build/demo`), 1440 and 390 px wide, with keys only: one idea saved, shown on the Ideas page and returned by `/api/ideas`, no console error; a save that fails keeps what was typed. No idea was saved in the real `registry/`
- Status: Done. The claim reached `main` only after the work, not before it as CLAUDE.md §7 asks
- Decisions: none
- Known: "with a number" only means a digit. A half-filled form is gone after a reload. At 390 px the page bar is 12 px wider than a window with a scroll bar; that was so before. `test_a_run_that_was_killed_shows_as_stopped_and_counts` fails only where a program may not leave the group of its session, as inside the Claude app (`jobs/README.md`, Limits). This session ran in a terminal, where it passes. Inside a Windows job object that forbids leaving, it fails on `main` and on the branch alike, at "It goes on if your session ends", and the other 10 tests of that file pass
- Next: the human merges, and writes the first real idea

## 2026-12-27: P9.7: did the pick stay on top? (Claude Code)
- Did: the page of a verdict now says where the winner of each window landed among the random combinations of that verdict, on the test days after it was picked: 0 is behind all, 1 ahead of all. With 5 windows or more also the average, next to what luck alone gives. New file `src/valain/validation/picks.py`; it works from the saved JSON, so nothing new is saved and older practice results have it too, once their page is made again
- `sharpe()` moved from `verdict.py` to `dsr.py`, unchanged. No limit, check or answer of a verdict changed. An exam, and a file on real data from before P7.9, show nothing of it
- Both example pages in `docs/` are made again with the final code, on made-up prices through the pinned Freqtrade: `example-report.html` over 535 tested days in 6 windows, `example-practice.html` over 214 days, so that both show the new parts
- Proof: `test_the_place_of_the_plan`, `test_a_small_verdict_by_hand`, `test_the_places_of_a_real_verdict` (through the real `verdict()`: the places against a second calculation, values that change nothing are ties, a test that breaks off, and the same verdict if this part breaks), `test_what_luck_alone_gives` (400 made-up verdicts without any skill average 0.5), `test_nothing_of_an_exam_and_of_an_older_file`, `test_when_there_is_nothing_to_compare`
- Review by a fresh subagent: 0 critical, 1 high, 4 medium, 4 low, all fixed. High: equal trades weren't a tie in a real verdict, because the last digits of the two accounts differ, so an idea that works with every value got 0 or 1 by chance. Medium: a coin that joins later moves the place without any skill (those windows now have a star); a test that broke off during the random combinations was compared with the few that had run; the page named the wrong number of them; and no test went through a real verdict
- A second fresh subagent reviewed the fixes of all four tasks. Nothing was wrong in the numbers of this one: 12,600 made-up windows with equal trades were all ties. What it found is under the other three. In the example pages only the sentence about the largest fall changed after that
- Known: with BTC and SOL the first 3 of the 12 windows get a star, because SOL wasn't listed long enough. They stay in the average, as the plan has it. The luck range takes the windows as independent, so it is a rough guide
- Status: Done
- Decisions: none
- Next: the human merges P9.6, P10.12, P10.13 and P9.7 in this order. P10.8, P10.9 and L.2 wait for the human

## 2026-12-27: P10.13: settings map (Claude Code)
- Did: the Research page draws every try of a run at the place of its values, from the steps its job saved. It starts with the fixed settings of a verdict, which are the fair picture; the search of each window is the second view. A wide area of good dots means that the exact value hardly matters, a lone one is probably luck. No setting is called the best, and the page says that changing the range after looking is a new try on days already seen
- Filled is above 0 and hollow is 0 or less, so it can be read without colours. A slider goes through the tries for the keyboard, and the mouse or a finger takes the nearest one. With three values or more, tries at the same place are set side by side
- `dots()` and the words of the luck line are as before. No package, no new run, nothing of an exam
- Proof: `test_a_run_past_the_most_tries_is_refused_and_the_page_shows_the_others` with `tries_check.mjs`: each dot against its saved step with 1, 2 and 3 values, the marks of the axes, missing steps, and every sentence. `test_tries_of_a_run_that_died_and_nothing_of_an_exam`: a missing file is named. In a browser with made-up runs, 1440 and 390 px wide and without colours: each dot of 13 views read back through the slider equals its step in the job file, also with 12 possible settings; an exam shows nothing
- Review by a fresh subagent: 0 critical, 1 high, 6 medium, 6 low, all fixed. High: a run whose file was gone got no sentence. Medium: tries at the same place covered each other; the sentence for an idea without runs was wrong in three cases; tries could vanish without a word if a step was missing in the file; a running verdict took the view away from under the reader; an error could stand under the name of another run; and the drawing had no tests
- New: `tests/unit/page_check.mjs` runs `research.js` itself in node, for the map too: every try of every view at its place and with its numbers, three values, tries at one place, the mouse, a running verdict that takes neither the view nor the try away, a lost answer, no runs. 19 mistakes made on purpose in the script each make it fail
- A second fresh subagent reviewed the fixes: 5 low, all fixed. If the only run of a home had a damaged file, the page said "no runs yet" and named nothing; the README promised that every missing try is named, but one whose own step is missing can't be; on a phone the first of many dots at one place was cut off at the edge; the axis didn't read a range written with a space after `??`; and with an app that wasn't restarted after an update the page showed nothing. What it found in the new check is under P10.12. A second look by the same subagent: all closed, and five more broken pages that the check now notices too (a script that isn't a module, a list or a slider that isn't one, a slider that skips tries, and text taken for a number)
- Known: that stand-in has no layout, so how the page looks is only checked in a browser. If the newest files are gone, nobody can tell that there were more runs, only that the registry holds more tries
- Status: Done
- Decisions: none
- Next: P9.7

## 2026-12-26: P10.12: account survival in "Could you live with it?" (Claude Code)
- Did: the answer on the Research page goes by the largest fall in percent. Before, it went by the fall that cost the most USDT, so an account that was down 25% early could get a "Yes" at a limit of 20%. The table shows the same number, and its column is now called "Largest fall", because the practice page calls another one the deepest. A run without that number says "Not known", never "Yes"
- Below it one sentence follows the slider: how many of the accounts that start in different months would have hit your limit within 180 days. It is the row of the table that P9.6 saved; the browser works nothing out. The page says why the two answers can differ
- Proof: `test_a_run_past_the_most_tries_is_refused_and_the_page_shows_the_others` with `tries_check.mjs` (the sentence against the saved table at every limit from 2% to 40%, 25% early and 15% later, older runs), `test_the_fall_in_percent_and_not_the_other_one`, `test_budget_and_limit_stay_in_the_browser`. In a browser with made-up data, 1440 and 390 px wide: all 39 places of the slider equal the saved table, and moving it sends nothing
- Review by a fresh subagent: 0 critical, 0 high, 3 medium, 7 low, all fixed. Medium: a verdict that broke off got a "Yes" for "all tested days" (now the number of days is named); the reason why the two answers differ left out falls in the last weeks, which no start is watched for; and no test noticed if the old number was sent to the page
- New: `tests/unit/page_check.mjs` runs `research.js` itself in node, on a stand-in for the page. The review had shown that the table could go back to the old number, the sentence could disappear and the budget could be sent without any test noticing. Now each of these fails
- A second fresh subagent reviewed the fixes: 1 high, 1 medium, both in that new check, both fixed. High: it counted turns instead of waiting for the page, so it always failed on Node 22. Medium: it knew only the names in `research.html`, so it passed on a page that stays empty in a browser. Now the stand-in is made from the html with its nesting and what is hidden, and loads the scripts that the html names. 18 mistakes made on purpose each make it fail, and it passes 20 times out of 20 on Node 22.13, 24.11 and 24.18
- Known: a stand-in has no layout, so how the page looks is only checked in a browser
- Status: Done
- Decisions: none
- Next: P10.13

## 2026-12-26: P9.6: account survival (Claude Code)
- Did: the human accepted `docs/plan-from-video.md` with its three decisions (D-038). The page of a practice result now also answers "what if you had started in another month?": a fresh account on the first tested day and on the first day of each month after it, each watched for 180 days, and how many of them fell as far as a loss limit. New next to the deepest fall: the largest fall in percent, which can be another fall. A verdict has both at double fees as well (`src/valain/validation/honest.py`, `page.py`)
- For information only. In `verdict.py` only the call of `honest.numbers()` changed: no limit, check or answer. An exam has neither key, in the JSON and on the page, and an error in them costs only their own sentence
- Proof: `test_survival_as_in_the_plan`, `test_the_largest_fall_in_percent`, `test_a_higher_limit_never_gives_more_hits` (against a slow second calculation), `test_too_few_days_for_survival`, `test_nothing_new_for_an_exam`, `test_practice_and_exam`, `test_the_survival_of_the_account_changes_no_verdict`, `test_no_error_costs_a_result`. For BTC's tested days `test_a_start_on_the_first_day_and_in_every_month` gives the 32 starts of the plan. 2,000 made-up histories agree with the table in practice.md §5
- Review by a fresh subagent: 0 critical, 0 high, 1 medium, 5 low, all fixed. Medium: the page didn't say that starts with fewer than 180 days left aren't counted, so its own sentence gave 37 starts where it showed 32. Low: a fall of exactly the limit could be missed by rounding; a bad number in the run at double fees also took away the normal ones; a "worst start" was named when nothing fell; "1 days"; and the docs didn't say that a trade that is open at a start brings all its costs with it
- A second fresh subagent reviewed the fixes: 1 low, fixed. A fall of 19.96% was "20.0%" in one sentence and "19.96%" in the next, above a table that said "20%: never"
- Known: falls within a day aren't seen, so the real number of starts that hit a limit can be higher (practice.md §7)
- Status: Done
- Decisions: D-038
- Next: P10.12

## 2026-12-26: P10.11: live candles that are good to watch (Claude Code)
- Did: the human found the live candles bad to watch. The page now starts with 1-minute candles instead of 5 seconds, the candles fill the height and the width, and they are drawn on whole pixels. New: dragging and arrow keys to look back, zoom at the mouse, "Back to now", EMA 20 and EMA 50, volume per candle, the highest and lowest price on the screen, the time until the candle ends. Big trades are see-through. The map of waiting orders and the price ladder are off until switched on. The page remembers the switches and panels
- 1-minute candles reach back 1,000 instead of 300, about 17 hours. That is within the 25 hours that the 5-minute candles already showed. Nothing older can be asked for, because those days are held back or exam days (D-033, D-036)
- Proof: `test_the_scripts_of_the_pages` (candles fill the height, looking back stops at what is loaded, averages by hand), `test_only_the_questions_of_the_page_reach_binance` (an older day is refused). Looked at in a browser with live data: BTC and WIF, all three lengths, 1440 and 390 px wide
- No test runs `live.js` itself, only the functions it uses. No other agent reviewed it
- Status: Done
- Decisions: none
- Next: the human decides whether longer candles are worth seeing more held-back days

## 2026-12-25: P10.10: the limits are in the backup, and the page says what a run takes (Claude Code)
- Did: the backup now copies `registry/limits.json` too, and the app also makes a copy when a limit is saved. Putting `registry` back from the backup brings the limits back with it. The Backup page lists the file
- It is no log, so a human may change it to anything at any time. Its copy is replaced by any whole file, but never by a damaged one, and the page says so. If the file is gone while its copy is there, the page says to put it back. The limits name the ideas by number, so they are only copied along with `ideas.jsonl`: those of another project, or of a record that starts again, can't take the place of the good ones
- Beside "Most tries for this idea" the Research page says: a backtest takes 1 try, a search as many as it has combinations, and a practice verdict on BTC and SOL up to 1,343. That is 13 windows of 100 combinations and 1 test each, and the 30 fixed settings. BTC's first whole day in the snapshot (2019-12-24) decides the 13; SOL joins later and adds none
- Also: the message about a damaged `limits.json` now says that the human repairs it, because an agent reads it too. The Backup page said that the runs of an agent are only copied at the next start; that is wrong since P10.5
- Proof: `test_the_limits_come_back_with_the_record`: set, change and take away limits, copy, restore; eight kinds of damage, a missing file and another project's file all leave the good copy as it was. `test_the_page_says_what_a_run_takes`: the number on the page is what `needed()`, which the MCP server uses, gives for the first and last hour of BTC and SOL as written in data-guard.md. No snapshot was opened. `test_the_limits_are_copied_when_they_change`. Looked at in a browser with demo data, 1440 and 390 px wide
- The app and the agent have no new way to start a run or to change a limit
- No other agent reviewed it
- Status: Done
- Next: the human's first real idea. P10.8, P10.9 and L.2 wait for the human

## 2026-12-25: P3.8: a flip opens at the open where the trade ended (Claude Code)
- Did: when an exit rule or `max_hold` ends a trade at an open, the other side may open at that same open (dsl.md §2), now also if Freqtrade rounded the exit to an older tick size. The compiled strategy used to compare the rounded exit with the open, so rounding could hide that they were the same. Now it notes for each exit, before it is rounded, whether it is at the open. Only `src/valain/dsl/codegen.py` changed. DSL hashes, file names and class names stay
- Found on the way, fixed by the same change: rounding could also move a take-profit that was hit inside the candle exactly onto its open. Then the other side opened at that open, before the target was hit: a small look into the future. It needs no change of the tick size, only a coarse one and a take-profit. In made-up prices with a tick of 0.1 at 100, a strategy with a narrow target had it 41 times in 603 trades. Stops and liquidations can't do it, because Freqtrade puts them on the tick size beforehand
- The same rule covers a price that jumped past the stop, the target or the liquidation price: that is an exit at the open too, as before
- Approved by the human: it may change trades of existing strategies. **The first real verdict was made before it.** A flip in it may have opened late or never; the documents and the code can't tell (verdict-rule.md §4). The look into the future can't be in it, because its strategy has no take-profit. It stands as it is and isn't run again
- Nothing else changes: at a constant tick size, the ten strategies of P3.7 with two time ranges, two fees and three hyperopts gave 20,402 equal trades with both compilers, and the bias gates said the same. On three coins whose tick size changes every month, with and without jumps, nine strategies gave 30,036 trades with the old compiler. Each first difference is one of the two mistakes (52 lost flips, 41 looks into the future), none is unexplained. And the new compiler gives the same times and reasons, for every trade, as a copy that never rounds an exit
- Proof: `tests/integration/test_exit_candle.py`, 12 new cases for both directions: a rounded exit by a rule and by `max_hold`; a target and a stop inside the candle; a jump past the stop and past the liquidation price. With the compiler before this change 6 of them fail. All 34 cases pass now, and so does `test_codegen.py`. The bias gates pass four strategies that flip, on prices with a changing tick size
- No other agent reviewed it
- Status: Done
- Next: P10.10

## 2026-12-25: P10.7: Research page (Claude Code)
- Did: `/research` in the app shows the runs of an idea side by side, newest first: what changed in the rules, tries, result after costs, deepest fall, and what just holding gave. Nothing is ranked. A picture has one dot per try. The settings over all tested days are compared with the luck line, `expected_best()` with the count and the variance of that verdict. A best try is only named beside that line; without a finished verdict there is none
- "Trades" opens the page with the candles in a sandbox that can load nothing and gets no answer from the app
- The human can set the most tries an idea may use (`registry/limits.json`). The MCP server works out the most tries a run can take and refuses it before anything starts. No tool of the agent can change that number. Budget and loss limit stay in the browser and change nothing
- Of an exam only its count is shown. The app still can't start a run
- Review by a fresh subagent: 0 critical, 2 high, 4 medium, 8 low. High: on narrow screens an older rule hid the luck line, while the best try still showed; and the page checked the whole record every ten seconds, which takes too long and too much memory once it is long. Medium, all fixed: a missing job file moved its tries to the run before; the text about the line said "white dots" where it means all tries; "What changed" left out removed rules, amounts and the kind of data; and a number that wasn't saved yet was put back during a run
- Second review, of the fixes only, by another fresh subagent: 3 low here, all fixed. A mistake while drawing ended the updates of the page for good and without a word; a limit that was typed but not saved went to an idea that was saved in between; and the chosen run lost the keyboard focus every ten seconds
- Live on this PC, with real Freqtrade on demo data: a verdict whose MCP server and its parent were killed after 6 tries ended by itself, with the same 54 tries and the same verdict as one that was left alone. In the record the two differ only in the clock times of the runs. In an earlier attempt the PC itself went off in the middle: that run shows as stopped, and its 13 tries are kept
- Known: the number a run is held to is the most it can take. That demo verdict was held to 56 tries and took 54, because its rules have only 56 possible values and a search never tries one twice. Only runs that name their idea can be held back. `limits.json` isn't in the backup. A practice page could send what is in it to a website by going there; a browser can't forbid that. No test runs `research.js` itself, only the functions it uses (`tries.mjs`)
- Proof: `test_a_run_past_the_most_tries_is_refused_and_the_page_shows_the_others`: for a backtest, a search and a verdict with two windows, the number said to be needed is what the registry gets, one less is refused, and nothing is written then. The luck line there equals the one worked out from the saved verdict. `test_a_practice_page_opens_in_a_sandbox`, `test_only_the_human_sets_the_most_tries`, `test_tries_of_a_run_that_died_and_nothing_of_an_exam`. In a browser with made-up data, 1440 and 390 px wide, with a run going and finished; from inside the sandbox every question to the app was blocked
- Status: Done
- Next: P10.8, P10.9 and L.2 wait for the human

## 2026-12-25: P10.6: Backtest page (Claude Code)
- Did: `/backtest` in the app shows the run that is going, from the file of its job: the days it learns on, how many combinations it has tried, the days it trades without having seen them, the account after real costs, and a log. A finished verdict is shown step by step, with what the costs did and the answer. "Watch it run again" replays it, and results can be hidden until the end. "Stop this run" asks twice; what was tried stays in the record
- An exam shows only its number and its window. The server sends the page nothing else, even if the file is damaged or held more. Nothing on the page names a best try, and nothing on it starts a run
- Left out of the design, as decided: "Edit rules", "Run on practice data" and "Go back to this version"
- Review by a fresh subagent: 0 critical, 1 high, 6 medium, 6 low. High: a verdict that ended early let the slider go on to steps that never ran, with the numbers of another one. Medium, all fixed: a damaged byte in the file of an exam could put its text into an error message; "Hide results" still showed win or loss by its colour; one odd file emptied the whole list; the tested days and the word "Trading" were wrong for a run that had ended early; and a window without trades was called a loss
- Second review, of the fixes only, by another fresh subagent: 1 medium here, fixed with a test. If the result of a window could not be written down, the page showed a total without it, and said so only in the log. Now it shows no total then, and compares its own total with the one of the report
- Known: while days are being traded the page can't say how far it is, because the engine doesn't tell. Runs from before P10.5 left no file. No test runs `backtest.js` itself, only the functions it uses (`runs.mjs`)
- Proof: `test_at_the_end_the_page_says_what_the_report_says` compares every number of the page with the saved verdict and its report. `test_an_exam_shows_only_its_number_and_its_window`, `test_an_odd_file_says_nothing_of_an_exam_and_hides_no_other_run`, `test_a_run_can_be_watched_and_stopped_but_not_started`, `test_the_app_can_not_start_a_run`. Looked at in a browser with made-up data, 1440 and 390 px wide, with a run going, finished, ended early, failed and stopped
- Status: Done
- Next: P10.7

## 2026-12-25: P10.5: job runner (Claude Code)
- Did: every backtest, hyperopt and verdict now runs in a program of its own (`src/valain/jobs/`, D-037). The MCP server checks what is asked for, writes the job into `build/jobs/` and starts the runner. The runner writes each step into the file of the job (`valain-job-v1`, `src/valain/jobs/README.md`), then the result, and makes the backup. `get_result` reads the files, also after a restart, and the new tool `list_jobs` shows the last 20 jobs. One run at a time, as before. An empty file `NUMBER.stop` stops a run; no tool of the agent can do that
- The registry format, the verdict and all numbers are the same: the verdict only got a callback that tells its steps. Of an exam the file holds its window, and nothing else
- Review by a fresh subagent: 0 critical, 1 high, 5 medium, 6 low. High: if somebody deleted `build/jobs/` during a run, a new job could get the number of the old one, and with it the old one's result. Now no job starts while a runner is alive, whatever the files say. Medium, all fixed: a stop at the very moment an epoch was logged could end as a FAIL with a saved report; a stop after the verdict was saved left a report for a "stopped" run; the agent is told not to open old exam results through `get_result`; the answer says so if the agent's program doesn't let a run go on without it; and the log no longer says "backup done" when there is none
- Second review, of the fixes only, by another fresh subagent: 1 high and 1 medium here, both fixed, each with a test. High: with the `python.exe` of a venv, which is what we use, the answer said "It goes on if your session ends" also when the agent's program takes the run with it. Medium: a stop while a long record was still being counted was told to the agent as a failed start
- Known: a program that starts the server in a Windows job object which nobody may leave (the Python MCP SDK does that) takes the run with it. If Docker hangs when you stop a run, there is no backup after it. If the server is killed in the moment between the start of a runner and its first step, and another job is asked for at once, the second one gives up after two minutes, and the first shows as stopped although it goes on
- Proof: `test_a_run_goes_on_without_the_server_and_its_parent` kills the server and its parent in the middle: the run ends by itself, with the same steps, results and number of tries as an undisturbed one. `test_the_human_can_stop_a_run`, `test_one_at_a_time_also_if_the_files_were_deleted`, `test_a_stop_comes_too_late_once_only_saving_is_left`, `test_a_run_that_was_killed_shows_as_stopped_and_counts`. Four fixes were undone on purpose, and a test caught each. The integration tests of the adapter, the server and the verdict pass with the pinned Freqtrade
- Status: Done
- Decisions: D-037
- Next: P10.6

## 2026-12-25: P3.7: an exit ends the trade in its candle (Claude Code)
- Did: Freqtrade rounds an exit to the tick size of the month of the entry. If the tick got finer since, that price could lie outside the candle. Then the exit waited, and the trade ended hours or days later. Compiled strategies now look at each exit just before Freqtrade rounds it, and don't round it if it would miss its candle: exit rule, `max_hold` and take-profit, also a take-profit in the last candle of the range. An exit that fits is rounded as before. The only code that changed is `codegen.py`
- Stop and liquidation: Freqtrade puts both on the old tick when the trade opens, so rounding them again changes nothing, and they can't miss. One exception: if the price jumps past them between two candles, the trade ends at the open, and that could miss. It did on made-up prices, and is fixed too
- Proof: `tests/integration/test_exit_candle.py`, 22 cases: long and short, 5m and 1h, normal and double fees, one hyperopt, and the other side opening in the candle of the exit. With the compiler before this change 21 fail: the exit rule on 1h, for example, ended the trade on 3 October at the end of the range instead of on 1 October. The other case checks that an exit that fits is still rounded. All 22 pass with the new one. The bias gates pass two clean strategies with such an exit. Before the review all 70 integration tests of that time and 509 unit tests passed (1 unit test is skipped on this PC). After it only this file and the unit tests of the compiler ran again, because no code changed
- Nothing else changes: ten strategies (the five examples and five that trade all the time), two time ranges and two fees on made-up prices with one tick size give the same trades in every field with the old and the new compiler, and so do three hyperopts: 20,402 trades. The bias gates say the same for five of them: four pass, one has too few trades for the check. Six of the ten strategies on prices with a tick that gets finer: 10,026 trades, all the same, because no exit there missed its candle. DSL hashes, file names and class names stay. The content of a compiled file changes, so its bias check runs again before the next backtest on real data. That is automatic
- The first real verdict was made before this. An exit in it may have come too late; the documents and the code can't tell (verdict-rule.md §4). It stands as it is
- Found on the way, not changed: if a rounded exit fits its candle but isn't exactly the open, the other side doesn't open there, as dsl.md §2 says. It opens at the earliest one candle later, and with a crossing rule never. It was like that before. New task P3.8, which waits for the human, because it changes trades of existing strategies
- Review by a fresh subagent: 0 critical, 0 high, 1 medium, 4 low. The medium one: these texts said that the other side opens one candle later, but with a crossing rule it never does (5 of 9 such trades in the reviewer's run). Corrected here, in the README and in verdict-rule.md, and P3.8 is new. Low: verdict-rule.md now says that later trades and the values of a training can change too; the README says that compiled files must not run with `--timeframe-detail`, and how much memory the candles take; and the reversal has a test of its own
- Status: Done
- Next: P10.5 to P10.7

## 2026-12-25: P10.4: backup (Claude Code)
- Did: the app copies all logs of `registry/` to a folder the human chooses on the new Backup page: at each start, after each saved idea, and when the button is pressed. It checks the chain first, never replaces a copy with a shorter or different log, and replaces in one step. Until a folder is chosen, or if a copy failed, every page says so in orange. How to put a copy back is on the page and in `src/valain/app/README.md`
- Review by two fresh subagents: 0 critical, 1 high, 10 medium, 17 low. High: when the copy was the damaged side, that log was never copied again and nothing said why. Now both sides are checked, and the page says which one is damaged and what to do. Medium, all fixed: the copy has a folder of its own (`valain-backup`), so it can't land in another project's record; the page keeps the last good copy of each log, also when the drive is gone; a drive that hangs is told and doesn't stop the app; a cloud program's own files do no harm; nothing is written if nothing changed; other spellings of the project folder are refused; the restore steps say what is missing afterwards; without a chosen folder the page no longer says that there was never a backup
- Known: runs that an agent starts are copied at the next start of the app, not at once. If `registry/` itself is lost, the choice of the folder is lost with it: the page then asks for it again. The page warns if the folder is on the same drive as the project; it can't see that two drive letters are one disk
- Proof: `test_backup.py`: a restored copy passes the check with the same last hash and goes on; seven kinds of damage leave the copy as it was and are told; a full disk, a missing folder, a copy that is open elsewhere, a stick that loses the end of a file, a damaged copy and a drive that hangs too. 23 deliberate faults: all are caught by a test. `test_app.py`: the folder is remembered, and each saved idea is in the copy. In a browser on the final code: a letter changed in the record and in the copy, an unplugged folder, and the restore steps of the page word by word, with the same last hashes afterwards. Looked at 1440 and 390 px wide. All with a temporary folder; the real registry has no backup folder yet, that is the human's choice
- Status: Done
- Next: P10.5 waits for the human

## 2026-12-25: P10.3: save idea (Claude Code)
- Did: the Live market page saves an idea with its reason, coin, last price, candle length and the server's time, only while the price is live. New log `registry/ideas.jsonl`, format `valain-ideas-v1` (`docs/spec/ideas.md`), chained like the trials and only added to. New Ideas page: each idea, how far it got, and its tries. New MCP tool `list_ideas`; the three `start_` tools take an optional idea number that must exist, and every run and bias check then carries it in its start line, like `exam`
- `Registry` and the new `Ideas` share the chain code (`Log` in `trials.py`). The lines of `valain-registry-v1` are the same as before, and the real registry still checks out with the same head
- Proof: `test_ideas.py` (a changed, removed or moved line is found; the hash worked out again from the spec; nothing but an idea gets in), `test_every_run_for_an_idea_is_counted_for_it` (all runs of a backtest, a hyperopt and a verdict), `test_app.py` (another website can't save or read ideas). Looked at in a browser, 1440 and 390 px wide. All tests and tries used a temporary folder; the real registry has no idea in it
- Review by a fresh subagent: 0 critical, 0 high, 2 medium, 9 low, all fixed or written down. Medium: an idea that took an exam was still shown as "In practice"; and nothing tested the rules that live in the page, which are now in `static/words.mjs` with `tests/unit/words_check.mjs`. It also ran old and new `Registry` side by side: 150 random logs came out byte for byte the same
- Known: any program on this PC can write into the log, so a reason is a note, not an instruction to the agent. The count per idea relies on the agent giving the number. The page shows how many tries have none
- Status: Done
- Next: P10.4

## 2026-12-25: P10.2: live market (Claude Code)
- Did: the human's live page moved into the app, with the look of their design. The feed (`static/feed.mjs`) hears live messages straight from Binance. Past trades, candles and the first order book come through our server (`market.py`), which only passes on four questions for four coins. The made-up demo feed is gone: without a connection the page says "No data", shows no current number and tries again
- Changed in the feed: a missing trade shows by its number and is asked for; the page says "Live" only when trades, candles and order book are all there; silence or old news on either of the two connections counts as a loss; and a candle that was loaded too early is finished later. That last one came out of the live check
- Review by a fresh subagent: 0 critical, 1 high, 5 medium, 12 low. Fixed, except for what is under "Known". High: a background tab kept an old price in its title. Medium: "Live" didn't look at how old the news was; a cut threw away the older 5-second candles; the ladder showed far too small amounts where the order book isn't known; the tests missed 16 of 17 deliberate faults; and a connection that keeps dropping could have asked Binance too often. Second round: 1 high, new in the fixes: the page never went live if Binance's order-book snapshot was a little older than the newest change. Fixed, with the 6 low ones
- Not in the design, so left out: open interest, mark price, the biggest trade, the filter and the pause button of the old page
- Proof: on this PC, for BTC and SOL, the 5-second candles of full minutes added up to Binance's own 1-minute candle, traded and bought, also for minutes in which the connection was cut. `tests/unit/feed_check.mjs` runs the feed against a made-up Binance: missing trades, an order book out of step, a cut, silence, old news, and the arithmetic of the chart (`static/scale.mjs`). It catches 51 of 52 deliberate faults; the other one has no effect. `test_market.py`: no other question reaches Binance. Looked at in a browser, 1440 and 390 px wide
- Known: Binance can count a trade right at the border of a minute in the neighbouring one (often for BTC, numbers in the app's README). Drawing needs a mouse, pen or finger, and the tool buttons are 40 px wide on a phone, not 44
- Status: Done
- Next: P10.3

## 2026-12-25: P10.1: app shell (Claude Code)
- Did: `python -m valain.app` starts a small server and opens the browser; on Windows a double-click on `Valain.cmd` does the same. Five pages with the slim page bar on the right. None is built yet, so they say "Later". Code: `src/valain/app/`, how it keeps others out: its README
- Decided by the human: D-035 (the app, with `starlette` and `uvicorn` as our own packages, no version changed), D-036 (the held-back days end on 2026-12-31; no code changed), and that "the same money" and the page of an exam stay as built (P9.5)
- Proof: `tests/unit/test_app.py` asks the real server on a free port: every page, ten kinds of foreign requests refused, the content policy, and that the app imports nothing that can start a run. `Valain.cmd` started it on Windows with only `C:\Windows` on the PATH, and the port was open on 127.0.0.1 only. Looked at in a browser, 1440 and 390 px wide
- Review by a fresh subagent: 0 critical, 0 high, 3 medium, 8 low. All are fixed. The medium ones: the test that the app can't start a run missed relative imports; a browser that blocks kept the server from starting; and the README sent people from WSL to the double-click file, which needs a setup made in Windows
- Status: Done
- Next: P10.2

## 2026-12-25: P9.5: honest numbers (Claude Code)
- Did: the practice page and the page of a verdict compare the idea with simply holding the same coins over the same days (long, no leverage, after fees and real funding), and say plainly if the idea did worse. They also show the number of trades, the longest losing streak, the deepest fall, and the loss if all open stops were hit at one time. Warnings below 30 trades, and if the stop is more than 5 times the take-profit. Code: `src/valain/validation/honest.py`
- `reports/practice/index.html` lists every result, newest first, without a ranking
- No check uses any of it: `test_the_honest_numbers_are_for_information_only`
- "The same money" is my choice: the most the idea could have in its trades at one time, within its wallet. The page shows the result for the whole wallet too (practice.md §5). The human may want another one
- Shared code: the rule about which funding payments count (D-019) moved into a function in `costs/funding.py`, so that holding uses the same one. No number changes
- Proof: each number against a calculation by hand in `tests/unit/test_honest.py`. Example on made-up prices: `docs/example-practice.html`, looked at in a browser: wide, phone width, light and dark
- Review by a fresh subagent: 0 critical, 1 high, 4 medium, 6 low. All are fixed except one low one, which is a question for the human. High: an error in these numbers could throw away a finished verdict. Now none can (`test_no_error_costs_a_result`). Medium: the loss at all stops didn't say that market impact and funding are missing; "the same money" could be more than the wallet; one odd JSON file could stop the overview; and holding counted a funding payment at the very end of the days, which after the last practice day belongs to the first exam day. The reviewer looked at the fixes too: 0 critical, 0 high, and 4 low ones, which are fixed as well
- The question: the page of an exam also shows what holding made, with the first and last price of each coin. No exam is taken now (D-034), so nothing depends on it yet
- Status: Done
- Next: for the human: the choice of "the same money", the question above, and P3.7

## 2026-12-25: P9.4: trades on candles (Claude Code)
- Did: `start_backtest` and every verdict that isn't an exam save a page in `reports/practice/`: each coin's candles with every entry, exit, stop and take-profit, what ended the trade, its profit after real costs, and the prices in the strategy's rules as lines. A list jumps to each trade. The JSON file beside it has the result without the candles. How it works: `docs/spec/practice.md`
- Exam days and the holdout of real data are refused before a price is read. An exam gets no candle page
- Size: at most 10 MB. If all candles are too many, the strategy's own ones are only there around the trades, and the page says what was left out. Four years of 5m candles for three coins with 6,066 trades: 7.6 MB
- Proof: `test_no_exam_day_of_real_data_is_ever_drawn`, `test_exam_days_need_an_exam`, `test_each_line_is_what_the_rules_see` (the lines against the second implementation of the language), `test_every_candle_and_line_is_there`, `test_a_page_stays_small`. Looked at in a browser: wide, phone width, light, dark, and with the largest page
- Shared code: `levels()` in `costs/fragility.py` is the stop and target that the cost stress already used, moved into a function. No number changes
- Review by a fresh subagent: 0 critical, 0 high, 2 medium, 7 low. All are fixed. The medium ones: larger candles were missing at the left edge of the view, and a line that has 1h values inside an average of 5m candles was missing for the first days of each window. Also new: lines go on through a pause in the data as in the engine, a trade that ends after the days it is given is refused, and the trades are kept in the JSON file if the page can't be drawn
- Status: Done
- Next: P9.5

## 2026-12-25: P3.6: no trade vanishes at the end of a time range (Claude Code)
- Did: Freqtrade ends an open trade at the open of the last candle, rounded to the tick size of the month of the entry. If the tick got finer since, that price could miss the candle, also a wide one, and the trade was gone from the results. Compiled strategies now remember the last candle of the run and don't round there if the rounded price would miss. This covers backtests, both fees, every training and test window and each cut run of the bias gates
- Also found: the bias gates cut the data one candle after each entry. So they could take a trade opened in the last candle of a month for one that needs later candles, and block a strategy that does nothing wrong. Fixed by the same change
- Proof: `tests/integration/test_range_end.py`: 16 cases (long and short, 5m and 1h, wins and losses; backtest, hyperopt, bias gates). All 16 fail with the compiler before this change and pass with it
- Nothing else changes: ten strategies (the five examples and five that trade all the time), two time ranges and two fees on made-up prices give the same trades in every field with the old and the new compiler, and so do a hyperopt and the bias gates. File names, class names and DSL hashes are the same. The content of a compiled file changes, so its bias check runs again before the next backtest on real data. That is automatic
- The first real verdict: a trade may be missing in it. The documents and the code can't tell (verdict-rule.md §4)
- Left as it is: in the middle of a run, an exit whose rounded price misses its candle isn't filled there. The trade doesn't vanish, but it can end days later, with another result. New task P3.7 (`src/valain/dsl/README.md`)
- Review by a fresh subagent: 0 critical, 0 high, 2 medium, 3 low. Both medium ones were about these texts: the last candle needn't be narrow, and "a little late" was too mild. Both are corrected, and the test now has a wide last candle too. Of the low ones, a target in the last candle is in P3.7 as well; an error inside `bot_loop_start` would be swallowed by Freqtrade, but nobody found an input that causes one; and cases with several pairs were tried by the reviewer and hold, without a test of their own
- Status: Done
- Next: P9.4

## 2026-12-25: P9.4: decision on exams (Claude Code)
- Did: recorded the human's decision D-034: option A with more days. No exam rule now, every full verdict stays "not final", and no exam is taken. An exam can only turn an idea down; only days that nobody has seen can make a result final (L.2, still `After go`). The README, the specs and the MCP texts say so. New tasks P9.4 and P9.5; P3.6 is claimed.
- Proof: `make check` by hand; no check, limit or cost changed.
- Status: Done
- Decisions: D-034 accepted
- Next: P3.6, then P9.4 and P9.5

## 2026-12-25: For the morning (Claude Code)
**Done and merged**
- Decisions D-031, D-032 (option A) and D-033, and the P7.6 finding in the release notes (PR #46)
- P7.9: practice days and counted exams (PR #47)
- P7.10: study of three exam rules, on simulated results only (PR #49)
- P2.8: SXP and AERGO can be backtested (PR #48)

Each PR of a task was reviewed by a fresh subagent, with no critical or high finding left open. Nothing ran on real data. `registry/main/` still holds 1,520 trials with the same last hash.

**Blocked:** nothing in these tasks. P8.3 still waits for somebody to try Cursor.

**What you must do**
1. **Decide on D-034, the exam rule.** None of the three rules is good enough, and no rule can meet both criteria on 731 days. You choose what gives: good ideas fail more often, at most two exams, or more days. Proposed: accept no rule yet, and test a repaired one first.
2. **Take no exam before that.** Each one raises the bar for all later ideas. Practice is free.
3. **Run `make listing` once** for the real files. The exact command for this PC is in data-guard.md §13. Until then SXP and AERGO are missing in every verdict on real data.
4. **Cut the holdout** (data-guard.md §11), if you haven't yet. An agent may not look.
5. A bug found on the way is a task of its own now, P3.6: in rare cases a trade that is still open when a test period ends vanishes from the results. It was there before today, and it could have touched earlier runs.
6. When you like: try Cursor (P8.3), the posts (P9.2), and the validation track (V.1 to V.8).

## 2026-12-25: P2.8: delisted pairs can be backtested (Claude Code)
- Did: SXP and AERGO get what Freqtrade lacks for them, as data files (D-026, option B). New `src/valain/data_guard/listing.py` (`make listing`, the last step of `make data`) writes Binance's market list and the margin table once more with both pairs in them; existing files and entries never change. Tick sizes come from the snapshot's candles, the margins from the official image 2025.11, whose digest is recorded (data-guard.md §13). The adapter lays that margin table over the container's own, and the hash of both files is in the registry and in every report. A trade that is open at a delisting is settled at the last price with the exit reason `delisted`, and its money is free from then on. After a second launch a pair needs a new warm-up. The cost stress counts the whole last candle of such a trade. The MCP server trades these pairs as soon as the files exist, and says what is missing until then.
- Proof: `tests/integration/test_delisting.py` in the pinned Freqtrade, on made-up prices under the names SXP and AERGO: long on 1h and short on 5m are settled at the last close, and BTC can only open afterwards because 900 of the 1,000 USDT are free again; a stop, a take-profit, `max_hold` or an exit rule that comes earlier in the last candle counts; AERGO waits for its new warm-up; the bias gates work across a delisting; and all three coins are in one verdict, whose report has both hashes. Without a delisting, generated strategies trade as before (`tests/integration/test_codegen.py`).
- Found on the way: a first version added two columns only if the last candle was in the data. Freqtrade's look-ahead check cuts the data and then crashed. Now the columns are always there, and a test covers it.
- Review by a fresh subagent: 0 critical, 1 high, 2 medium, 6 low, all fixed or written down. The high one: Freqtrade rounds an exit to the tick of the month of the entry. If that missed a narrow last candle, the settled trade vanished from the results together with its loss. Now a settlement isn't rounded. The medium ones: the bias check blocked a clean strategy if a trade opened two candles before a delisting, and a newer market list locked the delisted coins out. The new tests for these fail with the old code.
- Status: Done. On the real files the human runs one command (data-guard.md §13); nothing ran on real data.
- Decisions: none new; D-026 is built
- Next: the human runs `make listing`; then the next exam can have all five coins

## 2026-12-25: P7.10: no exam rule is good enough yet (Claude Code)
- Did: compared three rules that judge the 731 exam days alone, on simulated daily results only (docs/spec/exam-rule.md, `tests/fixtures/exam_rule.py`). The design was committed and pushed first (`2d2960b`), and the study ran once. Then a fresh subagent tried to beat the leading rule (`tests/fixtures/exam_rule_attacks/`).
- Result: none is good enough. "Spent", 5% / (k × (k + 1)) at exam number k, leads. With normal days it keeps luck at 4.3% over 20 exams, but in 5 of 7 cases luck gets past it more often than the 5% allowed. An idea with a true Sharpe ratio of 2 passes exam number 2 in only 67% of the cases. A hidden big loss gets past all three. And no other rule can meet both criteria on 731 days: the human has to accept a lower pass rate, fewer exams or more days.
- The attack beat it: ideas without skill with about 5 trades in two years pass exam number 2 in 25% of the cases instead of 0.83%. A calculation by hand agrees (62% for five trades of a fair bet that wins 2% or loses 20%). A minimum number of trades alone doesn't stop it. The table of P7.6, fitted on practice days only, does not beat it: 0.05% to 0.22%.
- Proof: 19 unit tests on the rules, the seeds and the cases (`tests/unit/test_exam_rule.py`); each result can be made again from its seed. Study and attack took about 27 minutes on the clock, with 4 to 6 processes at once; added up over the processes, roughly the 2 hours allowed.
- Status: Done. No check of a verdict changed.
- Review by a fresh subagent: the numbers hold (it worked them all out again from the raw results, and made samples of the study and the attack again from their seeds). 0 critical, 1 high, 3 medium, 6 low, all about how the numbers were read. All fixed, and confirmed by the reviewer, whose second look found 1 medium and 5 low ones, fixed too. The high one: D-034 didn't say that no rule can meet both criteria on 731 days.
- Decisions: D-034 (Proposed): accept no rule now; choose what gives, and test a repaired rule before the next exam
- Next: the human decides on D-034

## 2026-12-25: P7.9: practice and exam (Claude Code)
- Did: on real data ideas are now improved on practice days (up to 2023-12-31) and judged in exams. `start_backtest` and `start_hyperopt` refuse exam days, and the engine interface refuses every run on them that belongs to no exam. `start_verdict` uses practice days only, and its result is titled PRACTICE and is never a PASS. With `open_exam` it is an exam: the first call starts nothing and says what it costs and how many exams there were. The report, the JSON and the page show the exam number, and every full verdict on real data is "not final" until a rule for exams is accepted. The instructions for the agent and `list_data` explain it. No check, limit or cost changed.
- Proof: `test_exam_days_need_an_exam` (through the MCP server: each refusal, PRACTICE by default, the warning before the exam), `test_practice_and_exam` (no run of a practice verdict sees an exam day; a crashed exam counts), `test_exam_days_of_real_data_need_an_exam` (the engine interface), `test_the_three_answers` (the same results on practice days are never a PASS), `tests/unit/test_exams.py` (the count, and the format `valain-registry-v1` holds it). `count_exams()` on `registry/main` gives 1: the first verdict. Nothing ran on real data.
- Status: Done
- Review: round 1 by a new subagent: 0 critical, 0 high, 0 medium, 7 low, all fixed or written down as a limit. It tried time zones, days off by one, crashes at the first bias check and four weakened versions of the code; the tests caught each of those. Fixed: an exam without anything to tune no longer gets a number; the report says which days an exam was allowed to use, not that it used them; every result on real data now says how many exams were taken; a damaged registry no longer hides the coins in `list_data`; the JSON is format 2, because `final` means more since D-033.
- Decisions: none new; D-033 is built
- Next: P7.10

## 2026-12-25: P7.9: decisions for the research mode (Claude Code)
- Did: recorded three decisions of the human. D-032: option A, the DSR and the PBO stay, D-027 is unchanged, and research mode comes before L.1 and L.2, which stay `After go`. D-031: if both the DSR and the PBO miss their limit and all the rest is met, the answer is NOT PROVEN; the code already did that. D-033 (new): practice days end on 2023-12-31, exam days are 2024 and 2025, the holdout stays. New tasks P7.9 and P7.10. The finding of P7.6, that a rule read off the tested days can pass, is now in the release notes of v0.1.0 too; the GitHub release gets it as one paragraph after the merge. The tag isn't moved.
- Proof: docs/DECISIONS.md, docs/release-v0.1.md. Only texts changed. `test_the_three_answers` has covered the case of two missed limits since P7.8.
- Status: Done
- Review: round 1 by a new subagent: 0 critical, 0 high, 4 medium, 6 low, all fixed. Medium: this entry said that the GitHub release was changed already; D-033 named Rule I7 for moving the dates, which the human hadn't decided; the task of P7.9 left out some of what it needs; and D-033 didn't say that the tools don't enforce it yet.
- Decisions: D-031 (one case confirmed), D-032 and D-033 accepted
- Next: P7.9, the code

## 2026-12-24: P7.6: no second check is good enough yet (Claude Code)
- Did: a study, simulation only: what does a second check add once the DSR has passed? Four candidates, 17 cases, 718,000 made-up histories. None is good enough. Today's PBO lets through most of the luck in padded ranges and rejects nearly all edges that work with every value. The mix (the average of the 30 random configurations must pass a stricter DSR) stops luck best. Then a new subagent tricked it: a rule read off the tested days gets past the DSR and the mix every time, and past the DSR and today's PBO rule in 98% if the range is shaped for it (22% if not), without any skill. README and verdict-rule.md §4 now say so.
- Proof: design committed before any result (`1c03f36`, corrected after a review in `4f1ac84`, made faster in `b357016`); results, attack and seeds in `docs/spec/second-check.md`; `tests/unit/test_second_check.py` checks the simulation against brute force and against the real `pbo()`, and repeats one history of the strongest attack. The study was stopped once for speed and interrupted once by a restart of the PC; both are written down there.
- Status: Done
- Review: of the design, before any result: 1 critical, 3 high, 1 medium, 1 low, all fixed before the run. Of the result, by another new subagent, who worked out the whole table again from the raw files and repeated parts of the study and of the attack: 0 critical, 1 high, 6 medium, 5 low, all fixed. High: D-032 didn't say that today's PBO stops most attacks whose range isn't shaped on purpose, and that the mix doesn't.
- Decisions: D-032 (Proposed): keep the rule, and put the work into days that nobody has seen
- Next: the human decides D-032

## 2026-12-24: P9.3: the report page (Claude Code)
- Did: every verdict now also saves a page for the browser next to its report, made from the JSON of P7.7 alone (`validation/page.py`): the answer and the reason, each check against its limit, the balance with its deepest fall, the windows, the result by coin, by long and short and by kind of cost, the attempts, the gaps in the data, the missing coins and all hashes. One file, no server, no network, no new dependency.
- Proof: `tests/unit/test_page.py`: every part is there with numbers worked out by hand, made-up data is labelled, a hostile strategy text can't change the page, and nothing in it can load anything. The example `docs/example-report.html` is a verdict on demo data (made-up prices) through the pinned Freqtrade. Looked at in Chrome: wide and at phone width, light and dark.
- Status: Done
- Review: round 1 by a new subagent, who worked out the numbers of the example again from its JSON and tried 420 hostile texts: 0 critical, 0 high, 4 medium, 5 low, all fixed. Medium: a lone carriage return in a comment could look like a rule of the strategy; a mistake in the page would have cost the agent its answer after hours of work; a walk-forward that broke off was described as complete; on a phone the column "met" was outside the screen.
- Decisions: none
- Next: P7.6

## 2026-12-24: P7.8: three answers (Claude Code)
- Did: a verdict now answers PASS, NOT PROVEN or FAIL (D-031), and one sentence under the title says which check decided. Also in the JSON (`answer`, `reason`), in the texts for the agent, in the README, and in CLAUDE.md where its aims (§2) and its pipeline (§4) named only two answers.
- Proof: `test_the_three_answers` goes through the ways to miss each check. PASS has its old conditions: `passed` wasn't touched, and `test_the_decision` still holds on every limit. Apart from the title and that sentence, today's report equals the one that v0.1.0 wrote.
- Status: Done
- Review: round 1 by a new subagent, who compared the answers with a version of the rule of their own in 12,000 combinations: 0 critical, 0 high, 2 medium, 3 low. Medium: in two cases the sentence hid the real reason behind "something went wrong" or named the bias gates although nothing had run; it now quotes the problem, and names the loss too. Not fixed, because it is rare and harmless: a DSR that misses its limit by less than 0.0000005 is shown rounded to the limit.
- Decisions: D-031 accepted
- Next: P9.3

## 2026-12-24: P7.7: the daily results of every verdict (Claude Code)
- Did: every verdict now also saves a JSON file next to its report: the daily changes of the account at normal and at double fees, each trade with its costs split up, the random configurations day by day, the checks with their limits, the gaps in the data, and all hashes. The keys are in verdict-rule.md §4.
- Proof: no number changed: `tests/fixtures/verdict_v0.1.0.md` was written by the code of the tag v0.1.0, and today's report must equal it (`test_the_report_has_all_that_rule_i5_asks_for`). The file is complete: DSR, PBO, variance and Sharpe ratios worked out from the JSON alone are the same to the last digit (`test_the_saved_results_give_the_same_verdict_again`). In the pinned Freqtrade the parts of each trade lead back to its two prices (`tests/integration/test_verdict.py`, run on this PC and in CI).
- Status: Done
- Review: round 1 by a new subagent: 0 critical, 1 high, 0 medium, 5 low, all fixed. High: the new test failed in CI, because the hash of the made-up prices is another one on Linux; it is now left out of the comparison, like the hash of the log. The numbers are the same there.
- Decisions: none
- Next: P7.8

## 2026-12-24: P9.1: v0.1.0 released (Claude Code)
- Did: merged the decisions (#41), tagged the merge commit `5f2d436` as v0.1.0 and published the release, as approved by the human. No post anywhere.
- Proof: https://github.com/agunkokaa-dev/valain/releases/tag/v0.1.0. The links in its text lead to the files at that tag.
- Status: Done
- Decisions: none
- Next: P7.7

## 2026-12-24: P9.1: decisions for the release (Claude Code)
- Did: recorded two decisions of the human. D-030: option A for v0.1, the rule stays; D-027 stays as it is until P7.6 is decided. D-026: option B, and Rule F1 now allows laying a data file (market list, margin table) over the one in the container if its hash is in every report. New tasks for v0.2: P7.6, P7.7, P7.8 and P9.3.
- Proof: docs/DECISIONS.md, Rule F1 in CLAUDE.md. Only texts changed.
- Status: In progress: the tag v0.1.0 and the GitHub release follow on the merge commit. The human approved both and accepts that Cursor is untested.
- Decisions: D-026 and D-030 accepted
- Next: tag and release, then P7.7

## 2026-12-24: P9.1: ready to tag v0.1 (Claude Code)
- Did: version 0.1.0 in `pyproject.toml`, `uv.lock` and the package. `docs/release-v0.1.md`: what is in it, what we have seen so far, and the known limits. The README lists Cursor as untested, and says that an edge that works with every value fails.
- Proof: `test_the_version_is_the_same_everywhere`; `tests/unit/test_readme.py` now also checks the commands, links and words of the release notes (Rule S3).
- Status: Blocked: only the tag and the release are missing, and both are for the human. No tag, release or post was made.
- Review: round 1 by a new subagent: 0 critical, 0 high, 4 medium, 3 low, all fixed or noted. Medium: three known limits were missing in the release notes, and one sentence repeated advice that an earlier review had removed from the README. Round 2 by another one: 0 critical, 0 high, 0 medium, 4 low, all fixed.
- Decisions: none
- Next: human: D-030 with the review of D-027, D-026 (then P2.8), cut the holdout of the new snapshot (data-guard.md §11), try Cursor once (P8.3), and tag v0.1.0. In the text of the GitHub release, link to `docs/release-v0.1.md` instead of pasting it: its links only work inside the repo.

## 2026-12-24: P7.5: a planted edge (Claude Code)
- Did: `tests/fixtures/planted_edge.py`: two made-up coins with the same random prices, one with trends in them, and the strategy of the first real verdict on both. The design, with the true Sharpe ratio after costs (about 4.6) and the expected result, was committed before any run (`3845686`, `9586f9f`). Then one full verdict each, in the pinned Freqtrade, with the rules for real data.
- Proof: verdict-rule.md §5. **Strong edge: DSR 1.000000 ok, PBO 0.354468 FAIL, flagged 0.0000% ok, 16 files through the bias gates, no problems. No edge: DSR 0.000000 FAIL, no PBO because 0 of 29 configurations earned (FAIL, and the one problem), flagged 0.5102% ok, 18 files through the bias gates.** 3,040 trials, all in `registry/dev/`; `python -m valain.registry.trials` says OK. Reports in `reports/planted/`. `tests/unit/test_planted_edge.py` checks the made-up prices and the calculation of the true Sharpe ratio by hand.
- Status: Done. Any outcome counted. No run crashed, none was repeated, and the design wasn't changed.
- Review: the design, before the first run, by a new subagent: 0 critical, 0 high, 0 medium, 4 low, all fixed. The results, round 1 by another one: 0 critical, 1 high, 3 medium, 1 low, all fixed. High: the text said that a stronger edge wouldn't help the PBO, which nobody had measured; it does help, but only at Sharpe ratios far from realistic. The script behind the tables of D-030 is now in the repo: `tests/fixtures/pbo_options.py`. Round 2 by another one: 0 critical, 0 high, 2 medium, 3 low, all fixed: wording in D-030 that made one option look worse, and the PBO better, than measured.
- Decisions: D-030 (Proposed): what to do about an edge that works with every value. The human also reviews D-027 now.
- Findings: the verdict doesn't recognise this edge, and the PBO is the only reason. It was expected from a calculation before the first run. At realistic strengths an idea will rarely pass today unless some of the values it tunes are clearly better than the others.
- Next: P9.1, everything for the release but the release itself.

## 2026-12-24: P7.4: the report says that the coins are hand-picked (Claude Code)
- Did: every verdict report on real data and the README now say that the universe is five hand-picked coins, not a fair sample of all Binance perps, so even a verdict without "not final" can carry selection bias. Also in verdict-rule.md §4.
- Proof: `test_the_report_says_that_the_coins_are_hand_picked`, `test_the_readme_says_that_the_coins_are_hand_picked`. No rule or number of the verdict changed. The report of the first verdict stays as it was written.
- Status: Done
- Review: round 1 by a new subagent: 0 critical, 0 high, 0 medium, 2 low, both fixed: the test left out one of four kinds of report, and one sentence was too broad.
- Decisions: none
- Next: P7.5 (a planted edge).

## 2026-12-24: P7.4, P2.7: the human's decisions (Claude Code)
- Did: PRs #28 to #36 are merged into `main`, in order, as the human approved. Recorded the human's decisions: D-003, D-024 and D-028 as proposed; D-027 option C for v0.1, to be reviewed after P7.5; D-029 option B. Rule D2 in CLAUDE.md now covers `data/raw/` too, with only the L1 tools, run by the human, as the exception. New task P2.8 for option B of D-026. The specs no longer call these rules "Proposed".
- Proof: each merge left `main` with exactly the content that was tested on the branch, and `git merge-base --is-ancestor 372b93e origin/main` is true. No code changed: the verdict already used all of these options.
- Status: Done
- Review: round 1 by a new subagent: 0 critical, 0 high, 2 medium, 2 low, all fixed. Medium: the MCP server still told agents to run `make data`, which Rule D2 now forbids; P2.8 could have started if D-026 were accepted with option A.
- Decisions: D-003, D-024, D-027, D-028, D-029 (Accepted by the human). D-026 stays Proposed.
- Next: the report and the README say what the five coins are; then P7.5 (a planted edge).

## 2026-12-24: P9.1: docs, examples and demo (Claude Code)
- Did: the five examples of dsl.md as files in `docs/examples/`, with a short guide. `docs/demo.md`: a real Claude Code session with only the Valain tools, from an idea in plain words to a verdict on made-up data. The README links both.
- Proof: `test_the_examples_are_those_of_the_language_description` keeps the files equal to the spec, `tests/unit/test_readme.py` checks every command and link, also in the demo. `make check` green. On this computer, with the whole build: all commands of `make check` and `make test-integration` (22 passed), run by hand because there is no `make` here. Both exit 0, and both are green in CI.
- Status: Blocked. Only the tagged release is missing, and that is for the human ("P9.1 without the release").
- Review: round 1 by a new subagent: 0 critical, 1 high, 1 medium, 2 low, all fixed. High: the demo said that fees and funding explain the gap between the engine's figure and the one after real costs; they are in both, and the gap is market impact. Round 2: 0 critical, 0 high, 0 medium, 1 low, fixed.
- Final audits, each by a new subagent. (1) The whole repo against CLAUDE.md §6 and §8: 0 critical, 2 high, 1 medium, 5 low. High: the new test of `make data` started the real `uv`, and so most likely the real downloads, on GitHub's machines, because `uv run` hides the test's stand-in; the README said that the holdout's days "move", but `data/raw` keeps them. (2) A newcomer with the README, a clean clone and only the seven MCP tools: a verdict (FAIL, made-up data, 72 trials) in 4 min 58 s; 0 critical, 0 high, 1 medium, 7 low. All fixed on the P2.7 branch, except two: the version number belongs to the release, and four older entries of this log name tests that were renamed later. Round 2 of the audit, by another new subagent: 0 critical, 0 high, 1 medium, 4 low, all fixed.
- Decisions: D-029 (Proposed)
- Findings: the test above ran in 5 CI runs for up to 20 minutes until they were cancelled. The logs don't show how far it got, but it most likely fetched archives of Binance Vision onto GitHub's machines. These are thrown away after a run, and the workflow stores nothing.
- Next: human: merge the pull requests in order, decide on the Proposed decisions, cut the holdout of the new snapshot (data-guard.md §11), and make the release.

## 2026-12-23: P2.7: README and one command (Claude Code)
- Did: `README.md` for the public repo: what Valain is and isn't, how to try it with made-up data, how to use it with real data, the licence of the data, and the known limits. `make data` runs the whole data guard, from nothing to a frozen snapshot, and stops at the first error.
- Proof: the repo is public: https://github.com/agunkokaa-dev/valain. `tests/unit/test_readme.py`: every command and every link in a README exists, and the steps of `make data` are in the right order.
- Status: Done. No release, tag or post was made. The README is public once the PRs are merged.
- Review: round 1 by a new subagent: 0 critical, 3 high, 5 medium, 4 low, all fixed. High: the way through Git Bash failed at the first step of `make data`; a second `make data` on a later day changed the raw data, after which the holdout couldn't be cut any more (it now refuses to start once there is a snapshot); the README said that all five coins are compared between two sources, but the two delisted ones have only one. Round 2: 0 critical, 0 high, 4 medium, 2 low, all fixed: `make ft-download` alone refuses too, and an interrupted freeze can be repeated. The fixes of the final audits (see P9.1) are on this branch too, and were reviewed again: 0 critical, 0 high, 1 medium, 4 low, fixed.
- Decisions: D-029 (Proposed)
- Findings: `make data` as one command was never run here, because this computer has no `make` and a full download takes hours. Each of its steps ran on real data in its own task.
- Next: P9.1 (docs, example strategies, demo; without the release).

## 2026-12-23: P8.3: the whole path from an agent (Claude Code)
- Did: `.mcp.json` connects Claude Code to the server. `make demo` makes a project folder with made-up BTC prices, so the path can be tried without a download. How to connect Claude Code, Cursor and others: `src/valain/mcp_server/README.md`.
- Proof: a new Claude Code session (2.1.357) got an idea in plain words and only the seven MCP tools, no files and no shell. It read the language, wrote and compiled the strategy, started one verdict and reported it: FAIL, as always on made-up data. 21 turns, 5.6 minutes, 72 trials in the demo's `registry/dev/`. The project's own `.mcp.json` also connects. `make check` and the integration tests are green in CI.
- Status: Blocked for Cursor only: it isn't installed on this computer. The instructions for it come from its documentation and were never tried.
- Review: round 1 by a new subagent: 0 critical, 0 high, 5 medium, 7 low, all fixed. The demo folder now has its own `mcp.json`, so nobody has to change a tracked file, and every answer on made-up data says so.
- Decisions: none
- Findings: the agent noticed that the report marked "2 files passed" of the bias gates as FAIL without a reason. Fixed in P7.4. A CI run of P8.1 failed once because Gate's server sent no leverage tiers to the older funding test (P1.5), which needs the internet. The other run of the same commit passed.
- Next: P2.7 (README and one command).

## 2026-12-23: P8.2: MCP is the only way in (Claude Code)
- Did: closed the ways around the registry. The compose service for tests no longer mounts `data/snapshots`, and the one for downloads can only run `download-data`, so no command in this repo starts a backtest on real data by hand. Runs on real data are refused if they would be logged anywhere but in the registry of the project folder that holds the snapshot. A backtest or hyperopt answer ends with the trial count and the last hash of the registry.
- Proof: `tests/unit/test_only_way_in.py`: whenever the engine runs something for any tool of the server, its registry entry is already there, and a container starts only after its entry. Only the adapter starts programs, and only `run()`, `hyperopt()` and `check_bias()` call it. `make check` green (298 tests); `make test-integration` green in the CI of the pull request.
- Status: Done
- Review: round 1 by a new subagent: 0 critical, 2 high, 6 medium, 1 low, all fixed or written down. High: code in another folder logged real runs in `dev/` (fixed in P7.4: all data is real unless it was frozen as made up), and the test stopped at the first container, so it proved less than it said. Round 2: 0 critical, 1 high, 4 medium, 3 low, all fixed. High: a worktree with a linked `data` folder got a registry, and so a trial count, of its own. Round 3: 0 critical, 0 high, 1 medium, 3 low, all fixed.
- Decisions: none
- Findings: someone with write access to the computer can still start Freqtrade by hand with a command of their own, or use a second project folder. That can't be prevented here, and it makes a later verdict too lenient.
- Next: P8.3 (the whole path from Claude Code and Cursor).

## 2026-12-23: P8.1: MCP server (Claude Code)
- Did: new `src/valain/mcp_server/server.py` with seven tools: list the data, read the strategy language, compile a strategy, start a backtest, a hyperopt or a verdict, and get the result. Long runs are jobs, one at a time. Added the approved SDK `mcp`, locked at 2.3.0 (D-025). The adapter no longer lets Docker read the server's input, where the MCP messages arrive. What each tool does: `src/valain/mcp_server/README.md`.
- Proof: `test_every_tool_works` (a client calls every tool, with a made-up engine), `test_it_speaks_over_standard_input_and_output`, and `test_backtest_and_hyperopt_over_stdio` with the pinned Freqtrade. `make check` green (296 tests).
- Status: Done
- Decisions: D-025
- Findings: MCP clients pass on only a few environment variables. Without `PROGRAMFILES`, Docker on Windows doesn't find `docker compose`, so the server sets it. The newest SDK (2.4.1) was a few hours old, so the lock has 2.3.0 from October, without known security problems in the OSV database.
- Review: round 1 by a new subagent: 1 critical, 3 high, 8 medium, 5 low, all fixed. Critical: a coin name with a path in it could make the verdict open a file in another folder, also the holdout (shown on made-up data only; fixed in P7.4). High: a second text of the same strategy replaced the file of a running verdict; a killed session left Freqtrade running without a log; the tests didn't check any figure. Round 2: 0 critical, 1 high, 5 medium, 3 low, all fixed. High: with a damaged registry, a job ended as an empty success instead of an error. Round 3: 0 critical, 1 high, 4 medium, 4 low, all fixed. High: a hyperopt silently left out a coin that had no data in the chosen days, and still named it. Round 4: 0 critical, 0 high, 4 medium, 2 low, all fixed.
- Next: P8.2 (MCP as the only way in).

## 2026-12-24: P7.4: Verdict, and the first one on real data (Claude Code)
- Did: `src/valain/validation/verdict.py`: `verdict()` runs the walk-forward (search on 365 days, test on the next 90), prices every trade with real costs, counts the trials, works out the DSR and the PBO, and decides. `report()` writes all of it down, `save()` keeps it in `reports/verdicts/`. PASS needs everything; anything missing or not computable is FAIL. Rules: verdict-rule.md §4.
- Proof: the first full verdict on a real strategy: `docs/examples/channel_breakout.dsl` on snapshot `e54bb926…51f06`, with everything written down before any result was known. **FAIL, not final**: DSR 0.000027 (0.95 needed), PBO 0.400466 (0.05 or less needed), no trade flagged by the cost stress, 1,520 trials, 21 windows. Report: `reports/verdicts/channel_breakout-f1d01b12316b-3a67a771-20261223T161545Z.md`, summary in verdict-rule.md. It ran once, through the MCP server, with the code of `81e1cdf`. `tests/unit/test_verdict.py` watches every input of the decision, `tests/integration/test_verdict.py` runs a verdict in the pinned Freqtrade on made-up data.
- Status: Done
- Review: round 1 by a new subagent: 0 critical, 5 high, 5 medium, 3 low; round 2: 0 critical, 2 high, 3 medium, 5 low; round 3: 0 critical, 0 high, 3 medium, 2 low. All fixed. High in round 1: ways to try again until the answer is PASS (another seed, a copy of the snapshot, an empty registry), a false reason at the bias gates, and holes in the tests of the decision. High in round 2: such holes again.
- Decisions: D-024, D-027, D-028 (Proposed): how trials are counted, which go into the PBO, and what nobody can choose on real data. The verdict used the strictest option of each.
- Findings: no verdict can be final until delisted coins can be backtested (D-026). Whoever can write to the project folder can still cheat, for example by copying it.
- Next: P8.1 (MCP server). Human: D-024, D-026, D-027, D-028.

## 2026-12-23: P2.2: Delisted coins (Claude Code)
- Did: recorded D-009 (option A) and reworded Rule D5 as the human decided. New `src/valain/data_guard/universe.json`: all five pairs with the periods in which they traded. New `delisted.py` and `make delisted`: make Freqtrade's files for SXP and AERGO from the user's own copy of the archive, without ghost data. The Makefile takes its pairs from the universe file. The audit and this share one archive reader. The quality check now fails on any day without a trade, also in the middle. The engine interface refuses a trade that is open while its pair was delisted. Rules: data-guard.md §12.
- Proof: `test_the_universe_lists_active_and_delisted_pairs_with_dates`, `test_a_delisted_pair_can_be_frozen_without_ghosts`, `test_an_incomplete_archive_is_an_error`, `test_a_hole_in_the_holdout_period_is_a_warning`, `test_no_trade_can_outlive_a_delisting`. On the real data: both pairs pass the quality checks, and all five are in the new snapshot `e54bb92606af25c02d7115c5172adf8719054db153a54f94b01b2fb70ae51f06`. No backtest was run and the holdout was not cut. `make check` green (267 tests); `make test-integration` runs in the CI of the pull request.
- Status: Done
- Review: round 1 by a fresh agent: 0 critical, 1 high (AERGO was delisted twice, its ghost data was in the snapshot), 6 medium, 3 low; all ten fixed. Round 2 by another one: 0 critical, 0 high, 4 medium, 5 low; all nine fixed.
- Decisions: D-009 (Accepted), D-026 (Proposed): backtests of delisted pairs. Until then no verdict is final.
- Findings: Freqtrade can't backtest a delisted pair even with its data: it is missing from Binance's market list and from the margin table in the image. The table in Freqtrade 2025.10 to 2025.12 still has both.
- Next: P7.4 (decision rule and first verdict). Human: D-024, D-026; cut the holdout of the new snapshot (data-guard.md §11).

## 2026-12-23: P7.3: Probability of backtest overfitting (Claude Code)
- Did: new `src/valain/validation/pbo.py`: `pbo(trials, blocks=16)` splits the days in all ways into two halves and counts how often the best trial of one half is no better than the middle one in the other. Rules: verdict-rule.md §3. Recorded the human's decisions D-005 (thresholds) and D-025 (MCP SDK). No other module changed.
- Proof: `test_same_as_the_r_package`: the same values as the published R package `pbo` on three toy examples, run in R itself. `test_by_hand`, `test_equal_trials_never_help`, `test_noise_and_skill` (noise about 0.5, one real edge 0). `make check` green (247 tests).
- Status: Done
- Decisions: D-005 (Accepted), D-025 (Accepted)
- Findings: the paper warns against passing the steps of a guided search as trials. Freqtrade's hyperopt is one, so P7.4 must choose the trials for the PBO with care. 100 trials over five years take 2.5 s.
- Review: round 1 by a fresh agent: 0 critical, 0 high, 5 medium, 4 low; all nine fixed.
- Next: P2.2 (delisted coins), then P7.4. Human: D-024.

## 2026-12-23: P7.2: Deflated Sharpe Ratio (Claude Code)
- Did: merged PR #27 at the human's request; D-023 accepted (365 days of training, 90 of test). New `src/valain/validation/dsr.py`, pure functions only: `count_trials()` counts every run in the registry, `daily_changes()` and `track()` turn the equity curve after real costs into a daily Sharpe ratio, skewness and kurtosis, and `deflated_sharpe()` gives the probability that it isn't luck. Rules: verdict-rule.md §2. No other module changed.
- Proof: `test_the_papers_numerical_example`: the example of Bailey and López de Prado (2014), pages 9 and 10: SR0 0.1132, DSR 0.9004, and 0.9505 in both variants. `test_more_trials_lower_the_score`, `test_errors` (too few days, no variance, no trial count), `test_every_run_in_the_registry_counts` (failed and aborted runs too), `test_every_sharpe_ratio_is_per_day_and_after_real_costs`, `test_track_by_hand`. A separate calculation with scipy gives the same for 300 random series. `make check` green (230 tests).
- Status: Done
- Decisions: D-023 (Accepted), D-024 (Proposed): every run counts, and the variance is that of pure luck over the tested days. The human decides.
- Review: round 1 by a fresh agent: 0 critical, 0 high, 4 medium, 4 low; all eight fixed.
- Findings: Freqtrade's hyperopt score is a yearly Sharpe ratio with other costs, so it must not be used for the variance. A walk-forward can't be counted as one trial: whoever looks at the trainings of the later windows has seen the test days of the earlier ones. If every run counts, one idea with 100 epochs per window needs a yearly Sharpe ratio of about 2.3 for a DSR of 0.95.
- Next: P7.3 (PBO). Human: D-024, the rest of D-005, D-009; cut the holdout (data-guard.md §11).

## 2026-12-23: P7.1: Walk-forward windows (Claude Code)
- Did: merged PR #26 at the human's request; D-022 accepted. New `src/valain/validation/walk_forward.py`: `windows(period, train, test)` cuts a period into training and test time ranges for the engine. Each day after the first training is tested once, and the last test takes what is left. Rules: the new `docs/spec/verdict-rule.md` §1. No other module changed.
- Proof: cover the period: `test_windows_by_hand`, `test_windows_cover_the_period_without_leakage` (about 10,000 combinations of lengths). No leakage: `test_training_is_the_same_without_the_days_after_it` (integration): a hyperopt in the pinned Freqtrade gives the same epochs, trades and scores whether or not the data after the training exists. Given one hour too much, that test fails, as it should. `make check` green (223 tests).
- Status: Done
- Decisions: D-022 (Accepted), D-023 (Proposed): 365 days of training, 90 days of test. The human sets it.
- Findings: one hyperopt epoch for one pair on 5m candles takes about 7 s per year of data, on 1h candles 2 s. For P7.4: the parameters found in a window make a new strategy file, and on real data every file needs its own bias check before its test may run. It also needs a rule for pairs listed after the period starts.
- Next: P7.2 (Deflated Sharpe Ratio). Human: D-023, the rest of D-005, D-009; cut the holdout (data-guard.md §11).

## 2026-12-23: P6.5: Equity curve after real costs (Claude Code)
- Did: merged PR #25 at the human's request; D-021 accepted: more than 5% flagged trades = FAIL. New `src/valain/costs/equity.py`: `equity(trades, config, timerange)` gives the value of the account at every midnight UTC, with the profits after real costs and the open trades at the mark price. `Repriced` now also says when a trade ended (`closed`), because a liquidated one ends earlier than the engine says. Rules: cost-overlay.md §5. Phase 6 is complete.
- Proof: `test_trades_follow_the_spec` (integration): from the real Freqtrade trades to the curve; with Freqtrade's own profits it ends at Freqtrade's own final balance, in both runs. By hand: `test_open_trades_count_at_the_mark_price`, `test_midnight_belongs_to_the_new_day`, `test_a_part_of_a_day_at_both_ends`, `test_a_liquidated_trade_ends_when_it_was_liquidated`. `make check` green (212 tests). On the real snapshot, without a strategy or backtest: 150 made-up curves equal a slower calculation at every point. Nothing reads the curve yet; P7.2 is the first.
- Status: Done
- Decisions: D-021 (Accepted), D-022 (Proposed): open trades count every day at the mark price.
- Findings: a curve of ended trades only flatters strategies that hold their losers, but not by much: about 0.03 to 0.05 in the Sharpe ratio.
- Next: P7.1 (walk-forward slicer). Human: D-022, D-005, D-009; cut the holdout (data-guard.md §11).

## 2026-12-23: P6.4: Fragile trades (Claude Code)
- Did: merged PR #24 at the human's request; D-020 accepted. New `src/valain/costs/fragility.py`: `reprice(trades, strategy, config, margin_tiers)` gives each trade's profit after impact, real funding and liquidation, and flags the trades that would have ended another way because the real entry price moves the stop, the take-profit and the liquidation price. `score()` is the share of flagged trades, `report()` lists them. Rules: cost-overlay.md §4. No other module changed.
- Proof: `test_report_lists_the_flagged_trades`: the report has the score and every flagged trade. By hand: `test_another_exit` (14 cases), `test_costs_turn_a_win_into_a_loss`, `test_the_liquidation_price_moves_too`. `test_trades_follow_the_spec` (integration): on the more than 900 trades of both Freqtrade runs, a separate replay flags the same ones. `make check` green (208 tests). On the real snapshot, without a strategy or backtest: 45,000 made-up trades agree with a second replay.
- Status: Done
- Decisions: D-020 (Accepted), D-021 (Proposed): the limit for cost-fragile. The human sets it.
- Findings: with random entries, positions of 10,000 USDT have 0% to 2% flagged trades in BTC, but 5% to 11% in SOL and WIF when the target is 0.5% or less. On average the overlay's profit is not better than that of a full replay.
- Next: P6.5 (cost-adjusted equity curve). Human: D-021, D-009; cut the holdout (data-guard.md §11).

## 2026-12-23: P6.3: Liquidation by mark price (Claude Code)
- Did: merged PR #23 at the human's request; D-019 accepted. New `src/valain/costs/liquidation.py`: `liquidations(trades, config, margin_tiers)` finds the trades that the exchange would have liquidated, by the 1h mark price and Binance's margin table, and gives the loss that replaces their profit. New target `make margin-tiers` saves the table from the pinned image. Rules: cost-overlay.md §3.
- Proof: `test_binances_own_example`: both liquidation prices of Binance's published example, to the cent. `test_freqtrades_liquidations_are_reproduced` (integration): the 16 trades that Freqtrade itself liquidated are found, with its price worked out from ours. Unit, by hand: `test_the_mark_price_decides`, `test_hours_that_are_only_partly_in_the_trade`, `test_bigger_positions_need_more_margin`, `test_funding_uses_up_the_margin`. `make check` green (191 tests). On the real snapshot, without a strategy or backtest: 4,500 made-up positions agree with a second, slower calculation.
- Status: Done
- Decisions: D-019 (Accepted), D-020 (Proposed).
- Findings: Freqtrade looks up the maintenance margin with the stake instead of the size of the position, so large leveraged positions look safer than they are. If one candle passes both the stop and a nearer liquidation price, it reports the stop. Both are worth an upstream report (G.2). SXP and AERGO aren't in the margin table (D-009). SHA-256 of `data/markets/margin-tiers.json`: `85df37ceebf026a315aa70d419d4df8a3f8785fd788ad89dbe24b3dcf63cfba9`.
- Next: P6.4 (flag the trades whose outcome would change). It needs the human's threshold for cost-fragile (Rule I6). Human: D-020, D-009; cut the holdout (data-guard.md §11).

## 2026-12-23: P6.2: Real funding (Claude Code)
- Did: merged PR #22 at the human's request; D-018 accepted. New `src/valain/costs/funding.py`: `real_funding(trades, config)` works out each trade's funding from the snapshot's funding events and mark prices, and raises an error if the engine charged something else. Income from an event at the exact open or close doesn't count (D-019). Reading files from the snapshot moved to `costs/data.py`, which market impact uses too. Rules: cost-overlay.md §2.
- Proof: `test_strategy_to_backtest_to_registry_entry` (integration): the funding of a real Freqtrade trade equals the hand calculation. `test_trades_follow_the_spec` (integration): the funding of all trades of both runs, more than 900, equals the events. Unit, all by hand: `test_funding_by_hand`, `test_a_payment_at_the_open_or_close_is_never_income`, `test_another_amount_from_the_engine_is_an_error`, `test_a_missing_mark_price`. `make check` green (184 tests). On the real snapshot, without a strategy or backtest: 4,500 random holding periods agree with Freqtrade's own funding function.
- Status: Done
- Decisions: D-018 (Accepted), D-019 (Proposed).
- Findings: in the research period, one funding payment was more than the fees of a whole trade 92 times in BTC, 218 times in SOL and 60 times in WIF. All events in the snapshot are on the hour, have a mark price, and none is missing.
- Next: P6.3 (mark-price liquidation and its fee). The saved market list has the fee per pair. Human: D-019, D-009; cut the holdout (data-guard.md §11).

## 2026-12-23: P6.1: Market impact (Claude Code)
- Did: merged PR #21 at the human's request. New `src/valain/costs/impact.py`: `market_impact(trades, config)` gives every exported trade the price move that its own size causes at entry and exit, and the cost in USDT, by the square-root law with the pair's own volume and volatility of 24 hours. The rules, sources and limits are in the new `docs/spec/cost-overlay.md`. No other module changed.
- Proof: `test_strategy_to_backtest_to_registry_entry` (integration): the impact of a real Freqtrade trade equals a hand calculation. `test_trades_follow_the_spec` (integration): each of the more than 900 trades of both runs gets an impact above zero. Unit, all by hand: `test_impact_of_a_trade_by_hand`, `test_the_whole_candle_of_the_order_counts`, `test_a_reversal_is_one_order`, `test_no_price_without_trading`. `make check` green (180 tests).
- Status: Done
- Decisions: D-018 (Proposed): Y = 1 for every pair, a little more than orders paid in the two studies we use.
- Findings: on real candles, a made-up $10,000 order in and out costs 0.5 bp in BTC, 2.8 in SOL and 7.0 in WIF (medians), against 10 bp of fees. In SOL's early years it can reach 68 bp. 6,000 trades take 4 seconds. The bid-ask spread isn't covered; for $1,000 orders in SOL and WIF it is about as large as the impact.
- Next: P6.2 (real funding events). Human: D-018, D-009; cut the holdout (data-guard.md §11).

## 2026-12-23: P3.5: Backtests with a saved market list, without network (Claude Code)
- Did: merged PR #20 at the human's request. The engine now runs every backtest, hyperopt and bias check in a container without any network (new compose service `offline`). A small web server inside it gives Freqtrade the saved Binance futures list, so Freqtrade itself is unchanged (Rule F1). `Freqtrade(markets)` takes the saved file; the choice of another exchange is gone, because D-013 rejected using Gate's list. `make markets` saves the list. Its SHA-256 is part of the engine's name, which every `start` line in the registry now holds too.
- Proof: `test_strategy_to_backtest_to_registry_entry` (integration): a synthetic backtest with `binance` settings runs in the container without network, and the list's hash is in both lines of the log. `test_the_engines_container_has_no_network`. `make check` green (173 tests). The integration tests of the engine now use a small made-up list in Binance's format. With the real list, the same end-to-end test passes, and so does the bias check of `ema_cross` on the real snapshot: `registry/main/bias.jsonl`, 7 checks, head `38795595ac663a34acbd8f6e70b23f6dfa743a6e9a6532d5b77d2b5ec47bd31b`.
- Status: Done
- Decisions: D-017 (Accepted).
- Findings: only the futures list is needed (`fetchMarkets` limited to `linear`), not the 18 MB spot list. Fees and leverage tiers aren't in it; both are built into the pinned image. Runs are about three times faster without the downloads. The list also has a `liquidationFee` per pair (1.25% for BTC, 1.5% for SOL and WIF), which P6.3 needs.
- Next: P6.1 (market impact). Human: D-009; cut the holdout (data-guard.md §11).

## 2026-12-23: P5.2: Every backtest again at double fees (Claude Code)
- Did: merged PR #19 at the human's request. `Engine.run()` repeats every backtest at double the fee it was charged and returns both results. Both are in the same registry entry, the second under `double_fees`. An engine that ignores the doubled fee, or charges none, is refused. The registry format and the strategy language are unchanged. Also saved Binance's market list for P3.5.
- Proof: `test_strategy_to_backtest_to_registry_entry` (integration): the same trade at double fees earns less by exactly the fees, by hand calculation, and both profits are in the registry. `test_trades_follow_the_spec` (integration): the trades of both runs match the hand simulation, one by one. Unit: `test_double_fees_must_be_charged`, `test_every_run_is_logged`. `make check` green (173 tests).
- Status: Done
- Decisions: D-017 (Proposed): both runs are one trial.
- Findings: Binance's API answers from the development machine again, through the human's Cloudflare WARP connection. A copy of the end-to-end test with `binance` settings and synthetic data passed, with fees of 0.05% and 0.1%. Saved from `/fapi/v1/exchangeInfo`, `/api/v3/exchangeInfo` and `/dapi/v1/exchangeInfo`, the three lists that ccxt, Freqtrade's exchange library, loads by default, in `data/raw/binance_markets/2026-12-23/`. SHA-256 of the futures list: `192c3f228f49f357d85f639e65443afd0c70e1bd9c2c7d96a95fcd5f57e797d9`. It has BTC, SOL and WIF; SXP and AERGO are missing, as expected (D-009).
- Next: P3.5 (serve the saved list to Freqtrade), which has everything it needs now. Human: D-017, D-009; cut the holdout (data-guard.md §11).

## 2026-12-23: P5.1: Bias gates (Claude Code)
- Did: merged PR #18 at the human's request. `Engine.check_bias(...)` runs Freqtrade's `recursive-analysis` and `lookahead-analysis` on a strategy file and returns what it found. Any finding blocks that file for good in `run()` and `hyperopt()`; on a real snapshot a file must have passed first. Checks are logged in `bias.jsonl`, not as trials. The compiler now calculates in `populate_indicators`, with a column for every rule and every value that looks back, so the gates have something to compare. On a real snapshot the engine now accepts only files that are exactly what the compiler writes (Rules I3, I4): the strategy text is in the file's header, and `codegen.is_compiled()` compiles it again and compares. The strategy language and its hashes are unchanged; the generated files are not.
- Proof: `test_a_biased_strategy_is_blocked` (integration): a copy that reads the next candle and a copy with a too short warm-up are both found, and `run()` refuses them. `test_every_example_of_the_spec_passes`: all 5 examples of dsl.md pass. Unit: `test_a_strategy_with_bias_is_blocked_for_good`, `test_real_snapshots_need_a_passed_check_and_are_logged_in_main`, `test_a_check_without_a_result_is_an_error`, `test_only_the_compilers_own_files_count_as_compiled`, `test_the_source_cannot_put_code_in_the_file`. `make check` green (172 tests), all 16 integration tests pass. On the real snapshot (BTC, SOL, WIF; Gate's market list) all 5 examples pass too: `registry/main/bias.jsonl`, 6 checks, head `fa8bed48d2f11fca48c24f8493cfb484eeaf3e5037b88d1afe7c3800da378006`. The sixth is `funding_fade`, which made too few trades in half a year and was checked again from March 2024 on.
- Status: Done
- Decisions: D-016 (Accepted): the warm-up limit is 1%.
- Findings: both commands exit with 0 whatever they find, and `lookahead-analysis` writes no row for 10 trades or fewer, so the gate passes only on an explicit good result. The look-ahead check can miss a 5m strategy that uses a 1h candle before it has closed: 60 minutes early was found, 55 wasn't. That is why edited files are refused on real data. Docker stopped answering when the PC went into standby, which it does after 3 idle minutes.
- Next: P5.2 (every backtest again at 2x fees). Human: D-009; fetch Binance's market list once (P3.5); cut the holdout (data-guard.md §11).

## 2026-12-23: P4.4: Every hyperopt epoch is a trial (Claude Code)
- Did: merged PR #17 at the human's request; D-015 accepted. `Engine.hyperopt(...)` yields the epochs one by one and logs each in the registry before the caller sees it. The Freqtrade adapter runs `freqtrade hyperopt` and reads the epochs while they are written. Its containers now have a name and are removed when a run is stopped. Appending to the registry is fast now: 0.04 s instead of 2.6 s at 20,000 entries. The registry format is unchanged.
- Proof: `test_every_hyperopt_epoch_is_a_trial_with_its_own_values` (integration): 6 epochs asked for, only 4 combinations exist; trial count = epochs run, and each epoch's trades equal a simulation with its own parameters. `test_an_epoch_that_fails_or_is_stopped_counts`, `test_changes_between_two_appends_are_noticed`, `test_a_stopped_hyperopt_leaves_no_container`. By hand: the same seed gave the same 8 epochs twice, 23 trials for 23 epochs. `make check` green (162 tests), all 9 integration tests pass.
- Status: Done
- Decisions: none
- Findings: Freqtrade skips combinations it has tried already, so fewer epochs can run than were asked for. It reads seed 0 as "any seed", so `hyperopt()` refuses 0. A stopped `docker compose run` can leave its container running.
- Next: P5.1 (bias gates). `recursive-analysis` sees only columns from `populate_indicators`, so generated strategies need some there. Human: D-009; fetch Binance's market list once (P3.5); cut the holdout (data-guard.md §11).

## 2026-12-23: P4.3: Code generator (Claude Code)
- Did: merged PR #16 at the human's request. Built `src/valain/dsl/codegen.py`: `write(parse(text), folder)` gives a strategy file named after the strategy and its DSL hash. `src/valain/dsl/README.md` lists what the file corrects in Freqtrade. Clarified two open cases in dsl.md (D-015).
- Proof: `test_same_backtest_as_the_hand_written_twin`: `trend_pullback` and `funding_fade` give exactly the same trades as twins written by hand with TA-Lib. `test_trades_follow_the_spec`: over 500 trades equal a simulation of dsl.md §2. `test_signals_follow_the_spec_and_never_look_ahead`: 7 strategies equal a second implementation of the spec, and replacing all later candles changes no earlier signal; a cheating copy is caught. `test_hyperopt_tries_the_tunable_values`: each epoch has the trade count of its own values. A throwaway run of 300 random strategies gave the same signals too. `make check` green (156 tests), all 8 integration tests pass (about 3 minutes).
- Status: Done
- Decisions: D-015 (Proposed)
- Findings: Freqtrade can reverse a position in the candle that stopped it out, at that candle's open, so at a price from before the stop. In the test, 121 of 585 trades were wrong because of it, and the result looked better. Worth an upstream report (G.2). It also skips an exit while the same side's entry signal is on.
- Next: P4.4 (log hyperopt epochs). Use `--disable-param-export`; the epochs are in the `.fthypt` file, with parameters named `p_<name>`. For P5.1: `recursive-analysis` looks only at columns from `populate_indicators`, and generated strategies have none there, so it would pass without checking anything. Human: D-015, D-009; fetch Binance's market list once (P3.5); cut the holdout (data-guard.md §11).

## 2026-12-23: P4.2: Parser and type checker (Claude Code)
- Did: merged PR #15 at the human's request (D-014). Built `src/valain/dsl/parser.py`: `parse(text) -> Strategy`, or `DslError` with line, column and reason; `Strategy.hash()` is the DSL hash. dsl.md §9 now gives the exact JSON and the parser's limits.
- Proof: `test_looking_ahead_is_rejected` (20 cases, each checked for its message), `test_bad_strategies_are_rejected`, all 5 spec examples accepted with the expected warm-up, `test_hash_follows_the_written_rule` with the JSON written by hand. A throwaway fuzz run of 109,000 altered examples gave only `DslError` or a valid strategy. `make check` green (141 tests).
- Status: Done
- Decisions: none
- Findings: the spec left open whether functions accept conditions; only `ago` does.
- Next: P4.3 (code generator). `Strategy.warmup` counts candles as the spec does; the generator must also load the 1h candles that lie under the 5m warm-up, and the candle of delay until a 1h candle has closed. Human: D-009; fetch Binance's market list once (P3.5); cut the holdout (data-guard.md §11).

## 2026-12-23: P4.1: Strategy language spec (Claude Code)
- Did: merged PR #14 at the human's request. Wrote `docs/spec/dsl.md`: data, functions, types, `??`, look-ahead rules, grammar and 5 example strategies. Added P3.5 for the saved market list (D-013).
- Proof: a throwaway parser and type checker accepts all 5 examples and rejects 20 bad rules; it isn't committed, P4.2 builds the real one. Checked in the pinned Freqtrade on synthetic data: conflicting signals open nothing, a time exit closes after exactly the set time, a stop of 10% at 2x is a 5% price move, a 5m strategy sees only closed 1h candles and can read funding. From its source: warm-up is limited to 2,494 candles for Binance futures.
- Status: Done. The human approved the language (D-014), so the grammar is frozen now.
- Decisions: D-013 (Accepted), D-014 (Accepted)
- Not proven yet: that the warm-up limit applies to 1h candles separately in a 5m strategy (check in P4.3).
- Next: P4.2 (parser and type checker). Human: D-009; fetch Binance's market list once (P3.5); cut the holdout (data-guard.md §11).

## 2026-12-23: P3.4: Backtest to registry, end to end (Claude Code)
- Did: `Engine.run()` takes the registry folder and logs every run itself: `main/` for snapshots in `data/snapshots/`, `dev/` for all others. Failed and interrupted runs are logged as failed.
- Proof: `test_strategy_to_backtest_to_registry_entry` (integration): hand-written strategy, pinned Freqtrade, parsed trades, registry entry with a valid chain. Unit: `test_every_run_is_logged`, `test_real_snapshots_are_logged_in_main`. `make check` green (63 tests), all 3 integration tests pass.
- Status: Done. No run on real data yet, so `registry/main` is still empty.
- Decisions: D-013 (Proposed)
- Findings: the P3.2 adapter could not have started for Binance: Freqtrade refuses Binance futures with `use_order_book: false`. Fixed; the Gate tests couldn't show it. A saved market list lets Freqtrade start for Binance offline (D-013).
- Next: P4.1 (DSL spec, human reviews). Human: D-013, D-009; cut the holdout (data-guard.md §11).

## 2026-12-23: P3.3: Trial registry (Claude Code)
- Did: merged PRs #1 → #12 into `main` at the human's request; the result is identical to PR #12's tested tree. Built `src/valain/registry/trials.py`: `Registry.start()`, `finish()`, `verify()` and a check command. `docs/spec/registry.md`, 8 tests.
- Proof: `test_editing_any_line_breaks_the_chain` changes every byte of a log in turn, and also removes, reorders and duplicates lines; each time the check fails. Three processes writing at once keep the chain intact. `make check` green (61 tests).
- Status: Done. The human approved the format (D-012), so it is frozen now.
- Decisions: D-012 (Accepted)
- Findings: the chain alone can't show that the end was cut off; compare with a head hash noted elsewhere (`--head`).
- Next: P3.4 (log real engine runs). Human: D-009; cut the holdout (data-guard.md §11).

## 2026-12-23: P3.2: Freqtrade adapter (Claude Code)
- Did: `src/valain/engine/freqtrade_adapter.py`: `Freqtrade(exchange).run(...)` runs the pinned image via `docker compose run` and parses the exported trades. Test strategy `ShortHoldStrategy`, unit tests (3), integration test, `engine/README.md`.
- Proof: `test_hand_written_strategy_returns_parsed_trades`: a 2x short on a synthetic snapshot matches the hand calculation (prices, funding received, profit after fees); the end of the time range is excluded. `make check` green (53 tests), all 3 integration tests pass.
- Status: Done
- Decisions: none
- Findings: Freqtrade needs the exchange's live market list even for a backtest. (1) `fapi.binance.com` is blocked on this network, so real Binance runs won't work here yet. (2) It skips a pair the exchange doesn't list with only a warning (checked with a made-up pair on Gate; the adapter raises an error), so SXP and AERGO need more than data: part of D-009.
- Next: P3.3 (trial registry), then P3.4. Human: cut the holdout (data-guard.md §11); merge PRs #1 → #12 in order; D-009.

## 2026-12-22: P3.1: Engine interface (Claude Code)
- Did: `src/valain/engine/base.py`: `Engine.run(strategy, config, timerange) -> Result(engine, trades, metrics)`. `run()` is final and holds the shared rules; an engine implements only `_run()`. `src/valain/engine/README.md`, `tests/fixtures/fake_engine.py`, `tests/unit/test_engine.py` (5 tests).
- Proof: `test_run_returns_trades_and_metrics` with the fake engine. `test_bad_input_never_reaches_the_engine`: a changed snapshot, a holdout or empty time range, an unknown pair and a missing strategy file are refused first. `test_impossible_trades_are_refused`. `make check` green (50 tests).
- Status: Done
- Decisions: none
- Findings: nothing logs runs yet (Rule I1), so use synthetic snapshots only until P3.3 and P3.4.
- Next: P3.2 (Freqtrade adapter), then P3.3 (registry). Human: cut the holdout (data-guard.md §11); merge PRs #1 → #11 in order; D-009.

## 2026-12-22: P2.6: Frozen snapshot (Claude Code)
- Did: `src/valain/data_guard/snapshot.py`: `freeze()` (trim to the first mark candle, split, quality checks, hash, store with a record) and `verify_snapshot()`. `make snapshot`, data-guard.md §11. Tests: `tests/unit/test_snapshot.py` (5), `tests/integration/test_snapshot_backtest.py`. Shared test helpers moved to `tests/fixtures/futures_data.py` and `tests/integration/ft.py`.
- Proof: `test_backtest_reads_only_the_frozen_snapshot`: on synthetic data running to 2026-01-05, the pinned Freqtrade's backtest ends at 2025-12-31 23:55 and leaves the snapshot unchanged. Real download frozen as `0446ba9e…` (BTC, SOL, WIF); a repeat gives the same hash; Freqtrade's `list-data` reads all 15 datasets, none after 2025-12-31 23:59. `make check` green (45 tests), both integration tests pass.
- Status: Done. `data/holdout` was not touched.
- Decisions: none
- Findings: no backtest was run on the real snapshot, because Rule I1 needs the registry (P3.3) first. The snapshot has survivorship bias until D-009 is decided.
- Next: P3.1 (engine adapter; must call `verify_snapshot()`) or P2.7 (public release, README). Human: cut the holdout (§11); merge PRs #1 → #10 in order; D-009.

## 2026-12-22: P2.5: Holdout split (Claude Code)
- Did: `src/valain/data_guard/holdout.py`: `split_folder()` cuts at 2026-01-01 00:00 UTC (a constant), `check_no_holdout()` refuses a data folder with any later row. `safe_files()` taken out of `dataset_hash.py` and shared. `tests/unit/test_holdout.py` (6 tests), D-011, data-guard.md §10.
- Proof: `test_check_finds_a_single_leaked_row`; `test_freqtrade_never_mounts_the_holdout_or_raw_data` (a `--datadir` must be mounted, so this covers all of them). On Freqtrade's download, in a temporary folder: both halves add up to the original in all 15 files, the research half is clean, the unsplit folder is refused. `make check` green (40 tests).
- Status: Done. `data/holdout` was not touched.
- Decisions: D-011 accepted (split date)
- Next: P2.6 (freeze the snapshot). It cuts the real holdout, so the human runs that command. Human: merge PRs #1 → #9 in order; D-009 (blocks P2.2).

## 2026-12-22: P2.4: Dataset hash (Claude Code)
- Did: `src/valain/data_guard/dataset_hash.py` (stdlib only): SHA-256 over the canonical JSON of every file's SHA-256, scheme `valain-dataset-v1`. Refuses links, unreadable or empty folders and anything holding the holdout (Rule D2). `tests/unit/test_dataset_hash.py` (6 tests), data-guard.md §9.
- Proof: `test_same_data_same_hash` (written twice, and copied) and `test_any_change_gives_a_new_hash` (one candle changed by the smallest possible step; file renamed; file added). `test_hash_follows_the_written_rule` checks a value built by hand. Freqtrade's download (15 files, 224 MB): about 1 s, same hash twice. `make check` green (34 tests).
- Status: Done
- Decisions: none new. CLAUDE.md §10 allows raw file bytes or canonical JSON; this uses the bytes for each file and canonical JSON for the list.
- Findings: the hash covers bytes, not values, so a new polars or Freqtrade version may give the same candles a new hash. Equal hashes always mean equal data.
- Next: P2.5 (holdout split) needs the human's split date. Human: merge PRs #1 → #8 in order; D-009 (blocks P2.2).

## 2026-12-22: P2.3: Funding-events table (Claude Code)
- Did: `src/valain/data_guard/funding.py` (`events()`: time, rate, interval, missing events; drops ghosts; raises on an interval other than 1/2/4/8 h), `tests/unit/test_funding.py` (4 tests), `make funding`, data-guard.md §8.
- Proof: one-off comparison of every event with Binance's archive. BTC, SOL, WIF: 20,744 events, 0 differ in time or rate. The interval equals Binance's own column except on 3 events of 30,636 (all 5 pairs), each the last event before an interval change (a difference of definition). `make check` green (28 tests).
- Status: Done
- Decisions: none
- Findings: SOL's history is 8h → 4h (3 events) → 2h (98) → 8h; BTC is always 8h; WIF always 4h with 1 missing event before 2026-06-24 08:00. SXP and AERGO have no table until D-009. Live API answered HTTP 403 today, so no live spot check.
- Next: P2.4 (dataset hash). Human: merge PRs #1 → #7 in order; D-009 (blocks P2.2); split date for P2.5.

## 2026-12-22: P2.1: Quality checks (Claude Code)
- Did: `src/valain/data_guard/quality.py`: checks Freqtrade-format candles, mark price and funding. ERROR (exit 1): missing file, non-finite or non-positive values, high/low inconsistency, off-grid, duplicate or unsorted timestamps, ghost zero-volume run of at least a day at the end, funding off the hour or outside the mark data. WARN: gaps, zero-volume runs, outlier moves, 5m/1h candles that differ from the 1m aggregate, funding in a mark gap or after the last trade, likely missing funding events. `tests/unit/test_quality.py` (12 tests), `make quality`, data-guard.md §7. Makefile `VISION_SYMBOLS` renamed `SYMBOLS` (shared by three targets).
- Proof: `test_corrupted_file_fails` (7 corruptions, each an ERROR), `test_missing_file_and_funding_before_mark_fail`, `test_ghost_candles_after_delisting_fail`, `test_main_fails_loudly_and_writes_a_report` (exit 0 on clean data, 1 after one corrupted row). A clean synthetic dataset has no issues. `make check` green (24 tests). Real data: `reports/quality/*.md`, exit 1.
- Status: Done
- Decisions: none
- Findings: BTC fails: 313 funding events 2019-09-10 … 2019-12-23 08:00 before the first mark candle, so its snapshot must start at 2019-12-23 11:00 or later. SOL and WIF pass with warnings. SXP and AERGO fail (no data). Exchange-wide zero-volume runs on 2025-08-29 06:19–06:36 and 2024-10-28 20:00–21:13. Outliers fall on known crash days. Corrected P1.4's note: Freqtrade's BTC 1m candles are *not* flat on 2024-10-28 20:00; SOL's and WIF's are.
- Next: P2.2 needs D-009 first. P2.3 (funding-events table) and P2.4 (dataset hash) can start. Human: merge PRs #1 → #6 in order.

## 2026-12-22: P1.5: Funding-interval changes in Freqtrade (Claude Code)
- Did: read Freqtrade 2026.11's funding code (`combine_funding_and_mark`, `calculate_funding_fees`, `_run_funding_fees`, missing-candle fill-up). Wrote `tests/integration/test_funding_intervals.py` (synthetic BTC + ETH, one long through 8h → 4h → 1h → 8h funding, a missing mark candle, a late mark start), `tests/fixtures/strategies/FundingHoldStrategy.py`, `freqtrade/config/funding-test.json`. `make test-integration` now runs pytest on `tests/integration` after ft-smoke; CI job renamed `integration`. The `freqtrade` service got one writable mount, `build/results` → `/ft/results`, for exported backtest results. data-guard.md §6, CLAUDE.md §13.
- Proof: `pytest tests/integration` passes on the pinned image: funding per unit = 6.3524 (BTC) and 6.1913 (ETH), equal to the hand calculation (6 events + 24 hourly events, both ends included, mark price, gap filled with the previous close, ETH's 2 events before its first mark candle lost). `make check` green.
- Status: Done
- Decisions: none
- Findings: interval changes handled correctly (funding is charged per event row, no fixed schedule). Needs workarounds: events before the first mark candle are silently dropped (real case: BTC 2019-09-10 … 2019-12-23 in Freqtrade's download); a missing mark candle is filled with the previous close; `futures_funding_rate` charges the flat rate every hour (source only). Events at the exact open and close are both charged.
- Next: P2.1 (quality checks, now with 1h-vs-1m and mark-gap checks). Human: merge PRs #1 → #5 in order, decide D-009 before P2.2.

## 2026-12-22: P1.4: Audit both sources (Claude Code)
- Did: `src/valain/data_guard/audit.py` (compares Freqtrade's download with the Vision archive row by row: candles 1m/5m/1h, mark price 1h, funding; one year at a time), `tests/unit/test_audit.py` (5 tests, no network), `make audit`, data-guard.md §5, D-010 (polars). Added `polars>=2.2.0` (human approved).
- Proof: `reports/audit/{BTCUSDT,SOLUSDT,WIFUSDT,SXPUSDT,AERGOUSDT}.md`, one per pair (local only). `make check` green (12 tests).
- Status: Done
- Decisions: D-010 accepted (polars as the first runtime dependency)
- Findings: mark price and funding identical wherever both exist; SOL and WIF 1m/5m identical. 1h candles differ at the same 5–6 hours for every pair (e.g. 2024-10-28 20:00: the 1m candles are flat with zero volume, yet the API's 1h candle shows trading), so 1h is not always the aggregate of 1m. BTC 1m differs in 11 short runs; Vision's monthly file has flat filler where daily and the API have trades (daily now wins a conflict). All "only in one source" rows are explained by date ranges except BTC mark price 2019-12-25…30 (Freqtrade only).
- Next: P1.5 (funding-interval changes). P2.1 should check 1h vs aggregated 1m and flag flat zero-volume runs. Human: merge PRs #1 → #2 → #3 → #4, decide D-009 before P2.2.

## 2026-12-22: P1.3: Binance Vision download (Claude Code)
- Did: `src/valain/data_guard/vision.py` (stdlib only: lists the S3 bucket, downloads monthly + daily zips, verifies each against its SHA-256 `.CHECKSUM`, atomic `.part` → rename, reruns skip matching files), `tests/unit/test_vision.py` (7 tests, no network), `make vision-download`, data-guard.md §4. Downloaded 1m/5m/1h candles, 1h mark price and monthly funding for all 5 pairs into `data/raw/binance_vision/` (36,182 zips, 1.3 GB).
- Proof: every zip passed its checksum, no `.part` left, each symbol's final run exit 0 (`reports/p1.3-vision-20261222.log`). Coverage of the union of monthly + daily vs a gap-free grid: `reports/p1.3-coverage-20261222.txt`. BTC, SOL, WIF candles complete to 2026-12-20; SXP to its delisting (last volume 2025-12-05 09:00); AERGO to 2026-07-23 except 2025-04-16 00:00–10:59. `make check` green.
- Status: Done
- Decisions: none (D-009 still open: who may use this data)
- Findings: monthly files can be truncated (SOL 1m 2022-02 ends 02-25), so daily files are always fetched too; BTC mark price misses 2019-12-25…30; funding only monthly (ends 2026-11-30); archive BTC starts 2019-12-31. `fapi.binance.com` unreachable again on 2026-12-22; `data.binance.vision` fine. The download was killed twice by low system memory and resumed cleanly.
- Next: P1.4 audit (compare both sources candle by candle and event by event), P1.5 funding intervals. Human: merge PRs #1 → #2 → #3, decide D-009 before P2.2.

## 2026-12-13: P1.2: Download with Freqtrade (Claude Code)
- Did: `download` compose service (the only one that writes `data/raw`), `freqtrade/config/binance-futures.json` (5 pairs, futures, isolated), `make ft-download`. Downloaded 1m/5m/1h candles, 1h mark price and funding into `data/raw/binance/futures/` (224 MB, 41 min). Wrote data-guard.md §3, D-009 (Proposed), a Freqtrade fact in CLAUDE.md §13.
- Proof: one-off coverage check in the Freqtrade container (first/last candle, rows vs gap-free grid, funding gaps). BTC, SOL, WIF cover listing → 2026-12-13; only 1 candle missing (BTC 1m 2019-09-08 19:00); funding gaps all 8h, 4h or 2h as expected. Log: `reports/p1.2-download-20261213.log`.
- Status: Done (human agreed: delisted pairs are a documented gap, not a block)
- Decisions: D-009 proposed (data source for delisted perps; decide before P2.2)
- Findings: Freqtrade silently skips delisted pairs (exit 0); WIF's 2026-06-24 funding gap is real (also in the API); mark/funding start before the first trade for SOL, WIF; BTC mark price starts 2019-12-23; 110 transient fapi errors, all retried.
- Next: P1.3 (Binance Vision download of the same 5 pairs, incl. SXP and AERGO), then P1.4 audit, P1.5 funding intervals.

## 2026-12-13: P1.1: Pick the perps (Claude Code)
- Did: Scanned all 935 USDT-M perps in the Binance Vision archive index (first/last 1d candle), then the exact dates and funding-interval history for 23 candidates. Wrote `docs/spec/data-guard.md` §1 (universe) and §2 (data problems found). Scan scripts were throwaway (scratchpad); the method is written in the spec so it can be repeated.
- Proof: `docs/spec/data-guard.md` lists 5 pairs with listing and delisting dates; the human approved the list in the session.
- Status: Done
- Decisions: none
- Findings for later tasks: ghost zero-volume candles and ghost funding events after delisting (P1.4, P2.1); missing funding rows on 2026-06-24 and a missing AERGO July 2026 funding file (P2.3); real interval changes on SOL (8h/4h/2h, Nov 2022) and AERGO (4h/2h, Apr 2025) for P1.5.
- API recheck (same day, once Binance answered again): `exchangeInfo` confirms the listing times of BTC (2019-09-08 17:55, before the archive starts), SOL and WIF. SXP and AERGO are gone from `exchangeInfo` and the klines API. SXP's last traded minute is 2025-12-05 09:00. AERGO's archive ends 2026-07-23 23:59, but API funding suggests trading until ≈ 07-24 08:00 (P1.4 to resolve). The funding API keeps publishing ghost events for both, up to today.
- Open issue for the human before P2.2: Freqtrade probably can't download delisted pairs (they're missing from the exchange API), and the archive is personal-use only (D5). This collides with Rule D4 for users. P1.2 confirms first.
- Next: P1.2 (Binance reachable again, but unreliable) or P1.3.

## 2026-12-12: P0.1 + P0.3 closed; repo on GitHub (Claude Code)
- Did: Installed Docker Desktop and GitHub CLI. Fast-forwarded `main` to the P0 branches. D-004, D-007, D-008 accepted by the human. Created the public repo https://github.com/agunkokaa-dev/valain and pushed `main`. Fixed CI: `astral-sh/setup-uv@v10` does not exist upstream, so it is pinned to `v10.4.2`.
- Proof: locally (no `make` on Windows, Makefile commands run by hand): ruff, mypy and pytest green; Docker `freqtrade 2026.11` smoke backtest exit 0, 106 trades. CI run 48938129127 (commit bdc0b6a): `check` success, `ft-smoke` success with freqtrade 2026.11 and the same 106 trades, so Gate.io is reachable from GitHub runners.
- Binance reachability from the developer's machine: `fapi.binance.com` (futures), `data.binance.vision` and `data-api.binance.vision` answer; `api.binance.com` (spot) times out. Matters for P1.2 (futures download) and P1.3.
- Note for Windows: in Git Bash set `MSYS_NO_PATHCONV=1` before `docker compose run`, otherwise `/ft/...` container paths are rewritten.
- Status: Done (Phase 0 complete)
- Decisions: D-004, D-007, D-008 accepted
- Next: P1.1 (pick 3-5 perps incl. one delisted; human approves), V.1 (interview script).

## 2026-12-12: P0.3: Freqtrade in Docker, pinned, smoke test (Claude Code)
- Did: `freqtrade/docker-compose.yml` (2026.11 pinned by tag + digest; read-only mounts of freqtrade/config, build, data/snapshots, tests/fixtures; data/raw and data/holdout never mounted), `freqtrade/config/smoke.json`, `tests/fixtures/strategies/SmokeStrategy.py` (hand-written, test only), `tests/fixtures/make_ohlcv.py` (synthetic, seeded OHLCV), make targets `ft-smoke` and `test-integration`, a CI job `ft-smoke`. Also fixed a non-UTF-8 `§` byte in the Makefile from P0.4.
- Proof: this machine has no Docker or make, so the same backtest was run with `uv tool run --from freqtrade==2026.11 freqtrade backtesting --config freqtrade/config/smoke.json --strategy SmokeStrategy --strategy-path tests/fixtures/strategies --datadir build/smoke`: freqtrade 2026.11, exit 0, 106 trades. The Docker path (`make ft-smoke`) is not yet shown; it needs the first CI run.
- Status: In progress: waiting for CI (needs a GitHub remote)
- Decisions: D-008 proposed (pin 2026.11, synthetic smoke data, gate)
- Next: push to GitHub; when CI is green, set P0.1 and P0.3 to Done. Then P1.1 (pick pairs, human approves).

## 2026-12-12: P0.4: Folder layout (Claude Code)
- Did: `src/valain/` subpackages (data_guard, dsl, costs, engine, validation, registry, mcp_server), `docs/spec/`, `tests/integration/`, `tests/fixtures/`, `AGENTS.md` symlink to CLAUDE.md (git mode 120000; a plain text stub on Windows without symlink support). `.gitignore` now covers `/build/ /data/ /registry/ /reports/ .env config.private.json`. `make setup` creates build/strategies, data/{raw,snapshots,holdout}, registry/{main,dev}, reports. CLAUDE.md §5 now says `src/valain/`.
- Proof: tree matches CLAUDE.md §5; `git status` shows the local folders as ignored; checks green. data/holdout is never mounted into Freqtrade (P0.3 compose mounts only data/snapshots).
- Status: Done
- Decisions: none
- Next: P0.3

## 2026-12-12: P0.1: Repo skeleton (Claude Code)
- Did: git repo (docs moved from `project-docs/` to the root), `pyproject.toml` (package `valain`, uv, Python 3.14), `uv.lock`, `Makefile` (setup, check, test), `.github/workflows/ci.yml` (make check on every push and PR), `.gitattributes` (LF), `.gitignore`, `tests/unit/test_package.py`.
- Proof: locally `ruff check`, `ruff format --check`, `mypy` (strict) and `pytest` are all green (1 passed). Not yet shown: CI green, because the repo has no GitHub remote yet.
- Status: In progress: waiting for the human to push to GitHub so CI runs
- Decisions: D-007 proposed (uv, Python 3.14)
- Next: P0.4

## 2026-12-12: P0.2: Licence (Claude Code)
- Did: Added `LICENSE` (GPL-3.0 text from gnu.org). D-004 set to Accepted (GPL-3.0-only). Updated Rule F2 wording in CLAUDE.md.
- Proof: `LICENSE` exists; D-004 Accepted, as chosen by the human in this session.
- Status: Done
- Decisions: D-004 accepted
- Next: P0.1

## 2026-12-12: Planning (human + Claude chat)
- Did: Designed the architecture (whiteboard "Plan B: Integrity Layer on Freqtrade"), built the task tracker, researched Freqtrade user sentiment and futures support, wrote CLAUDE.md, TASKS.md, DECISIONS.md and this file.
- Proof: n/a (planning only)
- Status: Done
- Decisions: D-001, D-002, D-006 accepted; D-003, D-004, D-005 proposed
- Next: P0.1 (repo), P0.2 (licence), P1.1 (pick pairs), V.1 (interview script). These four can run in parallel.
