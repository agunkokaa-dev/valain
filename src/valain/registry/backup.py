"""Copy the logs of registry/ to another folder (P10.4). They exist nowhere else and can't be
rebuilt.

A copy only ever grows. If the log here is shorter than its copy, or says something else, the copy
stays as it is: then the human must look, and most likely restore it.
"""

import contextlib
import os
import time
from pathlib import Path

from valain.registry.ideas import Ideas
from valain.registry.trials import GENESIS, Log, Registry, locked

# In the chosen folder. With a name of its own, a copy can't land in the registry/ of a project.
COPY = Path("valain-backup", "registry")
# A cloud program may leave files of its own beside a copy, such as trials-MYPC.jsonl
LOGS = ("ideas.jsonl", "*/trials.jsonl", "*/bias.jsonl")


def back_up(registry: Path, folder: Path) -> tuple[dict[str, tuple[int, str]], list[str]]:
    """Copy every log to the folder. What each good copy holds now (entries, last hash), and what
    went wrong. One bad log doesn't keep the others from being copied."""
    if not folder.is_dir():  # an unplugged drive: making the folder would hide that
        return {}, [f"There is no folder {folder}. Is its drive connected?"]
    copies = folder / COPY
    names = {p.relative_to(registry) for p in registry.rglob("*.jsonl")}
    names |= {p.relative_to(copies) for log in LOGS for p in copies.glob(log)}
    held, problems = {}, []
    for name in sorted(names):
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


def _log(path: Path) -> Log:
    return (Ideas if path.name.startswith("ideas.jsonl") else Registry)(path)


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
    if not raw.startswith(old):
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
        entries = _log(target).verify()
        return len(entries), entries[-1]["hash"] if entries else GENESIS
    target.parent.mkdir(parents=True, exist_ok=True)
    new = target.with_name(target.name + ".part")
    try:
        with new.open("wb") as f:
            f.write(raw)
            f.flush()
            os.fsync(f.fileno())
        try:
            entries = _log(new).verify()
        except ValueError as e:
            why = str(e).replace(str(new), str(source))
            raise ValueError(f"{why}. It was not copied.") from e
        if new.read_bytes() != raw:
            raise ValueError(f"{target} could not be written correctly.")
        _replace(new, target)
    finally:
        with contextlib.suppress(OSError):  # it must not hide what really went wrong
            new.unlink(missing_ok=True)
    return len(entries), entries[-1]["hash"] if entries else GENESIS


def _replace(new: Path, target: Path) -> None:
    """In one step. Cloud programs and virus scanners hold a file for a moment on Windows."""
    for wait in (0.2, 0.5, 1.0):
        try:
            return os.replace(new, target)
        except PermissionError:
            time.sleep(wait)
    os.replace(new, target)
