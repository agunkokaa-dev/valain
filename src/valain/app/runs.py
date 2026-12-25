"""What the Backtest page gets to know about the jobs (P10.6), from their files in build/jobs/.

It reads them, and can ask a runner to stop. It can't start one (D-035).
"""

from collections.abc import Mapping
from pathlib import Path
from typing import Any

from valain.jobs import files

# shortcut: every question reads that many whole files (about 0.3 MB for a long verdict). Keep what
# is known of the ended ones if that gets slow. An older job opens by its number, /backtest#7.
LISTED = 20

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
    return {**told, "window": at.get("window"), "of": at.get("of")}


def listed(home: Path) -> list[dict[str, Any]]:
    """The newest first."""
    found = []
    for number in reversed(files.numbers(home)[-LISTED:]):
        try:
            found.append(_told(home, files.load(home, number)))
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
