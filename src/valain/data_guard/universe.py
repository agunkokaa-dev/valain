"""The universe (P2.2): every pair of the research, delisted ones included (Rule D4, D-009).

universe.json lists the periods in which each pair traded: the first and the last minute with a
trade in our data, UTC, and null for a pair that still trades. A pair can have several, because
Binance may delist a perp and launch it again under the same name.
Rules: docs/spec/data-guard.md §12.
Run: python -m valain.data_guard.universe (prints the symbols, for the Makefile)
"""

import json
from dataclasses import dataclass
from datetime import UTC, datetime
from itertools import pairwise
from pathlib import Path

FILE = Path(__file__).with_name("universe.json")


@dataclass(frozen=True)
class Period:
    listed: datetime  # the first minute with a trade
    delisted: datetime | None  # the last one; None while it still trades


def universe(file: Path = FILE) -> dict[str, tuple[Period, ...]]:
    """The periods of each symbol, oldest first."""

    def time(text: str) -> datetime:
        return datetime.strptime(text, "%Y-%m-%d %H:%M").replace(tzinfo=UTC)

    pairs: dict[str, tuple[Period, ...]] = {}
    # As a list of (symbol, periods), so that a symbol that is listed twice isn't lost.
    for symbol, rows in json.loads(file.read_text("utf-8"), object_pairs_hook=list):
        if symbol in pairs:
            raise ValueError(f"{file}: {symbol} is listed twice")
        try:
            periods = tuple(Period(time(a), None if b is None else time(b)) for a, b in rows)
        except (TypeError, ValueError) as e:
            raise ValueError(f"{file}: {symbol} is not a USDT pair with sensible dates") from e
        pairs[symbol] = periods
        good = all(p.delisted is None or p.listed < p.delisted for p in periods)
        good &= all(a.delisted is not None and a.delisted < b.listed for a, b in pairwise(periods))
        if not periods or not good or not symbol.endswith("USDT"):
            raise ValueError(f"{file}: {symbol} is not a USDT pair with sensible dates")
    if not pairs:
        raise ValueError(f"{file} has no pairs")
    return pairs


if __name__ == "__main__":
    print(*universe())
