# Forward test (L.2, L.6 to L.10)

One strategy is locked, the days pass, and then it trades them once. Only this can make a result final (D-034), because the rules were fixed before the days existed. The human's plan and the five decisions behind it: D-044.

**This page is the contract between the parts.** Each part has its own section with the details.

| Part | Task | Code | Who runs it |
|---|---|---|---|
| The pass mark: a study on simulated results | L.6 | `tests/fixtures/forward_rule.py`, [forward-rule.md](forward-rule.md) | done once |
| Which days are closed | L.7 | `src/valain/data_guard/holdout.py` | the engine interface, at every run |
| Lock, stop, and the list of all tests | L.2 | `src/valain/registry/forward.py` | the human |
| Download and freeze the new days | L.8 | `src/valain/data_guard/new_days.py` | the human (Rule D2) |
| Replay and answer | L.9 | `src/valain/validation/forward.py` | the human |

There is no MCP tool for any of this. An agent can't lock, stop, download or replay a test.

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
| `stop` | `number`, `reason` | the test was stopped or has its answer |
| `answer` | `number`, `decides`, `code`, `snapshot`, `answer`, `reason`, and the figures (§4) | the test has no data or was stopped; it `decides` and there is one that does |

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
| `mark` | `null` for a rehearsal. For a real test: `luck` (0.025) and `trades` (the fewest that count) |
| `engine` | name and version of the engine, with the hashes of the market list and the margin table |
| `markets`, `tiers` | SHA-256 of these two files, to find them again |
| `code` | hash of the code that decides (below) |
| `author` | who wrote the idea: the human, or which AI model |
| `salt` | 32 random hex digits |

- **Fingerprint** = the `hash` of the `lock` line. The salt is in it, so nobody can find the rules by trying values. The human puts it on GitHub before the first day, in `docs/forward-tests.md`: the time of that push proves the date. Later the line itself can be shown, and anybody can work the hash out again.
- **A lock is refused** if a value is still open (`??`), if the strategy hasn't passed the bias gates and had one practice backtest with the same text, coins and money, if it needs candles from before 2027, or if there is a real test too many. The gates have to be passed before, because the look-ahead check needs more than 10 trades and a rehearsal has only about 5.
- **How many:** at most two real tests on real data that start in 2027, stopped ones included (D-044). Other years have no decision yet, so they are refused. Rehearsals aren't limited.
- **`code`** covers `src/valain/{costs,data_guard,dsl,engine,registry,validation}` (`.py` and `.json`), `freqtrade/docker-compose.yml` and `uv.lock`. If it differs at the replay, the result is written down with `decides: false`. Only the locked version decides; the commit that put the fingerprint on GitHub has it.

## 3. New days (L.8)

One command for one test, after its last day: download `data_from` to the last day of its coins into `data/forward/<number>/`, check, freeze into `data/snapshots/<hash>/`, and write the `data` line. A test gets data once.

- A missing coin or a missing day stops it, and nothing is frozen. Then it can be run again.
- It never reads or writes `data/raw/` or `data/holdout/`.
- The record of the snapshot has `"forward": true`. No tool of the MCP server lists or takes such a snapshot. It names no test, because two tests with the same coins and days share one snapshot: the `data` line of a test says which one is its own.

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
