# A forward test, step by step

For the human: no tool of an agent can lock, stop, download or replay a test. Run every command in PowerShell, in the main project folder. What each step checks, and why: [spec/forward.md](spec/forward.md).

## Before the first day

1. **Take the newest version.** `git switch main`, then `git pull`. The lock keeps a hash of the code that judges the test, so that code must be in a commit.
2. **Only for a real test: choose the mark,** once, from [the study](spec/forward-rule.md#3-what-it-means), and have it put into `MARK` in `src/valain/registry/forward.py`. Do it before the rehearsal if you can. The mark is part of the locked code, so a later change means that the rehearsal is judged from a second folder (step 8).
3. **Fix every number.** A strategy that still has a `??` can't be locked. Choose one value yourself, for a reason. Trying many and keeping the best is how luck gets in.
4. **Run one practice backtest** of the fixed rules, with exactly the coins and the money of the test. In the app: Rules, then Run. Or ask your agent for it. It counts as a try, like every run. The result is in `reports/practice/`, once as a page and once as a `.json` file with the same name.
5. **Look first.** This writes nothing. It shows the rules, the days, the money, and how likely a PASS would be if all of the practice result were skill:

   ```powershell
   uv run python -m valain.registry.forward lock reports/practice/NAME.json --kind rehearsal --coins BTCUSDT SOLUSDT --first 2027-02-01 --wallet 10000 --stake 1000 --open-trades 3 --author "who wrote the idea"
   ```

   `--kind rehearsal` takes 30 days and is never a PASS. `--kind real` takes 12 months, and at most two of them may start in 2027. A text file with the rules works too, but one missing line end makes it another text. The `.json` file always fits.
6. **Lock it:** the same command with `--go` at the end. It can't be changed afterwards.
7. **Publish the fingerprint** before the first day begins, which is 00:00 UTC. The command prints the three `git` lines for it, and the time on your clock. Only the time at which GitHub gets that push proves the date.

Then leave it alone. Nobody has to run anything while the days pass, and nobody opens `data/forward/`.

## After the last day

8. **Get the days, then replay them.** Docker must be running. `1` is the number of the test:

   ```powershell
   uv run python -m valain.data_guard.new_days 1
   ```

   ```powershell
   uv run python -m valain.validation.forward 1
   ```

   If the code that judges has changed since the lock, the second command says that its answer doesn't decide, and prints the lines that run the locked version from a second folder. Run those.
9. **Read the answer** in `reports/forward/`. A PASS says that luck is an unlikely explanation for these days. It doesn't say what the rules will earn.

## If something is wrong

- `uv run python -m valain.registry.forward list` shows every test, and checks the whole record.
- `uv run python -m valain.registry.forward stop 1 --why "the reason"` shows what a stop means, and `--go` does it. A stopped test gets no answer, and a real one keeps its place in its year. Once a test has traded its days, it can't be stopped.
- If a day is missing in the download, run the same command again. If a coin was delisted during the test, nobody can get its days any more: stop the test.
