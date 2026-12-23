# mcp_server

The way in for AI agents: an [MCP](https://modelcontextprotocol.io) server over standard input and output. Only this package may import the `mcp` SDK (D-025).

| Tool | What it does | Trials |
|---|---|---|
| `list_data` | Frozen snapshots, their coins and days, and the whole universe with its delisted coins | none |
| `strategy_language` | The description of the strategy language (`docs/spec/dsl.md`) | none |
| `compile_strategy` | Checks a strategy text: its hash and tunable values, or the first mistake with line and column | none |
| `start_backtest` | Bias checks, then one backtest at normal and at double fees, priced with the real costs | 1 |
| `start_hyperopt` | Bias checks, then many combinations of the tunable values, priced with the real costs | 1 per combination |
| `start_verdict` | The whole path to PASS or FAIL (`docs/spec/verdict-rule.md` §4) | all its runs |
| `get_result` | The result of a job, or how far it is | none |

- **Jobs.** Backtests, hyperopts and verdicts take minutes to hours, longer than most clients wait for an answer. So they start a job and return at once; `get_result` waits up to 20 seconds and then says how far it is. One job runs at a time, because an engine run needs most of the memory.
- **A job ends with the server.** Closing the agent's session stops it. Its runs stay in the registry and count.
- **Mistakes come back as errors the agent can read**, before anything runs where possible. Input that is refused before the engine starts is not a trial.
- **The only way in (P8.2).** There is no command line for backtests. Only the engine adapter starts containers, and the engine interface writes the registry entry before it calls the adapter. `tests/unit/test_only_way_in.py` locks both. Runs on real data are refused if they would be logged anywhere but in this project's `registry/`, also for a copy of a snapshot. The limit: whoever can write files on this computer can still start Freqtrade by hand with a command of their own. Nothing on the same computer can prevent that, and such a result has no registry entry, so it can't be part of a verdict.
- **No tool takes a folder, a key or an order.** Runs always go into the project's own registry. There is nothing for live trading (Rule S1).
- **The holdout is off limits**, for every tool and by date.
- `--home DIR` starts the server on another project folder with made-up data. Runs there are logged in that folder's `registry/dev/` and never give a PASS (Rule I2).
