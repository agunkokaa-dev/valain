# Valain 0.1.0

The first version. Valain takes a trading idea for perpetual futures, tests it on past data and answers PASS or FAIL, with the reasons. It checks how honestly a result was found. It says nothing about what a strategy will earn.

## What is in it

- **Data guard.** Downloads five coins, two of them delisted, compares two sources where there are two, checks the quality and freezes a snapshot with a hash. The days from 2026-01-01 on are held back (the holdout).
- **Strategy language.** Ideas are written in a small language that can't look into the future. A compiler turns them into Freqtrade strategies, and each one must pass Freqtrade's bias checks.
- **Trial registry.** Every backtest is logged and counted, failed ones too. Each entry holds the hash of the one before.
- **Real costs.** Market impact, real funding and liquidations per trade, and a second run at double fees.
- **Verdict.** A walk-forward with 365 days of training and 90 of test. PASS needs a Deflated Sharpe Ratio (DSR) of at least 0.95, a probability of overfitting (PBO) of at most 0.05, at most 5% of the trades flagged by the cost stress, passed bias gates and no problem.
- **MCP server.** Seven tools, so that an AI agent can take an idea from plain words to a verdict without writing Python.

It runs the pinned Freqtrade 2026.11 in Docker, as a separate program. Start with the [README](../README.md); the [demo](demo.md) needs no market data.

## What we have seen so far

- **One verdict on real data: FAIL, not final.** The example strategy [channel_breakout](examples/channel_breakout.dsl) lost money after real costs, and neither the DSR nor the PBO was near its limit. The numbers: [verdict-rule.md](spec/verdict-rule.md), section 4.
- **A test with made-up prices, with and without a planted edge.** Without an edge: FAIL, as it should be. With a strong one: also FAIL. Only the PBO said no, everything else was ok. The numbers: [verdict-rule.md](spec/verdict-rule.md), section 5.
- **No strategy has ever got a PASS**, on real data or made up. Made-up data can't give one.

## Known limits

**What a verdict means**
- **An edge that works equally well with every value nearly always fails.** At realistic strengths the PBO rarely accepts an idea unless some of the values it tunes are clearly better than the others. So a FAIL doesn't prove that an idea is luck, above all if the PBO is the only check that fails. The rule stays as it is for v0.1, because it is the strictest (D-030 in [DECISIONS.md](DECISIONS.md)). A study has looked for a better second check since, and found none that is good enough (D-032).
- **The PBO alone is no protection either.** If all variants of an idea are nearly the same, luck can get past it (D-027). That is why the DSR is needed as well.
- **It can't see that somebody looked at the prices first.** Found after the release, and true for 0.1.0: a rule read off the tested days can pass. In a simulation without any skill, such a rule got past the DSR and the PBO in 98% of the cases if the range of its values was shaped for that, and in 22% if not (the bias gates and the cost stress weren't part of that simulation). Looking at prices is no attempt, so the count doesn't show it. Only days that nobody has looked at can tell. The numbers: [second-check.md](spec/second-check.md#3-the-attempt-to-trick-the-leading-candidate).
- **The bar is high.** Every attempt counts, so over five years of tested days even a single idea needs a yearly Sharpe ratio of about 2.3 after costs. An honest strategy with a true one of 1 or 2 will usually fail (D-024).
- **An idea needs something to tune.** Without a `??` (a value to tune) it always fails. It also fails if fewer than 10 of the up to 30 random variants earn anything after costs.
- **No verdict on real data is final.** Freqtrade can't backtest the two delisted coins, and leaving them out can make a result look better than it was.
- **The five coins are hand-picked**, not a fair sample of all Binance perps. So even a verdict without "not final" can carry selection bias.
- **Changing an idea after its verdict uses up the test days.** The count of attempts makes the next verdict stricter, but only a little. The holdout is meant for that.
- **The holdout is still closed.** No code opens it yet, so no verdict has been confirmed on it. You cut it yourself, once, and its days stay in `data/raw`, where an agent could read them: see [With real data](../README.md#with-real-data).
- **Only what runs through Valain is counted**, in one project folder. Attempts made elsewhere, in a new clone or before a log was cut off make a verdict too lenient.

**Costs**
- Market impact is an estimate from candles, not from order books. The spread between bid and ask isn't charged.
- Today's margin table is used for the whole history.

**Use**
- **Cursor is untested.** Only Claude Code has driven Valain so far.
- `make data` was never run as one command from start to end, only step by step. It needs a few hours, about 3 GB and a connection that can reach Binance.
- A verdict on real data takes hours and can't be resumed. Keep the agent's session open: closing it stops the verdict, and its runs still count.
- On Windows, use a short path. We advise WSL, but haven't tried it.
- Isolated margin and USDT-margined perps on Binance only.

**What it doesn't do:** it places no orders, gives no signals and takes no API keys.

## Licences

The code is under [GPL-3.0](../LICENSE). Market data isn't part of it. The archive of Binance Vision is for non-commercial use (CC BY-NC-SA 4.0): download it for yourself, and don't pass on the data or a snapshot made from it.
