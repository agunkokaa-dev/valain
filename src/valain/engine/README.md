# engine

The only package that may know which backtest engine runs (Rule F4). Everything else calls:

```python
result = engine.run(strategy, config, timerange)  # -> Result(engine, trades, metrics)
```

- `base.py`: the interface. `Engine.run()` checks the rules, then calls the engine's own `_run()`.
- The Freqtrade adapter comes in P3.2. An own engine could replace it later (L.5).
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

**Not here yet:** logging each run as a trial (Rule I1) comes with the registry (P3.3, P3.4). Until
then, run only on synthetic snapshots.
