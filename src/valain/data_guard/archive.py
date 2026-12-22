"""Read Binance Vision USDT-M archives for the personal audit (P1.3 files, Rule D5).

Files are found by name under one root, so any folder layout works as long as mark-price
files stay below a `markPriceKlines` folder. `holdout` folders are never entered (Rule D2).
"""

import csv
import hashlib
import io
import os
import re
import zipfile
from collections.abc import Iterator
from pathlib import Path

from valain.data_guard.audit import Candle, Funding

_SKIPPED_KINDS = {"indexPriceKlines", "premiumIndexKlines"}


class ArchiveError(Exception):
    """Bad or ambiguous archive input. The audit must not carry on."""


def refuse_holdout(path: Path) -> None:
    if "holdout" in (part.lower() for part in path.resolve().parts):
        raise ArchiveError(f"refusing to read a holdout folder (Rule D2): {path}")


def _walk(root: Path) -> Iterator[Path]:
    refuse_holdout(root)
    if not root.is_dir():
        raise ArchiveError(f"not a folder: {root}")
    for folder, dirs, files in os.walk(root):
        dirs[:] = sorted(d for d in dirs if d.lower() != "holdout")
        for name in sorted(files):
            yield Path(folder) / name


def find_files(root: Path, symbol: str, tag: str, *, mark: bool = False) -> list[Path]:
    """Files for one series, in time order. `tag` is a timeframe or `fundingRate`."""
    pattern = re.compile(
        rf"^{re.escape(symbol)}-{re.escape(tag)}-(\d{{4}}-\d{{2}}(?:-\d{{2}})?)\.(zip|csv)$"
    )
    found: dict[str, Path] = {}
    for path in _walk(root):
        match = pattern.match(path.name)
        if match is None or _SKIPPED_KINDS & set(path.parts):
            continue
        if tag != "fundingRate" and ("markPriceKlines" in path.parts) != mark:
            continue
        period = match.group(1)
        old = found.get(period)
        if old is None:
            found[period] = path
        elif old.with_suffix("") == path.with_suffix(""):
            # An extracted .csv beside its .zip: keep the .zip, it can be checksummed.
            found[period] = old if old.suffix == ".zip" else path
        else:
            raise ArchiveError(f"two files for {symbol} {tag} {period}: {old} and {path}")
    months = {period for period in found if len(period) == 7}
    return [found[p] for p in sorted(found) if len(p) == 7 or p[:7] not in months]


def _verify(path: Path) -> None:
    checksum = path.with_name(path.name + ".CHECKSUM")
    if not checksum.exists():
        return
    expected = checksum.read_text().split()[0].lower()
    if hashlib.sha256(path.read_bytes()).hexdigest() != expected:
        raise ArchiveError(f"checksum mismatch: {path}")


def _rows(path: Path) -> Iterator[list[str]]:
    """CSV rows of one file, without the header line that newer files carry."""
    if path.suffix == ".zip":
        _verify(path)
        with zipfile.ZipFile(path) as archive:
            names = archive.namelist()
            if len(names) != 1:
                raise ArchiveError(f"expected one CSV inside {path}, found {len(names)}")
            with archive.open(names[0]) as raw:
                yield from _without_header(csv.reader(io.TextIOWrapper(raw, encoding="utf-8")))
    else:
        with path.open(encoding="utf-8", newline="") as raw_text:
            yield from _without_header(csv.reader(raw_text))


def _without_header(reader: Iterator[list[str]]) -> Iterator[list[str]]:
    for index, row in enumerate(reader):
        if row and not (index == 0 and not row[0].isdigit()):
            yield row


def _millis(text: str) -> int:
    value = int(text)
    return value // 1000 if value > 10**14 else value  # some archives use microseconds


def read_candles(files: list[Path]) -> Iterator[Candle]:
    for path in files:
        for row in _rows(path):
            try:
                o, h, low, c, v = (float(x) for x in row[1:6])
                yield Candle(_millis(row[0]), o, h, low, c, v)
            except (ValueError, IndexError) as error:
                raise ArchiveError(f"bad kline row in {path}: {row}") from error


def read_funding(files: list[Path]) -> Iterator[Funding]:
    """Columns: calc_time, funding_interval_hours, last_funding_rate."""
    for path in files:
        for row in _rows(path):
            try:
                interval, rate = int(row[1]), float(row[2])
                if interval not in (1, 2, 4, 8):
                    raise ValueError("unexpected funding interval")
                yield Funding(_millis(row[0]), rate, interval)
            except (ValueError, IndexError) as error:
                raise ArchiveError(f"bad funding row in {path}: {row}") from error
