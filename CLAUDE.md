# CLAUDE.md: Integrity layer on Freqtrade

> **Every session, read in this order:** this file → `docs/TASKS.md` → the newest entry in `docs/PROGRESS.md`.
> Then work on **one task ID** from `docs/TASKS.md`. Finish every session by updating `docs/TASKS.md` and `docs/PROGRESS.md`.

---

## 1. What this project is

An open-source **integrity layer** that runs on top of **Freqtrade** on the user's own machine.
An AI agent (Claude Code, Cursor) proposes strategy ideas through an **MCP server**. Our core checks and freezes the data (L1), turns the idea into a strategy from a typed **DSL** (L2), applies **real perpetual-futures costs** (L3) and proves the strategy was researched honestly (L4 and L5): every trial counted, bias gates, walk-forward verdict, locked holdout, and later a pre-registered forward test.

**Freqtrade runs the trades. Our core sets the rules and the costs.**

- Market: **perpetual crypto futures** (USDT-margined). Isolated margin for v0.1 (D-003).
- Business: a free open-source core now; **hosted certification** later, for people who must prove a strategy to others (signal sellers, copy-trade leaders, prop-firm applicants). Paid work starts only if the validation track passes (§11).

## 2. Aims and non-aims

**Aims**
1. A strategy gets its answer, **PASS**, **NOT PROVEN** or **FAIL** (D-031), only through one auditable path: frozen data → DSL → bias gates → backtest → cost overlay → walk-forward → DSR + PBO → verdict. A **forward test** is the second path (D-046): locked before its days exist, replayed once, judged by the mark in its lock.
2. **Every trial counts.** Each backtest run and each hyperopt epoch is logged in a hash-chained registry, and that count feeds the Deflated Sharpe Ratio.
3. The AI agent **never writes Python.** It writes DSL. The compiler writes the strategy.
4. **Reuse Freqtrade**, don't rebuild it. Build only what Freqtrade lacks.
5. Keep the engine **swappable**: everything goes through the engine adapter.

**Non-aims (never build these)**
- Trading signals, trading advice, or "profitable bot" claims.
- Placing orders for users, or holding users' API keys or funds.
- A fork of Freqtrade, or patches to Freqtrade's source inside this repo.
- A new trading engine (only later, as task L.5, if needed).

## 3. Architecture: 5 layers

| Layer | What it does | Built by | Module | Tasks |
|---|---|---|---|---|
| **L1 Data** | Download (Freqtrade), audit, quality checks, delisted coins, real funding events, dataset hash, holdout split, frozen snapshot | Freqtrade + **ours** | `data_guard/` | P1.x, P2.x |
| **L2 Strategy builder** | Typed, causal-only DSL → Freqtrade strategy class; `??` → hyperopt parameter | **ours** | `dsl/` | P4.x |
| **L3 Execution & cost** | Freqtrade base costs (fees, 1-candle delay, `--timeframe-detail`) + our overlay: square-root impact, real funding, mark-price liquidation + fees, 2× fee re-run | Freqtrade + **ours** | `costs/` | P5.2, P6.x |
| **L4 Validation** | Freqtrade backtesting/hyperopt + bias gates + our walk-forward, DSR, PBO, decision rule | Freqtrade + **ours** | `engine/`, `validation/` | P3.1–P3.2, P5.1, P7.x |
| **L5 Audit integrity** | Trial registry, dataset hashes, holdout vault, forward-test registry, certificate | **ours** | `registry/` | P3.3, P4.4, P8.2, L.1–L.3 |
| Gate | The only way to a run: checks it, writes the job down and starts the runner. The MCP server and the app both go through it (D-043) | **ours** | `gate/` | P10.26 |
| Entry point | MCP server: the way in for agents | **ours** | `mcp_server/` | P8.x |
| Job runner | Runs every backtest, hyperopt and verdict in a program of its own, one at a time (D-037) | **ours** | `jobs/` | P10.5 |
| Screen | Local app: watch the market, save an idea, read its rules, start a backtest on practice days, watch it (D-035, D-043). It starts no other run | **ours** | `app/` | P10.x |
| Chat | Claude Code in the app, with Valain's tools only and none that starts a run. Closed until its lock test has passed (D-043) | **ours** | `agent/` | P10.28 |

