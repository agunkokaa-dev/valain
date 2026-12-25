"""Copy the logs of registry/ to another folder (P10.4). They exist nowhere else and can't be
rebuilt.

A copy only ever grows. If the log here is shorter than its copy, or says something else, the copy
stays as it is: then the human must look, and most likely restore it.
"""

import os
from pathlib import Path

from valain.registry.ideas import Ideas
from valain.registry.trials import GENESIS, Log, Registry, locked


def back_up(registry: Path, folder: Path) -> tuple[dict[str, tuple[int, str]], list[str]]:
    """Copy every log to folder/registry. What each copy holds now (entries, last hash), and what
    went wrong. One bad log doesn't keep the others from being copied."""
    if not folder.is_dir():  # an unplugged drive: making the folder would hide that
        return {}, [f"there is no folder {folder}. Is its drive connected?"]
    copies = folder / "registry"
    names = {p.relative_to(top) for top in (registry, copies) for p in top.rglob("*.jsonl")}
    held, problems = {}, []
    for name in sorted(names):
        try:
            held[name.as_posix()] = _copy(registry / name, copies / name)
        except (OSError, ValueError) as e:
            problems.append(str(e))
    return held, problems


def _copy(source: Path, target: Path) -> tuple[int, str]:
    raw = b""
    if source.exists():
        with locked(source.with_name(source.name + ".lock")):  # never half a line
            raw = source.read_bytes()
    old = target.read_bytes() if target.exists() else b""
    if not raw.startswith(old):
        here, there = raw.count(b"\n"), old.count(b"\n")
        what = "is shorter than" if old.startswith(raw) else "differs from"
        raise ValueError(
            f"{source} ({here:,} lines) {what} its copy {target} ({there:,} lines). "
            "The copy was not replaced"
        )
    target.parent.mkdir(parents=True, exist_ok=True)
    new = target.with_name(target.name + ".part")
    log: Log = (Ideas if source.name == "ideas.jsonl" else Registry)(new)
    try:
        with new.open("wb") as f:
            f.write(raw)
            f.flush()
            os.fsync(f.fileno())
        try:
            entries = log.verify()
        except ValueError as e:
            why = str(e).replace(str(new), str(source))
            raise ValueError(f"{why}. It was not copied") from e
        if new.read_bytes() != raw:
            raise ValueError(f"{target} could not be written correctly")
        if raw != old:
            os.replace(new, target)
    finally:
        new.unlink(missing_ok=True)
    return len(entries), entries[-1]["hash"] if entries else GENESIS
