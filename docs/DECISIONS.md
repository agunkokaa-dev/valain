# DECISIONS

One entry per decision, newest at the bottom. Numbers never change.
Status: `Proposed` (an agent or the human suggests it) → `Accepted` (the human agrees) → `Superseded by D-xxx`.
Agents may write `Proposed` entries. Only the human marks an entry `Accepted`.

**Template**

```
## D-000: Title
- Status: Proposed | Accepted | Superseded by D-xxx
- Date: YYYY-MM-DD
- Task: <task ID, if any>
- Context: why a decision is needed
- Options: A … / B … (with pros and cons)
- Decision: what we chose
- Consequences: what this makes easier or harder
```

---

## D-001: Plan B: an integrity layer on top of Freqtrade
- Status: Accepted
- Date: 2026-12-11
- Context: Layers 4–5 alone already exist as free open source. No product proves a strategy was researched honestly (trial count, locked holdout); existing verifiers only cover live results.
- Decision: Build L1 data guard, L2 DSL, L3 cost overlay and L5 audit ourselves, and reuse Freqtrade for backtesting, hyperopt, bias checks and dry-run/live.
- Consequences: Fast start and an existing community (about 50k GitHub stars). We depend on Freqtrade's release cycle and licence.

## D-002: Talk to Freqtrade as a separate program; never fork it
- Status: Accepted
- Date: 2026-12-11
- Decision: Core calls Freqtrade via CLI or REST through the engine adapter. The Freqtrade version is pinned. General bug fixes go upstream as pull requests.
- Consequences: Clean licence boundary and easy upgrades. The engine can be swapped later (L.5).

## D-003: Perpetual futures, isolated margin for v0.1
- Status: Accepted (human, 2026-12-24)
- Date: 2026-12-12
- Context: Freqtrade does not fully simulate cross-margin effects in backtests.
- Decision: v0.1 supports USDT-margined perpetual futures with isolated margin only.
- Consequences: Simpler, more honest cost model. Cross margin is out of scope for now.

## D-004: Licence
- Status: Accepted (human, 2026-12-12)
- Date: 2026-12-12
- Task: P0.2
- Options: A) GPL-3.0 for the whole app. B) Another licence (Apache-2.0, MIT), with Freqtrade called only as a separate program (CLI/REST).
- Decision: A, GPL-3.0 (`GPL-3.0-only`, the same licence as Freqtrade). Full text in `LICENSE`.
- Consequences: No licence conflict with Freqtrade, even if code is shared later. Hosted certification (L.4) is still allowed, because running a service is not distribution under GPL-3.0. Rule F2 (no `import freqtrade` in `src/`) is no longer needed for the licence, but stays in force for Rule F4 (swappable engine).

## D-005: Verdict thresholds (DSR, PBO, cost-fragile, walk-forward windows)
- Status: Accepted (human, 2026-12-23)
- Date: 2026-12-12
- Decision: PASS needs all of these, anything else is FAIL:
  - Deflated Sharpe Ratio of 0.95 or more, and
  - probability of backtest overfitting of 0.05 or less, and
  - not cost-fragile: at most 5% of the trades flagged (D-021), and
  - the bias gates passed (D-016).
  - Whatever is missing or can't be calculated counts as FAIL.
- Related: walk-forward windows of 365 and 90 days (D-023). How trials are counted for the DSR is D-024. The result at double fees (D-017) is part of the report, but it has no limit of its own here.
- Consequences: These thresholds change only through a new entry (Rule I7).

## D-006: Data sources and licensing
- Status: Accepted
- Date: 2026-12-11
- Context: Binance Vision data became non-commercial (CC BY-NC-SA 4.0) on 26 Aug 2026.
- Decision: Users download data with Freqtrade on their own machine for personal use. Binance Vision archives are used only for our personal audit (P1.3). Hosted certification will use licensed data (e.g. Tardis.dev, see V.6).

## D-007: Package tool and dev tools
- Status: Accepted (human, 2026-12-12)
- Date: 2026-12-12
- Task: P0.1
- Context: CLAUDE.md §10 asks P0.1 to choose the package tool. Python must match the pinned Freqtrade image's minor version.
- Options: A) uv: fast, lockfile (`uv.lock`), installs Python itself. B) pip + venv: nothing new to install, no lockfile.
- Decision: A, uv. Python 3.14 (`.python-version`), because the pinned image `freqtradeorg/freqtrade:2026.11` is built on `python:3.14.10-slim-trixie`. Build backend: hatchling. Dev-only dependencies: pytest, ruff, mypy (versions locked in `uv.lock`). No runtime dependencies yet.
- Consequences: `make setup` = `uv sync --locked`. Contributors need uv (`pip install uv` works). On machines without `make`, run the commands in the Makefile by hand (`UV="python -m uv"` if uv isn't on PATH).

## D-008: Pinned Freqtrade version and smoke test setup
- Status: Accepted (human, 2026-12-12)
- Date: 2026-12-12
- Task: P0.3
- Context: Rule F3 needs one pinned Freqtrade version, recorded here.
- Decision: `freqtradeorg/freqtrade:2026.11`, pinned by tag **and** digest `sha256:a12ed0f7fa242f963a55bd3e55bc261f225f9cad9ee6164965ab8d45e3060837` (latest release on Docker Hub on 2026-12-12; image is built on Python 3.14.10). The smoke test (`make ft-smoke`) backtests a hand-written test strategy on **synthetic** OHLCV made by `tests/fixtures/make_ohlcv.py`, in spot mode, with exchange `gate`.
- Why synthetic data: committed or CI-downloaded exchange data would conflict with Rule D5 and make CI depend on data downloads.
- Why gate: Freqtrade must load the exchange's market list over the network even for a backtest. From the developer's machine (Indonesia) only Gate.io answered (Binance, Kraken, OKX, Bybit, Bitget timed out). GitHub runners are in the US, where Binance blocks API access.
- Consequences: The smoke test still needs network access to api.gateio.ws. If Gate blocks GitHub runners, switch the smoke exchange in `freqtrade/config/smoke.json` and note the change here (accepted in advance with this entry). Upgrades go through G.1.

## D-009: Data source for delisted perps
- Status: Accepted (human, 2026-12-23): A
- Date: 2026-12-13
- Task: P1.2, P2.2
- Context: Rule D4 says to keep delisted pairs in the universe. But Binance removes a delisted perp from its API (`exchangeInfo`, klines), so `freqtrade download-data` silently skips it (data-guard.md §3). The only free source left is the Binance Vision archive, licensed CC BY-NC-SA 4.0. Under D5 and D-006 we use it only for our own audit (P1.3).
- Options:
  A) The user's own machine fetches delisted-pair data from Binance Vision with our tool, for the user's personal, non-commercial use. We never host or ship it. Needs D5 reworded from "personal audit only (P1.3)" to "downloaded by each user for personal use, never redistributed". Free, works now; commercial users would breach the licence.
  B) Licensed data (e.g. Tardis.dev) for delisted pairs, in the open-source core as well. Clean licence, but it costs money and needs every user to have an account.
  C) Leave delisted pairs out of the user path and flag every verdict "survivorship bias not controlled". Breaks Rule D4, and weakens the integrity claim.
- Decision: A for the free core. Rule D5 is reworded as option A says. B stays the plan for hosted certification (D-006, V.6).
- Consequences: Replaces the part of D-006 that limited the archive to our own audit. The user runs `make vision-download` and `make delisted`; nobody gets the data from us. Commercial users would breach the licence. Freqtrade still can't backtest these pairs: D-026.

## D-010: polars as the first runtime dependency
- Status: Accepted (human, 2026-12-22)
- Date: 2026-12-22
- Task: P1.4
- Context: The audit must read Freqtrade's downloads, which are Arrow IPC (`.feather`) files the standard library can't read, and compare millions of rows (BTC 1m: 3.8 M) on a machine with less than 1 GB of RAM free.
- Options: A) polars: one wheel, no other dependencies, reads Feather and CSV, fast joins. B) pyarrow: the library Freqtrade itself uses for Feather, but lower-level, so more code for joins. C) No dependency: have Freqtrade convert to JSON and use the standard library; several GB on disk and about 1 GB of RAM for BTC 1m.
- Decision: A, `polars>=2.2.0` (locked in `uv.lock`). Data guard code (L1) may use it; math in `validation/` and `costs/` stays in pure functions.
- Consequences: polars 2.x changed some 1.x APIs (`read_ipc` has no `memory_map`, `read_csv` `new_columns` must name every column); code is written against 2.2. On Windows, converting tz-aware polars datetimes to Python objects needs `tzdata`, so the audit works with integer milliseconds instead.

