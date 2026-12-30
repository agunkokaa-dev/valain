"""Synthetic futures data in Freqtrade's Feather layout, for tests only (Rules D5, I2)."""

import json
import math
import random
from datetime import UTC, datetime
from pathlib import Path

import polars as pl

from valain.data_guard.dataset_hash import dataset_hash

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


def clean(folder: Path, pair: str, days: int, start: int = 0, sigma: float = 0.001) -> Path:
    """Consistent 1m/5m/1h candles, 1h mark price, 8h funding; start in ms, sigma per minute."""
    rng = random.Random(7)
    rows, price = [], 100.0
    for i in range(days * 1440):
        # Rounded, because real prices are multiples of a tick size and Freqtrade relies on that.
        o, c = price, round(price * math.exp(rng.gauss(0, sigma)), 3)
        hi, lo = round(max(o, c) * 1.0005, 3), round(min(o, c) * 0.9995, 3)
        rows.append((start + i * M, o, hi, lo, c, float(rng.randint(1, 50))))
        price = c
    one = pl.DataFrame(
        rows, schema=["date", "open", "high", "low", "close", "volume"], orient="row"
    )
    funding = pl.DataFrame({"date": list(range(start, start + days * 24 * H, 8 * H))})
    return save(folder, pair, one, funding.with_columns(funding_rate=pl.lit(0.0001)))


def save(folder: Path, pair: str, one: pl.DataFrame, funding: pl.DataFrame) -> Path:
    """All five files of a pair, from its 1m candles and funding rates. Mark price = last price."""
    folder.mkdir(parents=True, exist_ok=True)
    hour = aggregate(one, H)
    files = {
        "1m-futures": one,
        "5m-futures": aggregate(one, 5 * M),
        "1h-futures": hour,
        "1h-mark": hour.with_columns(volume=pl.lit(0.0)),
        "1h-funding_rate": funding,
    }
    for kind, df in files.items():
        write(folder / f"{pair}-{kind}.feather", df)
    return folder


def lively(folder: Path, pair: str, days: int, start: int) -> Path:
    """clean() with changing funding rates, bursts of volume and candles without any."""
    clean(folder, pair, days, start, sigma=0.0006)
    rng, bursts = random.Random(3), [0, *[1] * 25, *[3] * 5]
    change = {
        "1h-funding_rate": lambda _: 0.0004 * rng.gauss(1, 1),
        "5m-futures": lambda volume: volume * rng.choice(bursts),
        "1h-futures": lambda volume: volume * rng.choice(bursts),
    }
    for kind, new in change.items():
        path = folder / f"{pair}-{kind}.feather"
        df = read(path)
        column = df.columns[-1]  # funding_rate or volume
        write(path, df.with_columns(pl.Series(column, [new(x) for x in df[column]])))
    return folder


def evenings(days: int, start: int) -> pl.DataFrame:
    """1m candles with an edge planted in them: the price rises by 1% a day between 17 and 23
    o'clock, falls by as much between 9 and 15, and goes nowhere in all other hours. Around that it
    moves by chance, 2% a day."""
    rng, rows, price = random.Random(7), [], 100.0
    drift = [(17 <= h < 23) - (9 <= h < 15) for h in range(24)]
    for i in range(days * 1440):
        move = drift[i // 60 % 24] * 0.01 / 360 + rng.gauss(0, 0.02 / math.sqrt(1440))
        o, c = price, round(price * math.exp(move), 3)
        hi, lo = round(max(o, c) * 1.0002, 3), round(min(o, c) * 0.9998, 3)
        rows.append((start + i * M, o, hi, lo, c, 100e6 / 1440 / o))  # 100 million USDT a day
        price = c
    names = ["date", "open", "high", "low", "close", "volume"]
    return pl.DataFrame(rows, schema=names, orient="row")


def forward_snapshot(
    snapshots: Path, coin: str, days: int, made_up: bool = True, planted: bool = False
) -> Path:
    """A snapshot for forward tests: days from 2027-01-01 on, and its record says so.
    planted: with the prices of evenings()."""
    start = datetime(2027, 1, 1, tzinfo=UTC)
    first, folder, pair = int(start.timestamp() * 1000), snapshots / "part", f"{coin}_USDT_USDT"
    if planted:
        funding = pl.DataFrame({"date": list(range(first, first + days * 24 * H, 8 * H))})
        rate = funding.with_columns(funding_rate=pl.lit(0.0001))
        save(folder / "futures", pair, evenings(days, first), rate)
    else:
        clean(folder / "futures", pair, days, first)
    name = dataset_hash(folder)
    doc = {"snapshot": name, "pairs": {f"{coin}USDT": f"{start:%Y-%m-%d %H:%M}"}, "forward": True}
    doc |= {"made_up": True} if made_up else {}
    (snapshots / f"{name}.json").write_text(json.dumps(doc, indent=2))
    return folder.rename(snapshots / name)
