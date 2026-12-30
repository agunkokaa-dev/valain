# gate

The one door to a run (P10.26). Whoever asks for one comes through here: your agent through the [MCP server](../mcp_server/README.md), and you through the [app](../app/README.md). Both get the same checks from the same code, so the same rules give the same job, and every run lands in the same record.

| File | What it does |
|---|---|
| `checks.py` | What must be right before a run starts: the rules, the coins, the days. It starts nothing |
| `gate.py` | `Gate`: the limits of tries, one run at a time, writing the job down, starting the [runner](../jobs/README.md) |
| `drafts.py` | Rules that an agent hands in for you to read (P10.27). They start nothing |

What is checked, in this order:

1. The rules are valid and compile, and their name isn't too long.
2. The snapshot is there, each coin is in it, the money makes sense, and the engine can trade the coins.
3. The rules are the ones that were read, if the app asks: it sends the fingerprint (DSL hash) of what it showed.
4. The days are practice days (up to 2023-12-31 on real data), and every coin has data on all of them.
5. The idea exists, if one is named.
6. The engine can run: Docker is open. This starts no container.
7. Nobody has just asked for the very same from the same page. Then that job is given back, and nothing starts. One that failed or was stopped doesn't count.
8. No other run is going.
9. The run fits the most tries of its idea, and the ceiling for all tries.

Who doesn't get through gets `Refused`, with a text that says why, a kind and its facts, so the app can say it in words of its own. Then nothing was written down, and no try was used. Only if the runner itself can't be started is there a job, marked as failed.

## Drafts

A draft is a file in `build/drafts/`, `000001.json` and so on, that is written once and never changed. The format is `valain-draft-v1`:

| Key | Value |
|---|---|
| `number`, `time` | Counted up, and the time in UTC |
| `idea` | The number of the saved idea, or `null` |
| `strategy`, `source` | Its name and its text. Only a text that compiles gets in |
| `added` | What the agent says that the idea doesn't have: names of `let`, or parts such as `stoploss` |
| `note` | What it wants to tell you, up to 1,000 letters |

To change something, the agent hands in a new one. The app shows a draft in plain words and marks what is in `added`. If one for the same idea came in after you opened a draft, an example or an earlier run for it, Run refuses and shows the new one. The files may be deleted, and nothing that has run depends on them.

## The last door

The engine interface and the runner check the days and the compiler's mark again. They are the last door, this is the first.
