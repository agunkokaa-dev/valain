"""The universe (P2.2): every pair of the research, delisted ones included (Rule D4, D-009).

universe.json lists them with the first and the last minute that traded, in UTC. Freqtrade can't
download a delisted pair, so this module makes its files from the user's own copy of the Binance
Vision archive (`make vision-download`). That data is for the user's personal, non-commercial use
only: never ship, host or redistribute it (Rule D5).
Rules: docs/spec/data-guard.md §12.
Run: python -m valain.data_guard.universe [--vision DIR --raw DIR]
Without the two folders it only prints the symbols, for the Makefile.
"""

import argparse
import json
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

import polars as pl

from valain.data_guard.audit import DATASETS, archive_files, fmt, merge

FILE = Path(__file__).with_name("universe.json")


@dataclass(frozen=True)
class Pair:
    listed: datetime  # the first minute with a trade
    delisted: datetime | None  # the last one; None while it still trades


def universe(file: Path = FILE) -> dict[str, Pair]:
    """By symbol, in the order of the file."""

    def time(text: str) -> datetime:
        return datetime.strptime(text, "%Y-%m-%d %H:%M").replace(tzinfo=UTC)

    pairs = {}
    for symbol, life in json.loads(file.read_text("utf-8")).items():
        end = life["delisted"]
        pairs[symbol] = pair = Pair(time(life["listed"]), None if end is None else time(end))
        if not symbol.endswith("USDT") or (pair.delisted and pair.delisted <= pair.listed):
            raise ValueError(f"{file}: {symbol} is not a USDT pair with sensible dates")
    return pairs


def make_files(symbol: str, pair: Pair, vision: Path, raw: Path) -> None:
    """Write the files of a delisted pair as Freqtrade would have, without its ghost candles.

    Raises ValueError if the archive says that it traded at other times than the universe does.
    """
    if pair.delisted is None:
        raise ValueError(f"{symbol} still trades: download it with Freqtrade (`make ft-download`)")
    first, last = (int(t.timestamp() * 1000) for t in (pair.listed, pair.delisted))
    frames = {}
    for _, suffix, dataset, tf, columns in DATASETS:
        years = archive_files(vision, symbol, dataset, tf)
        if not years:
            raise ValueError(f"{symbol}: no {dataset} {tf} in {vision}: run `make vision-download`")
        rows = pl.concat([merge(years[y], dataset, columns)[0] for y in sorted(years)]).sort("time")
        if suffix == "1m-futures":
            traded = rows.filter(pl.col("volume") > 0)["time"]
            found = (traded.min(), traded.max())
            if found != (first, last):
                there = " to ".join(fmt(int(t)) if t is not None else "never" for t in found)  # type: ignore[arg-type]
                raise ValueError(f"{symbol}: the archive has trades from {there}, not as listed")
        frames[suffix] = rows.filter(pl.col("time") <= last)
    (raw / "futures").mkdir(parents=True, exist_ok=True)
    for suffix, rows in frames.items():
        if suffix == "1h-mark":
            rows = rows.with_columns(volume=pl.lit(0.0))  # Freqtrade's files have this column
        date = pl.col("time").cast(pl.Datetime("ms", "UTC")).alias("date")
        name = f"{symbol.removesuffix('USDT')}_USDT_USDT-{suffix}.feather"
        part = raw / "futures" / f"{name}.part"
        rows.select(date, pl.exclude("time")).write_ipc(part)
        part.replace(raw / "futures" / name)


def main(argv: Sequence[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0] if __doc__ else None)
    ap.add_argument("--vision", type=Path, help="Binance Vision download dir")
    ap.add_argument("--raw", type=Path, help="Freqtrade download dir (has futures/)")
    args = ap.parse_args(argv)
    if (args.vision is None) != (args.raw is None):
        ap.error("--vision and --raw belong together")
    pairs = universe()
    if args.raw is None:
        print(*pairs)
        return 0
    try:
        for symbol, pair in pairs.items():
            if pair.delisted is not None:
                make_files(symbol, pair, args.vision, args.raw)
                print(f"{symbol}: {pair.listed:%Y-%m-%d} to {pair.delisted:%Y-%m-%d}", flush=True)
    except ValueError as e:
        print(f"ERROR: {e}", flush=True)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
