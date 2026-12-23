"""Square-root market impact (P6.1): how far an order's own size moves its price against it.

Rules, sources and limits: docs/spec/cost-overlay.md §1.
"""

import math
from collections import defaultdict
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime

import polars as pl

from valain.data_guard.audit import fmt
from valain.data_guard.quality import DAY, STEP, load
from valain.data_guard.snapshot import verify_snapshot
from valain.engine.base import Config, Trade

Y = 1.0  # D-018. Lowering it falls under Rule I7.


@dataclass(frozen=True)
class Impact:
    open: float  # how much worse the entry price is, as a fraction of it
    close: float  # the same for the exit price
    cost: float  # USDT, entry and exit together


def impact(amount: float, volume: float, volatility: float) -> float:
    """Price move against an order, as a fraction of the price: Y * volatility * sqrt(Q / V).

    amount and volume are in the same unit; volume and volatility cover the same period.
    """
    return Y * volatility * math.sqrt(amount / volume)


def market_impact(trades: Sequence[Trade], config: Config) -> tuple[Impact, ...]:
    """The impact on each trade of a backtest with this config, in the same order."""
    verify_snapshot(config.snapshot)
    # A reversal closes one trade and opens the next at the same time and on the same side: that
    # is one bigger order, which costs more than its two halves apart.
    orders: dict[tuple[str, datetime, bool], float] = defaultdict(float)
    for t in trades:
        orders[t.pair, t.open_time, not t.is_short] += t.amount
        orders[t.pair, t.close_time, t.is_short] += t.amount

    candles = {pair: _candles(config, pair) for pair in {t.pair for t in trades}}
    moves = {}
    for (pair, time, buy), amount in orders.items():
        # The candle in which the order fills counts too: a stop is often hit in a wild one.
        end = int(time.timestamp() * 1000) + STEP[config.timeframe]
        times = candles[pair]["time"]
        day = candles[pair][times.search_sorted(end - DAY) : times.search_sorted(end)]
        if not (volume := float(day["volume"].sum())) > 0:
            raise ValueError(f"{pair}: no trading in the 24 hours up to {fmt(end)}, so no price")
        moves[pair, time, buy] = impact(amount, volume, math.sqrt(day["squared"].sum()))

    result = []
    for t in trades:
        opened = moves[t.pair, t.open_time, not t.is_short]
        closed = moves[t.pair, t.close_time, t.is_short]
        cost = t.amount * (t.open_price * opened + t.close_price * closed)
        result.append(Impact(opened, closed, cost))
    return tuple(result)


def _candles(config: Config, pair: str) -> pl.DataFrame:
    """5m candles: time, volume in the base coin and the squared log return since the last one."""
    name = f"{pair.removesuffix('USDT')}_USDT_USDT-5m-futures.feather"
    df = load(config.snapshot / "futures" / name, ["open", "close", "volume"])
    if df is None:
        raise ValueError(f"{pair} is not in snapshot {config.snapshot.name}")
    before = pl.col("close").shift(1).fill_null(pl.col("open"))
    return df.select("time", "volume", squared=(pl.col("close") / before).log() ** 2)
