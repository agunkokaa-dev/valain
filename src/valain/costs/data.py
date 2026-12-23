"""What the cost overlay reads from a snapshot."""

import re

import polars as pl

from valain.data_guard.quality import load
from valain.engine.base import Config


def read(config: Config, pair: str, kind: str, columns: list[str]) -> pl.DataFrame:
    """time (ms) and the given columns of one file, e.g. kind "5m-futures"."""
    if not re.fullmatch("[A-Z0-9]+USDT", pair):  # as a path it could lead anywhere (Rule D2)
        raise ValueError(f"{pair!r} is not a symbol such as BTCUSDT")
    name = f"{pair.removesuffix('USDT')}_USDT_USDT-{kind}.feather"
    df = load(config.snapshot / "futures" / name, columns)
    if df is None:
        raise ValueError(f"{pair} is not in snapshot {config.snapshot.name}: no {name}")
    return df