## D-011: Holdout split date
- Status: Accepted (human, 2026-12-22)
- Date: 2026-12-22
- Task: P2.5
- Context: The last stretch of data must be split off before any strategy research and opened once, at the end. The download covers BTC from 2019-09, SOL from 2020-09 and WIF from 2024-01, all to 2026-12-13.
- Options: A) 2026-01-01: about 11 months of holdout, WIF keeps almost 2 years for research. B) Earlier: a stronger final test, but little WIF data left. C) Later: more research data, a weaker final test.
- Decision: A, **2026-01-01 00:00 UTC**, for every pair. Rows at or after this time are holdout. Proposed by Claude Code; the human answered "continue the process, use the best way".
- Consequences: The date is a constant in `data_guard/holdout.py`, not an option. Moving it once research has started would void every verdict, so it needs a new decision by the human. The L1 checks (P1.4, P2.1, P2.3) had already read 2026 data, for data quality only; no strategy was tested on it.

## D-012: Trial registry format
- Status: Accepted (human, 2026-12-23)
- Date: 2026-12-23
- Task: P3.3
- Context: The format can't change after P3.3 without breaking old hashes (CLAUDE.md §9), and the trial count feeds the Deflated Sharpe Ratio.
- Options: A) One JSON line per event, each holding the hash of the line before; a run is a `start` and a `finish` line. B) One line per finished run: simpler, but a crashed run leaves no trace, which breaks Rule I1. C) SQLite: faster, but harder to read and to verify by hand.
- Decision: A (`docs/spec/registry.md`). The envelope is fixed; extra keys in `body` stay allowed, so P4.4 and P5.2 don't need a new format.
- Consequences: Any edit is detectable, but a cut-off end only by comparing with a head hash noted elsewhere, so every verdict must print the head.

## D-013: Market list for Binance backtests
- Status: Accepted (human, 2026-12-23)
- Date: 2026-12-23
- Task: P3.4
- Context: Freqtrade fetches the exchange's market list (pairs, tick sizes, fees) at every start, also for a backtest. `fapi.binance.com` isn't reachable from the development machine. The live list also changes over time, so the same backtest could give a different result later, and it lacks delisted pairs.
- Tested 2026-12-23 in the pinned image, without any network: Freqtrade's `exchange.ccxt_config.urls` setting can point to a local copy of the list. Freqtrade then starts unmodified, and BTC's fee and leverage table load (max 150x). SXP is accepted as a pair, but its maintenance-margin rate is missing: Freqtrade's bundled leverage table has neither SXP nor AERGO.
- Options:
  A) Save the market list once, record its hash with every run, and serve it to Freqtrade locally. Works offline and is reproducible. Someone must fetch the list once from a place where Binance's API is available to them. Delisted pairs also need a list entry and a leverage table.
  B) Always use Binance's live list. Nothing to build, but it doesn't work on this machine, isn't reproducible, and never includes delisted pairs.
  C) Use Gate's list for Binance data. Works today, but the fees, tick sizes and leverage limits are the wrong exchange's.
- Decision: A, built in P3.5. Delisted pairs are then part of D-009: they need a data source, a market entry and a leverage table.

## D-014: Strategy language, version 1
- Status: Accepted (human, 2026-12-23)
- Date: 2026-12-23
- Task: P4.1
- Context: The AI agent may write only this language, and its grammar is frozen after P4.1 (CLAUDE.md §9).
- Options: A) An own small text language with types. B) YAML or JSON: no parser needed, but formulas become deeply nested and hard to review. C) A subset of Python: familiar, but `??` isn't Python, and it invites real Python.
- Decision: A (`docs/spec/dsl.md`). Main choices: 5m and 1h candles only; percentages are price moves, independent of leverage; leverage up to 10x; a stop is always required; no trailing stop, no position data and no dates; only named values are tunable, not the stop or take-profit.
- Consequences: Names can be added later without breaking old hashes. Changing a meaning needs `dsl 2`.

## D-015: Two gaps in the strategy language spec
- Status: Accepted (human, 2026-12-23)
- Date: 2026-12-23
- Task: P4.3
- Context: dsl.md left two cases open, and the generator had to do something. (1) A position closes at an open while the rule for the other side is true. (2) A value is missing in the middle of the data, for example after a division by zero volume.
- Options: (1) A) Reverse at that same open. B) Never reverse; the other side waits for a later signal. With B the `ema_cross` example would almost never go short, because a cross is true on one candle only. (2) A) A window with a missing value is missing, and `ema`, `rsi` and `atr` start their warm-up again. B) Skip missing values, so a window of 20 would sometimes cover 21 candles.
- Decision: A and A. No example or rule in the spec says otherwise, and the grammar and hashes don't change.
- Consequences: Frozen with the rest of dsl.md.

## D-016: When the bias gates block a strategy
- Status: Accepted (human, 2026-12-23, who left the choice to the recommendation)
- Date: 2026-12-23
- Task: P5.1
- Context: Freqtrade's two bias checks report numbers, but nothing says when a strategy fails. Its look-ahead check answers yes or no. Its warm-up check (`recursive-analysis`) gives the change of each value when only the strategy's own warm-up is loaded, and leaves the limit to the user. `ema`, `rsi` and `atr` never forget their starting value completely, so a limit of 0 would block nearly every strategy.
- Measured on synthetic data, 600 candles for each of 16 cases: with the warm-up of dsl.md §5, normal values (averages of prices, volume or funding, and RSI) change by less than 0.05% in 99% of the cases. Averages that swing around zero, such as `ema(close - ago(close, 1), 200)`, change more, because the change is relative to a value near zero.
- Options: A) Limit 1%: blocks 0–2% of the fair strategies with an average around zero, and none of the others. B) Limit 0.1%: blocks up to 20% of the former. C) Only record the number and let the user judge, as Freqtrade does.
- Decision: A. Any look-ahead, any value that is missing within the warm-up and any change above 1% blocks the file for good. Too few trades to check means not passed. The checks are logged in their own file, `bias.jsonl`, in the frozen registry format.
- Consequences: A fair strategy is blocked now and then, and has to be changed a little. The measured changes are logged, so another limit can be judged later without new runs. Loosening it falls under Rule I7.

## D-017: The run at double fees is part of its trial
- Status: Accepted (human, 2026-12-23)
- Date: 2026-12-23
- Task: P5.2
- Context: Every backtest now runs twice, at normal and at double fees. The trial count feeds the Deflated Sharpe Ratio, which lowers the score for every attempt at finding a good strategy.
- Options: A) One trial with two results. B) Two trials: the count doubles for everyone, although the second run tries nothing new, and its lower Sharpe ratio widens the spread between trials, which the Deflated Sharpe Ratio also uses.
- Decision: A. Both results are in one registry entry (Rule I1), the second under `double_fees`.
- Consequences: Hyperopt epochs aren't run at double fees; only backtests are. How bad the result at double fees may be is part of the verdict rule (D-005, P7.4).

## D-018: Strength of the market impact
- Status: Accepted (human, 2026-12-23)
- Date: 2026-12-23
- Task: P6.1
- Context: The square-root law needs one constant, Y, and a choice of what each order pays. Both are cost assumptions, so they can't be loosened later without the human (Rule I7).
- Measured by others: at the end of an order the price has moved by Y ≈ 0.9 for Bitcoin and, converted to our volatility, Y ≈ 1.3 for Tokyo stocks. The order pays the average along the way, two thirds of that: about 0.6 and 0.9 (sources in `docs/spec/cost-overlay.md` §1). Nothing was found for small coins.
- Options: A) Y = 1 for every pair and every order. A little more than an order paid in either study. B) Y = 0.6, what an order paid for Bitcoin: 40% cheaper, but from an exchange that closed in 2014, and too low for small coins if they are like the Tokyo stocks. C) Y = 1.3: every order pays the worst price of the way. Safe, but more than was measured. D) Fit Y per pair: needs order-level data we don't have.
- Decision: A.
- Consequences: The impact depends on the size of the orders, so a verdict holds only for the stake it was tested with. The bid-ask spread is not included, because the snapshot has no order book. If P7.4 needs it, that is a new task and a new decision.

## D-019: Funding at the exact open or close of a trade
- Status: Accepted (human, 2026-12-23)
- Date: 2026-12-23
- Task: P6.2
- Context: Backtests fill at the same second at which funding is settled. Freqtrade counts such a payment both at the open and at the close. On Binance it is uncertain: the settlement can be 15 seconds off. A strategy could collect a payment that it wouldn't get for certain in reality. One payment can be more than the fees of the whole trade (up to 2% in SOL).
- Options: A) Count it if the trade pays, not if it receives. B) Count both, as Freqtrade does. C) Count neither, which would also drop costs that may be real.
- Decision: A. What is uncertain counts only against the strategy.
- Consequences: Strategies that don't aim at the settlement lose about 0.003% of the position per trade (4,500 random holding periods on real data). The engine's own profit still includes such income, so verdicts must use the overlay's figure (P6.5). Loosening it falls under Rule I7.

