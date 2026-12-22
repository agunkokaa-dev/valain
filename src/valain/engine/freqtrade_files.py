"""Read the raw feather files that `freqtrade download-data` writes (read-only).

This reads files, it does not import Freqtrade (Rule F2). The file naming and columns are
Freqtrade's, so the code lives in `engine/` (Rule F4).

Needs pyarrow, which is not a project dependency yet: adding it needs a DECISIONS entry.
"""

import importlib
from collections.abc import Iterator
from pathlib import Path
from typing import Any

from valain.data_guard.audit import Candle, Funding


def data_file(datadir: Path, base: str, timeframe: str, kind: str) -> Path:
    """`kind` is futures, mark or funding_rate."""
    return datadir / f"{base}_USDT_USDT-{timeframe}-{kind}.feather"


def _batches(path: Path) -> Iterator[tuple[list[str], dict[str, list[Any]]]]:
    try:
        pa: Any = importlib.import_module("pyarrow")
    except ModuleNotFoundError as error:
        raise RuntimeError("pyarrow is needed to read feather files") from error
    with pa.memory_map(str(path)) as source:
        reader = pa.ipc.open_file(source)
        for index in range(reader.num_record_batches):
            batch = reader.get_batch(index)
            names: list[str] = batch.schema.names
            columns: dict[str, list[Any]] = {}
            for name in names:
                column = batch.column(name)
                if name == "date":
                    column = column.cast(pa.timestamp("ms", tz="UTC")).cast(pa.int64())
                columns[name] = column.to_pylist()
            yield names, columns


def _number(value: float | None) -> float:
    return float("nan") if value is None else float(value)


def read_candles(path: Path) -> Iterator[Candle]:
    for _, cols in _batches(path):
        fields = (cols[n] for n in ("date", "open", "high", "low", "close", "volume"))
        for ts, *values in zip(*fields, strict=True):
            yield Candle(ts, *(_number(v) for v in values))


def read_funding(path: Path) -> Iterator[Funding]:
    for names, cols in _batches(path):
        # Freqtrade 2026.11 stores `funding_rate`; older files used `open`.
        rates = cols["funding_rate" if "funding_rate" in names else "open"]
        for ts, rate in zip(cols["date"], rates, strict=True):
            yield Funding(ts, _number(rate))
