"""Cost fragility (P6.4): real costs per trade, and which trades would have ended another way.

Rules, sources and limits: docs/spec/cost-overlay.md §4.
"""

from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass, replace
from datetime import datetime, timedelta
from pathlib import Path

import polars as pl

from valain.costs.data import read
from valain.costs.funding import real_funding
from valain.costs.impact import market_impact
from valain.costs.liquidation import liquidations
from valain.dsl.parser import Strategy
from valain.engine.base import Config, Trade

LIQUIDATED = "liquidated"
STOPPED = "stop would have been hit"
MISSED = "take-profit would have been missed"
LOSS = "win turned into a loss"


@dataclass(frozen=True)
class Repriced:
    trade: Trade  # as the engine reported it
    closed: datetime  # when it ended: earlier than the engine says if it was liquidated
    profit: float  # USDT, after market impact, real funding and liquidation
    change: str  # how it would have ended another way; "" if it isn't flagged


def reprice(
    trades: Sequence[Trade], strategy: Strategy, config: Config, margin_tiers: Path
) -> tuple[Repriced, ...]:
    """One per trade of a backtest of this strategy with this config, in the same order.

    margin_tiers: Binance's table as saved by `make margin-tiers`.
    """
    impacts = market_impact(trades, config)
    funding = real_funding(trades, config)
    # The real entry price is worse, and the stop, the target and the liquidation price follow it.
    filled = [
        replace(t, open_price=t.open_price * (1 + _side(t) * i.open))
        for t, i in zip(trades, impacts, strict=True)
    ]
    dead = liquidations(filled, config, margin_tiers)
    kind = f"{config.timeframe}-futures"
    candles = {p: read(config, p, kind, ["low", "high"]) for p in {t.pair for t in trades}}
    result = []
    for t, i, received, f, liquidation in zip(trades, impacts, funding, filled, dead, strict=True):
        if liquidation is not None:
            result.append(Repriced(t, liquidation.time, liquidation.profit, LIQUIDATED))
            continue
        profit = t.profit - t.funding + received - i.cost
        change = _other_exit(f, strategy, candles[t.pair])
        if not change and t.profit > 0 >= profit:
            change = LOSS
        result.append(Repriced(t, t.close_time, profit, change))
    return tuple(result)


def score(trades: Sequence[Repriced]) -> float:
    """The fragility score: the share of trades that are flagged, from 0 to 1."""
    if not trades:
        raise ValueError("no trades, so there is no fragility score")
    return sum(bool(t.change) for t in trades) / len(trades)


def report(trades: Sequence[Repriced]) -> str:
    flagged = [t for t in trades if t.change]
    lines = [
        f"# Cost fragility: {score(trades):.1%} ({len(flagged):,} of {len(trades):,} trades)",
        "",
        "Trades that would have ended another way at real costs. Rules: docs/spec/cost-overlay.md "
        "§4. Times are UTC, profits in USDT.",
        "",
        "| Why | Trades |",
        "|---|---|",
        *(f"| {why} | {n:,} |" for why, n in Counter(t.change for t in flagged).most_common()),
        "",
        "| Pair | Side | Opened | Closed | Profit in the backtest | After real costs | Why |",
        "|---|---|---|---|---|---|---|",
    ]
    for r in flagged:
        t = r.trade
        lines.append(
            f"| {t.pair} | {'short' if t.is_short else 'long'} | {t.open_time:%Y-%m-%d %H:%M} "
            f"| {t.close_time:%Y-%m-%d %H:%M} | {t.profit:,.2f} | {r.profit:,.2f} | {r.change} |"
        )
    return "\n".join(lines) + "\n"


def _side(t: Trade) -> int:
    return -1 if t.is_short else 1


def levels(t: Trade, s: Strategy) -> tuple[float, float | None]:
    """The prices of the stop and, if there is one, of the take-profit (dsl.md §1)."""
    side = _side(t)
    stop = t.open_price * (1 - side * float(s.stoploss) / 100)
    if s.take_profit is None:
        return stop, None
    fees = (1 + side * t.fee_open) / (1 - side * t.fee_close)
    return stop, t.open_price * (1 + side * float(s.take_profit) / 100) * fees


def _other_exit(t: Trade, s: Strategy, candles: pl.DataFrame) -> str:
    """Whether a trade opened at t.open_price would have had another exit than the reported one."""
    if t.exit_reason == "stop_loss":  # stopped in any case, and with the same loss
        return ""
    side = _side(t)
    limit = None if s.max_hold is None else timedelta(minutes=s.max_hold)
    # "roi" is the take-profit or max_hold. A delisting settles at the close of its candle. Every
    # other exit is at the open of its candle, so the rest of that candle came too late.
    at_target = t.exit_reason == "roi" and (limit is None or t.close_time - t.open_time < limit)
    opened, closed = (int(x.timestamp() * 1000) for x in (t.open_time, t.close_time))
    whole = at_target or t.exit_reason == "delisted"
    end = candles["time"].search_sorted(closed, "right" if whole else "left")
    held = candles[candles["time"].search_sorted(opened) : end]
    against, in_favour = ("high", "low") if t.is_short else ("low", "high")

    stop, target = levels(t, s)
    if (side * (held[against] - stop) <= 0).any():
        return STOPPED
    if at_target:
        assert target is not None
        if side * (held[in_favour][-1] - target) < 0:
            return MISSED
    return ""