## D-020: What a liquidated trade loses
- Status: Accepted (human, 2026-12-23)
- Date: 2026-12-23
- Task: P6.3
- Context: Freqtrade closes a liquidated position 5% of the way before the liquidation price and charges no liquidation fee, so a part of the margin survives. On Binance the maintenance margin is what is left at that point, and the liquidation fee is taken from it.
- Options: A) The whole margin and the entry fee are lost. B) Subtract the fee and give back the rest. For small positions nothing is left anyway, because the fee (1.25% to 1.5% of the position) is higher than the maintenance margin (0.4% to 1%). For large ones Binance liquidates in steps, and a part of the rest goes to its insurance fund; we can't replay that. C) Keep Freqtrade's result, which is too good.
- Decision: A. A trade that the engine liquidated on traded prices counts too, even if the mark price never got there, because we don't know how it would have gone on.
- Consequences: Slightly too strict for very large positions. The margin table is today's, for the whole history. Loosening it falls under Rule I7.

## D-021: When a strategy is cost-fragile
- Status: Accepted (human, 2026-12-23): A, 5%
- Date: 2026-12-23
- Task: P6.4
- Context: The overlay flags trades that would have ended another way at real costs, but it can't replay them. The fragility score is the share of flagged trades. Rule I6 says that too many mean FAIL, not how many.
- Measured on real prices with 45,000 made-up trades (`docs/spec/cost-overlay.md` §4). Positions of 10,000 USDT: at most 1.8% flagged in BTC, whatever the kind of trade. In SOL and WIF, 0% to 1.9% for trades of days, 3.0% to 4.5% with a stop of 1% and a target of 2%, and 5.2% to 11.3% with a target of 0.5% or less.
- What the limit means: at worst, a flagged trade ends at its stop instead of its target. With a limit of 5% that is at most 5% of (stop + target) on the average trade: 0.05% of the position for a stop and target of 0.5% each, half of the normal fees; 0.15% for 1% and 2%.
- Options: A) FAIL above 5%. Fails small targets on small coins from about 10,000 USDT on, and day trades on them at 100,000. Trades of days pass, and so does everything in BTC. B) FAIL above 2%: also fails small targets on small coins at 1,000 USDT, and day trades on them at 10,000. C) FAIL above 10%: lets nearly everything pass up to 10,000 USDT, and the worst case is twice that of A.
- Decision: A. FAIL if more than 5% of the trades are flagged.
- Consequences: The score depends on the size of the positions, so a strategy can fail with a large stake and pass with a small one. With few trades it is coarse: of 20 trades, one flagged trade passes and two fail. P7.4 applies the limit. Loosening it later falls under Rule I7.

## D-022: How the equity curve counts open trades
- Status: Accepted (human, 2026-12-23)
- Date: 2026-12-23
- Task: P6.5
- Context: The verdict needs one result per day. Freqtrade books a profit or loss on the day the trade ends, so a loss that has been growing for a week is invisible until then.
- Options: A) Value open trades at the mark price every midnight UTC, as Binance shows them. B) Count ended trades only, as Freqtrade does.
- Measured with made-up trades on real prices, 25 runs of one year for each of two coins and three kinds of trade: the difference is small for most. The deepest fall was up to 13% of the wallet deeper with A (median of a kind). For trades that hold their losers (stop 20%, target 1%), B gave the higher Sharpe ratio in 43 of 50 runs, by about 0.03 to 0.05.
- Decision: A. B flatters exactly the strategies that hide their risk in open trades.
- Consequences: Fees, impact and funding of an open trade still count on the day it ends. Changing it later falls under Rule I7.

## D-023: How long the walk-forward windows are
- Status: Accepted (human, 2026-12-23): A, 365 / 90
- Date: 2026-12-23
- Task: P7.1
- Context: Parameters are tuned on a training window and judged on the test window right after it (`docs/spec/verdict-rule.md` §1). Someone has to fix both lengths once, for all strategies, before the first verdict. Trying several and keeping the best would be another way of overfitting.
- What the lengths change: over T days, a Sharpe ratio per year is off by about sqrt(365 / T), one standard deviation. A longer training tunes better, but leaves fewer days to test and follows a changing market more slowly. Shorter tests mean more trainings.
- Counted for the research period, which ends on 2025-12-31. The last column is an estimate for one pair on 5m candles with 100 epochs per window, from made-up data on the developer's PC (2 s per epoch for 90 days, 7 s for a year):

| Train / test (days) | Error of the training Sharpe | BTC: windows, days tested, error | SOL | WIF | Computing, BTC |
|---|---|---|---|---|---|
| 180 / 90 | 1.4 | 23, 2,020, 0.43 | 20, 1,755, 0.46 | 6, 533, 0.83 | 2 h |
| 365 / 30 | 1.0 | 62, 1,835, 0.45 | 53, 1,570, 0.48 | 12, 348, 1.02 | 12 h |
| **365 / 90** | 1.0 | 21, 1,835, 0.45 | 18, 1,570, 0.48 | 4, 348, 1.02 | 4 h |
| 730 / 180 | 0.7 | 9, 1,470, 0.50 | 7, 1,205, 0.55 | none | 3 h |

- Options: A) 365 / 90. A full year in every training, new parameters four times a year. B) 180 / 90: more days to test, above all for young coins, but it tunes on noise more often. C) 730 / 180: the steadiest tuning, but a coin needs more than two years of data. D) 365 / 30: hardly better than A on these numbers, for three times the computing.
- Decision: A. 365 days of training, 90 days of test.
- Consequences: A coin needs more than a year of data for a verdict. With WIF alone, A leaves 348 days to test: enough only for a Sharpe ratio above about 1.7 (95%, one trial), and more trials raise that. No real strategy was run for this, so it isn't known which lengths suit the examples best, and that must not decide it. Changing them later falls under Rule I7.

## D-024: How trials are counted across the windows, and how their variance is measured
- Status: Accepted (human, 2026-12-24): A for question 1, D for question 2
- Date: 2026-12-23
- Task: P7.2
- Context: The Deflated Sharpe Ratio (`docs/spec/verdict-rule.md` §2) needs the number of trials N and the variance V between their Sharpe ratios. The paper has a set of backtests over the same days. A walk-forward has thousands of short trainings and one long test, so both need a rule. With D-023 and 100 epochs per window, one idea in BTC is 21 × (100 + 1) = 2,121 runs.
- Numbers below: simulated or calculated for skill-less or normal daily returns over 1,835 tested days. The 0.95 is the paper's example, which is also our limit (D-005).

**Question 1: what counts as a trial?**

| Option | Yearly Sharpe needed for 0.95: 1 idea, 10 ideas, 50 ideas | Skill-less strategies that reach 0.95 |
|---|---|---|
| A) Every run in `registry/main/`: all epochs of all windows, all tests, all strategies, failed and aborted runs | 2.3, 2.5, 2.7 | 0% |
| B) A whole walk-forward counts once, all other runs one by one | 0.7, 1.4, 1.7 | 5% or less if nobody looks at the trainings; about 59% if someone does |
| C) A, reduced to the number of independent trials (the paper's appendix A.3) | between A and B | not measured |

- B is right for someone who never looks at the trainings. But the trainings of later windows contain the test days of earlier ones. Whoever keeps the best of 100 parameter sets from them and runs a second walk-forward has used the test days, and B counts 2. It would also need a mark in the registry for runs that belong together.
- C needs the daily results of every trial to see how alike they are. The registry keeps only a hash of the trades.
- A never needs a judgement about who looked at what, and it is what CLAUDE.md §2 says: every trial counts. Its price: an honest strategy with a true Sharpe ratio of 1 or 2 will usually not pass. Fewer epochs help only a little: with 10 instead of 100 per window, 2.0 instead of 2.3.

**Question 2: how is the variance V measured?** (with option A above)

| Option | V | Yearly Sharpe needed for 0.95, 10 ideas |
|---|---|---|
| A) Pure luck over the tested days | 1 / (T - 1), T = days tested | 2.5 |
| B) Measured between the trials, as in the paper | Variance of the daily Sharpe ratios after real costs, each over its own 365 training days | 4.8 if the trials have nothing in common, 0.9 if they are nearly the same |
| C) B, converted to the length of the test | B × 365 / T | not calculated |
| D) The larger of A and the measured variance between 30 random configurations over the same tested days, after real costs (added with P7.4) | max(1 / (T - 1), measured) | 2.5 or more |

- A is how much the Sharpe ratio of a strategy without skill varies over T days. The choice of trials can't influence it, it is always known, and it has the same unit and cost basis as the result because no trial's Sharpe ratio is used. It doesn't use the paper's measured variance, but the case the paper tests against: no trial has skill.
- B depends on how the trials were chosen. With a narrow tuning range all epochs are alike and V is close to zero: 24% of skill-less results then reach 0.95 (correlation 0.999, best of 10 ideas). A few hopeless epochs have the opposite effect. The trainings are also shorter than the test, so their ratios vary more by luck alone.
- B and C also need the real costs for every epoch, and a place to keep the results: the registry has only the engine's own figures, in another unit and with other costs. Failed and aborted runs have none at all.

