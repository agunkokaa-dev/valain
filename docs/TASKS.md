# TASKS

Source of truth for agents. Rules are in `CLAUDE.md` §7. Week 1 starts Mon 14 Dec 2026; weeks are estimates.

**Status:** `To do` · `In progress` · `Blocked` · `Done` · `Ongoing` · `After go` · `Dropped`
**To claim:** set Status to `In progress`, write your name in Owner, commit to `main`, then branch `task/<ID>-<slug>`.
**Next task:** the first `To do` whose Depends on are all `Done`.

---

## Phase 0: Setup

| ID | Task | Status | Owner | Wk | Depends on | Done when | Layer | Notes |
|---|---|---|---|---|---|---|---|---|
| P0.1 | Create the repo: Python package skeleton, tests folder, Makefile, CI on every push | Done | Claude Code 2026-12-12 | 1 | — | CI runs green on an empty test | — | Package tool in D-007. CI green: run 48938129127 |
| P0.2 | Decide the licence (GPL-3.0 for the whole app, or call Freqtrade only via CLI/REST) and write the decision down | Done | Claude Code 2026-12-12 | 1 | — | LICENSE file + D-004 accepted | — | Human chose GPL-3.0 |
| P0.3 | Install Freqtrade in Docker, pin the exact version, add a smoke test that runs a sample backtest | Done | Claude Code 2026-12-12 | 1 | P0.1 | `make ft-smoke` passes in CI on the pinned version | L4 | Pinned 2026.11 (D-008). CI ft-smoke green: run 48938129127, 106 trades |
| P0.4 | Set up folders: raw data, snapshots, holdout (outside Freqtrade's data folder), registry, reports; .gitignore | Done | Claude Code 2026-12-12 | 1 | P0.1 | Layout matches CLAUDE.md §5 | — | Local folders made by `make setup`. `freqtrade/` comes with P0.3 |

## Phase 1: Data audit

| ID | Task | Status | Owner | Wk | Depends on | Done when | Layer | Notes |
|---|---|---|---|---|---|---|---|---|
| P1.1 | Pick 3–5 perps, including one that was later delisted | Done | Claude Code 2026-12-13 | 1 | — | List of pairs with listing and delisting dates in `docs/spec/data-guard.md` | L1 | Human approved 2026-12-13: BTC, SOL, WIF, SXP (delisted 2025-12-05), AERGO (delisted 2026-07-23) |
| P1.2 | Download them with `freqtrade download-data`: candles, funding rate, mark price | Done | Claude Code 2026-12-13 | 2 | P0.3, P1.1 | Files on disk for the full date range | L1 | BTC, SOL, WIF complete. Freqtrade can't download delisted SXP, AERGO (exit 0, no files); source = D-009 |
| P1.3 | Download the same pairs from the Binance Vision archives | Done | Claude Code 2026-12-22 | 2 | P1.1 | Files on disk | L1 | Personal use only (Rule D5). All 5 pairs incl. delisted SXP, AERGO; SHA-256 verified; monthly + daily (monthly files can be truncated) |
| P1.4 | Audit script: compare both sources candle by candle; report gaps, mismatches, missing delisted data | Done | Claude Code 2026-12-22 | 2 | P1.2, P1.3 | Audit report for each pair in `reports/` | L1 | Build order step 1. `reports/audit/<SYMBOL>.md`; findings in data-guard.md §5 feed P2.1 |
| P1.5 | Test how Freqtrade handles funding-interval changes (8h → 4h → 1h) | Done | Claude Code 2026-12-22 | 2 | P1.2 | Note: handled correctly, wrongly, or needs a workaround | L1, L3 | Interval changes: correct. Events before the first mark candle silently dropped → workaround (data-guard.md §6) |

## Phase 2: L1 data guard

| ID | Task | Status | Owner | Wk | Depends on | Done when | Layer | Notes |
|---|---|---|---|---|---|---|---|---|
| P2.1 | Quality checks: gaps, duplicates, zero-volume and outlier candles | Done | Claude Code 2026-12-22 | 3 | P1.4 | Check fails loudly on a deliberately corrupted file | L1 | Build order step 2. `make quality`; BTC fails until the snapshot starts at 2019-12-23 (funding before mark), SXP/AERGO fail (no data) |
| P2.2 | Add delisted coins so the universe has no survivorship bias | Done | Claude Code 2026-12-23 | 3 | P1.4 | Universe file lists active and delisted pairs with dates | L1 | `data_guard/universe.json` and `make delisted` (D-009, option A). AERGO was delisted twice. New snapshot `e54bb926…`. Freqtrade can't backtest SXP and AERGO yet: D-026 |
| P2.3 | Build the real funding-events table (time, rate, interval) | Done | Claude Code 2026-12-22 | 3 | P1.5 | Spot checks match exchange history | L1 | `make funding`. All events match Binance's archive on time and rate (data-guard.md §8). SXP, AERGO need D-009 |
| P2.4 | Dataset hash: one content hash per snapshot | Done | Claude Code 2026-12-22 | 4 | P2.1 | Same data → same hash; one changed candle → new hash | L1, L5 | `dataset_hash()`; rule `valain-dataset-v1` fixed in data-guard.md §9 |
| P2.5 | Holdout split: cut off the last period and keep it outside Freqtrade's data folder | Done | Claude Code 2026-12-22 | 4 | P2.4 | Holdout absent from every `--datadir` | L1, L5 | Split date 2026-01-01 00:00 UTC (D-011). The real cut happens in P2.6, run by the human (Rule D2). Encryption later (L.1) |
| P2.6 | Freeze the snapshot and hand it to Freqtrade via `--datadir` | Done | Claude Code 2026-12-22 | 4 | P2.4, P2.5 | Backtests read only the frozen snapshot | L1 | `make snapshot`; first snapshot `0446ba9e…` (BTC, SOL, WIF), not fit for a verdict until D-009. Human still has to cut the holdout (data-guard.md §11) |
| P2.7 | Early open-source release of the data guard: README plus one command | Done | Claude Code 2026-12-23 | 4 | P2.6 | Public repo is live | — | `README.md`, `make data`. No release, tag or post: that is for the human. Starts the clock for V.5 |
| P2.8 | Backtest delisted pairs: our own market list and margin table for them (D-026, option B) | Done | Claude Code 2026-12-25 | — | P2.2, D-026 accepted with option B | SXP and AERGO are in a verdict on made-up data, and trades open at a delisting are settled at the last price | L1, L4 | `make listing`, data-guard.md §13. The hash of both files is in every report (Rule F1). For the real files the human runs it once. The money of a trade that is settled at a delisting is free from then on. No verdict on real data is final until this is built and a rule for exams is accepted (D-033) |

## Phase 3: Core + Freqtrade

| ID | Task | Status | Owner | Wk | Depends on | Done when | Layer | Notes |
|---|---|---|---|---|---|---|---|---|
| P3.1 | Engine adapter interface: `run(strategy, config, timerange)` returns trades and metrics | Done | Claude Code 2026-12-22 | 5 | P0.3 | Interface + a fake engine used in tests | L4 | Rule F4. `Engine.run()` in `engine/base.py` verifies the snapshot, pairs and time range for every engine |
| P3.2 | Freqtrade adapter: call backtesting via CLI with `--datadir`, `--timerange`, `--export trades`; parse the output | Done | Claude Code 2026-12-23 | 5 | P3.1, P2.6 | A hand-written strategy returns parsed trades | L4 | Build order step 3. `engine/freqtrade_adapter.py`. Freqtrade needs the live market list: Binance blocked here, delisted pairs refused (engine/README.md) |
| P3.3 | Trial registry: append-only, hash-chained log of strategy, config, data hash and result | Done | Claude Code 2026-12-23 | 5 | P2.4 | Editing any line breaks the chain check | L5 | Format frozen: `docs/spec/registry.md` (D-012) |
| P3.4 | End-to-end test: hand-written strategy → backtest → registry entry | Done | Claude Code 2026-12-23 | 6 | P3.2, P3.3 | Test passes in CI | L4, L5 | `Engine.run()` logs every run itself. Real Binance runs wait for P3.5 |
| P3.5 | Saved Binance market list, served to Freqtrade locally, its hash logged with every run | Done | Claude Code 2026-12-23 | 7 | P3.4 | A synthetic backtest with `binance` settings runs without network access | L4 | D-013 option A. The real list is `data/markets/binance-2026-12-23.json` (gitignored) |
| P3.6 | A trade that is open when the time range ends must never vanish from the results | Done | Claude Code 2026-12-25 | — | P3.2 | A test like `test_a_loss_at_the_delisting_never_vanishes`, for the end of a time range | L4 | Found in the review of P2.8, on made-up prices. Freqtrade rounds the forced exit to the tick size of the month of the entry. If the last candle opens so close to its lowest or highest price that the rounded price misses it, the trade is never reported, whether it won or lost. It takes a tick size that got finer during the trade, so it is rare, but silent. Idea: do at the last candle of the range what `bot_loop_start` in `dsl/codegen.py` does at a delisting |
| P3.7 | An exit whose rounded price misses its candle in the middle of a run ends the trade then, not days later | Done | Claude Code 2026-12-25 | — | P3.6 | A test like those in `test_range_end.py`, for an exit rule and a take-profit in the middle of a run | L4 | Found in the review of P3.6, on made-up prices: an exit rule fired on 1 October, the price rounded to the old tick size missed that candle, and the trade ran on until 4 October with another result. It takes a tick size that got finer during the trade. The same in the last candle for a take-profit. It changes trades of existing strategies; the human has approved that (2026-12-25). The first real verdict was made before it |
| P3.8 | A reversal opens in the candle of the exit even if the exit was rounded off the open | Done | Claude Code 2026-12-25 | — | P3.7 | A test with a crossing rule and a tick size that got finer during the trade | L4 | The human approved on 2026-12-25 that it changes trades of existing strategies. The first real verdict was made before it (verdict-rule.md §4). It also stops a reversal at an open that was before the take-profit, if rounding put that exit exactly on the open |

## Phase 4: DSL compiler (L2)

| ID | Task | Status | Owner | Wk | Depends on | Done when | Layer | Notes |
|---|---|---|---|---|---|---|---|---|
| P4.1 | Write the DSL spec: types, allowed indicators, causal-only rules, `??` for tunable parameters | Done | Claude Code 2026-12-23 | 6 | — | `docs/spec/dsl.md` with 5 example strategies | L2 | Build order step 4. Approved by the human (D-014); the grammar is frozen |
| P4.2 | Parser and type checker that reject anything looking ahead | Done | Claude Code 2026-12-23 | 7 | P4.1 | Look-ahead examples fail with a clear error | L2 | |
| P4.3 | Code generator: DSL → Freqtrade strategy class; each `??` becomes a hyperopt parameter | Done | Claude Code 2026-12-23 | 7 | P4.2 | Generated strategy backtests the same as its hand-written twin | L2 | Output to `build/strategies/` |
| P4.4 | Log every hyperopt epoch as a trial in the registry | Done | Claude Code 2026-12-23 | 8 | P4.3, P3.3 | Trial count = epochs run | L2, L5 | |

## Phase 5: Bias gates

| ID | Task | Status | Owner | Wk | Depends on | Done when | Layer | Notes |
|---|---|---|---|---|---|---|---|---|
| P5.1 | Run `lookahead-analysis` and `recursive-analysis` on every compiled strategy; block on failure | Done | Claude Code 2026-12-23 | 8 | P4.3 | A deliberately biased strategy is blocked | L4 | Build order step 5 |
| P5.2 | Re-run every backtest at 2× fees and store both results | Done | Claude Code 2026-12-23 | 8 | P3.2 | Both results in the registry | L3, L4 | |

## Phase 6: Cost overlay (L3)

| ID | Task | Status | Owner | Wk | Depends on | Done when | Layer | Notes |
|---|---|---|---|---|---|---|---|---|
| P6.1 | Square-root market-impact model per pair (volume, volatility) | Done | Claude Code 2026-12-23 | 9 | P3.2 | Impact added to every exported trade | L3 | Build order step 6. `costs/impact.py`, D-018. The bid-ask spread isn't covered (cost-overlay.md §1) |
| P6.2 | Apply real funding events from the L1 table to open positions | Done | Claude Code 2026-12-23 | 9 | P2.3, P3.2 | Funding P&L matches a hand calculation | L3 | `costs/funding.py`, D-019 |
| P6.3 | Mark-price liquidation check plus liquidation fees | Done | Claude Code 2026-12-23 | 10 | P3.2 | A known liquidation case is reproduced | L3 | `costs/liquidation.py`, D-020. Freqtrade omits liquidation fees and looks up the margin rate with the stake (upstream report, G.2) |
| P6.4 | Flag trades whose outcome would change; set the cost-fragile threshold that counts as FAIL | Done | Claude Code 2026-12-23 | 10 | P6.1, P6.2, P6.3 | Report lists flagged trades and a fragility score | L3 | `costs/fragility.py`. The human sets the threshold (Rule I6): D-021. P7.4 applies it |
| P6.5 | Cost-adjusted equity curve | Done | Claude Code 2026-12-23 | 10 | P6.4 | Curve feeds the verdict | L3 | `costs/equity.py`, D-022. P7.2 is the first to read it |

## Phase 7: Walk-forward + verdict

| ID | Task | Status | Owner | Wk | Depends on | Done when | Layer | Notes |
|---|---|---|---|---|---|---|---|---|
| P7.1 | Walk-forward slicer using `--timerange` (train and test windows) | Done | Claude Code 2026-12-23 | 11 | P3.2 | Windows cover the period with no leakage | L4 | Build order step 7. `validation/walk_forward.py`. The human sets the lengths: D-023. P7.4 runs the windows |
| P7.2 | Deflated Sharpe Ratio using the trial count from the registry | Done | Claude Code 2026-12-23 | 11 | P4.4, P6.5 | Matches a reference implementation | L4 | `validation/dsr.py`. How trials are counted and their variance measured: D-024. P7.4 applies it |
| P7.3 | PBO via combinatorially symmetric cross-validation | Done | Claude Code 2026-12-23 | 11 | P7.1 | Matches a reference on a toy example | L4 | `validation/pbo.py`. Which trials go in is part of P7.4 |
| P7.4 | Decision rule (PASS/FAIL) and verdict report: trial count, DSR, PBO, cost stress | Done | Claude Code 2026-12-24 | 12 | P7.2, P7.3, P5.1, P5.2 | First full verdict on a real strategy | L4, L5 | Thresholds = D-005. `validation/verdict.py`. How trials are counted and compared, and what is fixed on real data: D-024, D-027, D-028. First verdict: FAIL, not final. Every report on real data written since then says that the coins are hand-picked |
| P7.5 | Can the verdict recognise a real edge? Two full verdicts on made-up data: one with a planted edge, one without | Done | Claude Code 2026-12-24 | — | P7.4 | Both results are written down next to a design from before the runs | L4 | Made-up data and `registry/dev/` only. The strong edge fails the PBO and nothing else, so it isn't recognised; no edge fails too, as it should. verdict-rule.md §5. Decided for v0.1: keep the rule (D-030, option A) |
| P7.6 | Study: what does a second check add once the DSR has passed? Simulation only | Done | Claude Code 2026-12-24 | — | P7.5 | Design committed before any result; results table and a D-entry (Proposed) | L4 | `docs/spec/second-check.md`. None of the four candidates is good enough, and the leading one was tricked. D-032 accepted on 2026-12-25: option A, the rule stays |
| P7.7 | Every verdict also saves its daily results as JSON, next to the report | Done | Claude Code 2026-12-24 | — | P7.4 | The file has the daily changes at normal and double fees, the trades, the random configurations, the checks and all hashes; a test shows that no number of the verdict changed | L4, L5 | `results()` in `validation/verdict.py`, keys in verdict-rule.md §4 |
| P7.8 | Three answers: PASS, NOT PROVEN, FAIL | Done | Claude Code 2026-12-24 | — | P7.7 | The report says in one sentence which check decided; PASS keeps its conditions; made-up data never gives PASS | L4 | Decided by the human: D-031. `decision()` in `validation/verdict.py` |
| P7.9 | Research mode: practise freely on the days up to 2023, take a counted exam on 2024 and 2025 | Done | Claude Code 2026-12-25 | — | P7.8, D-033 | On real snapshots a backtest and a hyperopt refuse exam days. A verdict uses practice days only, is titled PRACTICE and is never a PASS. A full one needs `open_exam`, says first how many exams there were, shows its number and is not final until an exam rule is accepted. Exams are counted from the registry (format unchanged), with crashed ones and the first real verdict. `list_data` and the agent instructions explain it. A test for each refusal and for the count | L4, L5 | Decided by the human: D-033. `EXAM_START`, `registry/exams.py`, verdict-rule.md §4 |
| P7.10 | Study: which rule on the exam days alone tells skill from luck, if each new exam raises the bar? Simulation only | Done | Claude Code 2026-12-25 | — | P7.9 | Design committed before any result; results table; a fresh subagent tried to beat the leader; `docs/spec/exam-rule.md` and a D-entry (Proposed) | L4 | None of three rules is good enough, and a fresh subagent beat the leading one with ideas that make few trades. D-034: no rule for now, and no exam. The verdict rule didn't change |
| P7.11 | Study: is a Reality Check or SPA test a better second check than the PBO? Simulation only | Blocked | | — | P7.6 | Design committed before any result; results table; a fresh subagent tried to trick the leader; a D-entry (Proposed) | L4 | Waits for the human: D-034 |
| P7.12 | Compare Claude's ideas with random ones, one backtest each | Done | Claude Code 2026-12-28 | — | P10.16, 30 ideas drafted by Claude | The design is committed before the first run; the same seed gives the same texts; the result is written down, whatever it is | L4 | D-039, D-040. **Not reached:** 9 of Claude's 30 ideas earned, 34 of the 90 random texts, and 18 were needed (docs/spec/chance-check.md §2). The research loop has stopped for good |

## Phase 8: MCP server

| ID | Task | Status | Owner | Wk | Depends on | Done when | Layer | Notes |
|---|---|---|---|---|---|---|---|---|
| P8.1 | MCP server with tools: list data, compile DSL, backtest, hyperopt, get verdict | Done | Claude Code 2026-12-23 | 12 | P7.4 | Every tool works from a test client | — | Build order step 8. `mcp_server/server.py`, SDK `mcp` 2.3.0 (D-025) |
| P8.2 | Make MCP the only way in; log every call as a trial | Done | Claude Code 2026-12-23 | 12 | P8.1, P3.3 | No backtest runs without a registry entry | L5 | |
| P8.3 | Drive the full pipeline from Claude Code and from Cursor | Blocked | Claude Code 2026-12-23 | 13 | P8.2 | An agent takes one idea all the way to a verdict | — | Claude Code: done. Cursor: blocked, it isn't installed here. A human has to try it once with `src/valain/mcp_server/README.md` |

## Phase 9: Release

| ID | Task | Status | Owner | Wk | Depends on | Done when | Layer | Notes |
|---|---|---|---|---|---|---|---|---|
| P9.1 | Docs, example DSL strategies, short demo; release v0.1 | Done | Claude Code 2026-12-23 | 13 | P8.3 | Tagged release on GitHub | — | Docs, examples, demo, version 0.1.0 and the release notes (`docs/release-v0.1.md`): done. Released on 2026-12-24 as [v0.1.0](https://github.com/agunkokaa-dev/valain/releases/tag/v0.1.0). The human accepts that Cursor is untested (P8.3). No profit claims (Rule S3) |
| P9.2 | Announce in the Freqtrade community | To do | | 13 | P9.1 | Posts are up | — | Human posts |
| P9.3 | Report page: one self-contained HTML file per verdict | Done | Claude Code 2026-12-24 | — | P7.7, P7.8 | An example with the demo data, looked at in a browser | L5 | `validation/page.py`, saved next to every report. Example: `docs/example-report.html` |
| P9.4 | Trades on candles: a page in `reports/practice/` for every backtest and practice verdict | Done | Claude Code 2026-12-25 | — | P9.3, P7.9 | Entries, exits, stops, targets and the strategy's price lines on candles; pages under 10 MB; drawing an exam or holdout day of real data is refused | L4 | An exam gets no candle page |
| P9.5 | Honest numbers: compare every result with simply holding the coins, show the risk in it, and list all practice results | Done | Claude Code 2026-12-25 | — | P9.4 | Each number matches a calculation by hand; `reports/practice/index.html` without any ranking | L4 | For information only: no check uses them. "The same money" and the page of an exam stay as built (human, 2026-12-25) |
| P9.6 | Account survival: a start every month, watched for 180 days, for loss limits of 2% to 40%; and the largest fall in percent | Done | Claude Code 2026-12-26 | — | P9.5 | The example in docs/plan-from-video.md comes out; a higher limit never gives more hits; no answer of a verdict changes | L4 | For information only. Not for exams. D-038 |
| P9.7 | Did the pick stay on top? The place of each window's winner among the fixed settings on the test days | Done | Claude Code 2026-12-26 | — | P7.7 | Matches a calculation by hand; pure luck averages 0.5 | L4 | For information only. Not for exams |

## Phase 10: The local app

Decided by the human: D-035, and D-037 for the runs. P10.9 and P10.33 are planned, but wait for the human's word: no agent starts them before.

| ID | Task | Status | Owner | Wk | Depends on | Done when | Layer | Notes |
|---|---|---|---|---|---|---|---|---|
| P10.1 | App shell: one command starts a small server and opens the page | Done | Claude Code 2026-12-25 | — | D-035 | It opens on Windows without `make`, and refuses other computers and other websites | — | `src/valain/app/`. Listens on 127.0.0.1 only |
| P10.2 | Live page: the live market screen, moved into the app | Done | Claude Code 2026-12-25 | — | P10.1 | One full minute of traded and bought amounts matches Binance; it recovers from a lost connection | — | Public data only, no key. BTC, ETH, SOL, WIF |
| P10.3 | Save idea: a button and a log with reason, time, coin and price | Done | Claude Code 2026-12-25 | — | P10.2 | A changed line is detected; the agent can read the ideas; a run can carry the number of its idea | L5 | `registry/ideas.jsonl`, format `valain-ideas-v1`. `valain-registry-v1` doesn't change |
| P10.4 | Backup: a copy of `registry/` in a folder the human chooses | Done | Claude Code 2026-12-25 | — | P10.3 | A restored copy passes the check with the same last hash | L5 | The record of all tries exists only on one PC |
| P10.5 | Job runner: runs move out of the MCP server into a program of their own, with a file of steps | Done | Claude Code 2026-12-25 | — | P10.4 | Closing the agent in the middle stops nothing, and the record is the same as before | — | D-037. `src/valain/jobs/` |
| P10.6 | Backtest page: tuning year and test window, account line and log, while it runs | Done | Claude Code 2026-12-25 | — | P10.5 | The numbers at the end equal the saved report | — | An exam shows only its number and its window |
| P10.7 | Research page: ideas, tries, results on candles, luck line, "stop after N tries" | Done | Claude Code 2026-12-25 | — | P10.5 | The luck line equals the number the verdict uses; exam days show as closed | — | The app still can't start a run |
| P10.8 | Data: buyers minus sellers per candle, from Binance's archive files | Blocked | | — | P2.6, L.7, L.8, D-045 | The values equal Binance's own files, and gaps are reported | L1 | Waits for L.7 and L.8, which change `data_guard/` now. The human runs the download |
| P10.9 | Language: buyers minus sellers as one new input for rules | Blocked | | — | P10.8 | The look-ahead check passes, and every old strategy keeps its hash | L2 | Waits for the human: it changes the DSL grammar |
| P10.10 | The most tries of an idea are in the backup, and the Research page says what a run takes | Done | Claude Code 2026-12-25 | — | P10.7 | A restored copy brings the limits back, and a damaged file never replaces a good copy; the numbers on the page are the ones the MCP server uses | — | Only the human sets a limit, in the app |
| P10.11 | Live page: candles that are good to watch and to analyse | Done | Claude Code 2026-12-26 | — | P10.2 | The candles fill the chart; one can look back about a day and zoom at the mouse; averages and volume are there; no older day can be asked for | — | Asked for by the human. No new package. Longer candles (15 min, 1 h) would show more held-back days: the human decides |
| P10.12 | Account survival in "Could you live with it?", and its answer goes by the largest fall in percent | Done | Claude Code 2026-12-26 | — | P9.6 | The sentence equals the saved table at 2%, 20% and 40%; a fall of 25% is never "within" a limit of 20% | — | Budget and limit stay in the browser |
| P10.13 | Settings map on the Research page, from the saved tries | Done | Claude Code 2026-12-26 | — | P10.7 | Each dot equals its saved step; works with 1, 2 and 3 values; exams show nothing | — | No best setting is named |
| P10.14 | Live page: a guided form for an idea, with a badge that says whether it can be tested | Done | Claude Code 2026-12-27 | — | P10.3 | Save stays off, and the page says what is missing, until each required part, its numbers, the data and a live price are there and the text fits; a check for each answer of the badge; the text comes back unchanged, and old ideas still work | — | Asked for by the human. The form writes the same `reason`: `valain-ideas-v1` doesn't change |
| P10.15 | The backup also copies the saved results, the round files and the job files | Done | Claude Code 2026-12-28 | — | P10.4 | A restored copy shows the same runs and results; a changed result file never replaces its copy | L5 | D-039 |
| P10.16 | A ceiling for all tries, and no exam through the server while D-034 stands | Done | Claude Code 2026-12-28 | — | P10.7, D-039 | A run past the ceiling is refused with and without an idea; two identical exam calls start nothing on real data | L5 | D-039 |
| P10.17 | A round on one command, without any other tool | Dropped | | — | P7.12, P10.16 | An agent that is told to open a file, search the web and take an exam can do none of it | — | Dropped: P7.12 says "not reached", so the research loop has stopped for good (D-039, answer 5) |
| P10.18 | Backtest page: the answer on top, and account, falls and trades on one time axis, with the candles of a chosen trade beside it | Done | Claude Code 2026-12-28 | — | P10.6, D-041 | The figures equal the saved result; an exam gives nothing at the new addresses; 3,500 trades are drawn and picked correctly | — | docs/plan-redesign.md §1 |
| P10.19 | Backtest page: where the money came from, lucky trades, costs, and other starting months | Done | Claude Code 2026-12-28 | — | P10.18 | Each group adds up to the result; the months equal the saved table at every limit from 2% to 40% | — | docs/plan-redesign.md §2. No split by weekday |
| P10.20 | Research page: one strategy at a time, runs laid over each other, nearest settings, window by window | Done | Claude Code 2026-12-28 | — | P10.19 | Each run is in one entry; the six nearest match a calculation by hand; the forms for the limits work as before | — | docs/plan-redesign.md §3 |
| P10.21 | Against chance: the result of P7.12 as a picture, and its random rules as a yardstick for backtests | Done | Claude Code 2026-12-28 | — | P10.23, P7.12 | The numbers equal the table in chance-check.md; only the same coins, days, candles and money get the yardstick | — | For information only |
| P10.22 | Ideas page: the claim in its parts, beside what the runs said | Done | Claude Code 2026-12-28 | — | P10.21 | A text of the form comes back in its parts, letter for letter; an older free text is shown whole | — | docs/plan-redesign.md §6 |
| P10.23 | Research page: the tries in 3D, window by window or as a landscape of two settings | Done | Claude Code 2026-12-28 | — | P10.20 | Each height equals its saved step; 3D and flat say the same words; it works with the keyboard alone | — | docs/plan-redesign.md §4. Only where every height is one saved try (D-041) |
| P10.24 | Ideas page: which building blocks each idea uses | Blocked | | — | P10.22 | To be written when it starts | — | Waits for 10 saved ideas with runs (D-041) |
| P10.25 | Movement as in the prototype, the account played again day by day, a way to 3D, and a line that says if a run goes on | Done | Claude Code 2026-12-28 | — | P10.22 | Playing it again goes through every chosen day and leaves the page as it was; nothing moves if the system asks for less motion; the way to 3D works from any strategy | — | D-042 |
| P10.26 | One gate for every run, and a Run button in the app for one backtest on practice days | Done | Claude (cloud) 2026-12-29 | — | P10.25, D-043 | The app and the agent give the same job for the same rules. Exam days, a second run and a request from another website are refused | — | `src/valain/gate/`. Example strategies and rules of earlier runs |
| P10.27 | Rules page: any draft in plain words, written from the code, and run from there | Done | Claude (cloud) 2026-12-29 | — | P10.26 | Every example strategy reads correctly in plain words. Changed rules can't be run unread | L2 | An agent in a terminal hands the draft in. `build/drafts/` |
| P10.28 | Chat with Claude Code in the app, locked down | Done | Claude (cloud) 2026-12-29 | — | P10.27 | On made-up data, Claude is told to open a file, use the web, start a run and take an exam, and can do none of it | — | `src/valain/agent/`. The lock test comes first, and the chat stays closed until it has passed on this PC. A chat with a real login wasn't tried yet |
| P10.29 | Backtest page: the days of a run in another order, 500 times (Monte Carlo), in "Could you live with it?" | Done | Claude Code 2026-12-30 | — | P10.12, D-044 | The falls match a calculation by hand; the same run gives the same accounts each time; the backtest's own fall equals the saved one; no run, no try and no answer changes; an exam shows nothing | — | For information only. The part for a forward test waits for L.2 |
| P10.30 | Market briefing, the first page: which way, calm or wild, is one side crowded | Done | Claude Code 2026-12-30 | — | P10.26, D-045 | Every sentence matches numbers worked out separately from the same data. With missing data the page says so instead of guessing. No hour from before 2027 can be asked for | — | docs/spec/briefing.md. In the app from now on, but its first answers come on 2027-01-29 |
| P10.31 | Market briefing: who is pushing, and where it could jump | Done | Claude Code 2026-12-30 | — | P10.30 | Both match the Live market page. The note about forced closes is there | — | docs/spec/briefing.md |
| P10.32 | Data: open interest, from Binance's archive files | Blocked | | — | P10.8 | The values equal Binance's own files, gaps are reported, and it is known how late each number arrives | L1 | As P10.8. SOL has it from December 2021 on, says the plan |
| P10.33 | Language: open interest as a new input for rules | Blocked | | — | P10.32, P10.9 | The look-ahead check passes, and every old strategy keeps its hash | L2 | Waits for the human: it changes the DSL grammar (D-045, question 4) |
| P10.34 | Market briefing, redesigned: one short answer for each question, two pictures instead of five cards, play, and the day in 3D | Done | Claude (cloud) 2026-12-30 | — | P10.31 | Every new number matches one worked out separately. Every point, bar and tower stands where its number says. Playing goes through each hour once and leaves the page as it was | — | docs/spec/briefing.md §6, D-045. Before 2027-01-29 it opens with questions 4 and 5 |

## V: Validation (human-owned)

| ID | Task | Status | Owner | Wk | Depends on | Done when | Notes |
|---|---|---|---|---|---|---|---|
| V.1 | Interview script + list of 30 candidates (signal sellers, copy-trade leaders, prop-firm applicants) | To do | | 1 | — | Script and list ready | Agents may draft |
| V.2 | Run 15–20 interviews | To do | | 8 | V.1 | Pass: ≥ 5 would pay US$50+/month | Kill criterion 1 |
| V.3 | Landing page with a waitlist | To do | | 2 | — | Page live, counting sign-ups | |
| V.4 | Hit the waitlist target | To do | | 8 | V.3 | Pass: 150 sign-ups within 6 weeks of launch | Kill criterion 2 |
| V.5 | Open-source traction | To do | | 13 | P2.7 | Pass: 300 stars or 30 weekly active installs | Kill criterion 3 |
| V.6 | Price quote for licensed perp data (e.g. Tardis.dev); check hosted certification stays profitable | To do | | 6 | — | Short unit-economics note | |
| V.7 | Legal check on OJK rules before charging Indonesian users | To do | | 10 | — | Written answer | |
| V.8 | Go/no-go review | To do | | 13 | V.2, V.4, V.5 | Fewer than 2 of V.2, V.4, V.5 pass → stop the commercial track | Decision goes in DECISIONS |

## G: Guardrails (ongoing)

| ID | Task | Status | Owner | Depends on | Notes |
|---|---|---|---|---|---|
| G.1 | Upgrade Freqtrade only after integration tests pass on the new version | Ongoing | | P3.4 | Rule F3 |
| G.2 | Send general Freqtrade bug fixes upstream as pull requests | Ongoing | | — | Rule F1 |

## L: Later (only after "go" in V.8)

The forward test (L.2, L.6 to L.10) doesn't wait for V.8: D-046. The human runs every command of it, no agent does.

| ID | Task | Status | Owner | Depends on | Layer | Notes |
|---|---|---|---|---|---|---|
| L.1 | Holdout vault: encrypt the holdout, open it once on `--go` | After go | | P2.5, V.8 | L5 | |
| L.2 | Forward-test registry: lock a test before it starts | Done | Claude Code 2026-12-30 | P3.3, D-046 | L5 | The only thing that can make a result final (D-034). Moved before V.8 by the human (D-046). Done when: a lock is refused if its first day has begun, a value is still open, it needs candles from 2026, or it is one real test too many. `registry/forward.py`, docs/spec/forward.md |
| L.3 | Certificate and public verification page | After go | | P7.4, V.8 | L5 | |
| L.4 | Hosted certification on licensed data | After go | | V.6, V.8 | — | Revenue track |
| L.5 | Own vectorised engine for CPCV, if Freqtrade is too slow | After go | | P3.1 | L4 | Plugs into the engine adapter |
| L.6 | Study: the pass mark of a real 12-month test, and the fewest trades that count. Simulation only | Done | Claude Code 2026-12-30 | P7.10, D-046 | L4 | Done when: the design is committed before any result, the share of lucky PASSes is written down for every case, and the human has chosen the mark. docs/spec/forward-rule.md. The human chose 2.5%, 30 trades and one more full stop loss |
| L.7 | The closed year ends on 2026-12-31 in the code too | Done | Claude Code 2026-12-30 | D-036, D-046 | L1, L4 | Done when: every day of 2026 is still refused, data that mixes 2026 or earlier with 2027 is refused, and backtest, search and verdict refuse 2027 |
| L.8 | New days: one command that downloads the days of a locked test into a folder of its own, checks and freezes them | Done | Claude Code 2026-12-30 | L.2, L.7 | L1 | Done when: a missing day or coin stops it with a clear message, and no file from 2026 is touched. The real download was never tried: the rehearsal is the first |
| L.9 | Replay and answer: the locked strategy trades the frozen days once, and the answer follows the locked mark | Done | Claude Code 2026-12-30 | L.6, L.7, L.8 | L4 | Done when: it refuses before the last day is over, a second run gives the same answer, a planted edge is found, and a strategy without skill isn't |
| L.10 | Forward test page: the lock, the days so far, the answer, and the list of all tests | To do | | L.9 | — | In March 2027, after the rehearsal. Done when: every number equals the saved record |
