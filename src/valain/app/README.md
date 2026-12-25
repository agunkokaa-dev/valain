# The local app

Valain's own screen. It runs on your PC and answers only this PC. It can't start a backtest, a hyperopt, a verdict or an exam: your agent does that through the [MCP server](../mcp_server/README.md), so every run is counted. It has no place for an API key and no way to place an order.

## Start

- **Windows:** double-click `Valain.cmd` in the project folder. It needs neither `make` nor `uv` on the PATH, only the folder `.venv` that `uv sync --locked` makes in Windows.
- **WSL:** its setup is another one, and one folder can hold only one of them. Start the app there, with `make app`.
- **Anywhere:** `uv run python -m valain.app`, or `make app`

The browser opens <http://127.0.0.1:8017/>. To stop the app, close its window or press Ctrl+C. Starting it twice opens the page of the one that runs.

| Option | What it does |
|---|---|
| `--home DIR` | Uses another project folder, such as `build/demo` with made-up data |
| `--port N` | Listens on another port, if 8017 is taken |
| `--no-browser` | Starts without opening the page |

## Pages

| Page | State |
|---|---|
| Live market, Ideas, Research, Backtest, Forward test | later |

## What keeps others out

- It listens on 127.0.0.1, which other computers can't reach.
- Any website that is open in your browser can send requests to 127.0.0.1 too. So a request is refused if it names another host, comes from another website, or changes something without saying where it comes from (`Guard` in `server.py`).
- A page may only load the app's own files and connect to Binance's public stream (`SAFE` in `server.py`). Scripts and styles inside a page are blocked, so text that somebody typed can never run.
- It can't keep out other programs on your PC. Whatever runs there can send any request, and could also open the project folder itself.
- `test_the_app_can_not_start_a_run`: the app imports no part of Valain that runs or judges anything.
