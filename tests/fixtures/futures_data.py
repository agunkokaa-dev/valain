"""Synthetic futures data in Freqtrade's Feather layout, for tests only (Rules D5, I2)."""

import math
import random
from pathlib import Path

import polars as pl

M, H = 60_000, 3_600_000


def write(path: Path, df: pl.DataFrame) -> None:
    df.with_columns(pl.col("date").cast(pl.Datetime("ms", "UTC"))).write_ipc(path)


def read(path: Path) -> pl.DataFrame:
    return pl.read_ipc(path).with_columns(pl.col("date").cast(pl.Int64))


def aggregate(one: pl.DataFrame, step: int) -> pl.DataFrame:
    return (
        one.group_by((pl.col("date") // step * step).alias("date"), maintain_order=True)
        .agg(
            pl.col("open").first(),
            pl.col("high").max(),
            pl.col("low").min(),
            pl.col("close").last(),
            pl.col("volume").sum(),
        )
        .sort("date")
    )


def clean(folder: Path, pair: str, days: int, start: int = 0) -> Path:
    """Consistent 1m/5m/1h candles, 1h mark price and 8h funding from start (ms) on."""
    folder.mkdir(parents=True, exist_ok=True)
    rng = random.Random(7)
    rows, price = [], 100.0
    for i in range(days * 1440):
        o, c = price, price * math.exp(rng.gauss(0, 0.001))
        hi, lo = max(o, c) * 1.0005, min(o, c) * 0.9995
        rows.append((start + i * M, o, hi, lo, c, float(rng.randint(1, 50))))
        price = c
    one = pl.DataFrame(
        rows, schema=["date", "open", "high", "low", "close", "volume"], orient="row"
    )
    hour = aggregate(one, H)
    funding = pl.DataFrame({"date": list(range(start, start + days * 24 * H, 8 * H))})
    files = {
        "1m-futures": one,
        "5m-futures": aggregate(one, 5 * M),
        "1h-futures": hour,
        "1h-mark": hour.with_columns(volume=pl.lit(0.0)),
        "1h-funding_rate": funding.with_columns(funding_rate=pl.lit(0.0001)),
    }
    for kind, df in files.items():
        write(folder / f"{pair}-{kind}.feather", df)
    return folder
