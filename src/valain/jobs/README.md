# jobs

Every backtest, hyperopt and verdict is a job, and each job is done by a program of its own, the **runner** (D-037). So a run goes on when your agent's session ends, and you can see how far it is.

| File | What it does |
|---|---|
| `files.py` | Writes and reads the file of a job. It starts nothing, so the app may use it |
| `start.py` | Starts the runner. Besides the engine's adapter it is the only place that starts a program |
| `__main__.py` | The runner: takes the lock, does one job, writes how it ended, makes the backup and ends |
| `work.py` | What a job does: a backtest, a hyperopt or a verdict |

## How a job goes

1. The [gate](../gate/README.md) checks what is asked for, by your agent or by you in the app, writes the job into `build/jobs/` and starts the runner. Nothing else starts one.
2. The runner writes every step into the file of the job. `get_result` and `list_jobs` read it, also after a restart of the server.
3. At the end it writes the result for the agent, and copies the record to your backup folder, if you chose one in the app.

- **One run at a time** in a project folder, as before: an engine run needs most of the memory. The runner holds the lock on `build/job.lock` while it works.
- **A run that died** (it was killed, or the PC was shut down) shows as `stopped`. The system releases the lock of a dead program, so this can't be wrong for long. Its tries are in the registry and count. Nothing resumes it.
- **Stopping a run:** an empty file `NUMBER.stop` beside the job asks the runner to stop. It looks once a second, ends the container, and the try that was under way is logged as failed. If Docker hangs, it gives up after a minute, without a backup. A stop that comes when only saving is left is too late: the run ends as `done`. No tool of the agent can stop a run.
- **If you delete `build/jobs/`**, the steps are gone and the numbers start at 1 again. No try is lost: those are in `registry/`. Don't do it during a run: its result can't be found by its number any more. No new run starts before the old one has ended.

## The files

In `build/jobs/`, for job 7:

| File | What it holds |
|---|---|
| `000007.jsonl` | The job and its steps, one JSON object per line (below) |
| `000007.txt` | The result as text, for `get_result` |
| `000007.log` | What the runner printed: an error of Python, and how the backup went |
| `000007.stop` | There if somebody asked it to stop |

Every line has `event` and `time` (UTC). The first is `asked`, with `format`: `valain-job-v1`. A file with another format is refused. A new format gets a new name.

| `event` | What else is in it |
|---|---|
| `asked` | `job` (its number), `kind` (`backtest`, `hyperopt`, `verdict`), `what` (a line for people), `strategy`, `source`, `snapshot`, `made_up`, `pairs`, `timeframe`, `max_open_trades`, `stake_amount`, `wallet`, `idea` and `exam` (a number or `null`). A backtest and a hyperopt have `days` (first and last), a hyperopt and a verdict `epochs` and `seed` |
| `begin` | The runner has begun: `pid`, and `trials`, how many the registry held before (`null` if it can't be read). One job runs at a time, so the tries of a job are what the registry held at the next `begin` of a job with the same `made_up` (real and made-up data have logs of their own), less this. That is right for a job that died, too |
| `say` | `text` |
| `plan` | `windows` of a verdict: each with `train` and `test` (first and last day) and `pairs` |
| `train` | A search begins: `window`, `of`, `tries` (how many combinations), `text` |
| `try` | One combination: `params`, `trades`, `profit` (USDT) and `sharpe` (per year), both after real costs |
| `test` | A test begins with the values that were found: `window`, `params`, `text` |
| `tested` | Its result after real costs: `window`, `trades`, `profit`, `days` (what the account won or lost each day). A backtest has one |
| `configurations` | The random configurations of a verdict begin: `tries`, `text`. The `try` lines after it are theirs |
| `end` | `state`: `done`, `failed` or `stopped`. A finished backtest or verdict also has `costs`, as in the saved results; `honest`, with the deepest fall (USDT, and as a share of the highest balance before it), the largest fall in percent (`worst_fall_share`), how accounts that start in different months would have done at normal fees (`survival`, [practice.md](../../../docs/spec/practice.md) §5, here without `double`; both are missing in files from before P9.6, and `null` if they could not be worked out) and what holding the same coins gave; and `saved`, the name of its page in `reports/practice/`. A verdict has `answer`, `reason` and `luck`: the yearly Sharpe ratio that the best of so many `trials` reaches by luck alone, `expected_best()` with the count and the variance of this verdict. One that failed says `why` |

**An exam** (D-034) has only `asked`, `begin`, `end`, and one `window` line per window, with its number. No day, value or result of it is written here. The report of the exam is in its `.txt`, because `get_result` gives it to the agent, and in `reports/verdicts/`.

These files are for looking only. The verdict is worked out from the engine's results, never from them, and a step that can't be written is left out.

## Limits

- **An agent's program can take the runner with it.** On Windows a program can put all that it starts into one group that ends with it, and forbid leaving that group. The Python version of the MCP SDK does that. The answer of `start_` then says that the run dies with the session.
- A PC that sleeps pauses the run. A shutdown ends it.
- Whoever can write into `build/jobs/` can write a wrong step, or ask a run to stop. That changes no result and no count.