- D can only be stricter than A. It has the paper's measured variance, in the same unit, over the same days and with the same costs, and without the weakness of B: a narrow tuning range can't push it below pure luck. It also answers a trick against the PBO (D-027): a range full of hopeless values raises the variance.
- Decision: A for question 1 and D for question 2. N = every run in `registry/main/`, V = max(1 / (T - 1), measured). This is the strictest pair, and what P7.4 already uses.
- Consequences: The count never goes back, also for other coins and later snapshots, but the bar rises slowly: 50 times as many runs need 2.7 instead of 2.3. A single young coin hardly has a chance: with WIF's 348 tested days it takes 4.8. The code takes N from the registry and V as an argument without a default, so another choice changes only P7.4. The minimum of 30 days in the code isn't a limit for PASS; below it the formula itself is off (5 days: 8% to 9% instead of 5%). Changing any of this later falls under Rule I7.

## D-025: The official MCP SDK as the second runtime dependency
- Status: Accepted (human, 2026-12-23)
- Date: 2026-12-23
- Task: P8.1
- Context: The MCP server (P8.1) is the entry point for AI agents. Adding a dependency needs a decision (CLAUDE.md §9).
- Decision: The official Python SDK, package `mcp`, pinned in `uv.lock`. Nothing else is approved.
- Consequences: It is installed with P8.1, not before. Only `mcp_server/` may import it.

## D-026: Backtests of delisted pairs
- Status: Accepted (human, 2026-12-24): B
- Date: 2026-12-23
- Task: P2.2, P7.4, P2.8
- Context: The snapshot now has the data of SXP and AERGO, but Freqtrade refuses to trade them. It needs two more things that only exist for today's pairs: an entry in Binance's market list (tick size, smallest order), and the margin table that is built into the image. Neither has a setting that would let us add a pair.
- Options:
  A) Leave them out of backtests. That is survivorship bias (Rule D4): the coins that did badly are exactly the ones that are missing, so results can look better than they were. Every verdict lists the missing pairs and says that it is not final.
  B) Add both to what Freqtrade reads. The market list is our file already (D-013); the tick size can be read from the prices. The margin table is a file inside the image, so ours would have to be laid over it. Real values exist: the table in Freqtrade 2025.10 to 2025.12 has both pairs. Open question for the human: is replacing a data file inside the container a patch of Freqtrade (Rule F1)? Trades that are open at a delisting must then be settled at the last price; today they are refused (AERGO on 2025-03-27, data-guard.md §12).
  C) Our own engine (L.5), which would need neither.
- Decision: B. Laying a data file (market list, margin table) over the one in the container is no patch of Freqtrade, as long as its hash is in every report; changing Freqtrade's code is one. Rule F1 says so now.
- Consequences: P2.8 built it (2026-12-25, data-guard.md §13). On real data it is in use once the human has run `make listing`. Until then A stays in use: the two pairs are left out, and no verdict on real data is final, whatever its numbers say. That is part of the report (P7.4).

## D-027: Which trials go into the PBO
- Status: Accepted (human, 2026-12-24): C for v0.1, to be reviewed after P7.5
- Date: 2026-12-23
- Task: P7.4
- Context: The PBO compares configurations over the same days. D-005 sets its limit at 0.05, but not which configurations. The paper asks for all that were tried, and for the final result only if a search was guided by results. A walk-forward has 21 guided searches, one per window.
- Measured with made-up daily returns: 81 configurations, neighbours alike, 1,835 tested days, 21 trainings of 365 days, 10 blocks. How often the PBO is 0.05 or less:

| Option | No skill | No skill, half of the range loses | No skill, 9 in 10 lose | Skill (yearly Sharpe up to 2.5) in the middle of the range | The same skill everywhere |
|---|---|---|---|---|---|
| A) The winners of the 21 trainings (30 runs) | 0% | 0% | 3% | 3% | 0% |
| B) 30 random configurations (60 runs) | 2% | 82% | 100% | 48% | 2% |
| C) Of the 30, only those that earned something after real costs (60 runs) | 0% | 0% | 0% | 38% | 2% |
| D) Of the 30, the better half (60 runs) | 0% | 5% | 100% | 5% | 0% |

- A is the strictest, but it is no test: real skill passes as rarely as luck, because the winners are nearly the same configuration. B can be tricked: whoever adds hopeless values to a range gets a low PBO. D can be tricked too.
- C has a weak spot too, found in review: 81 configurations that are nearly the same (correlation 0.999 instead of 0.92) and differ only in how much costs they cause. Without any skill, the PBO is then 0.05 or less in 17% of all cases, and in 75% of those with 10 or more earners. In a second set-up of this kind it was 35%, and all of those with 10 or more earners, so these are no upper limits. The Deflated Sharpe Ratio is then the only protection. Both are needed for a PASS.
- Options for the smallest number of configurations that earned: 10 (the paper: far more than 10 to tell low values apart), or fewer.
- Decision: C for v0.1, with at least 10 of the 30, otherwise FAIL. It is the strictest option that can still tell skill from luck, and what P7.4 already uses. The human reviews it after P7.5, which tests the verdict on made-up data with a planted edge.
- Consequences: Each verdict adds 30 runs to the trial count. A strategy that works equally well with every value fails the PBO, as the last column shows: picking the best of equals is luck. That is a property of the PBO, not of this choice. Changing any of this later falls under Rule I7.

## D-028: What nobody can choose in a verdict on real data
- Status: Accepted (human, 2026-12-24): A
- Date: 2026-12-23
- Task: P7.4
- Context: A review of P7.4 showed ways to try again until the answer is PASS. Measured with made-up results: with skill in the middle of the range, the PBO was 0.05 or less for the first seed in 43% of the cases, and for one of 10 seeds in 64%. Without skill it was 0% and 0.7%. In a second test, seeds 2 to 12 all failed with one shared registry, but 7 of these 11 passed with a new, empty registry for each. A copy of the snapshot, or code in another folder, made real data count as made up.
- Options:
  - A) Fix it: on real data always seed 1 and 100 epochs. Every snapshot is real unless it was frozen as made up. Its runs are logged only in the registry of the project folder that holds it.
  - B) Leave the seed and the epochs free, and list all earlier verdicts on the same idea in the report.
  - C) Leave all of it free. The trial count alone makes later tries stricter, but only a little (D-024).
- Decision: A. It is the strictest, and what P7.4 already uses. Seed 1 and 100 epochs are what the first verdict was set up with, before any result.
- Consequences: A verdict can be repeated and gives the same result, but with a higher trial count. Whoever has write access can still cheat, for example by copying the project folder. The report shows how many trials the registry had before and since when.

## D-029: The holdout's days in data/raw
- Status: Accepted (human, 2026-12-24): B
- Date: 2026-12-23
- Task: P2.7
- Context: Cutting the holdout copies the days from 2026-01-01 on to `data/holdout/`. The same days stay in `data/raw/`, because the raw files are the input of the snapshot. Rule D2 only names `data/holdout/`, so an agent with access to files could look at them there without breaking a rule.
- Options:
  - A) Say it: the README and the instructions of the MCP server tell agents never to open `data/raw/`, and people to move it away from their agent if they want to be sure. Nothing else changes.
  - B) Add `data/raw/` to Rule D2 in CLAUDE.md, with the L1 tools as the only exception.
  - C) Delete those rows from `data/raw/` when the holdout is cut. Then the raw files no longer match the sources, and can't be checked or frozen again.
- Decision: B. Rule D2 now covers `data/raw/` too. The only exception is the L1 tools, and the human runs them. The texts of A stay.
- Consequences: An agent can no longer run `make data`, `make ft-download`, `make vision-download`, `make delisted`, `make audit`, `make quality`, `make funding` or `make snapshot`; it asks the human. It is a rule, not a lock: whoever can read files can still open the folder. Funding tables written before this change (`reports/funding/`) also hold the rates from 2026 on; running `make funding` again replaces them. The reports in `reports/audit/` and `reports/quality/` cover the whole raw data, so they can name prices and times from 2026 on too.

## D-030: An edge that works with every value fails the PBO
- Status: Accepted (human, 2026-12-24): A for v0.1
- Date: 2026-12-24
- Task: P7.5
- Context: P7.5 ran the whole verdict on made-up prices with a planted edge, worth a yearly Sharpe ratio of about 4.6 after costs (`docs/spec/verdict-rule.md` §5). DSR 1.000000, no trade flagged, all gates passed, no problems, and FAIL, because the PBO was 0.354468. All 29 configurations earned, so it hardly mattered which one was picked, and the PBO only sees that the pick was not reliably better than the others. D-027 (option C) named this weakness before; now it is seen in a full run. As the rule stands, an idea of realistic strength will rarely pass unless some of the values it tunes are clearly better than the others.
- The paper behind the PBO has a second measure from the same splits (section 3.2): the **probability of loss**, the share of the splits in which the configuration that was best in one half has a Sharpe ratio of 0 or less in the other half. It asks whether the pick loses, not whether it beats the others.
- Measured with `tests/fixtures/pbo_options.py`. First, the simple backtest of P7.5 on 40 histories of 2,200 days, with 1,520 trials. How many of the 40 meet a check:

