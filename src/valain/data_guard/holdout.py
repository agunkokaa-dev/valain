"""Holdout split (P2.5): cut off the last period, before any research, and keep it away.

The split date is a constant, not an option: moving it after research has started would void
every verdict. Set by the human in D-011. Rules: docs/spec/data-guard.md §10.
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
_START_MS = int(HOLDOUT_START.timestamp() * 1000)


def _time_ms(path: Path) -> pl.Series:
    if path.suffix != ".feather":
        raise ValueError(f"{path}: only .feather files can be checked against the holdout date")
    t = pl.read_ipc(path, columns=["date"])["date"].cast(pl.Datetime("ms", "UTC")).cast(pl.Int64)
    if t.null_count():
        raise ValueError(f"{path}: rows without a date")
    return t


def check_no_holdout(datadir: Path) -> None:
    """Raise if any file under datadir has a row from the holdout period."""
    for path in safe_files(datadir):
        rows = int((_time_ms(path) >= _START_MS).sum())
        if rows:
            raise ValueError(
                f"{path}: {rows:,} rows on or after {HOLDOUT_START:%Y-%m-%d}, the holdout period"
            )


def split_folder(src: Path, research: Path, holdout: Path) -> None:
    """Write src's rows before HOLDOUT_START to research and the rest to holdout.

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
        late = _time_ms(path) >= _START_MS
        df = pl.read_ipc(path)
        for part, rows in zip(parts, (df.filter(~late), df.filter(late)), strict=True):
            out = part / path.relative_to(src)
            out.parent.mkdir(parents=True, exist_ok=True)
            rows.write_ipc(out)
    check_no_holdout(parts[0])
    parts[1].rename(holdout)
    parts[0].rename(research)
