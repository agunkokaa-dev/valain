# Valain 0.1.0

The first version. Valain takes a trading idea for perpetual futures, tests it on past data and answers PASS or FAIL, with the reasons. It checks how honestly a result was found. It says nothing about what a strategy will earn.

## What is in it

- **Data guard.** Downloads five coins, two of them delisted, compares two sources where there are two, checks the quality and freezes a snapshot with a hash. The days from 2026-01-01 on are held back.
- **Strategy language.** Ideas are written in a small language that can't look into the future. A compiler turns them into Freqtrade strategies, and each one must pass Freqtrade's bias checks.
- **Trial registry.** Every backtest is logged and counted, failed ones too. Each entry holds the hash of the one before.
- **Real costs.** Market impact, real funding and liquidations per trade, and a second run at double fees.
- **Verdict.** A walk-forward with 365 days of training and 90 of test. PASS needs a Deflated Sharpe Ratio of at least 0.95, a probability of overfitting (PBO) of at most 0.05, at most 5% of the trades flagged by the cost stress, passed bias gates and no problem.
- **MCP server.** Seven tools, so that an AI agent can take an idea from plain words to a verdict without writing Python.

It runs the pinned Freqtrade 2026.11 in Docker, as a separate program. Start with the [README](../README.md); the [demo](demo.md) needs no market data.

## What we have seen so far

- **One verdict on real data: FAIL, not final.** The example strategy [channel_breakout](examples/channel_breakout.dsl) lost money after real costs, and neither the DSR nor the PBO was near its limit. The numbers: [verdict-rule.md](spec/verdict-rule.md), section 4.
- **A test with made-up prices, with and without a planted edge.** Without an edge: FAIL, as it should be. With a strong one: also FAIL. Only the PBO said no, everything else was ok. The numbers: [verdict-rule.md](spec/verdict-rule.md), section 5.
- **No strategy has ever got a PASS**, on real data or made up. Made-up data can't give one.

## Known limits

**What a verdict means**
- **An edge that works equally well with every value nearly always fails.** The PBO only accepts ideas that depend strongly on the values they tune. So a FAIL doesn't prove that an idea is luck, above all if the PBO is the only check that fails. What to do about it is open: D-030 in [DECISIONS.md](DECISIONS.md).
- **No verdict on real data is final.** Freqtrade can't backtest the two delisted coins, and leaving them out can make a result look better than it was.
- **The five coins are hand-picked**, not a fair sample of all Binance perps. So even a verdict without "not final" can carry selection bias.
- **The holdout is still closed.** No code opens it yet, so no verdict has been confirmed on it.
- **Only what runs through Valain is counted**, in one project folder. Attempts made elsewhere, in a new clone or before a log was cut off make a verdict too lenient.

**Costs**
- Market impact is an estimate from candles, not from order books. The spread between bid and ask isn't charged.
- Today's margin table is used for the whole history.

**Use**
- **Cursor is untested.** Only Claude Code has driven Valain so far.
- `make data` was never run as one command from start to end, only step by step. It needs a few hours, about 3 GB and a connection that can reach Binance.
- A verdict on real data takes hours and can't be resumed.
- On Windows, use WSL and a short path. Without `make`, run the commands of the Makefile by hand.
- Isolated margin and USDT-margined perps on Binance only.

**What it doesn't do:** it places no orders, gives no signals and takes no API keys.

## Licences

The code is under [GPL-3.0](../LICENSE). Market data isn't part of it. The archive of Binance Vision is for non-commercial use (CC BY-NC-SA 4.0): download it for yourself, and don't pass on the data or a snapshot made from it.
