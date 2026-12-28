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
| `reason` | Why it should work, 1 to 2,000 letters, without spaces around it. The form writes it (§2.1) |

There are no other keys. The time is that of the server when it saves (UTC), not one the page sends. The price comes from the page. Nobody checks it against Binance, so it is a note and never data for a test.

Check it: `uv run python -m valain.registry.ideas registry/ideas.jsonl`. It prints the number of ideas and the head. As with the trials, lines cut off the end only show if you noted the head: `--head`.

### 2.1 What the form writes

Since P10.14 the page has a form instead of one box, and joins its parts into `reason`: one line each, in this order. The format doesn't change. An older idea is free text and stays valid, and the server takes any text: these lines are a habit of the page, not a rule of the log.

| Line | From the field | Must be there |
|---|---|---|
| `Saw: ` | What I saw | yes, with a number |
| `Who acts, and why: ` | Who is forced or tempted to act, and why | yes |
| `Should happen: ` | What should happen next, and within how long | yes, with a number |
| `Wrong if: ` | What result would prove me wrong | yes |
| `Should not work when: ` | When it should not work | no |
| `Boring explanations: ` | Two boring explanations | no |
| `Data needed: ` | The ticked boxes | yes, at least one |
| `Can it be tested: ` | The answer of the badge at that moment | yes |

- The Ideas page takes the text apart again by the same labels (`parts()` in `words.mjs`), and shows any other text whole.
- An optional field that is empty has no line. A line break inside a field becomes a space, so no field can begin a line with the label of another one.
- The 2,000 letters are for the whole text, with the labels and the badge. Nothing is cut: a text that is too long can't be saved.
- "With a number" means that there is a digit. Whether it is a sensible one, nobody checks.

**The badge** follows only from the boxes and the coin (`badge()` in `src/valain/app/static/words.mjs`). It says whether the data is there, not whether the idea is good. The first row that fits counts:

| Boxes and coin | Answer |
|---|---|
| Open interest, forced closes or waiting orders | Can’t be tested: there is no test data about it |
| Buyers minus sellers | Not yet: it waits for P10.8 and P10.9 |
| Only candles, volume or funding, for ETH | Not on ETH: it isn't in the test data |
| The same, for WIF | Not on WIF: it was listed after the practice days end (D-033) |
| The same, for BTC or SOL | Can be tested today |

An idea that can't be tested may be saved all the same. The saved answer is the one of that day: it doesn't change when new data comes.

## 3. Tries of an idea

`start_backtest`, `start_hyperopt` and `start_verdict` take an optional `idea`, a number that must exist. Every run and bias check they start then has the key `idea` in its `start` line (registry.md §3), including all runs of a verdict.

- **Tries of an idea:** the `start` lines in `registry/main/trials.jsonl` with its number. `overview()` counts them, and the exams the idea took. Those in `registry/dev/` are shown apart, because made-up data says nothing about an idea.
- **It relies on the agent** to name the idea. A run without a number stays a try without an idea, and the Ideas page shows how many there are.
- **A run names the number only.** If the end of the log is cut off, a new idea could get the number of a lost one, with its tries. The noted head shows that, and so does the backup: it refuses a log that differs from its copy. Tries for a number that isn't in the log are told on the Ideas page.
- **It never changes a verdict.** The Deflated Sharpe Ratio counts all tries, with or without an idea.
- **The most tries (P10.7).** On the Research page you can set how many tries an idea may use. Before a run starts, the MCP server works out the most tries it can take (`needed()` in `validation/verdict.py` for a verdict) and refuses it if the tries so far and these together are more than that. Real and made-up data are counted apart, each against the same number. It is kept in `registry/limits.json`, `{"1": 500}`: no log, not chained, and you can change it at any time. If the file is damaged, no run for an idea starts. The backup copies it along with the logs (P10.10). Only runs that name the idea can be held back.
- **The ceiling (P10.16).** One number for all tries on real data together, with an idea or without, also set on the Research page. It is in the same file, `{"1": 500, "all": 8300}`. A run that would go past it is refused before its job is written. Without a ceiling all is as before. If the file is damaged, no run on real data starts; with a ceiling set that is also so if a log in `registry/` is damaged. Made-up data has no ceiling. It holds back an agent that can't change files; one with an editor could change the number.
