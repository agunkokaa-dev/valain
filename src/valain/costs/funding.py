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
        opened, closed, table = _ms(t.open_time), _ms(t.close_time), tables[t.pair]
        times = table["time"]
        held = table[times.search_sorted(opened) : times.search_sorted(closed, "right")]
        side = 1 if t.is_short else -1  # longs pay positive rates
        payments = [(time, side * t.amount * x) for time, x in held.iter_rows()]
        total = sum(p for _, p in payments)
        if not math.isclose(total, t.funding, rel_tol=1e-6, abs_tol=1e-6):
            raise ValueError(f"the engine's funding isn't the {total} USDT of the events: {t}")
        # Whether an order at the very second of an event is in time is uncertain on Binance, so
        # such a payment counts as a cost but never as income (D-019).
        result.append(sum(p for time, p in payments if p < 0 or opened < time < closed))
    return tuple(result)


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
