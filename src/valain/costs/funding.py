"""Real funding (P6.2): what each trade paid or received, from the funding events in the snapshot.

Rules and limits: docs/spec/cost-overlay.md §2.
"""

import math
from collections.abc import Sequence
from datetime import datetime

import polars as pl

from valain.costs.data import read
from valain.data_guard.funding import events
from valain.data_guard.snapshot import verify_snapshot
from valain.engine.base import Config, Trade


def real_funding(trades: Sequence[Trade], config: Config) -> tuple[float, ...]:
    """USDT per trade, in the same order: received > 0, paid < 0.

    Raises ValueError if the engine charged a trade something else than the events say.
    """
    verify_snapshot(config.snapshot)
    tables = {pair: _per_coin(config, pair) for pair in {t.pair for t in trades}}
    result = []
    for t in trades:
        side = 1 if t.is_short else -1  # longs pay positive rates
        total, counted = _payments(
            tables[t.pair], side * t.amount, _ms(t.open_time), _ms(t.close_time)
        )
        if not math.isclose(total, t.funding, rel_tol=1e-6, abs_tol=1e-6):
            raise ValueError(f"the engine's funding isn't the {total} USDT of the events: {t}")
        result.append(counted)
    return tuple(result)


def held_funding(config: Config, pair: str, amount: float, opened: int, closed: int) -> float:
    """USDT for a long of this amount between two times (ms) that no engine has traded. The caller
    verifies the snapshot, once for all coins."""
    return _payments(_per_coin(config, pair), -amount, opened, closed)[1]


def _payments(table: pl.DataFrame, amount: float, opened: int, closed: int) -> tuple[float, float]:
    """The sum of all events, and of those that count. amount: more than 0 for a short."""
    times = table["time"]
    held = table[times.search_sorted(opened) : times.search_sorted(closed, "right")]
    payments = [(time, amount * x) for time, x in held.iter_rows()]
    # Whether an order at the very second of an event is in time is uncertain on Binance, so such a
    # payment counts as a cost but never as income (D-019).
    counted = sum(p for time, p in payments if p < 0 or opened < time < closed)
    return sum(p for _, p in payments), counted


def _ms(t: datetime) -> int:
    return int(t.timestamp() * 1000)


def _per_coin(config: Config, pair: str) -> pl.DataFrame:
    """time and what a short receives per coin: the rate times the mark price at that moment."""
    traded = read(config, pair, "1m-futures", ["volume"]).filter(pl.col("volume") > 0)["time"]
    table = events(read(config, pair, "1h-funding_rate", ["funding_rate"]), traded.last(), pair)  # type: ignore[arg-type]
    mark = read(config, pair, "1h-mark", ["open", "close"]).with_columns(candle=pl.col("time"))
    # Without a mark candle at the event, the last known price: the close of the one before.
    price = pl.when(pl.col("candle") == pl.col("time")).then("open").otherwise("close")
    result = table.join_asof(mark, on="time").select("time", pl.col("rate") * price)
    if result["rate"].null_count():
        raise ValueError(f"{pair}: funding events before the first mark price")
    return result
