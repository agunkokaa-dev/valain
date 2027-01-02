# The local app

Valain's own screen. It runs on your PC and answers only this PC. It can start one kind of run, a backtest on practice days, and only when you press Run. That goes through the same [gate](../gate/README.md) as the runs of your agent, so every run is checked and counted (D-043). A search for values, a verdict or an exam it can't start. It has no place for an API key and no way to place an order.

## Start

- **Windows:** double-click `Valain.cmd` in the project folder. It needs neither `make` nor `uv` on the PATH, only the folder `.venv` that `uv sync --locked` makes in Windows.
- **WSL:** its setup is another one, and one folder can hold only one of them. Start the app there, with `make app`.
- **Anywhere:** `uv run python -m valain.app`, or `make app`

The browser opens <http://127.0.0.1:8017/>. To stop the app, close its window or press Ctrl+C. Starting it twice opens the page of the one that runs.

| Option | What it does |
|---|---|
| `--home DIR` | Uses another project folder, such as `build/demo` with made-up data |
| `--port N` | Listens on another port, if 8017 is taken |
| `--no-browser` | Starts without opening the page |

## Pages

| Page | State |
|---|---|
| Market briefing (the first page) | Five questions about one coin, each with a short answer, a picture and a next step (below) |
| Live market | BTC, ETH, SOL and WIF perpetuals, as they trade (below) |
| Ideas | Every saved idea, with the tries the record counts for it (below) |
| Work on an idea (from the Ideas page) | The rules, the Run button, the run as it goes, and its answer (below) |
| Backtest | The run that goes on now and the ended ones: the answer, the account and every trade (below) |
| Research | The runs of an idea side by side, next to what luck alone would give (below) |
| Forward test | later |
| Backup (link at the bottom of every page) | The folder for the copy of your record, and how the last copy went (below) |

## Market briefing

Five questions about BTC, ETH, SOL or WIF, always in the same order: which way over the last weeks, calm or wild, is one side too crowded, who is pushing now, and where could it jump. It explains the market. It gives no advice and no score, and nothing on it is a result. What each sentence means exactly is in [briefing.md](../../../docs/spec/briefing.md): `briefing.mjs` works it out, `briefing.js` shows it.

- **How to read it:** the big words are the answers. Under them, the first three questions share one picture of 28 days, and the last two one picture of the last 24 hours. Violet is bought or up, white is sold or down.
- **How to use it:** point at a picture, move a slider, or press play. "3D" shows the 24 hours as towers that you can turn.

- **The first three have no answer before 29 January 2027.** They need 28 days, and no hour from before 2027 is used, because those days are held back (D-036, D-045). The server refuses to ask for older ones (`FRESH` in `market.py`). Until then the page opens with the last two, and one line says how many days are left.
- **As of:** the first three are about the last full hour. The page asks for the new one 20 seconds after it is over, and again a minute after a failure. If one of the two sources fails, only its questions go blank, and they say why. An answer more than 65 minutes behind isn't shown.
- **The last two are live**, with the feed of the Live market page, and are drawn anew every 5 seconds. Without a connection they show nothing, because an old number must not look like a live one.
- **Hour:** a slider, or pointing at a picture, shows the same hour in every picture that has it. The answers stay about now.
- **"Make an idea from this"** opens the form of the Live market page with "What I saw" filled in and the data ticked. You write the rest, and nothing is saved until you press "Save idea" there. The button is off, with the reason under it, if there is no answer, no rule, or no test data for the coin or the question. The last two have a link to the Live market page instead, because there is no test data for them.
- Both pages keep the same coin.

## Live market

At `/live`.

Candles of 5 seconds, 1 minute and 5 minutes, with two average prices (EMA 20 and EMA 50). Below: how much was traded in each candle, and how much more was bought than sold. Violet is up or bought, white is down or sold. Under the current price: how long until the candle ends.

