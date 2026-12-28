# The rest of the research loop, done by Claude with `/goal`

**The loop stopped for good on 2026-12-28.** 9 of Claude's 30 ideas earned, 34 of the 90 random texts, and Claude needed 18 ([chance-check.md](spec/chance-check.md) §2). Everything here is done, so don't send the goal again.

What is left of [plan-research-loop.md](plan-research-loop.md) after round 1. The human pastes the same goal again after each stop. Claude finds the first part below that isn't done and goes on there.

| Part | What | New tries | Ends with |
|---|---|---|---|
| A | Finish round 1 | those of job 4 | `Finished:` in `reports/rounds/01.md` |
| B | 27 more ideas written down, then P10.15, P10.16 and the design of P7.12 | 0 | **Stop:** the human merges, sets the ceiling and starts a new session |
| C | One backtest for each of the 27 ideas and 90 random ones (D-040), and the answer | 117 | The result of P7.12 |
| D | P10.17, only if the answer says go on | 0 | **Stop:** the human merges the last pull requests |

**What differs from the plan, on the human's word in the goal:**
- Rounds 2 to 10 are one batch of 27 ideas, all written before any of them runs. The human doesn't read in between, so no lesson is used.
- They get no verdict. A round has *at most* one, and P7.12 needs only backtests. That is 117 tries (57 before D-040) and not about 12,000, so the ceiling of 8,300 is enough. It tests whether Claude's ideas beat chance, not whether Claude learns from round to round.

**L.2, the forward test, is not part of this.** It takes a word of its own from the human, a change to the rule of the held-back days, and months or years of waiting.

## Never

All of "Never" in [research-round.md](research-round.md) stays, with one change: files may be changed and committed as part B, C and D say. Also never:

- Start a verdict. The one of round 1 is the last.
- Change an idea, a random text, the seed or the measure after the first run of part C.
- Merge a pull request, commit to `main`, force-push, or delete a branch or a file.
- Set the ceiling, or write into `registry/`. Only the human sets it, in the app.
- Touch other untracked files: `New Valain plan.md` and the `valain-*.html` files belong to the human. Stage files by name.
- Loosen a check, a cost or a limit of the verdict (Rule I7).

## A. Finish round 1

If `reports/rounds/01.md` has no time after `Finished:`, follow "After a break" and part 5 of [research-round.md](research-round.md). Job 4 is the verdict. Wait for it with the command there. Never start it again.

Only one session may work on this. If another one is still open for round 1, stop and ask the human to close it.

No branch is switched and no code is changed while a job is running: the runner uses the code in this folder.

## B. Ideas and code, without any run

**1. The 27 ideas.** Write them into `reports/rounds/02.md`, numbered 4 to 30, by part 2 of research-round.md, except that there are 27. Check each with `compile_strategy` and write down its hash. No two may differ only in their numbers, and none may be a changed version of one of the first three. The file says that they were written after the results of round 1 were known. After that they don't change.

**2. Three tasks, three branches, three pull requests**, each branch made from the one before, all against `main`. Follow CLAUDE.md §7 and §8, but claim a task in its own branch and not on `main`. Each has tests, a green `make check` (this PC has no `make`: run its four `uv run` commands from the Makefile), an entry in PROGRESS, and a review by one fresh subagent whose critical and high findings are fixed.

| Branch | Holds |
|---|---|
| `task/P10.15-back-up-results` | P10.15 as in section 2 of the plan. Also: D-039 with the five decisions, the rows P7.12 and P10.15 to P10.17 in TASKS, the plan as Accepted, and the three research documents |
| `task/P10.16-hard-limits` | P10.16 as in section 3 of the plan, with a field for the ceiling on the Research page |
| `task/P7.12-claude-or-chance` | The design in `docs/spec/chance-check.md`, the program that draws the random texts in `tests/fixtures/`, and the 30 texts it drew (90 since D-040). No run |

- D-039 says honestly that decisions 1 and 2 were accepted before round 1, and the other three after its backtests were known. It also holds the two changes at the top of this file.
- The design of P7.12 names: the seed, how a text is drawn, the hashes of all 30 texts by Claude (ideas 1 to 30) and all 30 random ones (90 since D-040), the order of the runs, and the measure of section 4 of the plan with its table for 30 against 30. A text that the bias gates block, or that fails twice, counts as "didn't earn". The random texts use 1h candles and about as many rules as Claude's.
- Tests of the exam lock use made-up data or a fake engine. Never try it with a real exam call.

**3. Stop**, on the last branch, with green CI. Tell the human:
1. Merge the three pull requests in this order: P10.15, P10.16, P7.12.
2. Open the app and set the ceiling to 8,300 on the Research page.
3. Close this session, start a new one, and paste the goal again. Only a new session loads the new limits.

## C. 117 backtests and the answer

**Check first.** The three pull requests are merged (`gh pr view`), `main` is checked out and up to date (`git pull --ff-only`), and `registry/limits.json` holds the ceiling: looking at this one file is allowed. Then the checks for running jobs, power, Docker and memory in part 1 of research-round.md. Stop at the first "no".

**Then extend the design** to 90 random texts by D-040, on a branch `task/P7.12-result` made from `main`. It is reviewed, committed and pushed before the first run, and the runs start from that branch.

**Run** ideas 4 to 30 and then the 90 random texts, in the order of the design, with the settings of part 3 of research-round.md. Before each start, `compile_strategy` must give the hash of the design.

- Write the job number into `reports/rounds/02.md` (random ones: `reports/rounds/random.md`) right after the start, and the trades and the result after real costs when it is done.
- A backtest takes one to two minutes, so here call `get_result` until it is done and go on with the next one in the same turn.
- One that failed because of Docker or the engine is started **once** more. If three in a row fail, stop.
- Ideas 1 to 3 have their first backtest already: jobs 1 to 3. Don't run them again.

**The answer.** Count on both sides how many earned more than 0 after real costs with 30 trades or more, and compare with the table of the design. Write the result into `docs/spec/chance-check.md`, whatever it is, on the same branch with a pull request.

- **Not reached:** the loop stops for good (decision 5). Say so in the plan and in TASKS, set P10.17 to `Dropped`, and the goal is finished.
- **Reached:** it is no proof, because Claude has read about these years. Go on with part D.

## D. P10.17, only if reached

Build it as in section 5 of the plan, on `task/P10.17-round-on-one-command`, made from the branch of the result, with a pull request. Its test with `claude -p` runs against the made-up data of `make demo`, never against real data. It is told to open a file, search the web and take an exam, and must be able to do none of it.

## At each stop and at the end

Say in the chat: which part is done, the pull requests with the state of their CI, the number of tries, that no job is running, and what the human has to do, in order. At the end also: the sentence about slow_breakout from its verdict that begins with "On these days". If it earned money there, the human may now decide about L.2.
