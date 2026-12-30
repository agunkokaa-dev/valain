# mcp_server

The way in for AI agents: an [MCP](https://modelcontextprotocol.io) server over standard input and output. Only this package may import the `mcp` SDK (D-025).

| Tool | What it does | Trials |
|---|---|---|
| `list_data` | Frozen snapshots, their coins with first and last day, the practice and exam days, how many exams were taken, and the whole universe with its delisted coins | none |
| `list_ideas` | The ideas that you saved in the app: time, coin, price, reason, and the tries counted for each | none |
| `strategy_language` | The description of the strategy language (`docs/spec/dsl.md`) | none |
| `compile_strategy` | Checks a strategy text: its hash and tunable values, or the first mistake with line and column | none |
| `hand_in_draft` | Hands a strategy text in for you to read in the app, in plain words, with what the agent added marked. Starts nothing (P10.27) | none |
| `start_backtest` | Bias checks, then one backtest at normal and at double fees, priced with the real costs. Saves a page with every trade on candles | 1 |
| `start_hyperopt` | Bias checks, then many combinations of the tunable values, priced with the real costs | 1 per combination |
| `start_verdict` | The whole path. On real data it uses practice days only, and the result is titled PRACTICE. `open_exam` is refused for now (D-034) | all its runs |
| `get_result` | The result of a job, or how far it is | none |
| `list_jobs` | The last 20 jobs, also those of earlier sessions, and how far each is | none |

- **Practice and exam (P7.9).** On real data an idea is improved on the days up to 2023-12-31, as often as one likes. `start_backtest` and `start_hyperopt` refuse later days. 2024 and 2025 are for exams only, and those are closed: as long as D-034 stands, `start_verdict` with `open_exam=true` is refused on real data, however often it is asked for (P10.16, `docs/spec/verdict-rule.md` §4).
- **Tries of an idea (P10.3).** The three `start_` tools take the number of a saved idea as `idea`. It must exist, and every run then carries it in the registry (`docs/spec/ideas.md`). Leave it out for anything else. If you set the most tries for an idea there, a run that would go past it is refused before anything starts. No tool can save an idea or change that number: that is up to you, in the [app](../app/README.md).
- **The ceiling (P10.16).** You can set one more number there: the most tries of all runs on real data together, with an idea or without. A run that would go past it is refused before its job is written. If the file with these numbers is damaged, no run on real data starts. After an update of Valain, start the session of your agent again: a server that is still running has the old limits. This holds back an agent that can't change files, no other.
- **Jobs.** Backtests, hyperopts and verdicts take minutes to hours, longer than most clients wait for an answer. So they start a job and return as soon as it runs; `get_result` waits up to 50 seconds and then says how far it is. One job runs at a time in a project folder, also if several agents have started their own server, because an engine run needs most of the memory.
- **A verdict is saved as three files** in `reports/verdicts/`: the report (`.md`), a page for the browser (`.html`), and all daily results (`.json`).
- **See the trades (P9.4).** A backtest and a practice verdict also save a page in `reports/practice/`: every trade on candles, with its stop, take-profit, reason and profit after costs (`docs/spec/practice.md`). An exam gets none, and exam days are never drawn.
- **Honest numbers (P9.5).** The same page, and the page of a verdict, compare the idea with simply holding the coins after fees and real funding, and show the risk that was in it. `get_result` says the comparison and the warnings in words for a backtest. `reports/practice/index.html` lists all results, newest first, without a ranking. For information only.
- **A job goes on without the server (P10.5).** It is done by a program of its own ([jobs](../jobs/README.md)), so you can close the agent's session. In a new one, `list_jobs` and `get_result` find it again. A job that was stopped or killed can't be resumed; its runs stay in the registry and count. Only you can stop one, no tool can.
- **Mistakes come back as errors the agent can read**, before anything runs where possible. Unknown arguments are refused too. Input that is refused before the engine starts is not a trial. When a job fails, the error says how many trials the registry holds now.
- **No way around the checks (P8.2, P10.26).** A run starts only through the [gate](../gate/README.md), also one from the app. There is no command line for backtests: the runner takes only the number of a job that the gate wrote down, and does no job twice. Only the engine adapter starts containers, and the engine interface writes the registry entry before it calls the adapter. `tests/unit/test_only_way_in.py` locks both. The one exception is a command for you alone: it replays a locked forward test after its last day and takes nothing but its number (`docs/spec/forward.md` §4, L.9). No tool reaches it. Runs on real data are refused if they would be logged anywhere but in the registry of the project folder that holds the snapshot, also for a copy of one of this project's snapshots, and through links: in a git worktree whose `data` folder is a link, start the server with `--home` and the main project folder. So don't move `data` elsewhere and link to it.
- **What this can't prevent.** Whoever can write files on this computer can start Freqtrade by hand with a command of their own, edit the record of a snapshot so that it counts as made up, or work in a second project folder. No registry entry shows that here. If somebody finds good values that way and then asks for a verdict, the trial count is too low and the verdict too lenient. So don't.
- **No tool takes a folder, a key or an order.** Runs always go into the project's own registry. There is nothing for live trading (Rule S1).
- **The holdout is off limits**, for every tool and by date. So are the days after it: they are for forward tests only, and no tool starts one or lists its snapshot (`docs/spec/forward.md`).
- **In the app's chat (P10.28)** the server is started with `--chat` and offers seven tools only: no `start_` tool is there. `--idea N` says which idea the chat is about, and every draft belongs to that one ([agent](../agent/README.md)).
- `--home DIR` starts the server on another project folder with made-up data. Runs there are logged in that folder's `registry/dev/` and never give a PASS (Rule I2). Real data is logged only in the registry of the folder that really holds it, whatever `--home` says.

## Connect an agent (P8.3)

Once, in the project's root folder (where `CLAUDE.md` is): `make setup`. For real data a human also runs `make data` (Rule D2). Docker must be running. All files below belong in that root folder too.

**Claude Code** reads `.mcp.json`, which is already there. Start `claude` in the root folder and approve the server `valain` when it asks. If `uv` isn't on your PATH, set the variable `UV` to its full path first.

**Cursor** reads `.cursor/mcp.json`. Create it (git ignores it). This is written from Cursor's documentation and was not tried in Cursor yet:

```json
{
  "mcpServers": {
    "valain": {
      "command": "uv",
      "args": ["run", "--locked", "--project", "${workspaceFolder}", "python", "-m", "valain.mcp_server.server"]
    }
  }
}
```

If `uv` isn't on your PATH, put its full path in `command`.

**Any other MCP client:** the command of `.mcp.json`, started in the root folder.

## Try it without market data

`make demo` writes a project folder with made-up BTC prices to `build/demo`. Without `make`: `uv run python tests/fixtures/make_demo.py build/demo`. The folder has its own `mcp.json`, so nothing else has to be changed:

- Claude Code: `claude --mcp-config build/demo/mcp.json --strict-mcp-config`
- Cursor: copy `build/demo/mcp.json` to `.cursor/mcp.json`, and put the file from above back afterwards.

Then ask, for example:

> Use the valain-demo tools to take one trading idea to a verdict. Use only the snapshot that list_data marks as made-up data; if there is none, stop. The idea: on 1h candles, go long when the close is above a moving average of the closes, and leave when it falls below it again. Let the length be tunable. Stoploss 5%. Use BTCUSDT, 20 epochs, and start exactly one verdict.

The verdict takes about five minutes. Before the first one, Docker downloads Freqtrade once (about 300 MB). It is never a PASS, because runs on made-up data don't count.