## 4. Pipeline

```
 You, in the app / AI agent (Claude Code, Cursor), through the MCP server
        │  DSL strategy (never Python)
        ▼
 Gate ─────────── every run logged as a trial ──────►  Trial registry (L5, hash-chained)
        │                                                     ▲
        ▼                                                     │ trial count
 DSL compiler (L2) → generated Freqtrade strategy class       │
        │                                                     │
        ▼                                                     │
 Bias gates: lookahead-analysis + recursive-analysis ── FAIL → blocked
        │
        ▼
 Engine adapter ── CLI / REST ──► Freqtrade backtesting / hyperopt (pinned version)
                                        ▲                │ exported trades + epochs
          frozen snapshot (--datadir)   │                ▼
 freqtrade download-data → L1 data guard          Cost overlay (L3) + 2× fee re-run
   (raw data, user's machine)   │                        │ cost-adjusted equity
                                │                        ▼
                         holdout split ──┐        Walk-forward slices → DSR + PBO
                         (kept OUTSIDE   │               │
                          --datadir)     │               ▼
                                         │        Verdict report: PASS / NOT PROVEN / FAIL
                                         │               │
                                         └──► [later] Holdout vault, opened once on --go
                                                         ▼
                                              [later] Forward-test registry → certificate
```

## 5. Repository layout

P0.1 and P0.4 create this. Keep to it. Ask before adding a top-level folder.

```
.
├── CLAUDE.md                 # this file
├── AGENTS.md -> CLAUDE.md    # symlink, for Cursor, Codex and other agents
├── docs/
│   ├── TASKS.md              # task list, source of truth for agents
│   ├── PROGRESS.md           # session log, newest first
│   ├── DECISIONS.md          # decision records (D-001, D-002, …)
│   ├── demo.md               # one idea, from the question to the verdict
│   ├── examples/             # example strategies in the DSL
│   └── spec/                 # dsl.md, data-guard.md, cost-overlay.md, registry.md, ideas.md, verdict-rule.md, forward.md
├── src/valain/               # Python package (named in P0.1)
│   ├── data_guard/           # L1
│   ├── dsl/                  # L2: grammar, parser, type checker, codegen
│   ├── costs/                # L3: impact, funding, liquidation, fragility
│   ├── engine/               # adapter interface + freqtrade_adapter.py
│   ├── validation/           # L4: walk-forward, dsr.py, pbo.py, verdict.py
│   ├── registry/             # L5: trial registry, hashing
│   ├── gate/                 # the only way to a run (D-043)
│   ├── mcp_server/
│   ├── jobs/                 # runs every job in a program of its own (D-037)
│   ├── agent/                # starts Claude Code for the app's chat, locked in (D-043)
│   └── app/                  # local web app, for this PC only (D-035)
├── freqtrade/                # docker-compose.yml with the pinned version, config templates
├── tests/
│   ├── unit/                 # no network, no Freqtrade
│   ├── integration/          # runs the pinned Freqtrade in Docker
│   └── fixtures/             # small, committed sample data
├── build/strategies/         # GENERATED strategy files (gitignored, never hand-edited)
├── data/                     # gitignored
│   ├── raw/                  # freqtrade download-data output
│   ├── snapshots/<hash>/     # frozen snapshots, the only --datadir Freqtrade sees
│   ├── markets/              # Binance's market list and margin table: `make markets`, `make margin-tiers`, `make listing`
│   ├── forward/              # new days of forward tests, NEVER read by agents (Rule D2)
│   └── holdout/              # NEVER read by agents (see Rule D2)
├── registry/                 # gitignored: main/ and dev/ trial logs, ideas.jsonl
└── reports/                  # gitignored: audit and verdict reports
```

