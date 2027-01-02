"""Honest numbers (P9.5, P9.6): a result next to simply holding the same coins, and the risk in it.

For a person to read. No check of the verdict uses them. Rules and limits: docs/spec/practice.md §5.
"""

import math
from collections.abc import Mapping, Sequence
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from itertools import accumulate
from typing import Any

import polars as pl

from valain.costs.data import read
from valain.costs.fragility import Repriced, levels
from valain.costs.funding import held_funding
from valain.data_guard.quality import STEP
from valain.data_guard.snapshot import verify_snapshot
from valain.dsl.parser import Strategy
from valain.engine.base import Config, Timerange, Trade
from valain.validation.page import deepest_fall

FEW = 30  # trades; under that a warning
LOPSIDED = 5  # a stop more than this many times the take-profit
FEE = 0.0005  # per side, as in the pinned engine, if there is no trade that says it
WATCHED = 180  # days that each fresh account is watched (D-038)
LIMITS = range(2, 41)  # percent, as on the slider of the Research page


def numbers(
    s: Strategy,
    config: Config,
    days: Mapping[str, Timerange],
    trades: Sequence[Repriced],
    daily: Sequence[float],
    double: Sequence[float] = (),
    exam: bool = False,
) -> dict[str, Any]:
    """All of them, for the JSON file and the page.

    days: when the idea could trade each coin. daily: what the account won or lost on each day.
    double: the same at double fees, if there is such a run. An exam gets nothing of P9.6 (D-038).
    """
    fee = trades[0].trade.fee_open if trades else FEE
    found: dict[str, Any] = {"trades": len(trades), "result": sum(t.profit for t in trades)}
    # Whatever goes wrong here: a verdict that took hours must not be lost for it.
    try:
        found["holding"] = holding(config, days, fee)
    except Exception as e:
        found["holding"] = {"problem": _why(e)}
    found["words"] = _words(found, s)
    try:
        balance = list(accumulate(daily, initial=config.wallet))
        top, _, fall = deepest_fall(balance)
        risk = {
            "losing_streak": losing_streak(trades, s),
            "deepest_fall": fall,
            "deepest_fall_share": fall / balance[top] if fall else 0.0,
            "stops": all_stops(trades, s, config),
        }
    except Exception as e:
        found["words"] += [f"The risk could not be calculated: {_why(e)}."]
        return found
    found |= risk
    if exam:
        return found
    try:
        return found | _survived(config, days, daily, double)
    except Exception as e:
        found["words"] += [f"The survival of the account could not be calculated: {_why(e)}."]
        return found


def _why(e: Exception) -> str:
    return str(e) if isinstance(e, ValueError) else f"{type(e).__name__}: {e}"


def holding(config: Config, days: Mapping[str, Timerange], fee: float) -> dict[str, Any]:
    """Each coin bought at its first open and sold at its last close in these days: long, without
    leverage, after fees and real funding. In equal parts, together as much money as the idea could
    have in its trades at the same time."""
    if not days:
        raise ValueError("no days were tested")
    verify_snapshot(config.snapshot)
    # One trade per coin at a time, and Freqtrade keeps 1% of the wallet back.
    spans = days.values()
    coins_at_once = max(sum(x.start <= d.start < x.end for x in spans) for d in spans)
    affordable = int(config.wallet * 0.99 / config.stake_amount + 1e-9)
    money = config.stake_amount * min(config.max_open_trades, coins_at_once, affordable)
    coins: dict[str, dict[str, Any]] = {}
    for pair, span in days.items():
        start, end = (int(t.timestamp() * 1000) for t in (span.start, span.end))
        candles = read(config, pair, f"{config.timeframe}-futures", ["open", "close"]).filter(
            pl.col("time") >= start, pl.col("time") < end
        )
        if candles.is_empty():
            raise ValueError(f"{pair} has no candles in these days, so nobody could hold it")
        bought, sold = float(candles["open"][0]), float(candles["close"][-1])
        first, last = int(candles["time"][0]), int(candles["time"][-1]) + STEP[config.timeframe]
        amount = money / len(days) / bought
        fees = amount * (bought + sold) * fee
        # Without a payment at the very end: its rate and price belong to the next day, and after
        # the last practice day that is an exam day.
        funding = held_funding(config, pair, amount, first, last - 1)
        coins[pair] = {
            "from": _day(first),
            "to": _day(last - 1),
            "bought": bought,
            "sold": sold,
            "fees": fees,
            "funding": funding,
            "profit": amount * (sold - bought) - fees + funding,
        }
    profit = math.fsum(c["profit"] for c in coins.values())
    return {
        "money": money,
        "profit": profit,
        "wallet": config.wallet,
        "with_wallet": profit * config.wallet / money,
        "coins": coins,
    }


def _survived(
    config: Config,
    days: Mapping[str, Timerange],
    daily: Sequence[float],
    double: Sequence[float],
) -> dict[str, Any]:
    """The largest fall in percent, and survival() for a start on the first tested day and on the
    first day of every month after it."""
    if not all(map(math.isfinite, daily)):
        raise ValueError("the result of a day is not a number")
    # That run can break off earlier, and then it has fewer starts.
    whole = len(double) == len(daily) and all(map(math.isfinite, double))
    first = min((span.start for span in days.values()), default=datetime.min)
    dates = [f"{first + timedelta(days=i):%Y-%m-%d}" for i in range(len(daily))]
    starts = [i for i, date in enumerate(dates) if i == 0 or date.endswith("-01")]

    def lived(changes: Sequence[float]) -> dict[str, Any]:
        found = survival(changes, starts, config.wallet, WATCHED)
        if worst := found["worst"]:
            worst["start"] = dates[worst["start"]]
        return found

    return {
        "worst_fall_share": max(fall_shares(daily, config.wallet)),
        "survival": {
            "watched": WATCHED,
            "tested": len(daily),
            "wallet": config.wallet,
            "stake": config.stake_amount,
            **lived(daily),
            "double": lived(double) if whole else None,
        },
    }


