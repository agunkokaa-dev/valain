"""Equity curve after real costs (P6.5): what the account is worth, day by day.

Rules and limits: docs/spec/cost-overlay.md §5.
"""

from bisect import bisect_right
from collections.abc import Sequence
from itertools import accumulate

import polars as pl

from valain.costs.data import read
from valain.costs.fragility import Repriced
from valain.data_guard.quality import DAY
from valain.data_guard.snapshot import verify_snapshot
from valain.engine.base import Config, Timerange


def equity(trades: Sequence[Repriced], config: Config, timerange: Timerange) -> pl.DataFrame:
    """time (ms) and equity (USDT) at the start, at every midnight UTC after it and at the end.

    trades: all trades of a backtest with this config and timerange, from reprice().
    """
    verify_snapshot(config.snapshot)
    start, end = (int(t.timestamp() * 1000) for t in (timerange.start, timerange.end))
    times = [start, *range(start // DAY * DAY + DAY, end, DAY), end]
    marks = {
        pair: dict(read(config, pair, "1h-mark", ["open"]).iter_rows())
        for pair in {r.trade.pair for r in trades}
    }
    booked, floating = [0.0] * len(times), [0.0] * len(times)
    for r in trades:
        t, side = r.trade, -1 if r.trade.is_short else 1
        opened, closed = (int(x.timestamp() * 1000) for x in (t.open_time, r.closed))
        if not start <= opened <= closed <= end:
            raise ValueError(f"this trade isn't inside {timerange}: {t}")
        # An order at midnight sharp belongs to the new day, except at the very end.
        done = min(bisect_right(times, closed), len(times) - 1)
        booked[done] += r.profit
        # shortcut: fees, impact and funding count when the trade ends. Spread them over its days if
        # the funding of trades that stay open for weeks matters.
        for i in range(bisect_right(times, opened), done):
            if times[i] not in marks[t.pair]:
                raise ValueError(f"{t.pair} has no mark price at {times[i]} (ms), so no equity")
            floating[i] += side * t.amount * (marks[t.pair][times[i]] - t.open_price)
    total = [config.wallet + b + f for b, f in zip(accumulate(booked), floating, strict=True)]
    return pl.DataFrame({"time": times, "equity": total})
