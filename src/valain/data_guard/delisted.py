"""Freqtrade's files for delisted pairs (P2.2), which it can't download itself.

They are made from the user's own copy of the Binance Vision archive (`make vision-download`), and
that data is for the user's personal, non-commercial use only: never ship, host or redistribute
it, nor anything that contains it, such as a snapshot (Rule D5).
Rules: docs/spec/data-guard.md §12.
Run: python -m valain.data_guard.delisted --vision DIR --raw DIR
"""

import argparse
from collections.abc import Sequence
from datetime import datetime
from pathlib import Path

import polars as pl

from valain.data_guard.audit import DATASETS, STEP, archive_files, fmt, merge
from valain.data_guard.holdout import HOLDOUT_START
from valain.data_guard.quality import DAY
from valain.data_guard.universe import Period, universe

HOUR = STEP["1h"]


def _ms(t: datetime) -> int:
    return int(t.timestamp() * 1000)


def make_files(symbol: str, periods: Sequence[Period], vision: Path, raw: Path) -> list[str]:
    """Write the files of a delisted pair as Freqtrade would have, without any ghost data.

    Raises ValueError if the archive has trades at other times than the universe says, or if one
    of the files doesn't reach from the start to the end of each period. Returns what is missing
    in the holdout period, which is only a warning: no research run can read it.
    """
    lives = [(_ms(p.listed), _ms(p.delisted)) for p in periods if p.delisted is not None]
    if len(lives) < len(periods):
        raise ValueError(f"{symbol} still trades: download it with Freqtrade (`make ft-download`)")
    frames, late = {}, []
    for name, suffix, dataset, tf, columns in DATASETS:
        years = archive_files(vision, symbol, dataset, tf)
        if not years:
            raise ValueError(f"{symbol}: no {name} in {vision}: run `make vision-download`")
        rows = pl.concat([merge(years[y], dataset, columns)[0] for y in sorted(years)]).sort("time")
        if suffix == "1m-futures":
            traded = rows.filter(pl.col("volume") > 0)["time"]
            new = [0, *(i for i, d in enumerate(traded.diff()) if d is not None and d > DAY)]
            ends = [*(i - 1 for i in new[1:]), len(traded) - 1]
            found = [(traded[a], traded[b]) for a, b in zip(new, ends, strict=True) if len(traded)]
            if found != lives:
                there = ", ".join(f"{fmt(a)} to {fmt(b)}" for a, b in found) or "never"
                raise ValueError(f"{symbol}: the archive has trades {there}, not as listed")
        time = pl.col("time")
        # The mark price starts a few hours before the first listing, as in Freqtrade's own files.
        starts = [0, *(a // HOUR * HOUR for a, _ in lives[1:])]
        alive = [time.is_between(a, b) for a, (_, b) in zip(starts, lives, strict=True)]
        frames[suffix] = rows = rows.filter(pl.any_horizontal(alive))
        step = STEP[tf] if tf else 8 * HOUR  # funding is paid at least every 8 hours
        for (start, end), here in zip(lives, alive, strict=True):
            times = rows.filter(here)["time"].to_list()
            if not times or times[0] - start >= (step if not tf else 1):
                raise ValueError(f"{symbol}: {name} doesn't start by {fmt(start)}")
            if times[-1] + step <= end:
                text = f"{symbol}: {name} ends at {fmt(times[-1])}, not at {fmt(end)}"
                if times[-1] + step < _ms(HOLDOUT_START):
                    raise ValueError(text)
                late.append(text)
    (raw / "futures").mkdir(parents=True, exist_ok=True)
    for suffix, rows in frames.items():
        if suffix == "1h-mark":
            rows = rows.with_columns(volume=pl.lit(0.0))  # Freqtrade's files have this column
        date = pl.col("time").cast(pl.Datetime("ms", "UTC")).alias("date")
        file = f"{symbol.removesuffix('USDT')}_USDT_USDT-{suffix}.feather"
        part = raw / "futures" / f"{file}.part"
        rows.select(date, pl.exclude("time")).write_ipc(part)
        part.replace(raw / "futures" / file)
    return late


def main(argv: Sequence[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0] if __doc__ else None)
    ap.add_argument("--vision", type=Path, required=True, help="Binance Vision download dir")
    ap.add_argument("--raw", type=Path, required=True, help="Freqtrade download dir (has futures/)")
    args = ap.parse_args(argv)
    try:
        for symbol, periods in universe().items():
            if periods[-1].delisted is not None:
                for line in make_files(symbol, periods, args.vision, args.raw):
                    print(f"WARNING: {line} (holdout period)")
                print(f"{symbol}: written", flush=True)
    except ValueError as e:
        print(f"ERROR: {e}", flush=True)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
