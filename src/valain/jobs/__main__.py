"""The runner (P10.5): a program that does one job and ends. python -m valain.jobs HOME NUMBER

The MCP server starts it. It holds the lock as long as it works, so there is one run at a time, and
everybody can see if it has died. Nothing resumes a job: its runs so far stay in the count.
"""

import os
import signal
import sys
from _thread import interrupt_main
from collections.abc import Callable, Iterator, Mapping
from contextlib import contextmanager
from pathlib import Path
from threading import Event, Thread
from typing import Any

from valain.engine.base import Engine
from valain.jobs import files
from valain.jobs.work import trials, work
from valain.registry.backup import Backup
from valain.registry.trials import locked

PATIENCE = 60.0  # seconds that the engine gets to end after a stop
LAST = 600.0  # seconds that the backup gets: a drive that hangs must not keep the runner


class Stopped(BaseException):
    """Like Ctrl+C: nothing on the way may take it for a result."""


@contextmanager
def stoppable(home: Path, number: int) -> Iterator[Callable[[], None]]:
    """Raises Stopped in here once the human has asked for it, until the function that it gives is
    called: from then on a stop comes too late."""
    over = Event()

    def stop(*_: object) -> None:
        if not over.is_set():
            raise Stopped("the human stopped it in the app")

    def watch() -> None:
        while not over.wait(1):
            if files.path(home, number, "stop").exists():
                interrupt_main()
                if not over.wait(PATIENCE):  # Docker hangs: its container ends with our pipe
                    files.add(home, number, "end", state="stopped")
                    os._exit(1)
                return

    signal.signal(signal.SIGINT, stop)
    Thread(target=watch, daemon=True).start()
    try:
        yield over.set
    finally:
        over.set()


def run(home: Path, number: int, safe: Callable[[], None], tool: Engine | None = None) -> None:
    """safe: called once the engine has done its work and only saving is left. tool: the engine,
    for tests; the pinned one if left out."""
    with locked(home / files.RUNNING):
        job = files.load(home, number)
        exam = job.asked["exam"]
        if job.steps:
            raise ValueError(f"job {number} was done before, and no job is done twice")
        files.add(home, number, "begin", pid=os.getpid(), trials=trials(home, number))
        facts: dict[str, object] = {}
        try:
            text, facts = work(home, number, safe, tool)
            state = "done"
        except Stopped as e:
            state, text = "stopped", str(e)
        except BaseException as e:  # whatever it is, the agent must hear of it
            state, text = "failed", f"{type(e).__name__}: {e}"
            facts = {} if exam else {"why": text}  # it could name an exam day
        finally:
            safe()
        files.path(home, number, "txt").write_text(text, "utf-8", newline="\n")
        files.add(home, number, "end", state=state, **facts)


def main() -> int:
    home, number = Path(sys.argv[1]), int(sys.argv[2])
    # MCP clients pass on few variables, and without this one Docker can't find `docker compose`.
    if sys.platform == "win32":
        drive = os.environ.get("SYSTEMDRIVE", "C:")
        os.environ.setdefault("PROGRAMFILES", f"{drive}\\Program Files")
    try:
        with stoppable(home, number) as safe:
            run(home, number, safe)
    except Stopped as e:  # before the job began, or when it has just ended
        if not files.load(home, number).end:
            files.path(home, number, "txt").write_text(str(e), "utf-8", newline="\n")
            files.add(home, number, "end", state="stopped")
    finally:
        backup = Backup(home)
        backup.patience = LAST
        print("Backup:", _told(backup.state()), flush=True)
    return 0


def _told(state: Mapping[str, Any]) -> str:
    if state["busy"]:
        return "not done, the folder doesn't answer"
    if state["problems"]:
        return "; ".join(state["problems"])
    if state["waits"]:
        return "the record is done, the results wait for the end of the run that is going"
    return "done" if state["folder"] else "none, no folder is chosen"


if __name__ == "__main__":
    raise SystemExit(main())