def fall_shares(daily: Sequence[float], wallet: float) -> list[float]:
    """How far the account is below its highest balance so far, as a share of that: at the start,
    and at the end of each day."""
    balance = list(accumulate(daily, initial=wallet))
    return [(top - now) / top for now, top in zip(balance, accumulate(balance, max), strict=True)]


def survival(
    daily: Sequence[float], starts: Sequence[int], wallet: float, watched: int
) -> dict[str, Any]:
    """A fresh account with the full wallet for each start, a day in `daily`, 0 for the first one.
    For each limit: how many of them fell that far from their own highest balance or further, and
    after how many days the quickest one did.

    A start with fewer than `watched` days left isn't counted, so that all have the same chance.
    """
    falls = {i: fall_shares(daily[i : i + watched], wallet) for i in starts}
    falls = {i: shares for i, shares in falls.items() if len(shares) == watched + 1}
    limits = []
    for limit in LIMITS if falls else ():
        # A fall of exactly the limit is a hit, also if adding up the days made it 9.99999999%.
        at = limit / 100 - 1e-9
        hits = [[d for d, x in enumerate(f) if x >= at] for f in falls.values()]
        quickest = min((days[0] for days in hits if days), default=None)
        limits.append({"limit": limit, "hit": sum(map(bool, hits)), "quickest": quickest})
    worst = max(falls, key=lambda i: max(falls[i]), default=None)
    return {
        "starts": len(falls),
        "limits": limits,
        "worst": None if worst is None else {"start": worst, "share": max(falls[worst])},
    }


def losing_streak(trades: Sequence[Repriced], s: Strategy) -> int:
    """The most trades in a row that lost money after real costs, in the order they ended."""
    longest = now = 0

    def ended(r: Repriced) -> tuple[datetime, bool, datetime]:  # inside a candle: after its open
        inside = r.closed != r.trade.close_time or _inside(r.trade, s)
        return r.closed, inside, r.trade.open_time

    for r in sorted(trades, key=ended):
        now = now + 1 if r.profit < 0 else 0
        longest = max(longest, now)
    return longest


def full_stop(t: Trade, s: Strategy) -> float:
    """What this trade loses in USDT if it hits its stop: the way to it and both fees."""
    stop, _ = levels(t, s)
    return t.amount * (abs(t.open_price - stop) + t.open_price * t.fee_open + stop * t.fee_close)


def all_stops(trades: Sequence[Repriced], s: Strategy, config: Config) -> dict[str, Any]:
    """The most that would have been lost if every trade open at one time had hit its stop: the way
    to the stop and both fees."""
    candle = timedelta(milliseconds=STEP[config.timeframe])
    changes = []
    for r in trades:
        t = r.trade
        loss = full_stop(t, s)
        end = t.close_time + candle if _inside(t, s) else t.close_time
        # What ends at an open is over when the next trade starts there, so it comes first.
        changes += [(end, 0, -loss, -1), (t.open_time, 1, loss, 1)]
    worst, count, when = 0.0, 0, None
    open_loss, open_trades = 0.0, 0
    for time, _, loss, trade in sorted(changes):
        open_loss, open_trades = open_loss + loss, open_trades + trade
        if open_loss > worst + 1e-9:
            worst, count, when = open_loss, open_trades, time
    return {
        "loss": worst,
        "share": worst / config.wallet,
        "trades": count,
        "when": None if when is None else f"{when:%Y-%m-%dT%H:%MZ}",
    }


def _inside(t: Trade, s: Strategy) -> bool:
    """Whether it ended inside its last candle, and not at the open (dsl.md §2)."""
    if t.exit_reason == "roi":
        limit = None if s.max_hold is None else timedelta(minutes=s.max_hold)
        return limit is None or t.close_time - t.open_time < limit
    return t.exit_reason in ("stop_loss", "liquidation", "delisted")


def _words(found: Mapping[str, Any], s: Strategy) -> list[str]:
    """The comparison in a sentence, and the warnings."""
    result, held = found["result"], found["holding"]
    if "problem" in held:
        words = [f"The coins simply held could not be calculated: {held['problem']}."]
    else:
        gap = result - held["profit"]
        both = f"{result:,.2f} USDT against {held['profit']:,.2f} USDT"
        if gap < 0:
            words = [f"The idea did worse than simply holding the coins: {both}."]
        else:
            lost = " It lost money all the same." if result < 0 else ""
            words = [
                f"The idea did not do worse than simply holding the coins: {both}.{lost} That "
                "alone proves nothing: when prices fall, doing nothing is better than holding too."
            ]
    if found["trades"] < FEW:
        words += [
            f"Warning: only {found['trades']} trade{'s' * (found['trades'] != 1)}. With fewer than "
            f"{FEW}, one lucky or unlucky trade can change the whole result."
        ]
    if s.take_profit is not None:
        times = Decimal(s.stoploss) / Decimal(s.take_profit)
        if times > LOPSIDED:
            words += [
                f"Warning: the stop ({s.stoploss}%) is {times:.1f} times the take-profit "
                f"({s.take_profit}%). One stop costs more than {int(times)} wins bring in, so many "
                "small wins can hide a large loss."
            ]
    return words


def _day(ms: int) -> str:
    return f"{datetime.fromtimestamp(ms / 1000, UTC):%Y-%m-%d}"