## 6. Hard rules

Breaking any of these is a bug, even if the tests pass.

**Freqtrade and licence**
- **F1.** Never fork Freqtrade or patch its source here. Send general bug fixes upstream as pull requests (G.2). Laying a **data file** of ours (market list, margin table) over the one in the container is allowed if its hash is in every report (D-026). Changing Freqtrade's code is not.
- **F2.** Core code talks to Freqtrade only as a **separate program** (CLI or REST) through `engine/`. `src/` must not `import freqtrade` (licence is GPL-3.0 per D-004, but Rule F4 still requires this). Generated strategy files may import Freqtrade, because they run inside it.
- **F3.** Use the Freqtrade version pinned in `freqtrade/docker-compose.yml`. Change it only after the integration tests pass on the new version (G.1), and record it in DECISIONS.
- **F4.** Nothing outside `engine/` knows Freqtrade exists. Everything else uses the adapter interface (so L.5 can replace the engine).

**Data and holdout**
- **D1.** Freqtrade reads only frozen snapshots (`--datadir data/snapshots/<hash>/`), never `data/raw/`.
- **D2.** **Never read, list, load, sample or summarise `data/holdout/` or `data/raw/`.** No code may touch `data/holdout/` except the holdout vault (L.1), which the human runs with `--go`. Until L.1 exists, only the human opens it. `data/raw/` holds the same days (D-029): only the L1 tools may touch it, and only the human runs them. The same goes for `data/forward/`, the new days of forward tests (D-046).
- **D3.** A snapshot is immutable once hashed. A changed snapshot is a new snapshot with a new hash.
- **D4.** Keep delisted pairs in the universe (no survivorship bias). Use real funding events, never a flat `futures_funding_rate` guess, for any result that feeds a verdict.
- **D5.** Binance Vision archives are downloaded by each user for personal use, never redistributed, because they are licensed non-commercial (CC BY-NC-SA 4.0). They serve the audit (P1.3) and the delisted pairs that Freqtrade can't download (P2.2, D-009). Never ship, host or redistribute that data. Hosted certification needs licensed data (V.6).

**Integrity**
- **I1.** Every backtest and every hyperopt epoch on a real snapshot is logged in `registry/main/`, failed and aborted runs included. **Never delete or rewrite registry entries.**
- **I2.** Runs on fixtures or synthetic data go to `registry/dev/`, which never feeds a verdict.
- **I3.** Every strategy that reaches the engine comes from the DSL compiler and passes the bias gates. No hand-written strategy may enter a verdict (hand-written ones are only for tests, P3.4).
- **I4.** Never hand-edit files in `build/strategies/`. Fix the compiler instead.
- **I5.** Every verdict records: trial count, snapshot hash, DSL hash, config hash, Freqtrade version, seeds, DSR, PBO, cost-stress result.
- **I6.** Many cost-flagged trades mean the strategy is **cost-fragile = FAIL**, because the overlay can't replay a path that would have changed.
- **I7.** Never loosen a verdict threshold, bias gate or cost assumption to make a strategy pass. Changing thresholds needs a DECISIONS entry approved by the human.

**Safety, money, secrets**
- **S1.** No code that places live orders for users, sends signals, or stores API keys. Dry-run and live stay in the user's own Freqtrade.
- **S2.** No secrets in the repo. `.env` and `config.private.json` are gitignored. Never print keys in logs.
- **S3.** Don't make claims about profitability anywhere: README, reports or the MCP tool texts.

## 7. How an agent works on a task