| Trend per day | True yearly Sharpe ratio (n = 60) | DSR 0.95 or more | PBO 0.05 or less (today's rule) | Probability of loss 0.05 or less (all 30) | DSR and PBO | DSR and probability of loss |
|---|---|---|---|---|---|---|
| 0% (no edge) | -0.2 | 0 | 1 | 0 | 0 | 0 |
| 0.6% | 0.6 | 0 | 0 | 11 | 0 | 0 |
| 1.0% | 1.7 | 6 | 2 | 38 | 1 | 6 |
| 1.75% (P7.5) | 4.6 | 40 | 0 | 40 | 0 | 40 |
| 3.5% | 11.5 | 40 | 18 | 40 | 18 | 40 |
| 7% | 5.1 | 40 | 28 | 39 | 28 | 39 |

  The last two rows are far from any real market. They only show that differences between the configurations must be large before the PBO accepts an idea. The 5.1 is distorted: such trends make prices explode, and a few huge days count most. The single histories have a Sharpe ratio of about 9 on average.
- Second, made-up daily returns: 81 configurations, 1,835 days, 30 drawn, 100 runs per case. The cases are like those of D-027, but not set up in the same way, so the numbers differ. Above all "all nearly the same": here the PBO lets through 4%, in D-027 it was 17%, and 35% in a second set-up. How far the costs of the configurations differ decides that, so take the higher numbers as the known weak spot of the PBO.

| Case | PBO 0.05 or less (today's rule) | Probability of loss 0.05 or less (all 30) |
|---|---|---|
| No skill | 0% | 1% |
| No skill, half of the range loses | 0% | 3% |
| No skill, 9 in 10 lose | 0% | 3% |
| No skill, all nearly the same | 4% | 3% |
| Skill (yearly Sharpe ratio of 2.5) in the middle, less to both sides | 45% | 99% |
| The same skill (2.5) everywhere | 0% | 100% |

- Options:
  - A) Keep the rule. No luck gets through that is stopped today. But an edge that works equally well with every value will rarely pass at any realistic strength, and a FAIL because of the PBO alone doesn't say that the edge is luck.
  - B) Replace the limit on the PBO by a limit on the probability of loss, 0.05 or less over all 30 configurations. The PBO stays in the report. Such edges can pass, and the DSR still has to be met. In the second table it let through little more luck than the PBO (3% at most). What it adds to the DSR isn't known: in the first table it stopped 1 of the 126 histories that the DSR had accepted, but all of them had a real edge. Whether it stops luck that gets past the DSR wasn't measured, for the PBO neither. It is also no measure of overfitting: the paper says that a loss in the other half can have other reasons.
  - C) Only report the PBO, and leave the decision to the DSR and the other checks. The simplest, but the DSR would then be the only protection against luck.
- Decision: A for v0.1, because it is the strictest and nothing has to change, with the weakness written into the README and the release notes. D-027 stays as it is until P7.6 is decided: a study that looks for a better second check than the PBO. B is a first candidate there, not a finished answer. Before any change, its limit must be fixed and somebody else must try to trick it: these tables are a first look by the one who proposes it, not a proof.
- Consequences: B and C loosen the verdict, so only the human can choose them (Rules I7, §9), and D-005 and D-027 would have to change with them. The first verdict on real data stays FAIL under each option, because its DSR was 0.000027.

## D-031: Three answers: PASS, NOT PROVEN, FAIL
- Status: Accepted (human, 2026-12-24; the case of two missed limits on 2026-12-25)
- Date: 2026-12-24
- Task: P7.8
- Context: Until now everything that wasn't a PASS was a FAIL. So an idea that lost money, one whose costs were wrong and one that earned money but may have been lucky all got the same word. In P7.5 even a strong planted edge got FAIL, only because of the PBO.
- Decision:
  - **PASS** keeps exactly the conditions it had.
  - **NOT PROVEN**: no PASS, but the joined test days earned money after real costs, the bias gates passed, at most 5% of the trades are flagged, nothing went wrong, and only the DSR or the PBO missed its limit.
  - **FAIL**: everything else.
  - The report says in one plain sentence which check decided. Made-up data still never gives a PASS (Rule I2).
- "Only the DSR or the PBO" includes both: if both miss their limit and all the rest is met, the answer is NOT PROVEN. The code read it that way from the start, and the human confirmed it on 2026-12-25. A score that can't be calculated is a problem, so FAIL. Made-up data that meets every check is a FAIL, because then nothing missed its limit.
- Consequences: This replaces the sentence "anything else is FAIL" in D-005. The limits of D-005 stay. No threshold changes, and nothing passes that didn't pass before. NOT PROVEN is no weaker kind of PASS and no reason to trade: luck gets it as well, and nobody may call it anything else in a report, the README or a tool text. Old reports stay as they are. By this rule the first verdict on real data would still be a FAIL, because its test days lost money.

## D-032: No second check is good enough yet; the PBO stays for now
- Status: Accepted (human, 2026-12-25): A, with D-027 unchanged
- Date: 2026-12-24
- Task: P7.6
- Context: D-030 left the rule as it is until a study had looked for a better second check. The study is in `docs/spec/second-check.md`: its design was committed before any result, and a subagent who had written none of it then tried to trick the leading candidate.
- Result: **none of the four candidates is good enough.**
  - **PBO** (today's rule): of the luck that gets past the DSR it accepts about 1 in 9 if the variants are closely related, 0.8% if loosely, and 81% to 100% if a range is padded with hopeless values or its variants differ only in costs. Of real edges that work with every value it accepts 1% to 3%. The 0% that D-027 measured for hopeless values was over all histories, not over those that get past the DSR.
  - **Probability of loss** (D-030, option B): for closely related variants it accepts everything that the DSR accepts, real or not.
  - **DSR alone:** single lucky results get past it in 1 of 4 million to 1 of 50 million cases. But a million hidden ideas do in 20%, and a strategy that loses everything every 5 years in 38%.
  - **Mix** (the average of the 30 random configurations must pass a stricter DSR): leads. At most 0.2% of that luck gets past it, and 51% to 100% of the edges that work with every value. But it accepts 97% to 99% of the strategies with a big loss that hasn't happened yet, and rejects most closely related edges that only work in the middle of their range.
- What this result depends on: "at most 1%" can be read in two ways. Counted after the DSR, as above, the mix leads (it meets 7 of 9 cases without skill and 3 of 8 with skill; the PBO 1 and 2). Counted together with the DSR, the probability of loss and the DSR alone lead (7 of 9 and 6 of 8), because the DSR does the work and they accept what is left. Nobody is good enough either way. In the first reading that was certain beforehand: a big loss that hasn't happened yet looks exactly like skill (second-check.md §1). Without those two cases the mix still misses the 80% for real edges.
- The attempt to trick it: a rule read off the tested days, a table of 300 cells written in our language, gets past the DSR and the mix in all 200 histories, without any skill. With a range shaped for it, it gets past the DSR and **today's PBO rule** in 98%; without that, in 22%. The trial count doesn't see it, because looking at prices is no run. In simulation only: the bias gates and the cost stress weren't run.
- Options:
  - A) Keep the DSR and the PBO for now, say openly what they can't see (README, verdict-rule.md §4), and put the work into days that nobody has seen: the holdout vault (L.1) and the forward test (L.2). Then decide whether a PASS should need them.
  - B) Replace the PBO by the mix. Less plain luck and far more real edges would get through. But strategies with a hidden big loss would, too: the PBO stops about 97% of them, the mix 1% to 3%. And so would most attacks by somebody who doesn't shape the range: the table with 144 cells gets past the DSR and the PBO in 8%, past the DSR and the mix in 87%; 200 hidden ideas traded together in 9% and 99.5%; and whoever improves an idea step by step gets past the mix half of the time after 149 honest verdicts, while the PBO refuses variants that are all the same. That loosens the verdict (Rule I7).
  - C) Require both, the PBO and the mix. The strictest, but hardly any real edge would pass, and the table read off the tested days still would.
  - D) The DSR alone (D-030, option C). The simplest. Nothing would be left against luck that gets past the DSR.
- Decision: A. The DSR and the PBO stay, and D-027 stays as it is. But the work goes into a research mode first (P7.9, D-033): ideas are improved freely on practice days, and judged on other days, in exams that are counted. The holdout vault (L.1) and the forward test (L.2) stay `After go`, because no idea is ready for them.
- Why A was proposed: The mix is better against plain luck and keeps more real edges, but the PBO still stops most attacks by somebody who doesn't know how to shape a range. Against somebody who does, neither helps, and no check of the daily results alone can tell a fitted idea from a real one.
- Consequences: Under A no check of a verdict changes, and D-005, D-027 and D-030 stay. A PASS remains rare for ideas that work with every value; they get NOT PROVEN (D-031). B, C and D would change the rule, so only the human can choose them.

