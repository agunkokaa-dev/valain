# Valain

Valain checks trading ideas for perpetual futures on past data, and tells you whether a result was found honestly. An AI agent writes the idea in a small language. Valain backtests it with [Freqtrade](https://www.freqtrade.io), counts every attempt, adds the real costs, and answers PASS, NOT PROVEN or FAIL with the reasons.

It exists because a backtest that looks good is easy to make by accident: by trying many variants, by peeking at future prices, by leaving out coins that died, or by forgetting costs. Valain is built to catch these.

- **It is not a trading bot.** It places no orders and takes no API keys.
- **A PASS is not a promise.** It only says that a result on past data survived these checks. Nothing here says that a strategy will earn money.
- **NOT PROVEN is no PASS.** The idea earned money on the tested days, but the evidence isn't enough to rule out luck. That is no reason to trade it.

## What it does

| Part | What it guards against |
|---|---|
| **Data guard** | Bad or changing data. It compares two downloads row by row, checks quality, and freezes a snapshot with a hash. Delisted coins stay in. The year 2026 is held back and off limits. Later days are for forward tests only. |
| **Strategy language** | Code that looks into the future. Ideas are written in a [small language](docs/spec/dsl.md), not in Python, and every strategy must pass Freqtrade's bias checks. |
| **Trial registry** | Forgotten attempts. Every backtest is logged and counted, failed ones included. Each entry holds the hash of the one before, so an edited entry shows. |
| **Costs** | Results that only exist without costs. Funding, fees, market impact and liquidations are priced per trade, and once more with double fees. |
| **Practice and exam** | Fitting an idea to the days that judge it. On real data you may improve an idea freely on the days up to 2023, and a verdict on them is always titled PRACTICE. Only an exam uses 2024 and 2025. It has to be asked for, and every exam is counted. |
| **Verdict** | Luck. An idea passes only with a deflated Sharpe ratio of at least 0.95 and a probability of overfitting of at most 0.05, on days it was not tuned on. See [the rule](docs/spec/verdict-rule.md). |

## Start

You need [Docker](https://docs.docker.com/get-docker/), [uv](https://docs.astral.sh/uv/), Git and `make`, and memory for Docker (tested with 4 GB). On Windows, use WSL and a short path: Docker Desktop can't open very deep folders. The demo also works without it and without `make`: run `uv sync --locked`, then `uv run python tests/fixtures/make_demo.py build/demo`.

```bash
git clone https://github.com/agunkokaa-dev/valain.git
cd valain
make setup
```

### Try it without market data

```bash
make demo
```

This writes a project folder with made-up BTC prices to `build/demo`. Then [connect your agent](src/valain/mcp_server/README.md#try-it-without-market-data) to it and ask for a verdict on an idea in plain words. The answer takes about five minutes. Before the first one, Docker downloads Freqtrade once (about 300 MB). It is never a PASS there, because made-up data doesn't count.

### With real data

```bash
make data
```

Run this yourself, not through an agent. The one command runs the whole data guard, and freezes a snapshot of five coins in `data/snapshots/`. Three of them come from two sources, which are compared row by row. The other two are delisted and exist only in Binance's archive, so nothing confirms those. It needs a connection that can reach Binance, a few hours, and about 3 GB.

- It stops at the first error. Run it again to go on, until the snapshot is there. Its last step, `make listing`, adds the delisted coins to the market list, so that Freqtrade can trade them. If only that failed, run it alone.
- After that, cut the holdout yourself, once: the days of 2026 are copied into a folder that no agent may open. They are also still in `data/raw`, so no agent may open that either. Move it to a place that your agent can't read if you want to be sure. The command is in [data-guard.md](docs/spec/data-guard.md#11-frozen-snapshot-p26), section 11. Until then, `make data` refuses to download newer days.
- Differences between the sources and smaller gaps don't stop it. Read `reports/audit/`, and `warnings` in the snapshot's `.json` file.

The archive of Binance Vision is licensed for non-commercial use (CC BY-NC-SA 4.0). You download it for yourself. Don't pass on the data or a snapshot made from it.

Then [connect your agent](src/valain/mcp_server/README.md#connect-an-agent-p83) to this folder instead of the demo. A verdict on real data takes hours. By default it is practice: it uses the days up to 2023-12-31 and can't be a PASS. The exam on 2024 and 2025 is closed for now: the server refuses it (D-034).

### Open the app

Run `make app`. It opens a page in your browser that only this PC can reach. Its first page answers five questions about a coin, such as which way it went over the last weeks and which side pays the other. Three of them need 28 days from 2027 on, so their first answers come on 29 January 2027. There you also watch the live market, from Binance's public data, and save an idea with its reason. You can read the rules of an example, an earlier run or a draft of your agent in plain words, and test them with one press on **Run**, on practice days. If Claude Code is on your PC, you can talk to it there: it writes the rules, and [it can't start anything](src/valain/agent/README.md). You also watch the runs, and see all tries of an idea side by side ([what works](src/valain/app/README.md)). Every run is checked and counted the same way, whoever starts it. If you set Valain up in Windows itself instead of WSL (`uv sync --locked`), double-click `Valain.cmd`.

### Look at the trades

Each backtest and each practice verdict saves a page in `reports/practice/`. It shows every trade on candles, what simply holding the same coins would have brought after fees and real funding, and how much could have been lost. `reports/practice/index.html` lists all results, newest first and without a ranking. [Here is one with made-up prices](docs/example-practice.html); download it and open it in a browser. How it works: [docs/spec/practice.md](docs/spec/practice.md). The pages stay on your PC. No check uses them.

### Test an idea on days that don't exist yet

A forward test locks one idea with all its numbers, puts a fingerprint of it on GitHub, waits, and then replays the days once. No bot runs. The first one is a rehearsal of 30 days that tests Valain itself. [The steps](docs/forward-steps.md), and [the public list of all tests](docs/forward-tests.md).

## Known limits

- **No full verdict on real data is final yet.** The practice days in it may have been fitted, and we found no rule that judges the exam days alone well enough ([the study](docs/spec/exam-rule.md)). So an exam can only turn an idea down. Only days that nobody has seen yet can confirm one: that is a forward test, and none has been run yet.
- **The exam days are only as fresh as you keep them.** Our own first verdict already used them once. Whoever knows the prices of 2024 and 2025, a person or an AI model, has seen them, and Valain can't tell.
- Delisted coins need the last step of `make data` ([data-guard.md](docs/spec/data-guard.md#13-trading-delisted-pairs-p28), section 13). A verdict on real data without them names them as missing. What was open when a coin was delisted is settled at its last price in our data, which isn't exactly what Binance paid.
- An idea that works equally well with every value it tunes nearly always fails the overfitting check, even with a strong edge. We saw it [on made-up prices](docs/spec/verdict-rule.md#5-can-it-recognise-a-real-edge-p75). Such an idea gets NOT PROVEN, like one that was only lucky. The verdict can't tell them apart.
- The universe is five hand-picked coins, not a fair sample of all Binance perps. So even a verdict without "not final" can carry selection bias.
- The holdout is not opened by any code yet, so no verdict has been confirmed on it.
- Valain only counts what runs through it, in one project folder. It can't see attempts made elsewhere, in a new clone, or before a log was cut off or rebuilt. With any of those, a verdict is too lenient.
- **It can't see that somebody looked at the prices first.** In our simulations a rule read off the tested days, without any skill, could get past both the Sharpe and the overfitting check: in 98% of the cases if the range of its values was shaped for that ([the study](docs/spec/second-check.md#3-the-attempt-to-trick-the-leading-candidate)). Only days that nobody has looked at can tell.
- Market impact is an estimate from candles, not from order books. The spread between bid and ask isn't charged.
- The comparison with holding the coins is information, not a check. When prices fall, doing nothing is better than holding, so doing better than holding proves nothing.
- **Cursor is untested.** So far only Claude Code has driven Valain. The instructions for Cursor come from its documentation.
- This is early software. Expect changes.

## More

- [docs/spec](docs/spec): how each part works, and why
- [docs/demo.md](docs/demo.md): one idea, from the question to the verdict
- [docs/example-report.html](docs/example-report.html): the page that comes with every verdict, here with made-up prices. GitHub shows only its text, so download it and open it in a browser
- [docs/example-practice.html](docs/example-practice.html): the page with every trade that comes with a backtest, also with made-up prices
- [docs/examples](docs/examples): example strategies
- [docs/release-v0.1.md](docs/release-v0.1.md): what is in version 0.1, and its known limits
- [docs/DECISIONS.md](docs/DECISIONS.md) and [docs/PROGRESS.md](docs/PROGRESS.md): what was decided and done
- [CLAUDE.md](CLAUDE.md): the rules for everybody who changes this code, human or AI

`make check` runs the tests, `make test-integration` runs those that need Docker.

Licence: [GPL-3.0](LICENSE).
