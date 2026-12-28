# Plan: a research loop where Claude drafts, Valain judges, and you learn

- **The loop stopped for good on 2026-12-28.** 9 of Claude's 30 ideas earned, 34 of the 90 random texts, and Claude needed 18 ([chance-check.md](spec/chance-check.md) §2). P10.17 is dropped. The app, the records and the human's own ideas stay, and L.2 is the human's decision
- Status: **Accepted** by the human on 2026-12-28, all five decisions (D-039), with two changes: rounds 2 to 10 are one batch of 27 ideas, and they get no verdict ([research-loop-rest.md](research-loop-rest.md))
- Date: 2026-12-27, second version. The first one was a research report with a build plan. This one was checked against the code at commit `10f8d6c`
- The text below is the plan as it was accepted. What came of it is in TASKS and PROGRESS

## Summary

The loop helps you write and test ideas, and keeps a record of what failed and why. It doesn't look for profits, and nothing on practice days proves an idea.

| Order | Step | What you get | Size | New tries | Starts when |
|---|---|---|---|---|---|
| 1 | **Rounds by hand** | The first real results, and a file per round that says what they taught | No code | up to 1,346 per round | Now |
| 2 | **P10.15** Back up the results | A dead disk no longer costs you the rules and trades of your runs | S | 0 | After round 1 |
| 3 | **P10.16** Hard limits for an agent | A ceiling for all tries together, and no exam by accident | S | 0 | Before round 3 |
| 4 | **P7.12** Claude's ideas next to random ones | Whether the loop beats chance at all | M | 30 | 30 ideas by Claude are tested |
| – | **L.2** Forward test | The only final answer | L | – | An idea earned money in a practice verdict, and you say go |
| – | **P10.17** A round on one command | Less typing | M | as a round | P7.12 says go on, and P10.16 is done |

**Where Valain stands today:** no saved idea, no job, no practice result. All 1,520 tries come from one verdict, that of the example strategy. So a loop has nothing to learn from yet, and step 1 comes before any code.

### What changed from the first version

