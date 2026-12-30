# Forward test (L.2, L.6 to L.10)

One strategy is locked, the days pass, and then it trades them once. Only this can make a result final (D-034), because the rules were fixed before the days existed. The human's plan and the five decisions behind it: D-046.

**This page is the contract between the parts.** Each part has its own section with the details.

| Part | Task | Code | Who runs it |
|---|---|---|---|
| The pass mark: a study on simulated results | L.6 | `tests/fixtures/forward_rule.py`, [forward-rule.md](forward-rule.md) | done once |
| Which days are closed | L.7 | `src/valain/data_guard/holdout.py` | the engine interface, at every run |
| Lock, stop, and the list of all tests | L.2 | `src/valain/registry/forward.py` | the human |
| Download and freeze the new days | L.8 | `src/valain/data_guard/new_days.py` | the human (Rule D2) |
| Replay and answer | L.9 | `src/valain/validation/forward.py` | the human |

The steps for the human, one after the other: [forward-steps.md](../forward-steps.md).

No MCP tool can lock, stop, download or replay a test. An agent with a terminal could type these commands all the same, so the rule for agents is: don't.

## 1. Which days (L.7)

| Days | What they are |
|---|---|
| up to 2023-12-31 | practice (D-033) |
| 2024-01-01 to 2025-12-31 | exam: closed for now (D-034) |
| 2026-01-01 to 2026-12-31 | holdout: closed (D-011, D-036) |
| from 2027-01-01 on | for watching live, and for forward tests only |

- `HOLDOUT_START` is 2026-01-01 and `HOLDOUT_END` is 2027-01-01, the first day after it. Both are constants.
- A frozen snapshot may never hold a row of 2026. It may not hold days from before and from after the holdout together either.
- `Engine.run()` takes `forward=N`, the number of a forward test. Only with it, days from `HOLDOUT_END` on are allowed, and then only those. Without it everything stays as it was: no day from 2026-01-01 on. A hyperopt and a verdict can't name a forward test at all.
- An exam can't be a forward test. The snapshot's record must say that it is for forward tests (§3), and such a snapshot is refused in every other run.
- A run with `forward` has the key `forward` in its `start` line (registry.md §3). It is a trial like any other (Rule I1), but never an exam.

## 2. The record (L.2)

`registry/forward.jsonl`, scheme `valain-forward-v1`. The envelope, canonical JSON, hash, lock and check are those of [registry.md](registry.md) §2 and §4. One file for real and made-up data. Lines are only ever added.

| `event` | Body | Refused if |
|---|---|---|
| `lock` | see below | its first day has begun when the line is written; the number isn't the next one; a real test too many |
| `data` | `number`, `snapshot` | the last day isn't over; the test has data already, was stopped or has its answer |
| `stop` | `number`, `reason` | the test was stopped, has an answer, or has a finished run in a trial registry (its result may have been seen) |
| `answer` | `number`, `decides`, `code`, `snapshot`, `answer`, `reason`, and the figures (§4) | the test has no data or was stopped; it `decides` and there is one that does; it is a PASS and its figures don't meet the mark |

A line whose time is before that of the line above it is refused too.

**The body of a `lock`:**

| Key | Meaning |
|---|---|
| `number` | from 1, over all kinds |
| `kind` | `rehearsal` (30 days, never a PASS) or `real` (12 months) |
| `made_up` | `true` only for tests of Valain itself on made-up data |
| `strategy` | `name`, `source` (the full text, without any `??`), `dsl` (its hash), `file` (SHA-256 of the compiled file) |
| `config` | `pairs`, `timeframe`, `max_open_trades`, `stake_amount`, `wallet` |
| `days` | first and last day, both included |
| `data_from` | the first day of candles that it needs before its first trade. Never before 2027-01-01 |
| `mark` | `null` for a rehearsal. For a real test: `luck` (the most chance of luck, between 0 and 1), `trades` (the fewest that count) and `stop` (`true`: the result must also pass if one more trade had lost its full stop). The human chooses it: [forward-rule.md](forward-rule.md) |
| `engine` | name and version of the engine, with the hashes of the market list and the margin table |
| `markets`, `tiers` | SHA-256 of these two files, to find them again |
| `code` | hash of the code that decides (below) |
| `author` | who wrote the idea: the human, or which AI model |
| `salt` | 32 random hex digits |

