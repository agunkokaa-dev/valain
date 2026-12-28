# One research round, done by Claude with `/goal`

**The loop stopped for good on 2026-12-28.** 9 of Claude's 30 ideas earned, 34 of the 90 random texts, and Claude needed 18 ([chance-check.md](spec/chance-check.md) §2). Don't start another round.

The rules for one round of [plan-research-loop.md](plan-research-loop.md), step 1, when the human has no time to do it by hand. The human sends the goal. Claude does the rest and stops.

**What differs from a round by hand:** Claude drafts the ideas and writes them into the round file, because no tool may save them in the app (D-035). And a fixed rule picks the idea for the verdict, not the human. Everything else stays.

**The aim is a true record, not a good result.** A round in which every idea fails is a finished round. Practice days prove nothing (D-033).

## Never

- Take an exam: leave `open_exam` out. Don't suggest one either (D-034).
- Use `start_hyperopt`. A verdict does its own tuning.
- Change an idea, its text, the coins, the days or the money after the first backtest has started.
- Start a run again because its result is bad. Start more than one verdict.
- Open `data/`, `registry/`, `reports/verdicts/` or `build/jobs/`. The waiting command below is the one exception. Results come from `get_result`.
- Save an idea in the app or set a limit there, also not through a browser.
- Change any file except the round file. No code fix, no commit, no branch. This is not a task of `docs/TASKS.md`.
- Say or suggest that an idea will earn money. Never rank the ideas or call one the best.

## 1. Check first, before anything counts

Stop at the first "no", and tell the human in one sentence what to do. Nothing has been used up by then.

| Check | How | If not |
|---|---|---|
| No round is unfinished | The newest file in `reports/rounds/` has a line `Finished:` with a time | Go on with that round: see "After a break" |
| The human read the last round | Its line `Read by me:` is filled in. Not needed before round 1 | Stop |
| Fewer than 10 rounds | Count the files | Stop |
| Room for a full round | `Tries after` of the last round, or 1,520 before round 1, plus 1,349 is at most 8,300 | Stop |
| No job is running | `list_jobs` | Stop. It belongs to somebody else |
| The PC has mains power | `(Get-CimInstance Win32_Battery).BatteryStatus` is not 1, 4 or 5 (those mean: on battery). On battery this PC sleeps after 3 minutes | Stop |
| Docker answers | `docker info`. If not, start `C:\Program Files\Docker\Docker\Docker Desktop.exe` once and ask again for up to 5 minutes | Stop |
| 1 GB of memory is free, with Docker running | `(Get-CimInstance Win32_OperatingSystem).FreePhysicalMemory` is 1,000,000 or more | Stop: the human closes Chrome and other large programs |

## 2. Write the ideas down before any run

1. Read `strategy_language`, `list_ideas`, `list_data`, and the approved lessons in the earlier round files.
2. Choose **three** ideas. Ideas of the human that have no tries yet come first, with their number. Draft the rest yourself.
3. Each idea says how the market behaves and who loses the money that it earns. It names no event, year or price. The three have different reasons.
4. Write each one in the strategy language, with `timeframe 1h` (5-minute candles take about 3.5 times as long) and one or two `??` values with 100 combinations or more. It should trade 30 times or more in three years.
5. Check each text with `compile_strategy` until it is OK. That is no try.
6. Create `reports/rounds/NN.md` with the next free number, from the template below. Fill in everything that is known before a run, the three full texts included. Then show it in the chat.

From here on the ideas and their order don't change.

## 3. One backtest per idea

In the order of the file, one after the other: `start_backtest` with

- `snapshot_name`: the first one in `list_data` that has the three coins and isn't made up
- `pairs`: `BTCUSDT`, `SOLUSDT`, `SXPUSDT`
- `first_day` 2021-01-01, `last_day` 2023-12-31
- `stake_amount` 1000, `wallet` 10000, `max_open_trades` 3
- `idea`: only for a saved idea of the human

Write the job number into the round file **right after the start**, then wait, then write down the result.

**How to wait.** Run this in the background with the Bash tool, from the project folder, with the number of the job in place of `JOB`. Then end the turn: you are woken when the job has ended. Don't call `get_result` in a loop.

```bash
uv run --locked python -c 'import sys, time
from pathlib import Path
from valain.jobs import files
state = lambda: files.load(Path("."), int(sys.argv[1])).state
while state() == "running": time.sleep(30)
print("job", sys.argv[1], "is", state())' JOB
```

It also ends if the job died. Then call `get_result` once. If that says "still running", start the command again.

## 4. At most one verdict

An idea may get a verdict if its backtest shows, in the row **After real costs**, a result above 0 and 30 trades or more. If several do, take the one that comes **first in the round file**, not the one that earned most. If none does, there is no verdict, and the round goes on with part 5.

Check mains power, Docker and memory again. Then call `start_verdict` once, with the same text, snapshot, coins, money and idea number. Leave out everything else. It takes roughly 2 hours and up to 1,343 tries. Wait as above.

## 5. Finish the file

Fill in the rest from the texts of `get_result` only. Each lesson has the number of its job, and says what was seen, not why Claude thinks so. Tell the human the path of each page in `reports/practice/`, every warning, and each idea that did worse than simply holding the coins. Write `Finished:` last.

## If something goes wrong

| What | Then |
|---|---|
| A backtest failed because of Docker or the engine | Check part 1 again, and start the same one **once** more. If it fails again: stop the round |
| The bias gates block an idea | That idea is done. Write it down, don't repair it |
| A verdict failed | Never start it again: it would cost up to 1,343 more tries. Write it down and finish the file |
| The human stopped a job in the app | Start nothing more. Finish the file with what there is |
| A run is refused because of a limit | Leave that idea out, and say so |
| An error in Valain's own code | Don't fix it. Write the full message into the file and stop |

"Stop the round" means: write the reason into the file, then `Finished:`, and tell the human what to do.

**After a break** (session closed, usage limit, PC restarted): read the round file and `list_jobs`. A job that runs: wait for it. One that is done: write down its result. One that was stopped or died counts as failed, see the table. Never start a run whose strategy is already in `list_jobs` for this round, except by that table.

## The round file

```text
# Round NN
Started (UTC): ____   Finished: ____
Model: ____   Tries before: ____   Tries after: ____   Ceiling: 8,300

## Before any run
For each idea: name, drafted by, what the market does and who pays, expected, wrong if, the full text

## What happened
| Idea | Job | Expected | What happened | Trades | After real costs | Simply holding | What decided |
|---|---|---|---|---|---|---|---|

Verdict: job ____, chosen because ____, and the sentence that begins with "On these days"
Pages: ____
Warnings: ____
Went wrong: ____

## What each idea taught (one line each, with its job number; proposed by Claude)
-

## For the human
Read by me: ____
Lessons I approve: ____
My time: ____ min

These are practice days. Nothing here proves an idea. Claude was trained on texts about these
years. A pattern seen in a few runs is a guess.
```
