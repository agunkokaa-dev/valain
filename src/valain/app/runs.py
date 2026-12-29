"""What the Backtest page gets to know about the jobs (P10.6), from their files in build/jobs/.

It reads them, and can ask a runner to stop. Starting one is in work.py (D-043).
"""

from collections.abc import Mapping
from pathlib import Path
from typing import Any

from valain.jobs import files

ABOUT = ("kind", "strategy", "source", "made_up", "pairs", "timeframe", "days", "idea")
MONEY = ("wallet", "stake_amount", "max_open_trades")


def _told(home: Path, job: files.Job) -> dict[str, Any]:
    """Of an exam only its number and the window it is at (D-034): no name, day, value or result."""
    told = {
        "number": job.number,
        "exam": job.asked["exam"],
        "state": job.state,
        "stopping": job.state == "running" and files.path(home, job.number, "stop").exists(),
    }
    if job.asked["exam"] is None:
        return {**told, **{k: job.asked.get(k) for k in ("time", *ABOUT, *MONEY)}}
    at: Mapping[str, Any] = next((s for s in reversed(job.steps) if s["event"] == "window"), {})
    numbers = {k: at.get(k) for k in ("window", "of")}
    return {**told, **{k: v if isinstance(v, int) else None for k, v in numbers.items()}}


def listed(home: Path) -> list[dict[str, Any]]:
    """All of them, the newest first."""
    # shortcut: it opens every file each time, about 0.4 ms each. With some 1,000 runs, keep what is
    # known of the ended ones.
    found = []
    for number in reversed(files.numbers(home)):
        try:
            found.append(_told(home, files.load(home, number, whole=False)))
        except ValueError as e:
            found.append({"number": number, "error": str(e)})
    return found


def one(home: Path, number: int, after: int = 0) -> dict[str, Any]:
    """One job, with its steps from number `after` on. ValueError if it can't be read."""
    job = files.load(home, number)
    steps = [] if job.asked["exam"] is not None else list(job.steps[after:])
    return {**_told(home, job), "steps": steps}


def stop(home: Path, number: int) -> dict[str, Any]:
    """The human wants no more of it. What it tried so far stays in the record."""
    files.stop(home, number)
    return one(home, number)