## D-033: Practice days and exam days
- Status: Accepted (human, 2026-12-25)
- Date: 2026-12-25
- Task: P7.9
- Context: P7.6 showed that a rule read off the tested days can get past every check of the daily results, without any skill (D-032). Until now every backtest, hyperopt and verdict could use all days up to the holdout. So whoever improved an idea used up the same days that judged it.
- Decision: the days of the snapshots are split by date, for all ideas and all coins:
  - **Practice days** end on 2023-12-31. Ideas may be improved on them as often as one likes. A result from them alone is never a PASS.
  - **Exam days** are 2024-01-01 to 2025-12-31. Only a full verdict that is asked for as an exam may use them, and every exam is counted.
  - The **holdout** stays as it is: from 2026-01-01 on, closed (D-011).
- Consequences:
  - The dates are fixed for everybody. Moving them later would be another way to choose the days that judge an idea, so it needs a new decision by the human, as for the holdout (D-011).
  - **WIF and AERGO have no practice days.** They were listed on 2024-01-18 and 2024-09-10. An idea for them can only be practised on the other coins.
  - **The exam days aren't fresh.** The first verdict on real data (2026-12-24, verdict-rule.md §4) already used them once, so it counts as exam number 1.
  - Practice still counts as trials (D-024): every run is in the registry and raises the bar of the DSR.
  - Whoever has seen prices of 2024 and 2025 elsewhere has seen the exam days. No date can prevent that.
  - Which rule decides an exam is open: P7.10 studies it, and the human decides. Until then no full verdict is final.
  - The tools enforce this from P7.9 on, not before.

## D-034: No exam rule is good enough yet; full verdicts stay "not final"
- Status: Accepted (human, 2026-12-25)
- Date: 2026-12-25
- Task: P7.10
- Context: Which rule on the exam days alone tells skill from luck, if each new exam raises the bar? The study compared three (docs/spec/exam-rule.md): a one-sided 5% test divided by the exam number ("divided"), 5% / (k × (k + 1)) ("spent"), and our DSR formula with the number of exams ("deflated"). The design was committed before any result. None is good enough. "Spent" leads: it alone keeps luck below 5% over 20 exams with normal days. But with fat tails or few trading days it is 7%, and with days that depend on each other 24%. And an idea with a true Sharpe ratio of 2 passes exam number 2 in only 67% of the cases, and number 10 in 31%. Then a fresh subagent beat it: ideas without skill that make about 5 trades in two years pass exam number 2 in 25% of the cases instead of 0.83%. The table that beat every check in P7.6 fails if it is fitted on the practice days only.
- **What no study can change:** on 731 days no rule meets both criteria. If 80% of the ideas with a true ratio of 2 are to pass at each of ten exams, luck passes at least one of the ten in 21%. So the human has to choose what gives:
  1. Good ideas fail more often: with "spent", one in three at exam number 2, and two in three at number 10
  2. Few exams: at most two in all, for all ideas together, each with a limit of 2.5% instead of "spent". Then a true ratio of 2 passes in 81%. The first verdict already took one of the two
  3. More days: with "spent", about 3 years for exam number 2 and 5 years for number 10. The days after 2025 are the holdout (D-011, D-033), so this means using a part of it, or waiting: five years are over at the end of 2028. A forward test (L.2) gives new days too
- Options:
  - A) Accept no rule now. Every full verdict stays marked "not final". The human first chooses between 1, 2 and 3. Then a second study with criteria that fit this choice tests a repaired rule: "spent", a minimum number of trades, a count of the loss that the stop allows, and a comparison with holding the coins. Its design is committed first too
  - B) Accept "spent" as one more condition of a full verdict, next to all present ones. That is stricter than today. But the verdict must still be "not final": over 20 exams luck gets past "spent" in more than 5% of the cases in 5 of the 7 cases we tried, and few trades and a hidden loss get past it easily
  - C) Accept "divided" as one more condition. It keeps more good ideas (81% at exam number 2), but it misses the limit for luck in all 7 cases: over 20 exams at least 11% of the people without any skill pass one, and 17% with normal days. Few trades and a hidden loss get past it as well, so the verdict must still be "not final"
  - D) No rule on the exam days, ever. Only the holdout and the forward test (L.1, L.2) would make a verdict final
- Decision: A, and of the three ways to give something up number 3, more days:
  - No exam rule now. Every full verdict stays "not final", and **no exam is taken**.
  - An exam can only be a filter: it may turn an idea down, but it can't confirm one. Only days that nobody has seen can make a result final, and that takes the forward test (L.2).
  - No new study of rules until an idea has earned money in practice after real costs.
  - L.1 and L.2 stay "After go" until the human moves them.
- Why A: each exam raises the bar for all later ideas, and shows more of the exam days. So it is better to have the rule first. Practice stays free meanwhile
- Consequences: the verdict rule, its limits and "not final" stay as they are (D-005, D-027, D-033). The MCP server tells the agents that no exam is taken for now. The second study of option A waits for an idea that is worth it

## D-035: A local app, with starlette and uvicorn as our own packages
- Status: Accepted (human, 2026-12-25). D-043 (Proposed) changes one line of it: the app may start a practice backtest
- Date: 2026-12-25
- Task: P10.1 to P10.4
- Context: So far only an AI agent can use Valain. The human has no screen to watch the market on, and no place to write an idea down before it is tested.
- Decision: a small app that runs only on the user's own PC, in `src/valain/app/`.
  - `starlette` and `uvicorn` become our own dependencies, in the versions that `uv.lock` already had because the `mcp` package needs them. Nothing else is added.
  - The app may ask Binance for public market data, without a key.
- Consequences:
  - The app can't start a backtest, a hyperopt, a verdict or an exam. It can only save an idea. Runs still go through the MCP server, so they are counted as before (Rule I1).
  - No layer imports the app, and the app imports no layer that runs or judges anything.
  - Live prices never become test data. The app doesn't save them; only a saved idea holds one price.
  - It has no place for an API key, an order or a signal (Rule S1).

## D-036: The held-back days end on 2026-12-31
- Status: Accepted (human, 2026-12-25)
- Date: 2026-12-25
- Task: none yet; the forward test (L.2) needs it
- Context: D-011 holds back all days from 2026-01-01 on, without an end. So every new day would be held back too, and a forward test (L.2) could never start.
- Decision: the holdout is 2026-01-01 to 2026-12-31. Days from 2027-01-01 on are for watching live and for forward tests.
- Consequences:
  - **This is a decision only: no code has changed.** `HOLDOUT_START` still refuses every day from 2026-01-01 on, also those of 2027. That is on the safe side. The end date comes into the code with the forward test (L.2).
  - Whoever watches the live market before 2027 sees held-back days, a few minutes or hours at a time. Valain can't tell what somebody has seen. An idea that comes from watching those days isn't fresh for the holdout.
  - The start of the holdout and the exam days stay as they are (D-011, D-033).

## D-037: Runs move out of the MCP server into a program of their own
- Status: Accepted (human, 2026-12-25)
- Date: 2026-12-25
- Task: P10.5 to P10.7
- Context: A backtest, a hyperopt or a verdict ran inside the MCP server. So closing the agent's session stopped a verdict of two hours, and nobody could see how far it was except by asking the agent.
- Decision: runs move into a program of their own, in `src/valain/jobs/`. No new package.
  - The MCP server writes a job into `build/jobs/` and starts the runner. The runner needs neither the server nor the agent, and writes each step into a file. One run at a time, as before.
  - The app shows these files. It can stop a run, and it can set the most tries that an idea may use. It still can't start a run (D-035).
- Consequences:
  - All runs are in the registry as before, in the same format (Rule I1). A run that was stopped or died keeps its tries.
  - The files in `build/jobs/` may be deleted. Then the steps are gone, but no try is.
  - An exam leaves no dates, values or results in its steps, only its number and the window it is at (D-034).
  - The most tries of an idea, the budget and the loss limit are for the human. None of them changes a result or a check.

## D-038: Account survival: 180 days, from the highest balance; the Reality Check study waits
- Status: Accepted (human, 2026-12-26)
- Date: 2026-12-26
- Task: P9.6, P10.12, P10.13, P9.7
- Context: [plan-from-video.md](plan-from-video.md) takes four ideas from a video about backtesting. Its numbers depend on two choices. They are made here before any real result is shown, so that nobody picks the value that looks best.
- Decision: the human accepts the plan, and these three answers:
  1. **How long is each start watched?** 180 days. With 365, BTC would give only 26 starts instead of 32.
  2. **Is the limit counted from the highest balance or from the start?** From the highest balance of that account so far, in percent.
  3. **Does the Reality Check study (P7.11) wait?** Yes, as D-034 says: until an idea has earned money in practice after real costs.
