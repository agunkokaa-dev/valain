"""Holdout split (P2.5): cut off the year 2026, before any research, and keep it away.

The dates are constants, not options: moving one after research has started would void every
verdict. Set by the human in D-011 and D-036. Rules: docs/spec/data-guard.md §10.
This module only ever writes the holdout. Nothing here reads or lists it (Rule D2).
"""

from datetime import UTC, datetime
from pathlib import Path

import polars as pl

from valain.data_guard.dataset_hash import safe_files

HOLDOUT_START = datetime(2026, 1, 1, tzinfo=UTC)  # D-011
HOLDOUT_END = datetime(2027, 1, 1, tzinfo=UTC)  # D-036: the first day after it
# Ideas are improved on the days before it. From here to the holdout are the exam days (D-033).
EXAM_START = datetime(2024, 1, 1, tzinfo=UTC)
_START_MS, _END_MS = (int(t.timestamp() * 1000) for t in (HOLDOUT_START, HOLDOUT_END))


def _time_ms(path: Path) -> pl.Series:
    if path.suffix != ".feather":
        raise ValueError(f"{path}: only .feather files can be checked against the holdout date")
    t = pl.read_ipc(path, columns=["date"])["date"].cast(pl.Datetime("ms", "UTC")).cast(pl.Int64)
    if t.null_count():
        raise ValueError(f"{path}: rows without a date")
    return t


def check_no_holdout(datadir: Path) -> None:
    """Raise if a file under datadir has a row from the holdout period, or if the folder has days
    from before and from after it: the later ones are for forward tests only (D-036)."""
    before = after = None  # a file that has such days
    for path in safe_files(datadir):
        time = _time_ms(path)
        if rows := int(time.is_between(_START_MS, _END_MS, closed="left").sum()):
            raise ValueError(
                f"{path}: {rows:,} rows in the holdout period, from {HOLDOUT_START:%Y-%m-%d} "
                f"until {HOLDOUT_END:%Y-%m-%d}"
            )
        before = path if (time < _START_MS).any() else before
        after = path if (time >= _END_MS).any() else after
    if before and after:
        raise ValueError(
            f"{before} has days from before the holdout, and {after} has days from "
            f"{HOLDOUT_END:%Y-%m-%d} on. Those are for forward tests only, in a folder of their own"
        )


def split_folder(src: Path, research: Path, holdout: Path) -> None:
    """Write src's rows before HOLDOUT_START to research, and those before HOLDOUT_END to holdout.

    Later rows go to neither: they are for watching live and for forward tests (D-036).
    Both folders must be new. They get their final name only once everything is written, so a
    crash leaves "*.part" folders and never a half-cut holdout that looks complete.
    """
    r, h, s = research.resolve(), holdout.resolve(), src.resolve()
    if any(a.is_relative_to(b) for a in (r, h, s) for b in (r, h, s) if a is not b):
        raise ValueError("source, research and holdout folders must not contain each other")
    parts = [p.with_name(p.name + ".part") for p in (research, holdout)]
    for p in (research, holdout):
        if p.exists():
            raise FileExistsError(f"{p} exists: a split is never overwritten")
    files = safe_files(src)
    for part in parts:
        part.mkdir(parents=True)
    for path in files:
        time = _time_ms(path)
        halves = (time < _START_MS, time.is_between(_START_MS, _END_MS, closed="left"))
        df = pl.read_ipc(path)
        for part, half in zip(parts, halves, strict=True):
            out = part / path.relative_to(src)
            out.parent.mkdir(parents=True, exist_ok=True)
            df.filter(half).write_ipc(out)
    check_no_holdout(parts[0])
    parts[1].rename(holdout)
    parts[0].rename(research)