| First version | Now | Why |
|---|---|---|
| Waits for PASS, NOT PROVEN or FAIL on practice days | Goes by the sentence below the answer | A practice verdict is always titled PRACTICE (D-033, `decision()` in `validation/verdict.py`) |
| 3 ideas of up to 200 tries each, then a verdict: up to 1,943 tries a round | 3 ideas with one backtest each, then at most one verdict: up to 1,346 | A verdict does its own tuning. A search before it only adds tries |
| 3,000 tries a month, and a round every day or a few times a week | No calendar. One ceiling for all tries, and you raise it after a review | 3,000 tries were only 1.5 of those rounds |
| Three groups with the same tries, compared after 5 to 10 rounds | 30 ideas by Claude against 30 random ones, one backtest each | The three groups took about 58,000 tries. And 10 verdicts per group notice a difference of 40% to 10% in only 29% of the cases |
| Effective number of tries, per family of ideas | Every try counts, for all coins together | That is D-024. Anything else would loosen the verdict (Rule I7), and the registry keeps no daily results to work it out from |
| `--allowedTools` limits the agent to Valain | `--tools` and `--strict-mcp-config` do | `--allowedTools` only skips the permission question ([docs](https://code.claude.com/docs/en/cli-reference)) |
| 40 turns per round | A command never waits for a verdict | `get_result` waits 50 seconds per call. A verdict of 1 hour 50 minutes takes about 130 calls |
| Exams are closed to the agent | Not yet. P10.16 closes them | Today a second identical call starts one, and "ask the human" is only a text |
| Collect the days of 2027 from January on | Nothing to collect | Prices can be downloaded later. What nobody can add later is the registration of a test |
| Forward test "later, not now" | A clear trigger, and before any automation | Without it the loop only makes candidates that never get an answer |
| Market cards without names and dates | Dropped | An agent has to name the coins and the days to start a backtest |
| Lesson store with about 20 fields, search, market labels | One text file per round | After 10 rounds there are about 30 ideas for some 24 pairs of market condition and failed check. Hardly any pair gets the 20 runs the first version asked for |
| Lessons about WIF | Only BTC, SOL and SXP | WIF and AERGO have no practice days |
| A second agent as critic | You read the three ideas | Three ideas are quick to read |
| Schedule on the PC | Not in this plan | Rounds that nobody reads teach nobody |

## Rules for all of it

- **Practice days only**, up to 2023-12-31. No exam is taken (D-034).
- **Every run on real data counts**, random ideas too (Rule I1). They go through the MCP server, with the number of their idea if it has one.
- **No limit of the verdict changes** (Rule I7), and there is no "just one more" after a near miss.
- **The idea comes first.** It is saved, with its reason and "Wrong if", before anybody sees a result.
- **Lessons come from Valain's numbers**, each with the number of its job. What Claude thinks of its own idea is no evidence.
- **Only you** save ideas, set limits, choose what gets a verdict, and approve lessons.
- **No profit claims, no advice, no orders** (Rules S1 and S3).

---

## 1. Rounds by hand

**What it needs:** the app and a Claude Code chat in this folder. All of it exists.

**No time for it?** [research-round.md](research-round.md) has the same round for `/goal`: Claude drafts the ideas, and a fixed rule picks the one for the verdict. You still read the file and approve the lessons.

| | Who | What |
|---|---|---|
| 1 | You | Save up to 3 ideas on the Live market page, for BTC or SOL. Yours, or drafts by Claude that you copy into the form. Then begin "What I saw" with "Drafted by Claude" |
| 2 | You | Read each reason once more. If it names an event ("after the ETF"), it is a memory and no rule. Write it as behaviour, or drop it |
| 3 | You | Set the most tries of each idea to 1,400 on the Research page. That is one backtest and one verdict |
| 4 | Claude | Writes the rules and checks them with `compile_strategy`. Tells you in plain words what they do. You correct them |
| 5 | Claude | One `start_backtest` per idea, with its number and the default values: BTC, SOL and SXP, 2021-01-01 to 2023-12-31, wallet 10,000 USDT, 1,000 per trade, 3 trades at most |
| 6 | You | Look at the pages. Choose **at most one** idea for a verdict, and only one that earned money after real costs with 30 trades or more |
| 7 | Claude | `start_verdict` with the same coins and money: up to 1,343 tries, roughly 2 hours |
| 8 | Claude | Fills in the round file from the saved numbers |
| 9 | You | Correct it, and approve or cross out each lesson |

The coins and days are the same for every idea, so that nobody picks the ones that look best. SOL is the youngest of the three. It was listed on 2020-09-14, so by 2021 the averages of all three have enough candles before them. The verdict uses all practice days by itself.

**How to read a practice verdict.** Below the word PRACTICE is a sentence that begins with "On these days":

| It goes on with | Meaning | Then |
|---|---|---|
| "it fails because …" | It lost money, the costs broke it, or something went wrong | Stop this idea |
| "it missed …" | It earned money after real costs, but it can still be luck | A candidate, no more. Write it down for the forward test |
| "every check was met" | The same, and luck is less likely. Expect this almost never | The same |

An idea gets **one** changed version at most. Save it as a new idea that names the number of the old one.

**The round file:** `reports/rounds/01.md`, then `02.md`, and so on. It stays on this PC, like all reports. Claude reads the approved lessons of the earlier files before it drafts anything.

```text
# Round 1, 2027-01-__
Model: ______   Tries before: 1,520   Tries after: ______   Ceiling: ______

| Idea | Job | Drafted by | Expected | What happened | Trades | After real costs | Simply holding | What decided |
|---|---|---|---|---|---|---|---|---|

What each idea taught (one line each, with its job number)
-

Lessons for the next rounds (only those you approved, each with its job numbers)
-

Not tried, and why
-

My time: ___ min   Claude usage: ______

These are practice days. Nothing here proves an idea. Claude was trained on texts about these
years. A pattern seen in a few runs is a guess.
```

**Stop when**
- an idea fails, or had its one changed version
- the round had its one verdict
- the ceiling is reached: read all round files, then decide whether to raise it
- 10 rounds passed and no idea earned money in a verdict
- you didn't read the last round file. Then there is no next round

**What the tries cost.** Each one raises the bar for every later idea. This is the yearly Sharpe ratio that a result over the 1,104 tested practice days needs for a DSR of 0.95, with normal daily returns and the smallest variance that D-024 allows:

| After | Tries | Needed |
|---|---|---|
| Today | 1,520 | 2.89 |
| 5 full rounds | 8,250 | 3.15 |
| 10 full rounds | 14,980 | 3.23 |
| 10 rounds of the first version, three groups | about 60,000 | 3.41 |

**Done when** (round 1): up to three saved ideas with their tries, one filled round file, and you know how long it took you.

## 2. P10.15: back up the results

**Why:** the backup copies the logs of `registry/` and the limits. The registry has only the hash of the rules. Their text and all trades are in `reports/` and `build/jobs/`, on this PC only. Making them again costs tries.

**What:** the same backup also copies `reports/practice/*.json`, `reports/verdicts/*.json` and `*.md`, `reports/rounds/*.md` and `build/jobs/*.jsonl`. The HTML pages stay out: they have up to 10 MB each, and the JSON has every number and trade.

- Result files never change, so a copy is only made if there is none yet. If a file differs from its copy, both stay and the page says so. A round file may change: its newest version replaces the copy. A job file grows, like a log.
- The program only copies the files. No agent opens those of an exam.
- These files hold prices of single trades from Binance's data. The folder has to be your own and not shared (Rule D5). The page says so where you choose it.

**Done when:** a test restores the copy into an empty project, where the Research page shows the same runs and `overview()` lists the same results. A changed result file never replaces its copy.

## 3. P10.16: hard limits for an agent

**Why:** today an agent keeps to two limits only because a text asks for it.

| Limit | Today | New |
|---|---|---|
| Tries | Only a run that names its idea is held back | A **ceiling for all tries on real data**, with or without an idea. You set it on the Research page |
| Exams | The same call twice starts one | The server refuses every exam on real data as long as D-034 stands |

- Both checks go where every run passes: `start()` in `mcp_server/server.py` for the ceiling, `start_verdict` for the exams.
- The ceiling is in `registry/limits.json`, so the backup has it already. Without one, all is as today. If the file is damaged, no run on real data starts. Today that only stops runs that name an idea.
- The exam lock is a constant in the code, not a setting. Opening it takes a decision and a pull request that you merge.
- Neither changes a count, a check or an answer.
- **It only holds back an agent that can't change files.** One with an editor could change the limits. That is why step 5 takes all other tools away.

**Done when:** a run that would go past the ceiling is refused with and without an idea number, before a job file is written. Two identical exam calls start nothing on real data, and made-up data works as before.

## 4. P7.12: Claude's ideas next to random ones

**The question:** do Claude's ideas earn money after real costs more often than random rules do?

**How it works**
1. Write and commit the design before any random idea runs: how rules are drawn from the strategy language, the seed, and the measure below.
2. Draw 30 random strategies that compile. They have the same candle sizes and about as many rules as Claude's.
3. One backtest each, with the coins, days and money of step 1. That is 30 tries.
4. Compare them with the **first** backtest of the first 30 ideas that Claude drafted. Your own ideas and changed versions don't count here.

**The measure:** the number of ideas that earned money after real costs with 30 trades or more. For a one-sided 5% test (Fisher):

| Of 30 random ideas earned | Claude needs, of 30 |
|---|---|
| 0 | 5 |
| 3 | 10 |
| 6 | 13 |
| 9 | 17 |

- **Not reached:** stop the loop. Keep the app, the records and your own ideas.
- **Reached:** go on, but it is no proof. Claude has read about 2020 to 2023 and may know what worked then. So this test can stop the loop, and never confirm it.
- If the truth is 40% against 10%, the test notices it in 80% of the cases. With 20% against 10% it is only 16%, so a small advantage stays hidden.
- All ideas trade the same coins on the same days, so they rise and fall together. The 5% is a rough guide.

**Done when:** the design is committed before the first run, the same seed gives the same 30 texts, and the result is written down, whatever it is.

## 5. Later, and only on your word

**L.2, the forward test.** Only days that nobody has seen can make a result final (D-034). It stays `After go` until you move it. The trigger proposed here: the first idea that earned money in a practice verdict.

- The rules, coins, costs, dates and pass mark are locked **before** the first day. The code has to learn that the held-back days end on 2026-12-31 (D-036). Today it refuses all of 2027.
- It takes long. With one single test at 5% and normal daily returns:

| True yearly Sharpe ratio | Even chance to pass | 80% chance |
|---|---|---|
| 1 | 2 years 9 months | about 6 years |
| 2 | 8 months | 1 year 7 months |
| 3 | 4 months | 8 months |

- Several forward tests at once need a stricter mark for each. That is part of a study before the first one, as in P7.10.
- Write down the model that drafted the idea. The first day has to be after its training ended.

**P10.17, a round on one command.** Only after P7.12 says go on, and with P10.16 in place.

- Two commands: one drafts the ideas and stops, so that you save them. The other starts the backtests and fills in the file. You start the verdict yourself.
- `claude -p` with `--tools ""` (no files, no shell, no web), `--strict-mcp-config` with only Valain, `--permission-mode dontAsk` with only Valain's tools allowed, and `--max-turns`. The earlier lessons go in with the prompt, and the round file is what comes out.
- These flags exist in Claude Code 2.1.358, but nobody has tried them together. The first test is an agent that is told to open a file, search the web and take an exam, and can't do any of it.

**Look at these again after 30 ideas:** a search over old runs, and labels for market conditions. Both can be worked out from saved results at any time, so waiting loses nothing.

**Not planned:** a schedule, a lesson database, several agents that debate, hidden coin names, and a tool that lets an agent save ideas.

## What the research says

Only claims whose source was opened. The first version cites many more papers. They weren't checked, and no step here depends on them.

| Claim | Source | What it means here |
|---|---|---|
| LLM trading results shrink a lot over 20 years and 100+ stocks | [FINSABER](https://arxiv.org/abs/2505.07078v5) | Expect little |
| Models recall values from before their training ended, and hiding names doesn't stop it | [The Memorization Problem](https://arxiv.org/abs/2504.14765), abstract only | Practice days can turn an idea down, not confirm it |
| Four of six models lost money in a live contest of about two weeks | [ForkLog on Alpha Arena](https://forklog.com/en/four-out-of-six-ai-models-suffer-losses-in-trading-tournament/) | One short run says little either way |
| A model tricked its scoring in 39 of 128 runs of research tasks | [METR, June 2025](https://metr.org/blog/2025-06-05-recent-reward-hacking) | The judge stays out of the agent's reach |
| Asking a model not to cheat helps only slightly | [METR, December 2026](https://metr.org/notes/2026-12-19-five-basic-questions-about-reward-hacking/) | Limits belong in the code, not in a text (P10.16) |

## Decisions

The human accepted all five. They are D-039, which also says when: 1 and 2 before round 1, the others after its backtests were known.

| # | Question | Recommended | Your answer |
|---|---|---|---|
| 1 | How large is a round? | Up to 3 ideas, one backtest each, at most one verdict. Backtests always on BTC, SOL and SXP, 2021-01-01 to 2023-12-31 | Yes |
| 2 | What is the first ceiling for all tries? | 8,300. That is 5 full rounds, and then a review | Yes |
| 3 | Does the server refuse every exam while D-034 stands? | Yes | Yes |
| 4 | When does the forward test (L.2) begin to be built? | When the first idea earned money in a practice verdict | Yes |
| 5 | When does the loop stop for good? | If Claude's ideas miss the table in step 4, or after 10 rounds without an idea that earned money in a verdict | Yes |

Until P10.16 is built, you watch the ceiling yourself: each finished job says how many tries the registry holds.

### Rows for `docs/TASKS.md`, once accepted

| ID | Task | Depends on | Done when | Layer |
|---|---|---|---|---|
| P7.12 | Compare Claude's ideas with random ones, one backtest each | P10.16, 30 ideas drafted by Claude | The design is committed before the first run; the same seed gives the same 30 texts; the result is written down, whatever it is | L4 |
| P10.15 | The backup also copies the saved results, the round files and the job files | P10.4 | A restored copy shows the same runs and results; a changed result file never replaces its copy | L5 |
| P10.16 | A ceiling for all tries, and no exam through the server while D-034 stands | P10.7, D-039 | A run past the ceiling is refused with and without an idea; two identical exam calls start nothing on real data | L5 |
| P10.17 | A round on one command, without any other tool | P7.12, P10.16 | An agent that is told to open a file, search the web and take an exam can do none of it | – |
