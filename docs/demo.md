# Demo: one idea, one verdict

This is a real session from 2026-12-23. Claude Code had only the seven Valain tools, no files and no shell. It took 4 minutes and 38 seconds. The prices are **made up** (`make demo`), so the result says nothing about the strategy, and it can't be a PASS (Rule I2).

You can repeat it: [Try it without market data](../src/valain/mcp_server/README.md#try-it-without-market-data). To give Claude Code only these tools, as here, add `--tools ""` (in Windows PowerShell: `--tools '""'`).

## The question

> Use the valain-demo tools to take one trading idea to a verdict. Use only the snapshot that list_data marks as made-up data; if there is none, stop. The idea: on 1h candles, go long when the close is above a moving average of the closes, and leave when it falls below it again. Let the length be tunable. Stoploss 5%. Use BTCUSDT, 20 epochs, and start exactly one verdict.

## What the agent did

1. `list_data` and `strategy_language`: which data there is, and how to write the idea down.
2. `compile_strategy`: checked this text before it saw any result. It is not a trial, because nothing runs.

   ```
   dsl 1
   strategy close_above_sma
   timeframe 1h

   let n   = ??(10..200, default 50)
   let avg = sma(close, n)

   long when close > avg
   exit long when close < avg

   stoploss 5%
   ```

3. `start_verdict`: once, with BTCUSDT and 20 epochs. The rest were the defaults.
4. `get_result`: six times, until the job was done. In between it said how far it was, for example `window 2 of 2: training until 2025-12-07`.

## The answer

From the report, shortened and rounded:

| Check | Result | Needed for PASS | |
|---|---|---|---|
| Deflated Sharpe Ratio (DSR) | 0.0004 | 0.95 or more | **FAIL** |
| Probability of overfitting (PBO) | could not be calculated | 0.05 or less | **FAIL** |
| Trades flagged by the cost stress | 0.00% | 5% or less | ok |
| Bias gates | 2 files passed | every file that ran | ok |
| Nothing went wrong | 1 problem | no problems | **FAIL** |

| All test windows together | Trades | Result (USDT) | Sharpe ratio per year |
|---|---|---|---|
| As the engine reports it | 80 | -129.30 | not calculated |
| After real costs | 80 | -165.59 | -1.64 |
| After real costs, at double fees | 80 | -245.60 | -2.34 |

How to read it:

- **DSR:** taking into account that 72 runs were made, nothing here is better than luck.
- **PBO:** comparing combinations takes at least 10 that earned something after costs. None of the 30 did. What can't be calculated counts as a FAIL.
- **Costs:** the engine's own figure already has fees and funding in it. The gap of 36 USDT to the second row is almost only market impact, the price moved by the orders themselves. The third row charges the fees twice.
- **72 trials:** 20 combinations and 1 backtest in each of the two windows, and 30 combinations for the PBO. They stay in the registry of that folder, and the next verdict there would be stricter for it.

The report also holds what is needed to check it: the hashes of the data, the strategy and the settings, the exact version of the engine, and the seed.