- **Fingerprint** = the `hash` of the `lock` line. The salt is in it, so nobody can find the rules by trying values. The human puts it on GitHub before the first day, in `docs/forward-tests.md`, with the commit that has the code: only the time of that push proves the date. The times in the file are those of this PC's clock. Later the line itself can be shown, and anybody can work the hash out again.
- **A lock is refused** if a value is still open (`??`), if the strategy hasn't passed the bias gates and had one practice backtest with the same text, coins and money, if it needs candles from before 2027, or if there is a real test too many. The gates have to be passed before, because the look-ahead check needs more than 10 trades and a rehearsal has only about 5.
- **How many:** at most two real tests on real data that start in 2027, stopped ones included (D-046). Other years have no decision yet, so they are refused. Rehearsals aren't limited.
- **`code`** covers `src/valain/{costs,data_guard,dsl,engine,registry,validation}` (`.py` and `.json`), `src/valain/__init__.py`, `freqtrade/docker-compose.yml` and `uv.lock`. If it differs at the replay, the result is written down with `decides: false`. Only the locked version decides. It is the commit beside the fingerprint in `docs/forward-tests.md`.

**Details**

- **`code` is worked out** as the SHA-256 of the canonical JSON `{path: SHA-256 of the file}`, over all these files. The paths start at the project folder and have forward slashes. CRLF is read as LF, so Windows and Linux agree. It is the code that runs, whatever `--home` says.
- **`data_from`** is the day (UTC) that holds the first day minus the longest of three times: `startup_candle_count` candles of the strategy; its warm-up and the hours until its 1h values and funding rates are there; and 24 hours for the market impact (`lead()` in `dsl/codegen.py`).
- **Days:** a rehearsal has 30. A real test ends the day before the same date of the next year, such as 2027-04-01 to 2028-03-31.
- **The decisions in the code:** `REHEARSAL` (days), `MOST` (how many real tests may start in each year) and `MARK` (the whole `mark` of a real test). `MARK` is `None` until the human has chosen it from the study (L.6), and no real test can be locked before that. After it, a new real test gets exactly `MARK`.
- **The body of an `answer`:** `number`, `decides`, `code`, `snapshot`, `answer` (`REHEARSAL`, `PASS`, `NOT PROVEN` or `FAIL`), `reason`, `trades`, `profit` and `double_fees` (USDT after real costs, at normal and at double fees), `luck` and `flagged` (0 to 1, or `null` if it can't be worked out).
- **An answer is also refused** if its snapshot isn't that of the `data` line, if it `decides` with other `code` than the locked one, if a rehearsal has anything but REHEARSAL or a real test has that, and if made-up data has a PASS.
- **An answer that doesn't decide** leaves the test open for the one that does. But the test can't be stopped any more, because its result was seen.
- **`verify()` checks all of this in every line**, so a file that was made by hand with a good chain is refused too. Two things are only compared when a lock is written: that its year has a decision, and that its mark is today's `MARK`. For older lines `verify()` checks the form of the mark. The reason: a later decision may change both for new tests, and the version of the code that a test was locked with must still read this file then.

**The commands.** They are for the human. No tool of the MCP server does any of this.

| Command (after `uv run python -m valain.registry.forward`) | What it does |
|---|---|
| `lock FILE --kind rehearsal --coins BTCUSDT SOLUSDT --first 2027-02-01 --wallet 10000 --stake 1000 --open-trades 3 --author "…"` | Checks everything and shows what would be locked. Writes nothing |
| the same with `--go` | Keeps a copy of the market list and the margin table in `registry/forward/`, writes the line, prints the fingerprint, adds a row to `docs/forward-tests.md`, and copies the record to the backup folder. Then the human commits that file and pushes it before the first day, with the three lines that it prints |
| `stop NUMBER --why "…"` | Says what a stop means. Writes nothing |
| the same with `--go` | Ends the test without an answer, for good |
| `list` | Every test with its state (locked, has data, stopped, answered), its fingerprint and its answers. Also checks the whole file |

- `FILE` is the saved practice result, `reports/practice/NAME.json`, which has the rules letter by letter in `strategy.source`. A text file in UTF-8 works too, but it must be the very same text, comments and line ends included.
- **Only `lock` checks this**, because it can't be seen from the file later: the coins still trade on the first day and, for real data, were listed before 2024 (`data_guard/universe.json`); the compiled file passed the bias gates and had a finished backtest on practice days with the same coins (in the same order), candles, money, number of open trades, engine and market list; no run in that registry is later than now; `docs/forward-tests.md` has exactly the fingerprints of the record, so that no test can vanish from either; and git says that a commit has the code of `code` as it is now. Without such a commit nobody could get back to the version that decides. If the backtest was made with something else, the message says what differs.
- **How likely a PASS is.** It takes the yearly Sharpe ratio after real costs from the newest practice result with the same text, coins and money, and shows `P(Z > z(1 - luck) - Sharpe * sqrt(days / 365))`: the share of such tests that would meet the chance of luck if all of that ratio were skill. It is a rough guide: it treats the daily results as normal, and the number of trades, `stop` and the other checks aren't in it. For a rehearsal it takes a luck of 0.025. A real test needs such a result. A rehearsal only says that it isn't known.
- `--made-up` is for tests of Valain itself: it looks into `registry/dev/`, and coins may have any name. `--home` names another project folder.

## 3. New days (L.8)

One command for one test, after its last day: download `data_from` to the last day of its coins into `data/forward/<number>/`, check, freeze into `data/snapshots/<hash>/`, and write the `data` line. A test gets data once.

- A missing coin or a missing day stops it, and nothing is frozen. Then it can be run again.
- It never reads or writes `data/raw/` or `data/holdout/`.
- The record of the snapshot has `"forward": true`. No tool of the MCP server lists or takes such a snapshot. It names no test, because two tests with the same coins and days share one snapshot: the `data` line of a test says which one is its own.

**The command:** `uv run python -m valain.data_guard.new_days NUMBER`. `--home` names another project folder.

| Step | What it does |
|---|---|
| 1. Look up | It refuses, before any download: no such test, stopped, has data already, the last day isn't over (UTC), or a test on made-up data |
| 2. Download | The engine adapter starts the compose service `new-days`: 1m, 5m and 1h candles, mark price and funding, for the coins and days of the `lock` line. That service can only run `download-data`, and sees only the settings and the folder of this one test |
| 3. Cut | Every file is cut to `data_from` 00:00 until 00:00 after the last day, before anything else looks at it. Freqtrade downloads whole blocks, so it may bring a few rows more |
| 4. Check | See below. Every problem is listed with coin, file and days |
| 5. Freeze | As `data/snapshots/<hash>/`, with the same code as research snapshots (data-guard.md §11). If that snapshot is there already, it is only checked |
| 6. Write down | The `data` line, and then the backup |

**It stops, and freezes nothing, if:**
- one of the five files of a coin is missing or broken;
- a day (UTC) has no row in one of the five files, funding included;
- candles or mark price don't begin at `data_from` 00:00, or don't reach the last candle of the last day;
- the quality checks report an ERROR (data-guard.md §7), such as a day or more without any trade.

A shorter hole is a warning in the record, as in a research snapshot.

**What to do then:**
- **Run the same command again.** It empties `data/forward/<number>/` first and downloads everything once more. Freqtrade would only add rows to files that are there, wherever they came from.
- **If a coin was delisted during the test,** Freqtrade can't download it any more (data-guard.md §3), so the test can have no answer. End it with `stop`. A stopped real test still counts as one of the two of its year.

**Details**
- **If the command dies at any point, run it again.** A snapshot that was frozen before the crash is found by its hash.
- **The record** has `snapshot`, `hash_scheme`, `pairs` (the start of each coin), `warnings` and `"forward": true`, and nothing about a holdout. For made-up data it also has `"made_up": true`.
- **For tests of Valain itself**, `freeze_days(raw, coins, first, last, snapshots, made_up=True)` does steps 3 to 5 with made-up files. A `--made-up` test gets its `data` line with `Forward.data()`.
- **Each file is written in one piece.** polars keeps the pieces in which a long file was read, and other pieces give other bytes. Without this, two tests with the same days would get two hashes.
- `data/forward/` holds prices of days that a test waits for, so agents never open it (D-046).

## 4. Replay and answer (L.9)

The compiled file, the engine and the two tables must be the locked ones. The strategy trades the locked days once, at normal and at double fees, and the cost overlay re-prices the trades as in every verdict.

| Answer | When |
|---|---|
| REHEARSAL | always for a rehearsal. The report shows the figures, and that they mean nothing |
| PASS | a real test that earned money after real costs, with a chance of luck of at most `mark.luck`, at least `mark.trades` trades, and at most 5% of them flagged by the cost stress (D-021, Rule I6) |
| NOT PROVEN | it earned money and wasn't cost-fragile, but missed the chance of luck or the number of trades |
| FAIL | everything else, and everything on made-up data (Rule I2) |

- **Chance of luck:** how likely so good a Sharpe ratio is if the true one is 0. The formula of the DSR with one trial, as in [exam-rule.md](exam-rule.md) §1. The number of practice trials doesn't matter here, because none of them saw these days.
- **One more stop loss** (`mark.stop`): the chance of luck is worked out a second time, with one more day on which one more trade lost its full stop, and the worse of the two counts. Without that, a small target with a wide stop passes by luck in up to 97 of 100 tests ([forward-rule.md](forward-rule.md) §3). The size of that loss is the largest that a full stop would have meant for any of the trades: the way to the stop and both fees, as `all_stops` in `validation/honest.py` works it out for one trade.
- **One look.** It refuses before the last day is over. A second run must give the same answer, or it stops with an error.
- The report goes to `reports/forward/`, and the backup copies it.

**The command,** for the human: `uv run python -m valain.validation.forward NUMBER`. `--home DIR` names another project folder. It writes the `answer` line, saves the report, and copies the record to the backup folder.

**Details**

- **It refuses** a number that isn't there, a test that was stopped, one whose last day isn't over (UTC), one without a `data` line, and one whose snapshot doesn't have every coin from `data_from` to the last hour of the last day. It also refuses while a job runs, and no job starts while it runs (D-037). Nothing has run then, and nothing is written.
- **Everything comes from the lock:** the text of the strategy, which is compiled again, the coins, the money, the days and the mark. The market list and the margin table are the copies that `lock --go` kept in `registry/forward/`, named by their hash. A file in `data/markets/` with the same content does as well. If one is missing, it says so. A new download is another file.
- **Real or made up:** what the record of the snapshot says must agree with `made_up` in the lock.
- **Which version decides:** the code that runs is compared with `code` in the lock.

| Code | Compiled file and engine | What happens |
|---|---|---|
| the locked one | the locked ones | the answer decides |
| the locked one | another one | error, nothing runs |
| changed | the locked ones | it runs, and the answer has `decides: false` |
| changed | another one | error, nothing runs: nothing could be compared |

- **How to run the locked version:** in a git worktree at the commit beside the fingerprint in `docs/forward-tests.md`, with `uv sync --locked`, and with `--home` and the main project folder. Whenever the code has changed, the command shows these lines with the right numbers. The data, the registry, the strategy file and the report stay in the main folder. The code, the image of Freqtrade and the packages are those of the worktree.
- **The days** go from 00:00 of the first day to 00:00 after the last. A trade that is still open then ends at the open of the last candle, as in every run (P3.6).
- **The registry:** the replay is one trial with `forward`, the number of the test ([registry.md](registry.md) §3). A second run is another one.
- **What decides,** in this order. A problem with the costs is a FAIL, because the money isn't known. So is a test without a trade. Then it is a FAIL if more than 5% of the trades are flagged, if there was no money after real costs, or if the chance of luck can't be worked out. After that it is NOT PROVEN if the chance of luck is above `mark.luck` or there are fewer than `mark.trades` trades. A value exactly at a limit meets it. `reason` names every check that decided.
- **On made-up data** the answer of a real test is a FAIL in any case. Its reason still says whether every check was met, or which one was missed.
- **`luck` in the answer** is the one that counts: with `mark.stop` the worse of the two. A rehearsal has no mark, so it gets the plain one. `luck` and `flagged` are `null` without a trade.
- **If the costs can't be worked out,** such as for a coin that isn't in the margin table, the run has happened all the same. The answer is a FAIL as in a verdict, or REHEARSAL. `profit` and `double_fees` are 0 then, which means "not known". The reason says so, and the report leaves the figures out. If the engine itself fails, there is no answer, and the command can be run again.
- **A second run** of the locked version compares the whole body of the answer, to the last digit. If it is the same, no line is added, but a report is saved. If not, the error shows both values of everything that differs. A run that doesn't decide adds its line every time.
- **A crash** before the line is written costs nothing: run it again.
- **The report** is `<number>-<name>-<time>.md`, for reading. The `.json` beside it has everything: the lock line with its hash, the data line, the answer, both chances of luck and the added loss, the three kinds of costs, every day, every trade with its costs and its flag, and the last hash of the registry. Every report says that hand-picked coins which survived are no fair sample (D-046), and that of a real test also what no mark can see (forward-rule.md §3).
- **Proof:** `tests/unit/test_forward_answer.py` with a made-up engine, and `tests/integration/test_forward.py` with the pinned one. On the same made-up days a strategy that trades the hours with a planted rise meets every check, and one that trades other hours loses its costs.
