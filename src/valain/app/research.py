"""What the Research page gets to know (P10.7): the ideas, their runs, and the most tries of each.

It ranks nothing and starts nothing. Nothing of an exam is told, only how many an idea took.
"""

import re
from pathlib import Path
from typing import Any

from valain.jobs import files
from valain.registry.ideas import overview
from valain.registry.limits import limits

ABOUT = ("kind", "strategy", "source", "made_up", "pairs", "timeframe", "days", "idea", "time")
FOUND = ("answer", "costs", "honest", "luck", "saved")


def everything(home: Path) -> dict[str, Any]:
    """ValueError if a log or the limits can't be read."""
    registry = home / "registry"
    known, most = overview(registry), limits(registry)
    for idea in known["ideas"]:
        idea["most"] = most.get(idea["number"])
    return {**known, "runs": _runs(home, {False: known["tries"], True: known["made_up"]})}


def _runs(home: Path, total: dict[bool, int | None]) -> list[dict[str, Any]]:
    """Newest first, without exams and without those whose file can't be read. tries: how many the
    registry holds for this run, also if it died; None if that isn't known. total: how many it
    holds now, on made-up data or not."""
    found = []
    for number in reversed(files.numbers(home)):
        try:
            job = files.load(home, number, whole=False)
        except ValueError:  # the Backtest page says so
            continue
        # One run at a time: what a log held when the next run began, less what it held at first.
        made_up = job.asked["made_up"]
        began = job.steps and job.steps[0]["event"] == "begin"
        before = job.steps[0].get("trials") if began else total[made_up]
        after, total[made_up] = total[made_up], before
        if job.asked["exam"] is None:
            tries = None
            if before is not None and after is not None and after >= before:
                tries = after - before
            about = {k: job.asked.get(k) for k in ABOUT} | {k: job.end.get(k) for k in FOUND}
            found.append({"number": number, "state": job.state, "tries": tries, **about})
    return found


def practice_page(home: Path, name: str) -> bytes | None:
    """A page of reports/practice, or nothing. Exams have none there."""
    path = home / "reports" / "practice" / f"{name}.html"
    if not re.fullmatch(r"[\w-]{1,200}", name) or not path.is_file():
        return None
    return path.read_bytes()
