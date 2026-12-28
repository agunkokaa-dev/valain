"""What the Research page gets to know (P10.7): the ideas, their runs, and the most tries of each.

It ranks nothing and starts nothing. Nothing of an exam is told, only how many an idea took.
"""

import re
import time
from pathlib import Path
from threading import Lock
from typing import Any

from valain.jobs import files
from valain.registry.ideas import overview
from valain.registry.limits import ALL, limits

ABOUT = (
    *("kind", "strategy", "source", "made_up", "snapshot", "pairs", "timeframe", "days", "idea"),
    *("wallet", "stake_amount", "max_open_trades", "time"),
)
FOUND = ("answer", "costs", "honest", "luck", "saved")


LOGS = ("ideas.jsonl", "main/trials.jsonl", "dev/trials.jsonl", "main/bias.jsonl")
_turn = Lock()
_last: dict[
    Path, tuple[object, float, dict[str, Any]]
] = {}  # state of the logs, when to look again


def _checked(registry: Path) -> dict[str, Any]:
    """The overview, which checks every line of the logs. The page asks every few seconds, so it is
    only made anew if a log has changed, and takes at most a twentieth of the time."""
    # shortcut: all entries are in memory for a moment, some 10 MB per 1,000 lines. If the logs
    # get past 50,000 lines, check only the new ones.
    with _turn:
        now = [
            (p.stat().st_size, p.stat().st_mtime_ns) if p.exists() else 0
            for p in (registry / log for log in LOGS)
        ]
        seen, again, found = _last.get(registry, (None, 0.0, {}))
        if seen != now and time.monotonic() >= again:
            began = time.monotonic()
            found = overview(registry)
            _last[registry] = (now, time.monotonic() + 20 * (time.monotonic() - began), found)
        return found


def everything(home: Path) -> dict[str, Any]:
    """ValueError if a log or the limits can't be read."""
    registry = home / "registry"
    known, most = _checked(registry), limits(registry)
    ideas = [{**idea, "most": most.get(idea["number"])} for idea in known["ideas"]]
    runs, gone = _runs(home, {False: known["tries"], True: known["made_up"]})
    return {**known, "ideas": ideas, "most": most.get(ALL), "runs": runs, "gone": gone}


def _runs(home: Path, total: dict[bool, int | None]) -> tuple[list[dict[str, Any]], list[int]]:
    """Newest first, without exams; and the numbers of those whose file is gone or can't be read.
    tries: how many the registry holds for this run, also if it died; None if that isn't known.
    total: how many it holds now, on made-up data or not."""
    found: list[dict[str, Any]] = []
    gone = []
    for number in range(max(files.numbers(home), default=0), 0, -1):
        try:
            job = files.load(home, number, whole=False)
        except ValueError:  # gone or damaged: how many tries it had can't be told from the others'
            total = {False: None, True: None}
            gone.append(number)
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
    # The page asks every few seconds and needs this long table only for the newest result.
    told = set()
    for run in found:
        if (honest := run["honest"]) and honest.get("fall_share") is not None:
            if run["idea"] in told:
                honest.pop("survival", None)
            told.add(run["idea"])
    return found, gone


def practice_page(home: Path, name: str) -> bytes | None:
    """A page of reports/practice, or nothing. Exams have none there."""
    path = home / "reports" / "practice" / f"{name}.html"
    if not re.fullmatch(r"[\w-]{1,200}", name) or not path.is_file():
        return None
    return path.read_bytes()
