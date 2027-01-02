# engine

The only package that may know which backtest engine runs (Rule F4). Everything else calls:

```python
findings = engine.check_bias(strategy, config, timerange, registry)  # () if the strategy passes
result, double = engine.run(strategy, config, timerange, registry)  # two Results
for epoch in engine.hyperopt(strategy, config, timerange, registry, epochs, seed):
    ...  # Epoch(params, result); a Result has engine, trades, metrics
```

- `base.py`: the interface. `Engine.run()`, `Engine.hyperopt()` and `Engine.check_bias()` check the rules, then call the engine's own `_run()`, `_hyperopt()` or `_check_bias()`.
- `freqtrade_adapter.py`: runs the pinned Freqtrade in Docker. An own engine could replace it later (L.5).
- `tests/fixtures/fake_engine.py`: a fake engine for tests; it returns the trades it is given.

**Checked before every run, whatever the engine.** Any breach raises `ValueError`:
- The snapshot is unchanged and has no holdout rows, nor days from before and after the holdout together (`verify_snapshot`, Rules D1–D3).
- Every pair is in the snapshot, and none is given twice. Freqtrade would skip a missing pair without an error.
- There is at least one trade slot, the wallet and the stake are more than 0, and the stake is at most 99% of the wallet: Freqtrade keeps 1% back.
- Real data (every snapshot that wasn't frozen as made up) is logged only in the registry of the project folder that holds it.
- The time range is not empty and ends no later than the holdout date. On a real snapshot it ends no later than the practice days (2023-12-31), unless the caller names the exam that the run belongs to (`exam=`, D-033). The name goes into the registry.
- **Days from 2027 on are for forward tests only** (L.7, `docs/spec/forward.md` §1). `run(..., forward=N)` names the test. Then the time range starts on 2027-01-01 or later, and the snapshot is one that was frozen for forward tests. Without `forward` such a snapshot is refused. An exam can't be a forward test, and `hyperopt()` and `check_bias()` can't name one. The number goes into the registry. Only the command that replays a locked test names one (`validation/forward.py`, L.9).
- The strategy file exists.
- The bias gates haven't blocked it. On a real snapshot it must also have passed them (next section).
- On a real snapshot, the file is exactly what the compiler writes (Rules I3, I4). Edited and hand-written files are refused, also by `check_bias()`.

**Checked after it:** every trade is in a given pair and inside the time range, and none is open while its pair was delisted (`universe.json`). Compiled strategies settle such trades themselves (Freqtrade adapter, below).

**Conventions:** pairs are exchange symbols (`BTCUSDT`), times are UTC, the end of a time range is
excluded, and funding is positive when received. `metrics` are the engine's own figures, kept for the
record; verdicts are computed from `trades`.

**Every run is logged** in the trial registry by `run()` and `hyperopt()` themselves, so no caller can skip it (Rules I1, I2).
Runs on real data go to `<registry>/main/trials.jsonl`, those on made-up data to `<registry>/dev/`. Failed and
interrupted runs are logged too. Input refused before the engine starts isn't a trial. The log holds a hash
of the trades, not the trades: the caller gets those in `Result`.

## New days (L.8)

`download_days(coins, first, last, folder)` downloads the days of a forward test into `folder/futures`. It is no run: it uses
a compose service that can only run `download-data` and sees only that folder. Only `data_guard/new_days.py` calls it.
Freqtrade ends without an error if a coin or a day is missing, so the caller checks the files (`docs/spec/forward.md` §3).

## Double fees (P5.2)

`run()` does every backtest twice: at the engine's own fees, then at double the fee it charged. It returns both results.

- **It is a real second run, not a recalculation.** The take-profit includes the fees (dsl.md §2), so exits move, and with them the trades that follow.
- **One trial, not two.** The second run is no other attempt at finding a strategy, so it is stored in the same registry entry, under `double_fees` (D-017).
- If the second run fails, the whole trial is logged as failed and nothing is returned.
- Refused: an engine that charges no fees, or that doesn't charge the doubled fee it was given. Without any trades there is no second run, because nothing would change.
- **Hyperopt epochs aren't run at double fees.** That would double the time for thousands of combinations nobody keeps. A backtest of the chosen strategy gets both results.

## Bias gates (P5.1)

`check_bias()` runs Freqtrade's `recursive-analysis` and `lookahead-analysis` on a strategy file and returns what it found.

- **Any finding blocks that file for good**, for backtests and hyperopts, also if a later check finds nothing.
- **A real snapshot needs a passed check** of exactly this file, on the same timeframe. A check that crashed or found too few trades isn't a pass. On synthetic data an unchecked strategy may run, for tests.
- **Blocked are:** a value or signal that changes when later candles are removed, and a value that is missing or changes by more than 1% when only the strategy's own warm-up is loaded (D-016).
- Checks are logged in `bias.jsonl`, next to `trials.jsonl`. They aren't trials, because nobody sees the results of their backtests. The measured changes are in the log too.
- It needs more than 10 trades in the time range and looks at the first 20. Use a range with enough of them. The warm-up check looks at one candle of one pair.
- **What Freqtrade's check can miss:** a 5m strategy that uses a 1h candle before it has closed. Freqtrade removes later 1h candles by opening time but keeps the last one whole. Tried: 60 minutes too early was found, 55 minutes wasn't. The compiler never does this (`test_signals_follow_the_spec_and_never_look_ahead` proves it), and an edited file can't run on real data.

## Hyperopt (P4.4)

- **Every epoch is a trial**, with its parameters, metrics and a hash of its trades. An epoch is logged before the caller gets it, and passes the same checks as a backtest.
- **Counted are the epochs that ran, not the ones asked for.** Freqtrade leaves out combinations it has tried already.
- If the run fails or is stopped, the epoch that was under way counts too, as failed.
- Keep only what you need of each epoch. The trades of thousands of epochs don't fit in memory.
- The metric `loss` is what the optimiser minimises: the daily Sharpe ratio, negated (Freqtrade's `SharpeHyperOptLossDaily`).
- The same seed gives the same epochs. Seed 0 is refused, because Freqtrade reads it as "any seed".
- **Not logged:** epochs that Freqtrade finished but that were never read, because the caller stopped or the Python process was killed. Freqtrade doesn't wait for the reader. If pricing an epoch takes longer than running it, finished epochs pile up unread, dozens after a while. Freqtrade itself stops within a second or two after a kill: the container's input is a lifeline that closes with the process (`test_a_killed_process_leaves_no_container`). The registry doesn't show such an abort, because an epoch is logged when it is read. Results of the last epochs can stay in a temporary folder. Whoever reads them there has seen a trial that isn't counted.

## Freqtrade adapter (P3.2)

`Freqtrade(Path("data/markets/binance-2026-12-23.json")).run(...)` starts one container per run through
`docker compose`. It has no network and gets only the strategy file, the snapshot, the market list, a
generated config without keys, and an empty results folder. The export is parsed into `Trade`s, then deleted.

- The strategy class must be named after its file.
- The container is removed as soon as a run fails or is stopped, also if the Python process is killed.
- `Result.engine` holds the image with its digest and the SHA-256 of the market list, and of the margin table if one is laid over. It is also in the
  `start` line of every run in the registry, so failed runs have it too.
- **Dropped pairs are an error.** Freqtrade only logs a warning when it skips a pair that the exchange
  doesn't list or that has no data in the time range. The adapter compares the pairs and refuses. The export of a hyperopt doesn't show them, so the interface refuses a pair whose data starts after the time range, before anything runs.
- **The market list is a saved file (P3.5, D-013).** Freqtrade needs Binance's futures list at every start:
  pairs, tick sizes, order limits. `make markets` saves it once in `data/markets/`; it needs a network that
  can reach `fapi.binance.com`. Backtests then never contact Binance, and the same list gives the same result.
  Today's tick sizes and limits also apply to old candles.
- **Delisted pairs (P2.8, D-026).** Binance's list and Freqtrade's margin table only have today's pairs.
  `make listing` writes both files once more, with the delisted pairs added (data-guard.md §13).
  `Freqtrade(markets, tiers)` lays that margin table over the one in the container: a data file, no change of
  Freqtrade's code (Rule F1). Then `Result.engine` and the registry hold the hash of both files. Without `tiers`
  the container's own table is used.
- **Settlement.** The adapter gives the strategy the times of each delisting from `universe.json`, in the
  setting `delistings`. The compiled strategy ends an open trade at the close of the last candle, with the exit
  reason `delisted`, and its money is free from then on. A hand-written strategy doesn't, so its trade is refused.
- **The end of the time range (P3.6).** What is still open there ends at the open of the last candle, with the exit reason
  `force_exit`.
- **Exits that miss their candle (P3.6, P3.7).** Freqtrade rounds an exit to the tick size of the month of the entry. When the
  tick had become finer since, the price could miss the candle. Then the trade ended later, or at the end of the range it
  vanished from the results. Compiled strategies prevent both. A hand-written one doesn't.
- Fees and leverage tiers aren't in the list. They are built into the pinned image: 0.05% per side, the rate
  for an account without discounts. Slippage isn't modelled; the cost overlay adds it (P6).
