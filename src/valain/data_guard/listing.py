"""Market list and margin table with the delisted pairs (P2.8, D-026), for Freqtrade.

Binance's market list and Freqtrade's margin table only have today's pairs. This adds the delisted
ones of the universe and writes both as new files, so that the engine can trade them. What is
there already stays as it is.
A pair that is still listed but no longer trades gets a new entry.
- Tick and lot size: the finest that the candles of the snapshot show.
- Smallest order: 5 USDT, as for 973 of the 983 markets in the list of 2026-12-23.
- Margin: delisted_tiers.json, copied from an older official Freqtrade that still had both pairs.
Rules: docs/spec/data-guard.md §13.
Run: python -m valain.data_guard.listing --snapshot DIR --markets data/markets
"""

import argparse
import json
from decimal import Decimal
from pathlib import Path
from typing import Any

import polars as pl

from valain.data_guard.quality import PRICES, load
from valain.data_guard.snapshot import verify_snapshot
from valain.data_guard.universe import universe

TIERS = Path(__file__).with_name("delisted_tiers.json")
NEVER = 4_133_404_800_000  # what Binance gives as the delivery date of a perpetual
ADDED = "_with-delisted"  # sorts after the plain name, so the server takes these files


def decimals(values: pl.Series) -> int:
    """How many decimals these numbers need, up to 10. Allows for the rounding of sums."""
    for n in range(10):
        if ((values - values.round(n)).abs() <= 1e-9 * values.abs().clip(1e-3)).all():
            return n
    return 10


def market(snapshot: Path, symbol: str) -> dict[str, Any]:
    """The entry of a pair in Binance's format, as if it still traded."""
    base = symbol.removesuffix("USDT")
    file = snapshot / "futures" / f"{base}_USDT_USDT-1m-futures.feather"
    if (candles := load(file, [*PRICES, "volume"])) is None:
        raise ValueError(
            f"{symbol} is not in {snapshot}: freeze a snapshot with it first (Rule D4)"
        )
    price = max(decimals(candles[c]) for c in PRICES)
    amount = decimals(candles["volume"])
    tick, step = (f"{Decimal(1).scaleb(-n):f}" for n in (price, amount))
    return {
        **{"symbol": symbol, "pair": symbol, "contractType": "PERPETUAL", "status": "TRADING"},
        **{"onboardDate": int(candles["time"][0]), "deliveryDate": NEVER},
        **{"baseAsset": base, "quoteAsset": "USDT", "marginAsset": "USDT"},
        **{"pricePrecision": price, "quantityPrecision": amount},
        "filters": [
            {
                "filterType": "PRICE_FILTER",
                "minPrice": tick,
                "maxPrice": "1000000",
                "tickSize": tick,
            },
            {"filterType": "LOT_SIZE", "minQty": step, "maxQty": "1000000000", "stepSize": step},
            {"filterType": "MIN_NOTIONAL", "notional": "5"},
        ],
    }


def write_files(snapshot: Path, folder: Path) -> tuple[Path, Path]:
    """The newest market list and the margin table in the folder, each with the delisted pairs."""
    lists = sorted(folder.glob("binance-????-??-??.json"))
    if not lists or not (folder / "margin-tiers.json").is_file():
        raise ValueError(f"no market list or margin table in {folder}: make markets margin-tiers")
    sources = lists[-1], folder / "margin-tiers.json"
    new = [p.with_stem(p.stem + ADDED) for p in sources]
    markets, tiers = (json.loads(p.read_text("utf-8")) for p in sources)
    old = json.loads(TIERS.read_text("utf-8"))["tiers"]
    verify_snapshot(snapshot)
    listed = {m["symbol"] for m in markets["symbols"] if m["status"] == "TRADING"}
    for symbol in (s for s, periods in universe().items() if periods[-1].delisted):
        name = f"{symbol.removesuffix('USDT')}/USDT:USDT"
        if symbol not in listed:
            others = [m for m in markets["symbols"] if m["symbol"] != symbol]
            markets["symbols"] = [*others, market(snapshot, symbol)]
        if name not in tiers:
            if name not in old:
                raise ValueError(f"{symbol} has no maintenance margin in {TIERS.name}")
            tiers[name] = old[name]
    texts = {p: json.dumps(d, indent=1) + "\n" for p, d in zip(new, (markets, tiers), strict=True)}
    for path, text in texts.items():
        if path.exists() and path.read_text("utf-8") != text:
            raise ValueError(
                f"{path} exists already with other content, and is never changed. "
                "To make it again, delete it yourself first"
            )
    parts = [path.with_suffix(".part") for path in new]  # a full disk must not leave half a file
    for part, text in zip(parts, texts.values(), strict=True):
        part.write_text(text, encoding="utf-8", newline="\n")
    for part, path in zip(parts, new, strict=True):
        part.replace(path)
    return new[0], new[1]


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description="Add the delisted pairs to the market list.")
    ap.add_argument("--snapshot", type=Path, required=True, help="data/snapshots/<hash>")
    ap.add_argument("--markets", type=Path, required=True, help="data/markets")
    args = ap.parse_args()
    try:
        for file in write_files(args.snapshot, args.markets):
            print(f"Wrote {file}")
    except (OSError, ValueError) as e:
        raise SystemExit(f"Nothing was written: {e}") from e
