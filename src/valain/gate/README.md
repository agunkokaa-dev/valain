# gate

The one door to a run (P10.26). Whoever asks for one comes through here: your agent through the [MCP server](../mcp_server/README.md), and you through the [app](../app/README.md). Both get the same checks from the same code, so the same rules give the same job, and every run lands in the same record.

| File | What it does |
|---|---|
| `checks.py` | What must be right before a run starts: the rules, the coins, the days. It starts nothing |
| `gate.py` | `Gate`: the limits of tries, one run at a time, writing the job down, starting the [runner](../jobs/README.md) |

What is checked, in this order:

1. The rules are valid and compile, and their name isn't too long.
2. The snapshot is there, each coin is in it, the money makes sense, and the engine can trade the coins.
3. The days are practice days (up to 2023-12-31 on real data), and every coin has data on all of them.
4. The idea exists, if one is named.
5. No other run is going.
6. The run fits the most tries of its idea, and the ceiling for all tries.

Who doesn't get through gets `Refused`, with a text that says why. Then nothing was written down, and no try was used. Only if the runner itself can't be started is there a job, marked as failed.

The engine interface and the runner check the days and the compiler's mark again. They are the last door, this is the first.