1. **Pick.** Open `docs/TASKS.md`. Take the task the human named. If none was named, take the first `To do` task whose **Depends on** are all `Done`.
2. **Claim.** Set its status to `In progress`, fill **Owner** (agent or session name) and the date. Commit that one-line change to `main` before branching, so parallel agents see it. Never take a task someone else has claimed.
3. **Branch.** `task/<ID>-<short-slug>`, e.g. `task/P2.1-quality-checks`. One task per branch. Commit messages start with `[<ID>]`.
4. **Plan.** If the task will take more than about half a day, write a 5–10 line plan in the PR description, and in chat if the human is present, before coding.
5. **Build.** Code + tests. Stay inside the module that belongs to the task's layer (§3). If you need to change another layer's interface, stop and ask.
6. **Check.** Run `make check` (lint, types, unit tests), plus `make test-integration` if you touched `engine/` or anything Freqtrade runs. Show that the task's **Done when** is met (test name or command output).
7. **Close.** Set the task to `Done` in `docs/TASKS.md`. Add an entry at the top of `docs/PROGRESS.md`. Record any decision in `docs/DECISIONS.md`. Open a PR titled `[<ID>] <task>`.
8. **Blocked?** Set the status to `Blocked`, write the reason in **Notes**, log it in PROGRESS, and stop. Don't work around a block by breaking a rule.

**Parallel agents:** each agent works in its own git worktree, on its own task and branch. Two agents never work on the same module at the same time. The human merges.

## 8. Definition of done

A task is `Done` only when **all** of these are true:
- Its **Done when** check is met and the proof is written in PROGRESS.
- Unit tests cover the new code. Math (impact, funding, DSR, PBO) is checked against a reference value or a hand calculation.
- `make check` is green, and `make test-integration` too if Freqtrade is involved.
- Docs are updated: the module README, or `docs/spec/` if behaviour changed.
- No new dependency was added without a DECISIONS entry.
- `docs/TASKS.md` and `docs/PROGRESS.md` are updated.

## 9. Stop and ask the human before

- Anything touching `data/holdout/`, the holdout split rule, or the vault.
- Choosing or changing the licence (D-004), verdict thresholds (D-005), or the cost-fragile threshold (P6.4).
- Changing the pinned Freqtrade version, or adding a dependency.
- Changing the DSL grammar after P4.1 is Done, or the registry format after P3.3 is Done (both would break old hashes).
- Deleting files, rewriting git history, or force-pushing.
- Anything that sends data off the machine, or uses money, keys or exchange accounts.
- Any task in the validation track (V.x), except drafting texts when asked.

## 10. Coding conventions

- **Python ≥ 3.11**, the same minor version as the pinned Freqtrade image. P0.1 chooses the package tool and records it in DECISIONS.
- Type hints everywhere. `mypy --strict` on `src/`. `ruff` for lint and format. `pytest`.
- `make` targets (created in P0.1): `setup`, `check`, `test`, `test-integration`, `ft-smoke`.
- Math stays in small **pure functions** (`dsr.py`, `pbo.py`, `impact.py`, …), with no I/O.
- All timestamps are **UTC** and timezone-aware. Candle times are open times.
- Hashes are SHA-256 of **canonical JSON** (sorted keys, UTF-8, fixed float format) or of the raw file bytes. The rule is written in `docs/spec/` and never changed silently.
- Everything is deterministic: record seeds, versions and hashes in every trial.
- Unit tests make no network calls and don't need Freqtrade. Fixtures stay small (< 1 MB each).
- Errors fail loudly with a clear message. Never pass silently on bad data.

## 11. Validation track and kill criteria

The human owns this track. It runs alongside the build from week 1. Go/no-go review: **week 13** (V.8).

| # | Test | Pass |
|---|---|---|
| 1 | 15–20 interviews (V.2) | at least 5 would pay **US$50+/month** for certification |
| 2 | Waitlist (V.4) | **150 sign-ups** within 6 weeks |
| 3 | Open-source traction (V.5) | **300 GitHub stars** or **30 weekly active installs** |
| – | Licensed data quote (V.6) | hosted certification still profitable |
| – | OJK legal check (V.7) | cleared before charging Indonesian users |

**If fewer than 2 of tests 1–3 pass:** stop the commercial track. Keep the project as an open-source portfolio piece, or pivot to a forward-test notary.
P2.7 releases the L1 data guard early (week 4) so that test 3 has time to count.

