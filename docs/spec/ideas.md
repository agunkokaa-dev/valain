# Saved ideas (L5): format `valain-ideas-v1`

Code: `src/valain/registry/ideas.py`. An idea is what the human saw in the market and why it should work, written down **before** any test. So nobody can invent the reason afterwards, and every try can be counted for its idea.

## 1. The file

`registry/ideas.jsonl`, one for real and made-up data. It is a chain like the trial registry: the envelope (`scheme`, `seq`, `time`, `event`, `body`, `prev`, `hash`), canonical JSON, the hash, the lock and the check are those of [registry.md](registry.md) §2 and §4. Only these differ:

- `scheme` is `valain-ideas-v1`, and `event` is always `idea`.
- Lines are only ever added. An idea is never changed or deleted. A better version is a new idea.

## 2. Body

| Key | Meaning |
|---|---|
| `number` | The idea's number, from 1. Always `seq` + 1 |
| `coin` | 1 to 20 capital letters and digits. The app saves `BTC`, `ETH`, `SOL` or `WIF`: the USDT perpetual on Binance |
| `price` | The last price on the screen, in USDT. A decimal number (`123.0`, not `123`), more than 0 |
| `candle` | Length of the candles on the screen: `5s`, `1m` or `5m` |
| `reason` | Why it should work, 1 to 2,000 letters, without spaces around it |

There are no other keys. The time is that of the server when it saves (UTC), not one the page sends. The price comes from the page. Nobody checks it against Binance, so it is a note and never data for a test.

Check it: `uv run python -m valain.registry.ideas registry/ideas.jsonl`. It prints the number of ideas and the head. As with the trials, lines cut off the end only show if you noted the head: `--head`.

## 3. Tries of an idea

`start_backtest`, `start_hyperopt` and `start_verdict` take an optional `idea`, a number that must exist. Every run and bias check they start then has the key `idea` in its `start` line (registry.md §3), including all runs of a verdict.

- **Tries of an idea:** the `start` lines in `registry/main/trials.jsonl` with its number. `overview()` counts them, and the exams the idea took. Those in `registry/dev/` are shown apart, because made-up data says nothing about an idea.
- **It relies on the agent** to name the idea. A run without a number stays a try without an idea, and the Ideas page shows how many there are.
- **A run names the number only.** If the end of the log is cut off, a new idea could get the number of a lost one, with its tries. The noted head shows that, and so does the backup: it refuses a log that differs from its copy. Tries for a number that isn't in the log are told on the Ideas page.
- **It never changes a verdict.** The Deflated Sharpe Ratio counts all tries, with or without an idea.
- **The most tries (P10.7).** On the Research page you can set how many tries an idea may use. Before a run starts, the MCP server works out the most tries it can take (`needed()` in `validation/verdict.py` for a verdict) and refuses it if the tries so far and these together are more than that. Real and made-up data are counted apart, each against the same number. It is kept in `registry/limits.json`, `{"1": 500}`: no log, not chained, and you can change it at any time. If the file is damaged, no run for an idea starts. The backup copies it along with the logs (P10.10). Only runs that name the idea can be held back.
