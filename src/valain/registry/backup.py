"""Copy the logs of registry/ and the saved results to another folder (P10.4, P10.15). They exist
nowhere else and can't be rebuilt.

A copy only ever grows. If the log here is shorter than its copy, or says something else, the copy
stays as it is: then the human must look, and most likely restore it.

limits.json is no log (P10.10): the human may change it at any time, so its copy is replaced by any
file that is whole. It names the ideas by number, so it is only copied along with their log, if
there is one: a ceiling for all tries (P10.16) needs no idea.

A result never changes once it is saved, so its first copy stays for ever. The file of a job grows
like a log. A round file is written by hand, so its newest version counts; if that is shorter, the
older one stays beside it under another name.
"""

import contextlib
import errno
import json
import os
import threading
import time
from collections.abc import Callable
from concurrent.futures import Future
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from valain.jobs.files import RUNNING
from valain.registry.ideas import Ideas
from valain.registry.limits import FILE as LIMITS
from valain.registry.limits import limits
from valain.registry.trials import GENESIS, Log, Registry, busy, locked

# In the chosen folder. With a name of its own, a copy can't land in the registry/ of a project.
COPY = Path("valain-backup", "registry")
# A cloud program may leave files of its own beside a copy, such as trials-MYPC.jsonl
LOGS = ("ideas.jsonl", "forward.jsonl", "*/trials.jsonl", "*/bias.jsonl")
# By folder of the project. Pages (.html) stay out: they are large, and the JSON has every number
JOBS, ROUNDS = "build/jobs", "reports/rounds"
RESULTS = {
    JOBS: ("*.jsonl",),
    "reports/practice": ("*.json",),
    ROUNDS: ("*.md",),
    "reports/verdicts": ("*.json", "*.md"),
    "reports/forward": ("*.json", "*.md"),
    "registry/forward": ("*.json",),  # the market lists and margin tables of the locks
}
NAMED = 3  # files that a problem names, of all that have it
RUNS = "a copy is still running. Try again in 10 minutes. If that doesn't help, start Valain again"


def back_up(registry: Path, folder: Path) -> tuple[dict[str, tuple[int, str]], list[str]]:
    """Copy every log and the limits to the folder. What each good copy holds now (entries, last
    hash), and what went wrong. One bad file doesn't keep the others from being copied."""
    if not folder.is_dir():  # an unplugged drive: making the folder would hide that
        return {}, [f"There is no folder {folder}. Is its drive connected?"]
    copies = folder / COPY
    names = {p.relative_to(registry) for p in registry.rglob("*.jsonl")}
    names |= {p.relative_to(copies) for log in LOGS for p in copies.glob(log)}
    names |= {Path(LIMITS) for top in (registry, copies) if (top / LIMITS).exists()}
    held, problems = {}, []
    for name in sorted(names):  # ideas.jsonl comes before limits.json
        if name.name == LIMITS and Path("ideas.jsonl") in names and "ideas.jsonl" not in held:
            problems.append(f"{registry / name} was not copied, because ideas.jsonl was not.")
            continue
        try:
            held[name.as_posix()] = _copy(registry / name, copies / name)
        except OSError as e:
            why = e.strerror or e
            problems.append(
                f"{copies / name} could not be written: {why}. It is tried again later."
            )
        except ValueError as e:
            problems.append(str(e))
    return held, problems


def back_up_results(
    home: Path, folder: Path
) -> tuple[dict[str, tuple[int, str]], list[str]] | None:
    """The same for the saved results: how many files of each kind have a good copy. Nothing in a
    file is shown to anybody: some are of an exam.

    None: a run is going. Then nothing is copied, because a file may be half written; its runner
    does it at the end."""
    # shortcut: it reads every file and its copy each time, some 100 KB per run. Compare sizes and
    # times instead once thousands of runs make that slow.
    held, problems = {}, []
    for kind, patterns in RESULTS.items():
        good, odd, bad = 0, [], []
        copies = folder / COPY.parent / kind
        for source in sorted(p for pattern in patterns for p in (home / kind).glob(pattern)):
            target = copies / source.name
            try:
                raw = source.read_bytes()
            except OSError as e:
                bad.append(f"{source} could not be read: {e.strerror or e}")
                continue
            if busy(home / RUNNING):  # asked after reading: a run may have begun in between
                return None
            try:
                if _result(raw, target, kind):
                    good += 1
                else:
                    odd.append(source.name)
            except (OSError, ValueError) as e:
                why = (isinstance(e, OSError) and e.strerror) or e
                bad.append(f"{target} could not be written: {why}")
                if isinstance(e, OSError) and e.errno == errno.ENOSPC:
                    break  # a full drive has no room for the others either
        if bad:
            more = f", and {len(bad) - 1:,} more like it" if len(bad) > 1 else ""
            problems.append(f"{bad[0]}{more}. It is tried again later.")
        if odd:
            more = f" and {len(odd) - NAMED:,} more" if len(odd) > NAMED else ""
            problems.append(
                f"In {home / kind}, {', '.join(odd[:NAMED])}{more} differ from the copy in "
                f"{copies}. Nothing was replaced. Look which one is right. If it is the copy, put "
                "it back over yours. If it is yours, give the copy another name, then a new one is "
                "made; if you deleted the whole folder here before, rename the whole one there."
            )
        if good:
            held[kind] = (good, "")
    return held, problems


