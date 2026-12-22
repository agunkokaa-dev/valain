# engine

The only package that may know which backtest engine runs (Rule F4). Everything else calls:

```python
result = engine.run(strategy, config, timerange, registry)  # -> Result(engine, trades, metrics)
for epoch in engine.hyperopt(strategy, config, timerange, registry, epochs, seed):
    ...  # Epoch(params, result)
```

- `base.py`: the interface. `Engine.run()` and `Engine.hyperopt()` check the rules, then call the engine's own `_run()` or `_hyperopt()`.
- `freqtrade_adapter.py`: runs the pinned Freqtrade in Docker. An own engine could replace it later (L.5).
- `tests/fixtures/fake_engine.py`: a fake engine for tests; it returns the trades it is given.

**Checked before every run, whatever the engine.** Any breach raises `ValueError`:
- The snapshot is unchanged and has no holdout rows (`verify_snapshot`, Rules D1–D3).
- Every pair is in the snapshot. Freqtrade would skip a missing pair without an error.
- The time range is not empty and ends no later than the holdout date.
- The strategy file exists.

**Checked after it:** every trade is in a given pair and inside the time range.

**Conventions:** pairs are exchange symbols (`BTCUSDT`), times are UTC, the end of a time range is
excluded, and funding is positive when received. `metrics` are the engine's own figures, kept for the
record; verdicts are computed from `trades`.

**Every run is logged** in the trial registry by `run()` and `hyperopt()` themselves, so no caller can skip it (Rules I1, I2).
Runs on `data/snapshots/` go to `<registry>/main/trials.jsonl`, all others to `<registry>/dev/`. Failed and
interrupted runs are logged too. Input refused before the engine starts isn't a trial. The log holds a hash
of the trades, not the trades: the caller gets those in `Result`.

## Hyperopt (P4.4)

- **Every epoch is a trial**, with its parameters, metrics and a hash of its trades. An epoch is logged before the caller gets it, and passes the same checks as a backtest.
- **Counted are the epochs that ran, not the ones asked for.** Freqtrade leaves out combinations it has tried already.
- If the run fails or is stopped, the epoch that was under way counts too, as failed.
- Keep only what you need of each epoch. The trades of thousands of epochs don't fit in memory.
- The metric `loss` is what the optimiser minimises: the daily Sharpe ratio, negated (Freqtrade's `SharpeHyperOptLossDaily`).
- The same seed gives the same epochs. Seed 0 is refused, because Freqtrade reads it as "any seed".
- **Not logged:** epochs that Freqtrade finished but that were never read, because the caller stopped or the Python process was killed. Nobody has seen their results. After a kill the container also runs on until it is done.

## Freqtrade adapter (P3.2)

`Freqtrade(exchange="binance").run(...)` starts one container per run through `docker compose`. On top
of the compose file's usual read-only mounts it gets the strategy file, the snapshot, a generated config
without keys, and an empty results folder. The export is parsed into `Trade`s, then deleted.

- The strategy class must be named after its file.
- The container is removed as soon as a run fails or is stopped.
- `Result.engine` holds the image with its digest, and the exchange.
- **Dropped pairs are an error.** Freqtrade only logs a warning when it skips a pair that the exchange
  doesn't list or that has no data in the time range. The adapter compares the pairs and refuses.
- **It needs the exchange's live market list**, also for backtests: pairs, fees and leverage tiers.
  So a network that blocks `fapi.binance.com` can't run `binance`, and a pair Binance has delisted
  can't be backtested even when its data is in the snapshot. Both are open (D-009, D-013).
- Fees are the exchange's current ones. Slippage isn't modelled; the cost overlay adds it (P6).
