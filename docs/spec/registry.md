# Trial registry (L5): format `valain-registry-v1`

Code: `src/valain/registry/trials.py`. Rules I1 and I2 in CLAUDE.md. **Frozen** (D-012): a different format needs a new scheme name and a human decision.

## 1. Files

- `registry/main/trials.jsonl`: runs on real snapshots. `registry/dev/trials.jsonl`: runs on synthetic data, which never feed a verdict.
- `bias.jsonl` in the same folders: the bias checks of P5.1, in the same format with `kind` `bias-check`. They aren't trials, so they have their own file and never change the trial count. The `result` holds `engine`, `findings` (empty if the strategy passed) and `metrics`.
- UTF-8, one entry per line, each line ending in `\n`. Lines are only ever added.

## 2. One line

| Key | Meaning |
|---|---|
| `scheme` | `valain-registry-v1` |
| `seq` | Line number, from 0 |
| `time` | UTC time of writing, `2026-12-23T10:00:00Z` |
| `event` | `start` or `finish` |
| `body` | See §3 |
| `prev` | `hash` of the line before; 64 zeros on the first line |
| `hash` | SHA-256 of this entry's canonical JSON without `hash` |

**Canonical JSON:** keys sorted, no spaces, non-ASCII characters as they are, no NaN or infinity, UTF-8. In Python: `json.dumps(e, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False)`. The line itself must be canonical too, so even a changed space is detected.

## 3. Body

A run is two lines, so a crash can't hide it:

- **`start`**, written before the run. Required: `kind` (e.g. `backtest`), `strategy`, `config`, `snapshot` (its hash), `timerange`. Extra keys are allowed, such as a seed, parameters or a DSL hash. Since P3.5 there is `engine`: its name and version, and the SHA-256 of the market list. Since P7.9 the runs and bias checks of an exam have `exam`, its name (the time it began). All others don't have the key. Since P10.3 a run or bias check for a saved idea has `idea`, its number ([ideas.md](ideas.md)); it doesn't change any count. Since L.7 a run of a forward test has `forward`, its number ([forward.md](forward.md) §1): it is a trial like any other, but never an exam. `count_exams()` in `src/valain/registry/exams.py` counts the exams (verdict-rule.md §4).
- **`finish`**: `trial` (the `seq` of its start), `status` (`ok` or `failed`) and `result` (any JSON object: metrics, engine version, hash of the trades, or the error).

The `result` of a finished **backtest** also holds `double_fees`: the same backtest at double fees, with the same keys plus `fee`, the fee charged per entry and exit as a fraction of the traded value (`null` if there were no trades). It isn't a trial of its own (D-017). Backtests logged before P5.2 don't have it.

A **hyperopt** (`kind`: `hyperopt`) has these two lines for every epoch. The `start` also holds `epochs` (how many were asked for), `seed`, `epoch` (its number) and, from the second epoch on, `first` (the `seq` of the first epoch's start). The parameters are in `result`. Only the first start is written before its epoch runs, because an engine may skip later ones; the others are written when their epoch is done, or when it fails.

**The trial count is the number of `start` lines.** Failed runs count, and so do aborted ones (a start without a finish).

## 4. What the check proves

`python -m uv run python -m valain.registry.trials registry/main/trials.jsonl` prints the counts and the **head** (the last hash).

- **Detected:** any changed, removed, inserted or reordered line, down to one byte.
- **Not detected by the chain alone:** lines cut off the end, or a log rebuilt from some line on with new hashes. Note the head somewhere else (a verdict report, a commit) and pass it as `--head`; the check fails if it is gone.
- A damaged or half-written log is never extended or repaired. The human decides what to do.

The app, and the runner after each job (P10.5), copy all logs to a folder that the human chooses (P10.4, `src/valain/registry/backup.py`). They go into `valain-backup/registry/` there. A copy is only replaced by a log whose chain is intact and that begins with the very same bytes. `registry/limits.json`, the most tries of each idea and of all together, is copied too (P10.10, P10.16). It is no log, so any whole file replaces its copy, but only if the log of the ideas, if there is one, was copied as well. `registry/backup.json` holds the folder, what went wrong the last time and, of each log, the last good copy; it is no log and isn't chained. The registry has only the hash of the rules, so the saved results, the round files and the files of the jobs are copied as well (P10.15), into `reports/` and `build/jobs/` beside it.

`registry/forward.jsonl`, the forward tests ([forward.md](forward.md) §2), is a log like the others, and is copied like them. The reports in `reports/forward/` are copied like those of the verdicts, and so are the market lists and margin tables in `registry/forward/`. The commands that lock or stop a forward test make a copy at their end, as the runner does after a job (L.2).

One writer at a time, through a lock on `trials.jsonl.lock`. The first append of a run checks the whole log (20,000 entries take about 3 s). Later ones check that the old part is still the same, byte for byte, and then only the new lines.
