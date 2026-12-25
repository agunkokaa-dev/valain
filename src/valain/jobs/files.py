"""The file of a job (P10.5): what was asked for, every step, and how it ended.

The MCP server writes the first line, the runner all others. This module starts nothing and opens
no data, so the app may use it. Format: README.md in this folder.
"""

import json
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from valain.registry.trials import busy

FORMAT = "valain-job-v1"
RUNNING = Path("build", "job.lock")  # held by the runner, so the system knows if it is alive
STARTING = Path("build", "jobs.lock")  # held by the MCP server until the runner has begun


@dataclass(frozen=True)
class Job:
    number: int
    asked: Mapping[str, Any]
    steps: tuple[Mapping[str, Any], ...]
    state: str  # running, done, failed, or stopped: by the human, or because the runner died

    @property
    def end(self) -> Mapping[str, Any]:
        """The last step of a job that ended by itself or was stopped by the human, or nothing."""
        return self.steps[-1] if self.steps and self.steps[-1]["event"] == "end" else {}


def path(home: Path, number: int, kind: str = "jsonl") -> Path:
    return home / "build" / "jobs" / f"{number:06}.{kind}"


def numbers(home: Path) -> list[int]:
    return sorted(int(p.stem) for p in path(home, 0).parent.glob("*.jsonl") if p.stem.isdigit())


def create(home: Path, asked: Mapping[str, Any]) -> int:
    """Write a new job. Returns its number."""
    number = max(numbers(home), default=0) + 1
    path(home, number).parent.mkdir(parents=True, exist_ok=True)
    path(home, number).open("x").close()  # never over another one
    add(home, number, "asked", format=FORMAT, job=number, **asked)
    return number


def add(home: Path, number: int, event: str, **facts: object) -> None:
    step = {"event": event, "time": f"{datetime.now(UTC):%Y-%m-%dT%H:%M:%SZ}", **facts}
    line = json.dumps(step, separators=(",", ":"), allow_nan=False) + "\n"
    with path(home, number).open("a", encoding="utf-8", newline="\n") as f:
        f.write(line)


def _read(
    home: Path, number: int, whole: bool
) -> tuple[dict[str, Any], tuple[dict[str, Any], ...]]:
    try:
        text = path(home, number).read_bytes().decode("utf-8")
        lines = text[: text.rfind("\n") + 1].splitlines()  # the last one may still be written
        lines = lines if whole else lines[:2] + lines[2:][-2:]
        asked, *steps = map(json.loads, lines)
        if asked["format"] != FORMAT:
            raise ValueError(f"its format is {asked['format']}, not {FORMAT}")
        if not isinstance(asked["exam"], int | None) or not all(s["event"] for s in steps):
            raise ValueError("a line is not as it should be")
    except FileNotFoundError:
        raise ValueError(f"there is no job {number}") from None
    except (OSError, KeyError, TypeError, ValueError) as e:  # str(e): repr can hold all the text
        why = f"{type(e).__name__}: {e}"
        raise ValueError(f"the file of job {number} can't be read: {why}") from None
    return asked, tuple(steps)


def load(home: Path, number: int, whole: bool = True) -> Job:
    """ValueError if there is no such job, or its file can't be read. Not whole: only its first and
    its last two steps, which is quick."""
    job = Job(number, *_read(home, number, whole), "running")
    if not job.end:
        if number == max(numbers(home)) and (busy(home / STARTING) or busy(home / RUNNING)):
            return job
        job = Job(number, *_read(home, number, whole), "stopped")  # it may have ended in between
    state = job.end.get("state")
    return Job(number, job.asked, job.steps, state if state in ("done", "failed") else "stopped")


def progress(job: Job) -> str:
    text, tried, tries = "starting", 0, 0
    for step in job.steps:
        if step["event"] == "try":
            tried += 1
        elif "text" in step:
            text, tried, tries = step["text"], 0, step.get("tries", 0)
    return text + (f", {tried} of {tries} combinations" if tries else "")


def stop(home: Path, number: int) -> None:
    """Ask the runner to stop. Only the human does that, in the app: no tool of the agent can."""
    if load(home, number).state != "running":
        raise ValueError(f"job {number} isn't running")
    path(home, number, "stop").touch()