def _result(raw: bytes, target: Path, kind: str) -> bool:
    """Copy one file if that can't harm its copy. Whether both are the same now."""
    try:
        old = target.read_bytes()  # not exists(): that says no if a network folder is gone
    except FileNotFoundError:
        old = None
    if raw == old:
        return True
    if old is not None and kind == ROUNDS and raw.strip(b"\0\r\n\t "):  # a crash can empty a file
        if len(raw) < len(old):  # it may be another round with this number, or cut off
            _put(old, target.with_name(f"{target.name}.before-{datetime.now(UTC):%Y%m%dT%H%M%S%f}"))
    elif old is not None and not (kind == JOBS and raw.startswith(old)):
        return False
    _put(raw, target)
    return True


def _log(path: Path) -> Log:
    if path.name.startswith("forward.jsonl"):
        # Only now: its rules need the strategy language, which the app doesn't load at its start.
        from valain.registry.forward import Forward

        return Forward(path)
    return (Ideas if path.name.startswith("ideas.jsonl") else Registry)(path)


def _held(path: Path) -> tuple[int, str]:
    """How many entries it has, and its last hash. ValueError if it is damaged."""
    if path.name.startswith(LIMITS):
        return len(limits(path.parent, path.name)), ""
    entries = _log(path).verify()
    return len(entries), entries[-1]["hash"] if entries else GENESIS


def _fault(path: Path) -> str:
    try:
        _log(path).verify()
    except ValueError as e:
        return str(e)
    return ""


def _copy(source: Path, target: Path) -> tuple[int, str]:
    raw = b""
    if source.exists():
        try:
            with locked(source.with_name(source.name + ".lock")):  # never half a line
                raw = source.read_bytes()
        except OSError as e:
            why = f"{source} could not be read, a run may be writing to it: {e.strerror or e}."
            raise ValueError(f"{why} It is tried again later.") from e
    old = target.read_bytes() if target.exists() else b""
    if source.name == LIMITS:
        if not source.exists():
            raise ValueError(f"{source} is gone. Put its copy {target} back.")
    elif not raw.startswith(old):
        here, there = _fault(source), _fault(target)
        lines, copied = raw.count(b"\n"), old.count(b"\n")
        what = "is shorter than" if old.startswith(raw) else "differs from"
        said = [
            f"{source} ({lines:,} lines) {what} its copy {target} ({copied:,} lines). "
            "The copy was not replaced."
        ]
        said += [f"Your log is damaged: {here}."] if here else []
        said += ["Its copy is fine, so put it back."] if here and not there else []
        said += [f"The copy is damaged: {there}."] if there else []
        if there and not here and lines >= copied:
            said += ["Your log is fine. Give the copy another name, then a new one is made."]
        raise ValueError(" ".join(said))
    if target.exists() and raw == old:
        return _held(target)

    def checked(new: Path) -> tuple[int, str]:
        try:
            return _held(new)
        except ValueError as e:
            why = str(e).replace(str(new), str(source))
            raise ValueError(f"{why}. It was not copied.") from e

    return _put(raw, target, checked)


def _put(
    raw: bytes, target: Path, check: Callable[[Path], tuple[int, str]] = lambda _: (1, "")
) -> tuple[int, str]:
    """Write the copy in one step. check: says what is in the new file, or that it is damaged."""
    target.parent.mkdir(parents=True, exist_ok=True)
    new = target.with_name(target.name + ".part")
    try:
        with new.open("wb") as f:
            f.write(raw)
            f.flush()
            os.fsync(f.fileno())
        held = check(new)
        if new.read_bytes() != raw:
            raise ValueError(f"{target} could not be written correctly.")
        _replace(new, target)
    finally:
        with contextlib.suppress(OSError):  # it must not hide what really went wrong
            new.unlink(missing_ok=True)
    return held


def _replace(new: Path, target: Path) -> None:
    """In one step. Cloud programs and virus scanners hold a file for a moment on Windows."""
    for wait in (0.2, 0.5, 1.0):
        try:
            return os.replace(new, target)
        except PermissionError:
            time.sleep(wait)
    os.replace(new, target)


