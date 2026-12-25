"""Start the runner (P10.5): besides the engine's adapter the only place that starts a program.

Run by start(): python -m valain.jobs.start COMMAND... HOME NUMBER
"""

import os
import subprocess
import sys
import time
from pathlib import Path

from valain.jobs import files

ROOT = Path(__file__).resolve().parents[3]
PROGRAM = [sys.executable, "-m", "valain.jobs"]
PATIENCE = 120.0  # seconds that the runner gets to begin
if sys.platform == "win32":
    HIDDEN = subprocess.CREATE_NO_WINDOW
    # python.exe of a venv puts the real one into a group of its own, which anybody may leave. Then
    # "tied" below would never come. So start the real one, as multiprocessing does.
    PYTHON = getattr(sys, "_base_executable", sys.executable)
    VENV = {"__PYVENV_LAUNCHER__": sys.executable}
else:
    HIDDEN = 0
    PYTHON = sys.executable
    VENV = dict[str, str]()


def start(home: Path, number: int) -> bool:
    """Returns once the job has begun: whether the runner now needs neither us nor our parent.

    RuntimeError if it didn't begin.
    """
    # A program in between, which ends at once: whoever ends the agent's program together with all
    # that it started can't find the runner through it (`taskkill /T` on Windows).
    between = subprocess.run(
        [PYTHON, "-m", "valain.jobs.start", *PROGRAM, str(home), str(number)],
        stdin=subprocess.DEVNULL,  # never ours: the MCP server gets its messages there
        capture_output=True,
        cwd=ROOT,
        env={**os.environ, **VENV},
        creationflags=HIDDEN,
    )
    if between.returncode:
        raise RuntimeError(between.stderr.decode("utf-8", errors="replace").strip()[-1000:])
    return not between.stdout


def _started(command: list[str], log: Path) -> subprocess.Popen[bytes]:
    def popen(flags: int) -> subprocess.Popen[bytes]:
        with log.open("wb") as out:
            return subprocess.Popen(
                command,
                stdin=subprocess.DEVNULL,
                stdout=out,
                stderr=out,
                creationflags=flags,
                start_new_session=True,  # Windows has the flags for that
            )

    if sys.platform != "win32":
        return popen(0)
    alone = HIDDEN | subprocess.CREATE_NEW_PROCESS_GROUP
    try:
        return popen(alone | subprocess.CREATE_BREAKAWAY_FROM_JOB)
    except PermissionError:
        # shortcut: an agent's program can forbid that, and then a run ends with it: README.md
        print("tied")
        return popen(alone)


def main(command: list[str]) -> int:
    home, number = Path(command[-2]), int(command[-1])
    log = files.path(home, number, "log")
    runner = _started(command, log)
    until = time.monotonic() + PATIENCE

    def begun() -> bool:
        return any(s["event"] in ("begin", "end") for s in files.load(home, number).steps)

    while not begun():
        if runner.poll() is not None and not begun():
            said = log.read_text("utf-8", errors="replace").strip()
            print(f"the runner ended before it began: {said}", file=sys.stderr)
            return 1
        if time.monotonic() > until:
            runner.kill()
            print("the runner did not begin: another one is still at work", file=sys.stderr)
            return 1
        time.sleep(0.1)
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