- **Look back:** drag the chart, or use the left and right arrow keys. The mouse wheel zooms at the mouse, and so do the plus and minus keys once you have clicked the chart. "Back to now", a double-click or the End key follows the market again.
- **How far back:** about 17 hours in 1-minute candles, and 25 hours in 5-minute ones when the page opens. Not more, on purpose: older days are held back or exam days (D-033, D-036). The server refuses to ask for them.
- **Switches under the chart** show and hide each part. A map of the waiting orders, and a price ladder with what waits and what was traded at each price, are off until you switch them on. The page remembers your choice.

- **Drawing tools** on the left: line, price level, zone, measure. Drawings belong to a coin and a candle length, and are gone when the page closes.
- **Panels** on the right can be closed, which makes the chart wider.
- **"Live" means at most 9 seconds old.** Without a connection, or if the news is older or something is missing for longer, the page says "No data". It then dims the old picture, shows no current price and tries again by itself, with pauses that grow to 20 seconds. After a cut it loads the missing trades. If more than 10,000 are missing, it starts anew with the newest.
- A tab in the background shows no price in its title, because browsers slow it down.
- Times are shown in the time zone of your PC.

Where the data comes from:

| What | How |
|---|---|
| Live trades, orders, candles, funding, forced closes | Binance's public stream, straight to the page |
| The last trades and candles, and the order book at the start | Through our server (`market.py`): only the questions in `PATHS`, for four coins |
| For the briefing: 1-hour candles and settled funding rates | The same way, only from 2027-01-01 on (`SINCE`) |

It is public market data, asked for without a key. Nothing of it is saved, and it never becomes test data.

**Is it right?** Every trade has a number. If one is missing, the page asks for it before it goes on. So the 5-second candles of a full minute add up to Binance's own 1-minute candle, for all that was traded and for what was bought. We compared them on 2026-12-25. One exception: Binance can count a trade right at the border of a minute in the neighbouring one. In a check of a few minutes that touched 5 of 14 minutes for BTC, 3 of 16 for ETH, and none for SOL and WIF. What one minute has too much, its neighbour has too little.

Limits:

- Binance keeps no history of waiting orders, so their map starts empty and fills in while you watch. In a background tab it fills in more slowly or not at all.
- Binance tells only the 1,000 nearest prices to buy and to sell. For BTC that is about 0.3% to each side. Farther away the ladder shows "–" and the map stays black, because the page doesn't know what waits there. When the price moves, the page asks again.
- The 5-second candles start with about the last ten minutes, or less when the market is very busy (10,000 trades). For a quiet coin it can be more.
- Binance reports at most one forced close per second and coin, so there can be more than the page shows.
- **Whoever watches before 2027 sees days that are held back** (D-036).

## Ideas

While you watch, fill in the form beside the chart and press "Save idea". The coin, the last price, the candle length and the time are saved with it.

- **You have to say** what you saw and what should happen next, both with a number, who is forced or tempted to act, what result would prove you wrong, and which data the idea needs. When it should not work, and two boring explanations, are optional.
- **The badge** says whether the idea can be tested. Only the data you tick and the coin decide. Candles, volume and funding can be tested today. Buyers minus sellers can't yet (P10.8, P10.9), and there is no test data about open interest, forced closes or waiting orders. ETH isn't in the test data, and WIF has no practice days. The badge doesn't say whether an idea is good, and you may save one that can't be tested.
- **"Save idea" stays off** until all of that is there, the text has at most 2,000 letters and the price is live. The page says what is missing. It never cuts a text, and if saving fails, what you typed stays. It is gone if you reload the page.
- Each part becomes a line of the reason ([docs/spec/ideas.md](../../../docs/spec/ideas.md) §2.1). A line break inside a field becomes a space.
- In a wide window the panels scroll beside the chart. The pencil on the right hides the form.

An idea never changes and can't be deleted: it is a line in `registry/ideas.jsonl`, chained like the trials ([docs/spec/ideas.md](../../../docs/spec/ideas.md)). So the reason is older than the test.

The Ideas page lists every idea, newest first, with how many tries the record counts for it and whether it took an exam. Of the chosen one it shows **the claim beside what its runs said** (P10.22):