class Backup:
    """Copies in a thread of its own, because a drive that is asleep or gone can take long.

    registry/backup.json holds the folder the human chose, and of each log the last good copy: when
    it was made, its entries and its last hash. Of the results: how many files. So the page can tell
    them when the drive isn't there. problems, and those of the results: of the last copy, whoever
    made it, the app or the runner of a job. waits: the results are copied once a run has ended.
    """

    patience = 3.0  # seconds that state() waits for a copy that is still running

    def __init__(self, home: Path) -> None:
        self.home, self.registry = home, home / "registry"
        self._choice = self.registry / "backup.json"
        self._turn = threading.Lock()  # one copy after the other
        self.begin()  # at each start of the app, and after each job

    def begin(self) -> None:
        last: Future[tuple[list[str], bool]] = Future()

        def work() -> None:
            with self._turn:
                last.set_result(self._copy())

        self._last = last
        # daemon: a drive that hangs can't keep the app from closing. The old copy stays whole.
        threading.Thread(target=work, daemon=True).start()

    def state(self) -> dict[str, Any]:
        """How the last copy went, also if the runner of a job made it. busy: ours is still running,
        and this is what was known before."""
        problems: list[str] = []
        same = busy = False
        try:
            found, same = self._last.result(self.patience)
            problems += found
        except TimeoutError:
            busy = True
        note = self._empty("")
        try:
            if self._choice.exists():
                note = self._note()
        except (OSError, ValueError) as e:
            problems += [] if str(e) in problems else [str(e)]
        return {
            "folder": note["folder"],
            "logs": [{"name": name, **log} for name, log in sorted(note["logs"].items())],
            "problems": problems + ([] if busy else note["problems"] + note["results"]),
            "waits": note["waits"],
            "same_drive": same,
            "busy": busy,
        }

    def _copy(self) -> tuple[list[str], bool]:
        """What kept it from being tried or written down, and whether the folder is on our drive."""
        problems: list[str] = []
        try:
            if not self._choice.exists():
                return [], False
            # Two programs on one project: the slower must not put an older log over a newer one
            with locked(self.registry / "backup.json.lock"):
                note = self._note()
                folder = Path(note["folder"])
                held, problems = back_up(self.registry, folder)
                note["problems"] = problems
                self._noted(note, held)  # now, because the results may take long
                found = back_up_results(self.home, folder) if folder.is_dir() else ({}, [])
                note["waits"] = found is None
                if found is not None:  # else what was wrong with a result is still wrong
                    held, note["results"] = found
                    self._noted(note, held)
                    problems = problems + note["results"]
                else:
                    self._write(note)
            here = self.registry.stat().st_dev
            return [], folder.is_dir() and os.stat(folder).st_dev == here
        except Exception as e:  # whatever it is, the human must see that there is no good copy
            return [*problems, str(e) or type(e).__name__], False

    def _noted(self, note: dict[str, Any], held: dict[str, tuple[int, str]]) -> None:
        now = f"{datetime.now(UTC):%Y-%m-%dT%H:%M:%SZ}"
        for name, (entries, head) in held.items():
            note["logs"][name] = {"time": now, "entries": entries, "head": head}
        self._write(note)

    @staticmethod
    def _empty(folder: str) -> dict[str, Any]:
        return {"folder": folder, "logs": {}, "problems": [], "results": [], "waits": False}

    def _note(self) -> dict[str, Any]:
        """ValueError if it is damaged."""
        try:
            note = json.loads(self._choice.read_text("utf-8"))
            logs = {
                str(name): {
                    "time": str(log["time"]),
                    "entries": int(log["entries"]),
                    "head": str(log["head"]),
                }
                for name, log in note["logs"].items()
            }
            # not there before P10.5 and P10.15
            told = {k: [str(p) for p in note.get(k, [])] for k in ("problems", "results")}
            waits = bool(note.get("waits"))
            return {"folder": str(Path(note["folder"])), "logs": logs, **told, "waits": waits}
        except (AttributeError, KeyError, TypeError, ValueError) as e:
            raise ValueError(f"{self._choice} is damaged. Choose the folder again.") from e

    def _write(self, note: dict[str, Any]) -> None:
        new = self._choice.with_name("backup.json.part")
        new.write_text(json.dumps(note, indent=1), "utf-8")
        os.replace(new, self._choice)

    def choose(self, text: str) -> None:
        """ValueError if it can't be used. Nothing is copied yet."""
        folder = Path(text.strip().strip('"'))  # Windows copies a path with quotes
        str(folder).encode("utf-8")  # half a letter is a ValueError too
        if not folder.is_absolute():
            raise ValueError("write the whole path of the folder, from the drive on")
        if not folder.is_dir():
            raise ValueError(f"there is no folder {folder}. Make it first, or check the spelling")
        above = folder.resolve()
        if any(p.exists() and p.samefile(self.home) for p in (above, *above.parents)):
            raise ValueError("this is inside the project folder, so both would be lost together")
        self.registry.mkdir(exist_ok=True)
        if not self._turn.acquire(timeout=self.patience):
            raise ValueError(RUNS)
        try:
            until = time.monotonic() + self.patience
            while busy(self.registry / "backup.json.lock"):
                if time.monotonic() > until:
                    raise ValueError(RUNS)  # the one of a runner
                time.sleep(0.1)
            self._choose(str(folder))
        finally:
            self._turn.release()

    def _choose(self, folder: str) -> None:
        with locked(self.registry / "backup.json.lock"):
            note = self._empty(folder)
            try:
                if (before := self._note())["folder"] == folder:
                    note = before
            except OSError, ValueError:
                pass  # none yet, or a damaged one: this one replaces it
            self._write(note)
