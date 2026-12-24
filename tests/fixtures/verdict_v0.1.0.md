# Verdict on made_up: FAIL

**A test run on made-up data. It says nothing about the strategy** (Rule I2).

This judges how honestly the strategy was found, on past data. It says nothing about what it will earn.

| Check | Result | Needed for PASS | |
|---|---|---|---|
| Deflated Sharpe Ratio (DSR) | 0.001096 | 0.95 or more | **FAIL** |
| Probability of overfitting (PBO) | 0.000000 | 0.05 or less | ok |
| Trades flagged by the cost stress | 1.2300% | 5% or less | ok |
| Bias gates | 4 files passed | every file that ran | ok |
| Nothing went wrong | no problems | no problems | ok |

## Cost stress

All test windows together:

| | Trades | Result (USDT) | Sharpe ratio per year |
|---|---|---|---|
| As the engine reports it | 75 | 98.49 | not calculated |
| After real costs | 75 | 98.49 | 24.34 |
| After real costs, at double fees | 75 | 94.74 | 23.61 |

## Walk-forward

| Training | Test | Coins | Values found | Trades | Result after real costs (USDT) |
|---|---|---|---|---|---|
| 2025-09-01 to 2025-09-30 | 2025-10-01 to 2025-10-20 | AUSDT | n = 40, k = 0.5 | 20 | 31.64 |
| 2025-09-21 to 2025-10-20 | 2025-10-21 to 2025-11-09 | AUSDT, BUSDT | n = 36, k = 0.5 | 35 | 48.91 |
| 2025-10-11 to 2025-11-09 | 2025-11-10 to 2025-11-29 | AUSDT | n = 37, k = 0.5 | 20 | 17.93 |

## Record

| | |
|---|---|
| Trials counted | 45: every run in the registry, failed ones too |
| Before this verdict | 0 trials: its registry was empty |
| Registry head | `HEAD` |
| Variance used for the DSR | 0.572: the larger one of the next two |
| - between the 30 configurations | 0.572, daily Sharpe ratios |
| - from luck alone | 0.0169, over the tested days |
| Configurations that earned | 23 of 30 |
| Tested days | 2025-10-01 to 2025-11-29 |
| Snapshot | `25af1b977608f950f25437f079dc06765cf4101185fb17316f71e531e4efcdbb` |
| DSL hash | `7cba0347ff2de2e6173d5397f3134475c01c9f9a044411d99932772b054fed34` |
| Config hash | `bd94546767f711fed13602508860e9002df9e2bbf78433de42225a54bc1583a9` |
| Config | `{"configurations":30,"epochs":4,"max_open_trades":2,"pairs":["AUSDT","BUSDT"],"seed":3,"stake_amount":1.0,"test_days":20,"timeframe":"1h","train_days":30,"wallet":1000.0}` |
| Seed | 3, for every search |
| Engine | scripted 1 |
| Margin table | `1eddfc1e4371a239c3da79be13d89d56822e1f307c2249b9bae114eaa755bcae` |
| Rules | docs/spec/verdict-rule.md §4; limits: D-005, D-021, D-023; how trials are counted and compared: D-024, D-027, D-028. Which ones the human has accepted: docs/DECISIONS.md |

## Strategy

```
dsl 1
strategy made_up
timeframe 1h
# let n = ??(2..40, default 7)
let n = ??(2..40, default 9)   # default 3
let k = ??(-1.50..3.00, default - 0.25)
long when rsi(close, n) > k
exit long when rsi(close, 5) < 20
stoploss 90%
```