- The claim stands in the parts of the form, with "Wrong if" marked. A text that the form didn't write is shown whole: `parts()` in `words.mjs` takes a text apart only if every line begins with a label, in the order of the form, and no required one is missing.
- Each run of the idea has its result after real costs, just holding, and a link to the Backtest page. A verdict has its own sentence too. Above them: only you can say if this fits "Wrong if". The page judges nothing, and a good result on days you know is no proof.
- That sentence needs a run on real data that traded. Made-up data, runs in progress, failed runs, searches and runs without a trade are listed, but they are no evidence.
- If files of runs are gone, the page says so, also when only some are. An exam shows only that it was taken.
- The chosen idea is in the address (`/ideas#2`), so the way back from a run leads to it.

"Work on this" leads to its rules (next part). "Copy for my agent" puts a text on the clipboard that you can paste into Claude Code. The agent then finds the idea with the tool `list_ideas` and hands its rules in for you to read. If it starts runs too, it gives the number of the idea with every one. The count relies on that: a run without a number is counted as a try without an idea, and the page says how many there are.

## Work on an idea

"Work on this" on the Ideas page opens it with that idea, and "Run an example" without one. Three steps, and the address says which rules or which run is shown.

1. **Rules.** From a draft of your agent, an example strategy or an earlier run, in plain words. The words are written from the rules themselves ([how](../dsl/README.md#in-plain-words)), not by the agent. The text in the strategy language is one press away. Below: what the run takes. Data, coins, days, money and the idea can be changed, and the page says why Run is off, for example because a coin has no data on some of the days. Rules of an earlier run stay with the idea they were made for.
2. **Watch.** First what the run does now, then its account and trades day by day, as fast as you like. Closing the page changes nothing: the run goes on.
3. **Answer.** The result after costs, just holding the same coins, double fees, and where the money went. Then you change one thing, which is a new try, or stop.

**From your idea to its rules (P10.27).** "Copy for my agent" gives you a text for Claude Code or another agent. The agent reads the idea, writes the rules and hands them in as a [draft](../gate/README.md#drafts). The page looks for it every two seconds and opens it. Orange marks what your agent says it added, because your idea doesn't say it. That is only its own word, so read the other rows too. If it hands in new rules for the idea while you read, the page says so, and Run is off until you look at them or press "Stay with these". That also holds for the rules of an earlier run, or an example that you took for the idea.

**The chat (P10.28).** Beside the rules you can talk to Claude Code, if it is on your PC: it writes the rules of the idea, changes one thing, or explains a result. It has only Valain's tools. It can't open a file or a web page, and it can't press Run. The first time, press "Test the locks": Valain then checks that this is true on your PC. After an update of Claude Code it does so again by itself. How it is locked in, and what it does with your login (nothing): [agent](../agent/README.md). Without Claude Code all the rest works as described here.

What happens when you press **Run**:

- The page sends no rules. It names where they are and the fingerprint of what it showed. If they changed since, nothing starts and the page shows the new ones.
- The [gate](../gate/README.md) checks everything again. What it refuses costs no try, and the page says why, with a link to what is in the way: the run that is going, or the limit to change.
- Pressed twice, it is still one run. The page sends the number of the last run it knew of, and a later one that asked for just the same is opened instead. One that failed or was stopped doesn't count, so you can press again.
- If the same rules ran on the same coins, days and money before, the page says so: again would give the same answer and use one more try.
- Only the app's own page can press it. A request of another website is refused, like every change (below).

It is one backtest with the default values of the rules, so one try. Tuning and verdicts are started by your agent.

## Backtest

You or your agent start a run, and here you watch it and read its result. The page reads the file of the job in `build/jobs/` ([format](../jobs/README.md)) once a second, so you can close the page, the app or Claude Code and come back.

From top to bottom:

- **Which run:** every run, in groups: going on now, verdicts, searches, backtests, the random rules of P7.12, exams. The buttons beside it go to the older and the newer one.
- **The answer.** A verdict on practice days says PRACTICE, with the saved sentence and a bar for each of its three scores. The orange line in a bar is the limit. A backtest says "Earned, but on days you know" or "Lost money after costs". A search names no best values: the best of many always looks good on the days it was picked on.
- **The figures:** the result after real costs, just holding the same coins, the trades, how many won, the largest fall in percent of the highest balance before it, and the costs.
- **The picture:** the test windows, the account, its falls and every trade, all on one time axis. Move over it, or use the arrow keys, to read a day. Drag, or press a year or a window, to choose a period: the figures follow. The orange line is your own limit for a fall. It stays in this browser and changes no result.
- **One trade** with its candles, entry, exit, stop and what it paid. Click a trade in the picture, or go to the one before or after.
- **Could you live with it?** compares the largest fall in percent with a budget and a limit of your own. Exactly at the limit counts as hit. Beside it stands how many of the accounts that start in different months would have hit your limit within 180 days: the row for your limit in the table that the run saved ([practice.md](../../../docs/spec/practice.md) §5). The boxes below show which months those are, worked out from the daily results by the same rule. The two answers can differ: the first is about the whole period, the second about fresh accounts, and the same loss weighs more in those than after the account has grown, while a fall that takes longer than 180 days isn't all in them, and one in the last weeks can be in none: starts with fewer than 180 days left aren't counted. With fewer than 180 tested days there are no starts, and the page says so. The first answer names the number of tested days, because a verdict that broke off has fewer. Budget and limit stay in your browser and change nothing. A run without these numbers says "not known": one from before P9.6, or one where they could not be worked out.
- **If the days had come in another order (P10.29)**, in the same part of the page: a Monte Carlo test. The days of the run are mixed again 500 times, in pieces of 10 days, and the page says how many of these accounts hit your limit, how far the middle one fell, and how far 1 in 20 did. "Watch them one by one" shows them coming in 10 seconds, and "Mix again" takes another mix. A run always opens with the same one. It is about what you could bear and no sign that a strategy works: if the backtest was lucky, all of these accounts are lucky too. Nothing is run, no try is counted, no verdict uses it, and the app's server isn't asked for anything. It needs 180 tested days. Rules and limits: [practice.md](../../../docs/spec/practice.md) §5.
- **Where the money came from:** by coin, side, how it ended and how long it was held. Each group adds up to the result. Press a bar to see only its trades, in the figures and in the picture. Then the page shows what those trades added up to, in steps, and "–" for what nobody knows: how far the account would have fallen, the result at double fees, and just holding.
- **Does it hang on a few lucky trades?** The result without its best 1 to 10 trades.
- **What costs did to it:** the price move, then each cost. A backtest saves no single costs, so there they are one figure, and so they are if the report of a verdict is gone. The result at double fees comes from the run's own test at double fees.
- **Among random rules (P10.21):** a finished backtest with the same coins, days, candle length and money as the check of P7.12 is shown among its random rules, 34 of 90 of which earned money too. A verdict, a search and any other backtest get none, because the comparison would not be fair. It is one more reason for doubt and no check: the more ideas you try, the easier it is to be above most of them. So no page says of a single run that it is better than chance.
- **All trades as a table**, folded, 60 at a time.
- **"Watch it run again"** beside the account plays all of it, or the chosen period, in 10 seconds, day by day. It only covers what comes later: nothing is run and nothing is worked out anew. A click, an arrow key or "Stop" ends it.
- **The log**, folded. A verdict or a search can be replayed there step by step, with every combination it tried.
- **Whether a run goes on now** is said at the top, with a button that goes to it. Runs start on the page above, or from your agent.
- **Movement (P10.25):** lines draw themselves, figures run to their new number, bars grow from the length they had, and dots fall when they are first seen (`motion.mjs`). The page is complete underneath from the start, and nothing moves if your system asks for less motion.

**While it goes** the page says which window it is at, how many combinations it has tried and how the account does. The trades come at the end. "Hide results until the end" takes the results off the page, so that a bad start doesn't tempt you to stop. **"Stop this run"** ends it within seconds, and nothing continues it. All it tried so far stays in the record and counts.

**An exam** shows only its number and the window it is at (D-034). The app's server sends the page nothing else, even if the file held more.

The trades and candles come from two addresses that only read (`saved.py`): `/api/runs/N` and `/api/runs/N/candles?trade=I`. They use what the run left in `reports/practice/`. The report of a verdict is used only if it says itself that it is one on practice days and no exam (D-041). If a file is gone, the page says what is missing and shows the rest.

The numbers are the saved ones: `test_at_the_end_the_page_says_what_the_report_says` and `test_the_page_shows_what_was_saved` compare them.

Limits:

- A trade counts on the day it closed, but the account moves on every day a trade is open. So in a chosen period the two can differ a little. The page says so.
- What just holding made is known for all days together only.
- The trades of a verdict on made-up data aren't shown, because its report doesn't say practice.
- Runs from before the job runner (P10.5) left no file, so they aren't here.
- While days are being traded the page can't say how far it is: the engine doesn't tell.

## Research

Choose an idea or a strategy, and see all its runs, newest first. Nothing is ranked and nothing is recommended: of many runs one always looks good.

- **What you choose:** your saved ideas, newest first, then each strategy whose runs name no idea, by its name. The random rules of P7.12 are one entry. Every run is in exactly one of them. The address of the page names the entry, so `/research#slow_breakout` opens that one. What you read stays, also when your agent begins a new strategy.
- **What changed** is worked out from the rules of the run before, and marked in them: new words violet, words that are gone crossed out. "All rules" opens the whole text. The table shows 12 runs, and more if you ask. **Tries** is what the registry holds for that run, so a run that was stopped or died keeps its tries. **Largest fall** (in percent of the highest balance before it) and **just holding** are the figures of its practice page.
- **Accounts over each other:** the newest three runs at first. Tick up to three of your own choice. They share one time axis and one scale, and each begins at 0 on its first day. If they had different days, coins or data, the page says that it is no fair comparison. A search for values has no account.
- **"Trades"** opens the page with every trade on candles, in a tab of its own. It runs in a sandbox: it can load nothing, and can't ask the app for anything (`BOXED` in `server.py`). It could still send what is in it to a website by going there: a browser can't forbid that. A link in it to another file works only if you open the page from `reports/practice/` yourself.
- **The luck line** is the yearly Sharpe ratio that the best of so many tries would reach by luck alone: `expected_best()` with the count and the variance of that verdict ([verdict-rule.md](../../../docs/spec/verdict-rule.md) §2). Without a finished verdict there is none, and then the page names no best try. Only the white dots, the 30 fixed settings over all tested days, can be compared with it. The violet ones were tuned on fewer days, so luck moves them more.
- **The settings map** shows every try of the chosen run at the place of its values, from the steps of its job. With one tuned value the Sharpe ratio goes up, with two each has an axis, and with more you choose which two to see. A dot above 0 is filled and one at 0 or below is hollow; the stronger the colour, the farther from 0. The mouse or the slider below reads the numbers of each. With three values or more, several tries can have the same place: they are set side by side, and the page says how many they are. The axes are the ranges in the rules, and what was never tried stays empty.
  - It starts with the fixed settings of a verdict (30, or fewer if the rules have fewer): drawn at random over all tested days, so they are the fair picture. In 3D with one tuned value it starts with the first window, at the value it chose. The search of each window is the second view. After its first 30 tries a search goes where results were good, so many dots in one place don't mean that the place is good.
  - Lines go from the chosen try to its six nearest, and the page says how many of those earned money. "Nearest" is the distance between the values, each divided by its range in the rules (`nearest()` in `tries.mjs`). Of two that are as near, the one with the lower values counts, so the answer doesn't hang on how the map is shown. With fewer than seven tries, all the others count.
  - Below the map lie all these tries in a row by Sharpe ratio. The luck line is only drawn for the fixed settings, because it belongs to them.
  - **In 3D (P10.23)** the same tries can be turned: drag, the arrow keys, or the buttons. It is offered only where every height is the saved Sharpe ratio of one try: nothing is averaged or smoothed. With one tuned value there is a ridge for each test window, with a ring at the value it chose: violet if the unseen days after it earned, white if they didn't, grey as long as there is no result. With two, the values are the ground, for the fixed settings or the search of one window. With three or more there is only the flat map, because several tries would stand in one place at different heights. "Flat" is one press away and says the same words about each try.
    - The skin of the landscape joins only tries at most 30% of the ranges apart (`APART` in `scene.mjs`), so what was never tried stays open. The grey sheet "best by luck alone" is only there for the fixed settings of a verdict that has a luck line.
    - There is no perspective, so the same height has the same length everywhere. `scene.mjs` works out the places and shapes without a page, and `turn.mjs` paints them on a canvas. If your system asks for less motion, nothing glides.
  - No setting is called the best. **Changing the range after looking at the map is a new try on days you have already seen.** Our own study shows what it can do: a rule without skill, with its range shaped on purpose, got past the DSR and the PBO in 98% of the histories ([second-check.md](../../../docs/spec/second-check.md) §3).
- **Window by window**, only for a verdict: one row for each test window, with every try of its search at its value, a ring at the value that was chosen, and what the unseen days after it brought. With more than one tuned value you choose which one to see. Each search trains on 365 days and the next one begins 90 days later, so neighbours share most of their days: good values that stay in one place prove little.
- **Against chance (P10.21):** the answer of P7.12, which is about all 30 ideas by Claude together: they did not beat chance. One dot for each of the 118 texts with a result, by that result after real costs, random rules above and Claude's below. A hollow dot had fewer than 30 trades and can't count. Below, one idea beside the three random rules that share its frame, with their accounts if the very runs of the check are on this PC. The 120 results are in `chance.mjs`, so the picture needs no file of a job. A test compares them with [chance-check.md](../../../docs/spec/chance-check.md) §2, line by line.
- **Every try raises the bar:** the tries used, your ceiling, and what a backtest, a search of 100 or a verdict on BTC and SOL would add. The buttons start nothing. Without a ceiling there is no bar, only the numbers.
- **Most tries for this idea:** the gate works out how many tries a run needs, and refuses it if the idea would go past your number. A backtest needs 1, a search its number of combinations, a verdict (combinations + 1) for each window and 30 more. That is the most it can take: a search never tries the same values twice, so rules with few possible values take less. Made-up data is counted on its own. On real data a practice verdict on BTC and SOL has 13 windows of 100 combinations, so it takes up to 13 × 101 + 30 = 1,343. The page says so, and `test_the_page_says_what_a_run_takes` compares it with the number the MCP server uses. The number you set is in `registry/limits.json`, and the backup copies it. No tool of the agent can change it, but a run without the number of an idea isn't held back by it: the page lists those by the name of their strategy.
- **Ceiling for all tries (P10.16)**, at the bottom: one number for all runs on real data together, with an idea or without. The gate refuses every run that would go past it. Without one all is as before. It is in the same file under the name `all`, and if that file is damaged no run on real data starts.
- **Exam days are closed:** an idea's exams are only counted here.

Limits: the runs come from the files in `build/jobs/`. The registry counts every try even if those are gone, and the count at the top of the page is the registry's. If the file of a run is gone or damaged, the tries of the runs before it can show as "not known". The page names such runs, but can't tell whose they were. If only a step in the middle can't be read, the run is listed, and the page says that its settings can't be shown. If the step that begins a search is missing, or a number of a try, it says how many tries that leaves out of the map. A try whose own step is missing can't be named, because nothing in the file tells of it. If every file after a run is gone, nobody can tell that there were more, only that the registry holds more tries. The picture shows the newest 12 runs. The page asks every ten seconds. Checking the logs takes longer the more is in them, so with a long record the numbers of a run that is going can be some minutes old.

## Backup

`registry/` holds every idea and every try, but not the rules and trades of a run: those are in `reports/` and `build/jobs/`. All of it exists only on your PC. The record can't be rebuilt, and making a result again costs a try. So the app copies them to a folder you choose. Until you choose one, every page says so in orange, and also if a copy failed or takes long. Take another drive, a USB stick, or a folder that your cloud program copies. It has to be your own and not shared: the results hold prices of single trades from Binance's data (Rule D5).

- **When:** at each start of the app, after each saved idea or limit, after each run, also if the app is closed (not if Docker hung when you stopped it), and when you press the button on the Backup page.
- **What:** all logs (`*.jsonl`) and the most tries of your ideas and of all runs (`limits.json`), into `valain-backup/registry/` in the folder you chose. Your choice, and when each log was last copied, are in `registry/backup.json`, which isn't copied.
- **The results too (P10.15):** `reports/practice/*.json`, `reports/verdicts/*.json` and `*.md`, `reports/forward/*.json` and `*.md`, `registry/forward/*.json` (L.2), `reports/rounds/*.md` and `build/jobs/*.jsonl`, into the same folders in `valain-backup/`. The pages (`.html`) stay out, because they have up to 10 MB each and the JSON has every number and trade.
  - A saved result never changes. So it is copied once, and if the two differ later, both stay and the page says so. The file of a job grows, like a log. A round file may change, so its newest version replaces the copy, unless it is empty. If it is shorter than the copy, that one is kept beside it as `NAME.md.before-TIME`.
  - While a run is going no result is copied, because a file may be half written. The runner does it at the end, and the page says that they wait. If the next run has begun by then, they wait for that one.
  - If you delete a result, its copy stays. If you delete `build/jobs/`, new jobs begin at number 1 again and differ from the copies of the old ones. The page says so, and the new ones have no copy until you give the old folder `jobs` in the copy another name.
  - The program only copies these files. Those of an exam are for no agent to open, there as here.
- **Only a good log is copied.** The app checks the chain of every log first. It never replaces a copy with a log that is shorter or that says something else, and it changes a copy in one step, so a crash can't leave half of one (a USB stick with FAT or exFAT doesn't promise that). One bad log doesn't stop the others. If the copy is the damaged one, the page says so: give it another name, and the app makes a new one.
- **The limits are no log**, and you may change them at any time. So the copy is always the last whole file: a damaged one never replaces it, and if the file is gone the page says so. They name the ideas by number, so they are only copied if the log of the ideas, if there is one, was copied too.
- **To get it back:** close the app and your agent, give the folder `registry` in the project the name `registry-old`, and copy `registry`, `reports` and `build` from `valain-backup` into the project, without replacing files that are there. Start the app and choose the folder again. If no orange line comes, the record is whole and the same as its copy. Lines that were written after the last copy are only in `registry-old`. The orange line doesn't notice results that are only in the copy: compare the numbers of files on the page. What doesn't come back: the pages with the candles, `build/jobs/*.txt` with the texts that the agent got, and `data/`, without which no new run can start. To see the last hash yourself: `uv run python -m valain.registry.trials registry/main/trials.jsonl`, and for the ideas `valain.registry.ideas registry/ideas.jsonl`.
- It isn't a proof against cheating: whoever changes both the record and its copy leaves no trace here. For that, note the last hash in another place (docs/spec/registry.md §4).

## What keeps others out

- It listens on 127.0.0.1, which other computers can't reach.
- Any website that is open in your browser can send requests to 127.0.0.1 too. So a request is refused if it names another host, comes from another website, or changes something without saying where it comes from (`Guard` in `server.py`).
- A page may only load the app's own files and connect to Binance's public stream (`SAFE` in `server.py`). Scripts and styles inside a page are blocked, so text that somebody typed can never run.
- It can't keep out other programs on your PC. Whatever runs there can send any request, and could also open the project folder itself.
- Claude Code in the chat gets no way in either: it has no tool that opens an address or sends a request ([agent](../agent/README.md)).
- `test_the_app_starts_a_run_only_through_the_gate`: the app imports no part of Valain that runs, tunes or judges anything, and asks the gate for one thing only, a backtest on practice days (D-043).
