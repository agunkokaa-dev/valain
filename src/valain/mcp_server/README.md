# mcp_server

The way in for AI agents: an [MCP](https://modelcontextprotocol.io) server over standard input and output. Only this package may import the `mcp` SDK (D-025).

| Tool | What it does | Trials |
|---|---|---|
| `list_data` | Frozen snapshots, their coins with first and last day, and the whole universe with its delisted coins | none |
| `strategy_language` | The description of the strategy language (`docs/spec/dsl.md`) | none |
| `compile_strategy` | Checks a strategy text: its hash and tunable values, or the first mistake with line and column | none |
| `start_backtest` | Bias checks, then one backtest at normal and at double fees, priced with the real costs | 1 |
| `start_hyperopt` | Bias checks, then many combinations of the tunable values, priced with the real costs | 1 per combination |
| `start_verdict` | The whole path to PASS or FAIL (`docs/spec/verdict-rule.md` §4) | all its runs |
| `get_result` | The result of a job, or how far it is | none |

- **Jobs.** Backtests, hyperopts and verdicts take minutes to hours, longer than most clients wait for an answer. So they start a job and return at once; `get_result` waits up to 50 seconds and then says how far it is. One job runs at a time in a project folder, also if several agents have started their own server, because an engine run needs most of the memory.
- **A job ends with the server.** Closing the agent's session stops it, and its container within a few seconds. Its runs stay in the registry and count. A verdict can't be resumed, so keep the session open for the hours it takes.
- **Mistakes come back as errors the agent can read**, before anything runs where possible. Unknown arguments are refused too. Input that is refused before the engine starts is not a trial. When a job fails, the error says how many trials the registry holds now.
- **The only way in (P8.2).** There is no command line for backtests. Only the engine adapter starts containers, and the engine interface writes the registry entry before it calls the adapter. `tests/unit/test_only_way_in.py` locks both. Runs on real data are refused if they would be logged anywhere but in the registry of the project folder that holds the snapshot, also for a copy of one of this project's snapshots, and through links: in a git worktree whose `data` folder is a link, start the server with `--home` and the main project folder. So don't move `data` elsewhere and link to it.
- **What this can't prevent.** Whoever can write files on this computer can start Freqtrade by hand with a command of their own, edit the record of a snapshot so that it counts as made up, or work in a second project folder. No registry entry shows that here. If somebody finds good values that way and then asks for a verdict, the trial count is too low and the verdict too lenient. So don't.
- **No tool takes a folder, a key or an order.** Runs always go into the project's own registry. There is nothing for live trading (Rule S1).
- **The holdout is off limits**, for every tool and by date.
- `--home DIR` starts the server on another project folder with made-up data. Runs there are logged in that folder's `registry/dev/` and never give a PASS (Rule I2). Real data is logged only in the registry of the folder that really holds it, whatever `--home` says.