- Consequences:
  - All four parts are for information only. No check, limit or answer of a verdict changes (Rule I7).
  - They come from saved results. No new run, so the trial count stays the same (Rule I1).
  - Nothing new is worked out or shown for an exam.
  - Another length or another way to count the limit needs a new entry here.

## D-039: The research loop: Claude drafts ideas, Valain judges them, and one test says if that beats chance
- Status: Accepted (human, 2026-12-28)
- Date: 2026-12-28
- Task: P7.12, P10.15 to P10.17
- Context: [plan-research-loop.md](plan-research-loop.md) asks the human five questions. An answer that is given after a result was seen is worth less, so this entry says what was known at each one.
- Decision: the human accepts the plan and its five answers.

| # | Question | Answer | Accepted |
|---|---|---|---|
| 1 | How large is a round? | Up to 3 ideas, one backtest each, at most one verdict. Backtests always on BTC, SOL and SXP, 2021-01-01 to 2023-12-31 | Before round 1 |
| 2 | The first ceiling for all tries? | 8,300, and then a review | Before round 1 |
| 3 | Does the server refuse every exam while D-034 stands? | Yes | After the three backtests of round 1 were known, while its verdict was running |
| 4 | When does the forward test (L.2) begin to be built? | When the first idea earned money in a practice verdict | As 3 |
| 5 | When does the loop stop for good? | If Claude's ideas miss the table in section 4 of the plan, or after 10 rounds without an idea that earned money in a verdict | As 3 |

- Two changes to the plan, accepted together with 3 to 5 ([research-loop-rest.md](research-loop-rest.md)):
  - Rounds 2 to 10 are one batch of 27 ideas, all written down before any of them runs. The human doesn't read in between, so no lesson is used.
  - They get no verdict. P7.12 needs only their backtests: 57 tries with the random ones, not about 12,000.
- Consequences:
  - P7.12 can say whether Claude's ideas beat chance. It can't say whether Claude learns from round to round.
  - The 27 ideas were written after all of round 1 was known, its verdict too.
  - Git can't prove what was known when. The plan and this entry were first committed after round 1; the times come from the human's messages and the times of the jobs.
  - The second half of answer 5 can't stop the loop any more: rounds 2 to 10 get no verdict, and an idea has already earned money in one. Only the comparison in P7.12 can.
  - In that verdict slow_breakout earned money after real costs, but missed the DSR and the PBO. So the trigger of answer 4 is met. L.2 still stays `After go` until the human says so, because it also changes the rule for the held-back days (D-036).
  - No check, limit or cost of a verdict changes (Rule I7), and no exam is taken (D-034).

## D-040: Claude's 30 ideas are compared with 90 random texts, not 30
- Status: Accepted (human, 2026-12-28)
- Date: 2026-12-28
- Task: P7.12
- Context: with 30 random texts the check would often miss a real advantage. By luck alone about a third of the random texts earn on made-up coins. If 60% of Claude's ideas earn in truth, against 33% of the random ones, the check notices it in 56% of the cases with 30 random texts, and in 76% with 90. More ideas by Claude would help more, but they would have to be written now, after the design was known.
- **What was known:** only the results of ideas 1 to 3 and the verdict of round 1. No backtest of ideas 4 to 30 and none of a random text had run: `list_jobs` showed jobs 1 to 4 and nothing else.
- Decision: random texts 31 to 90 are added before the first run. The commit with this entry is pushed before it, and the runs start from the branch `task/P7.12-result`, without a merge in between.
  - Texts 1 to 30 stay exactly as they are. The others come from the same program and the same seed. Text i takes frame ((i - 1) mod 30) + 1, and no two texts enter by the same conditions.
  - The measure stays: above 0 after real costs with 30 trades or more, and Fisher's exact test, one-sided, at 5%. It is now for 30 against 90, so its table is new. The table in chance-check.md replaces the one in section 4 of the plan, which D-039, answer 5, names.
  - Everything else in [chance-check.md](spec/chance-check.md) stays: coins, days, money, the order, and what a failed run means.
- Consequences:
  - It takes 117 tries and not 57. The registry goes from 2,840 to about 2,957, far below the ceiling of 8,300. Every try makes later verdicts a little stricter.
  - Claude begins with 2 of 3 ideas that earned. With 90 random texts that head start weighs more, in Claude's favour: if in truth both sides are equally good, a false "reached" goes from 5% to 11% of the cases if 10% earn, from 5% to 8% if 20% do, from 4% to 5% if a third do, and it is higher still below 10%. So the comparison without ideas 1 to 3 is written down too. It takes the random texts with the same frames, now 81, and it still decides nothing.
  - Three random texts share each frame, and all 120 trade the same coins on the same days. So 90 tell a little less than 90 separate ones would.
  - "Not reached" still stops the loop for good (D-039, answer 5). No check, limit or cost of a verdict changes (Rule I7).

## D-041: The Backtest, Research and Ideas pages are redesigned
- Status: Accepted (human, 2026-12-28). On 2026-12-30 the human allowed one more place for 3D: the last 24 hours on the Market briefing (P10.34, see D-045)
- Date: 2026-12-28
- Task: P10.18 to P10.24
- Context: the pages were built for a few runs. The record now holds 121 runs: the Research page is 21,569 pixels tall, and the only verdict is missing from the list of the Backtest page. A prototype with made-up data shows another way. [plan-redesign.md](plan-redesign.md) says what of it is taken over, what isn't, and why.
- Decision: the human accepts the plan and its six answers.

| # | Question | Answer |
|---|---|---|
| 1 | Settings in 3D now? | Yes (P10.23), but only where every height is the saved result of one try |
| 2 | The table of building blocks on the Ideas page now? | Later (P10.24), with 10 saved ideas that have runs |
| 3 | "What nobody tried" and results by weekday? | Left out: they invite rules that are read off days one has already seen |
| 4 | A layout for phones? | Left out: the app answers only this PC (D-035). Narrow windows still work |
| 5 | The page bar at the top, as in the prototype? | It stays at the right |
| 6 | May the app read the report of a practice verdict? | Yes, read only, and only if it says `practice: true` and `exam: null` |

- Consequences:
  - Only `src/valain/app/`, `tests/` and `docs/` change. No check, limit or cost of a verdict changes (Rule I7), no run is started and no try is added (Rule I1).
  - The trades of a verdict on made-up data aren't shown, because its report doesn't say `practice`. Those of a backtest are.
  - Nothing of an exam is shown but its number and its window, as before (D-034).

## D-042: The movements of the prototype come back
- Status: Accepted (human, 2026-12-28)
- Date: 2026-12-28
- Task: P10.25
- Context: plan-redesign.md left most movements out and said so only in its text, not among the six questions of D-041. The human missed them, and also 3D (which only 1 of 31 strategies has), playing a run again, and seeing a run live.
- Decision: the movements come back. "Watch it run again" plays the account day by day. Research shows the way to 3D from every strategy, and Backtest says whether a run goes on now.
- Consequences:
  - The answer and all figures are there at once. Movement only covers them for a moment, and nothing moves if the system asks for less motion.
  - 3D is still offered only where every height is the saved result of one try (D-041, answer 1).
  - The app still can't start a run (D-035). A live run is one that the agent started.

## D-043: The app may start a practice backtest, and Claude Code for a chat
- Status: Proposed
- Date: 2026-12-29
- Task: P10.26 to P10.28
- Context: The app shows runs, but only an agent in a terminal can start one, and Claude Code lives outside the app. The human's plan "Claude Code and the Run button in Valain" (2026-12-29) puts both into the app, and names four questions that only the human can answer. The code follows the plan's advice on them. Merging it is the answer yes; each part can be left out by itself.

| # | Question | Built as | If no |
|---|---|---|---|
| 1 | May the app start backtests on practice days? This changes D-035 | Yes. Only this kind, only by a press on Run, and only through the gate, which the agent's runs go through too | Take out `/api/run`; the page still shows rules |
| 2 | May the app start Claude Code on this PC? | Yes, but only after the lock test has passed on this PC with this version of Claude Code | Take out `src/valain/agent/` and the chat panel |
| 3 | May an agent in a terminal still start runs? | Yes, as before | Its three `start_` tools would go |
| 4 | Should the button also start a search for values and a verdict? | Not yet. To be looked at again once the Rules page has been used | Nothing to change |

- Decision:
  - One gate for every run, `src/valain/gate/`, with the code that was in the MCP server. Whoever asks gets the same checks, so the same rules give the same job.
  - The Run button names a place where rules are (an example, an earlier run, a draft) and the fingerprint of what the page showed. It can't send rules of its own. If the rules changed since, nothing starts and the page shows the new ones.
  - An agent hands rules in as a draft, a file in `build/drafts/` that is never changed. The page says them in plain words, written from the code itself and not by the agent. What the agent added by itself is marked.
  - Claude Code in the app has only Valain's tools, and of those only the ones that read, check rules and hand a draft in. It has no files, no terminal, no web, and no tool that starts a run or takes an exam. `src/valain/agent/` is the only place that starts it.
  - The human signs in to Claude Code themselves. Valain never asks for the login, never sees it and stores nothing of it.