## 12. Tracking

| File | Purpose | Who updates |
|---|---|---|
| `docs/TASKS.md` | Every task: ID, status, owner, dependencies, done-when. **Source of truth for agents.** | agents + human |
| `docs/PROGRESS.md` | One entry per session, newest first | agents |
| `docs/DECISIONS.md` | Decision records: why things are the way they are | agents propose, human accepts |
| Task tracker (Sheet) | The human's view, with dates | human, or Claude in chat |
| Architecture whiteboard | The picture of the architecture | human |

- Status values: `To do` · `In progress` · `Blocked` · `Done` · `Ongoing` · `After go`.
- Task IDs never change. A new task gets the next free number in its phase (e.g. P2.8). A dropped task stays in the list with Notes `Dropped: <reason>`.
- Links: Sheet https://claude.ai/artifact/8QFTDHgrc2nMfz3qMhAYUr · Whiteboard https://claude.ai/artifact/QaDoFbDrbiVy9ZoPyw4onq

## 13. Known facts about Freqtrade (checked Dec 2026)

- GPL-3.0, about 50k GitHub stars, monthly releases, active maintainers.
- Futures exchanges: Binance, Bitget, Bybit, Gate, Hyperliquid, Kraken, OKX. Pair naming: `BTC/USDT:USDT`. Shorting needs `can_short = True`.
- **Known gaps for perps, which L1/L3 fill:** funding rates are often missing in backtest data (Freqtrade's fallback is the flat `futures_funding_rate`, usually 0); liquidation **fees** are not calculated; cross margin is not fully simulated in backtests. Funding-interval changes (8h → 4h → 1h) are handled correctly, because funding is charged per event row; but funding events before the first mark-price candle are silently dropped, and `futures_funding_rate` charges the flat rate every hour (data-guard.md §6, P1.5).
- **`download-data` silently skips delisted pairs** (they vanish from Binance's API), still exiting 0, even with `--include-inactive-pairs`. Always check coverage after a download (data-guard.md §3, D-009).
- Useful commands: `download-data --trading-mode futures`, `backtesting --datadir --timerange --timeframe-detail --export trades`, `hyperopt`, `lookahead-analysis`, `recursive-analysis`.

## 14. Glossary

- **Trial:** one backtest run or one hyperopt epoch. All of them count.
- **Snapshot:** frozen, hashed copy of cleaned data. The only thing Freqtrade reads.
- **Practice days:** real data up to 2023-12-31. Ideas are improved on them; a verdict on them is titled PRACTICE and is never a PASS (D-033).
- **Exam:** a full verdict that was asked for with `open_exam`. Only exams use the exam days, 2024-01-01 to 2025-12-31, and each one is counted (D-033).
- **Holdout:** the last stretch of data, split off before any research and opened once at the end. 2026-01-01 to 2026-12-31 (D-011, D-036). Later days are only for forward tests.
- **Idea:** what the human saw in the market and why it should work, saved before any test (`docs/spec/ideas.md`). Runs can name its number.
- **DSL:** our typed, causal-only strategy language. `??` marks a tunable parameter.
- **Bias gates:** Freqtrade's `lookahead-analysis` and `recursive-analysis`, run on every compiled strategy.
- **Cost overlay:** re-prices exported trades with impact, real funding and mark-price liquidation.
- **Cost-fragile:** too many trades whose outcome would change under real costs → FAIL.
- **Walk-forward:** repeated train/test windows moving forward in time.
- **DSR:** Deflated Sharpe Ratio; corrects the Sharpe for the number of trials.
- **PBO:** Probability of Backtest Overfitting, via CSCV (combinatorially symmetric cross-validation).
- **CPCV:** combinatorial purged cross-validation (later, may need a faster engine, L.5).
- **Forward test:** one strategy with fixed values is locked before its first day, and replayed once after its last (L.2, D-046, `docs/spec/forward.md`). No bot runs. A **rehearsal** takes 30 days and is never a PASS; a **real** one takes 12 months.
