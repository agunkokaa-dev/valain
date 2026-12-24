"""Liquidation by mark price (P6.3): which trades the exchange would have closed, and their loss.

Rules, sources and limits: docs/spec/cost-overlay.md §3.
"""

import json
import math
from collections.abc import Sequence
from dataclasses import dataclass, replace
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import polars as pl

from valain.costs.data import read
from valain.costs.funding import real_funding
from valain.data_guard.quality import STEP
from valain.engine.base import Config, Trade

HOUR = 3_600_000


@dataclass(frozen=True)
class Liquidation:
    time: datetime  # start of the candle in which it happened
    price: float  # the mark price that triggers it
    profit: float  # USDT, in place of the trade's own: the whole margin and the entry fee are lost


def liquidation_price(
    open_price: float,
    amount: float,
    margin: float,
    is_short: bool,
    tiers: Sequence[tuple[float, float]],
) -> float:
    """The mark price at which an isolated position has only its maintenance margin left.

    tiers: (rate, deduction) for each size of position. The maintenance margin of a position is
    rate * value - deduction. The rates rise and the steps join up, so its own tier is always the
    one that asks for the most, and the first price reached is the one that counts.
    """
    value = amount * open_price
    if is_short:
        return min((value + margin + less) / (amount * (1 + rate)) for rate, less in tiers)
    return max((value - margin - less) / (amount * (1 - rate)) for rate, less in tiers)


def liquidations(
    trades: Sequence[Trade], config: Config, margin_tiers: Path
) -> tuple[Liquidation | None, ...]:
    """One per trade, in the same order; None if the trade was never liquidated.

    margin_tiers: Binance's table as saved by `make margin-tiers`.
    """
    funding = real_funding(trades, config)  # checks the snapshot too
    tables = json.loads(margin_tiers.read_text("utf-8"))
    pairs = {t.pair for t in trades}
    tiers = {pair: _tiers(tables, pair) for pair in pairs}
    marks = {pair: read(config, pair, "1h-mark", ["low", "high"]) for pair in pairs}
    prices = {pair: read(config, pair, "5m-futures", ["low", "high"]) for pair in pairs}
    result = []
    for t, received in zip(trades, funding, strict=True):
        margin = t.amount * t.open_price / t.leverage
        # Funding comes out of the margin. All that the trade paid counts from its start.
        left = margin + min(0.0, received)
        price = liquidation_price(t.open_price, t.amount, left, t.is_short, tiers[t.pair])
        held = t
        if t.exit_reason == "delisted":  # settled at the close of this candle, not at its open
            candle = timedelta(milliseconds=STEP[config.timeframe])
            held = replace(t, close_time=t.close_time + candle)
        time = _reached(held, price, marks[t.pair], prices[t.pair])
        if time is None and t.exit_reason == "liquidation":  # the engine's own, on traded prices
            time = t.close_time
        loss = margin + t.amount * t.open_price * t.fee_open
        result.append(None if time is None else Liquidation(time, price, -loss))
    return tuple(result)


def _reached(t: Trade, price: float, mark: pl.DataFrame, traded: pl.DataFrame) -> datetime | None:
    """When the mark price first got to `price` while the trade was open."""
    opened, closed = (int(x.timestamp() * 1000) for x in (t.open_time, t.close_time))
    beyond = pl.col("high") >= price if t.is_short else pl.col("low") <= price

    def rows(df: pl.DataFrame, start: int, end: int) -> pl.DataFrame:
        return df[df["time"].search_sorted(start) : df["time"].search_sorted(end)]

    first_hour = opened // HOUR * HOUR
    if rows(mark, first_hour, closed).height != math.ceil((closed - first_hour) / HOUR):
        raise ValueError(f"{t.pair}: hours without a mark price while this trade was open: {t}")
    at_close = t.close_price >= price if t.is_short else t.close_price <= price

    def while_open(hour: int) -> bool:
        """The first and the last hour may have got there before the trade opened or after it
        closed, so they count only if the traded price got there too in the part it was open."""
        end = hour + HOUR
        if opened <= hour and end <= closed:
            return True
        part = rows(traded, max(opened, hour), min(closed, end))
        return (end > closed and at_close) or not part.filter(beyond).is_empty()

    hits = rows(mark, first_hour, closed + 1).filter(beyond)["time"]
    hit = next((hour for hour in hits if while_open(hour)), None)
    return None if hit is None else datetime.fromtimestamp(max(hit, opened) / 1000, UTC)


def _tiers(tables: dict[str, Any], pair: str) -> list[tuple[float, float]]:
    name = f"{pair.removesuffix('USDT')}/USDT:USDT"  # the table's own spelling
    if name not in tables:
        raise ValueError(f"{pair} has no maintenance margin in the table (D-026)")
    return [(t["maintenanceMarginRate"], float(t["info"]["cum"])) for t in tables[name]]