- Consequences:
  - Exam days, held-back days, orders and keys: nothing changes (D-033, D-034, D-036, Rule S1). The app refuses them in the same place as the MCP server.
  - A run from the app is a try like any other (Rule I1), and the limits of the human hold for it.
  - No new package. The format of the registry and the strategy language stay as they are.
  - Valain works without Claude: the Run button needs no agent, and no Claude Code needs to be there.
  - With an account of Claude, what is typed into the chat, the ideas and the results that Claude reads go to Anthropic, as they do from a terminal. Without the chat the app sends nothing of that anywhere; it only asks Binance for public prices, as before (D-035).

## D-044: Monte Carlo on the Backtest page, for information only
- Status: Proposed
- Date: 2026-12-30
- Task: P10.29
- Context: The human drew a screen "How bad could it get? (Monte Carlo)" and asked for it, if it suits Valain. It does as a question about the person: how deep a fall must you be ready for? It would not as a question about the strategy: mixing the days of a lucky backtest gives 500 lucky accounts. D-043 belongs to P10.26.
- Decision: the first half of the drawing is built, as a part of "Could you live with it?".

| # | In the drawing | Built as | Why |
|---|---|---|---|
| 1 | A page of its own | A part of "Could you live with it?" | It is the same question, with the same limit and budget |
| 2 | "During a forward test": is a paper account still normal? | Not built | It needs the forward-test registry (L.2), which waits for the go in V.8 |
| 3 | Pieces of 10 days, 500 accounts, "Watch it one by one", "Mix again" | As drawn | Another length gives nearly the same (practice.md §5) |
| 4 | The first and the last days of the run come up less often | Every day has the same chance | A bad start or end would have counted too little |

- Consequences:
  - No check, limit or answer of a verdict changes (Rule I7). No run is started and no try is counted (Rule I1). Nothing is saved, and nothing is worked out for an exam.
  - The page never says how many of the accounts earned money, because that would read like a chance to win (Rule S3).
  - Another length of the pieces, or a use of these numbers in a verdict, needs a new entry here.

## D-045: The market briefing is the first page, and it uses no hour from before 2027
- Status: Proposed
- Date: 2026-12-30
- Task: P10.30 to P10.33, P10.8, P10.9
- Context: The human's plan "Market briefing in Valain" (2026-12-30) puts one page in front of the app. It answers five questions about a coin, and each answer can become an idea. The human asked to review it, to make it fit Valain, and to build it. The plan names four questions that only the human can answer. The code follows the plan's advice on them, as in D-043. Merging it is the answer yes.

| # | Question of the plan | Built as |
|---|---|---|
| 1 | May the app start practice backtests? | Not part of this. It is D-043, in the pull request of P10.26 |
| 2 | A page of its own, or on top of Live market? | A page of its own at `/`, the first one. Live market moved to `/live` |
| 3 | May Valain download open interest, and buyers minus sellers? | Yes, but not built here. P10.8 is free, and P10.32 is new. Both wait for the forward test (L.7, L.8), which changes the same module now. Only the human runs a download (Rule D2) |
| 4 | May both become inputs in the rule language? | Open. The human decides after P10.8 and P10.32, when it is known how good the data is |

- What the plan didn't see, and how it was changed:
  - **"To see 28 days" would show held-back days.** On 2026-12-30 the last 28 days are all in the holdout (D-011, D-036), and until 2027-01-29 some of them are. D-036 accepts a few minutes or hours of watching live, not weeks. So questions 1 to 3 use no hour from before 2027-01-01, and the server refuses to ask for one. **They have no answer until 2027-01-29**, and the page says why. Questions 4 and 5 work at once.
  - **Question 2 is measured in another way than in the drawing "Market state".** Its exponential average of 240 hours needs 1,200 hours of warm-up in our language, and the volume of one hour against its day says mostly what time it is. Now the last 24 hours stand against the last 28 days, for all questions that have room for it.
  - **"Many sell orders wait 1% above" can't be known for BTC.** Binance tells the 1,000 nearest prices, about 0.3% for BTC. The page says how far it sees.
  - The text that a button hands over always holds what its rule says, because both are worked out from the same definition (docs/spec/briefing.md).
- **Redesigned the same day (P10.34).** The human found the page hard to use and dull. The five questions, their arithmetic, their days and their limits stay. New: a short answer for each question, pictures in two groups, play, and the last 24 hours in 3D. Two things differ from the plan: questions 4 and 5 have a link to the Live market page in place of a button that is always off, and "buyers minus sellers" is drawn hour by hour against the price, not added up as a second line. **3D here is the human's decision (2026-12-30).** D-041 and D-042 allowed it only where every height is the saved result of one try. The human was asked and said yes for this page: every height is what was traded in five minutes, nothing is smoothed, and it is no result. For results the rule stays as it was.
- Not built: ideas A and B were not run. Each is a try that counts (Rule I1), and the plan leaves the button to the human. Idea B needs a repair first: `funding_rate < 2 * usual` turns around when the usual rate is below 0, and then it refuses hours in which nobody is crowded. `funding_rate < max(2 * usual, 0.0001)` doesn't.
- Consequences:
  - The app may ask Binance two more questions: 1-hour candles and settled funding rates, both only from 2027-01-01 on. Without a key, and nothing is saved (D-035).
  - Whoever wants the first three answers before 2027-01-29 has to open held-back days to watching. That is a new decision (D-011, D-036), and one date in the code (`FRESH`, in `market.py` and in `briefing.mjs`), with the sentence that names it.
  - No check, limit or cost of a verdict changes (Rule I7), and no run is started.

## D-046: The forward test is built now, and what a real one needs to pass
- Status: Accepted (human, 2026-12-30)
- Date: 2026-12-30
- Task: L.2, L.6 to L.10
- Context: D-034 says that only days nobody has seen can make a result final. D-039, answer 4, lets the forward test begin once an idea has earned money in a practice verdict, and slow_breakout has. The human's plan "Forward test plan (L.2)" (2026-12-30) asks five questions. The human said yes to all five.

| # | Question | Answer |
|---|---|---|
| 1 | Build L.2 now, before the review in March (V.8)? | Yes. Days that pass without a lock are lost for a test |
| 2 | Replay the days afterwards, with no bot running? | Yes. It uses the engine and the costs that are there |
| 3 | slow_breakout for a rehearsal of 30 days that can't PASS? | Yes. It tests the machine and keeps both real places free |
| 4 | At most two real tests that start in 2027, 12 months each, with 2.5% luck allowed for each? | Yes. Two keep the chance of any lucky PASS at 5% or less. The study (L.6) may still change the mark, and then the human decides again |
| 5 | Put the fingerprint of each lock on GitHub? | Yes. The human does it. It proves the date and shows nothing of the rules |

- Added when the plan was checked against the rules of this project:
  - A PASS also needs money earned after real costs and at most 5% of the trades flagged (D-021, Rule I6), and the run at double fees is written down (P5.2). The plan named only the chance of luck and the number of trades.
  - The strategy passes the bias gates and one practice backtest **before** the lock (Rule I3). Afterwards it can't: the look-ahead check needs more than 10 trades, and 30 days have about 5.
  - The replay is built before the first lock, or the locked version of Valain couldn't judge its own test.
  - The fingerprint has a random part. Without it, anybody could find the one tuned value of slow_breakout by trying 301 numbers.
  - No real test can be locked until the human has chosen the mark from the study.
- **The mark** (human, 2026-12-30, from the study of L.6): a chance of luck of at most 2.5%, at least 30 trades, and the result must also pass if one more trade had lost its full stop.
  - The plain 2.5% of answer 4 was too weak: a small target with a wide stop passes by luck in up to 97 of 100 tests.
  - No mark is good enough in every case. This one holds in 51 of 54, and the worst lets 5.8% pass. It was chosen over the stricter "1%, 30 trades, one more stop": worst 3.2%, but a true yearly Sharpe ratio of 2 passes in 30% of the tests instead of 44%.
- Consequences:
  - There is a second way to a PASS besides the verdict (CLAUDE.md §2, aim 1). The rule of the verdict doesn't change (Rule I7).
  - The end of the holdout (D-036) comes into the code. Every day of 2026 stays closed, and every tool that improves ideas still refuses 2027.
  - `data/forward/` holds prices of days that a test waits for, so Rule D2 covers it as well.
  - The exact yearly Sharpe ratio of slow_breakout in practice is 0.62. If all of that were skill, it would pass a real test in about 9% of the cases.
  - Only BTC and SOL can be in a test that starts in 2027: SXP and AERGO are delisted, and WIF has no practice days. Two coins that survived until today are no fair sample, and every report says so.
