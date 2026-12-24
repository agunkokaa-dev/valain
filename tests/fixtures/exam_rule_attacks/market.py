"""Made-up 1h candles without an edge, and a strategy that buys a fall and takes small wins.

Between two closes the price moves like a Brownian motion, so its high and low are drawn exactly.
Every step has mean 0, whatever came before: any rule that sees only the past earns 0 before costs.
Volatility comes in clusters, with the numbers of a2_market.py. Several coins move together (0.7).
"""

import math
import random
from collections.abc import Sequence

import polars as pl
from shared import DAYS, PRACTICE

from valain.dsl.parser import parse

COST = 0.0006  # fee and impact per order, as in a2_market.py
ALIKE = 0.7
Coin = tuple[list[float], list[float], list[float]]  # close, high, low
FALLS = [x / 1000 for x in range(250, 9, -5)]
SWINGS = [x / 20 for x in range(80, 3, -1)]


def candles(rng: random.Random, coins: int, days: int) -> list[Coin]:
    gauss, uniform = rng.gauss, rng.random
    found: list[Coin] = [([], [], []) for _ in range(coins)]
    last, logvol, own = [100.0] * coins, 0.4 * gauss(0, 1), math.sqrt(1 - ALIKE)
    for h in range(days * 24):
        if h % 24 == 0:
            logvol = 0.98 * logvol + 0.4 * math.sqrt(1 - 0.98**2) * gauss(0, 1)
            sd = 0.03 / math.sqrt(24) * math.exp(logvol - 0.08)
        market = math.sqrt(ALIKE) * gauss(0, 1)
        for i, (close, high, low) in enumerate(found):
            p, s = last[i], last[i] * sd
            q = p + s * (market + own * gauss(0, 1))
            reach = (q - p) ** 2
            high.append((p + q + math.sqrt(reach - 2 * s * s * math.log(1 - uniform()))) / 2)
            low.append((p + q - math.sqrt(reach - 2 * s * s * math.log(1 - uniform()))) / 2)
            close.append(q)
            last[i] = q
    return found


def swing(coin: Coin) -> list[float]:
    """stdev(close, 480) / sma(close, 480): how far the price moved in the last 20 days."""
    close = pl.Series(coin[0])
    return (close.rolling_std(480, ddof=0) / close.rolling_mean(480)).fill_null(math.nan).to_list()


def falls(
    coin: Coin, fall: float, first: int, last: int, scale: Sequence[float] | None = None
) -> list[int]:
    """The candles of these days at whose close the price is lower by `fall` than 24 h ago.

    With a scale, by `fall` times that. Then the trades come more evenly.
    """
    close, hours = coin[0], range(max(24, first * 24 - 1), last * 24 - 1)
    if scale is None:
        return [h for h in hours if close[h] < (1 - fall) * close[h - 24]]
    return [h for h in hours if close[h] < (1 - fall * scale[h]) * close[h - 24]]


def trade(
    coin: Coin, signals: Sequence[int], target: float, stop: float, first: int, last: int
) -> tuple[list[float], int]:
    """What 1 USDT per trade earns each day, and the number of trades. Accounts as in equity.py."""
    close, high, low = coin
    days, count, free = [0.0] * (last - first), 0, 0
    for h in signals:
        if h < free:
            continue
        entry, worth, j, end = close[h], 0.0, h, None
        up, down = entry * (1 + target + 2 * COST), entry * (1 - stop)
        while end is None:
            j += 1
            if low[j] <= down:  # also if both are reached in one candle
                end = -stop
            elif high[j] >= up:
                end = target + 2 * COST
            elif j == last * 24 - 1:
                end = close[j] / entry - 1
            elif j % 24 == 23:
                now = close[j] / entry - 1
                days[j // 24 - first] += now - worth
                worth = now
        days[j // 24 - first] += end - 2 * COST - worth
        count, free = count + 1, j
    return days, count


def practised(
    coin: Coin, wanted: Sequence[int], scale: Sequence[float] | None, days: int = PRACTICE
) -> dict[int, float]:
    """For each wanted number of trades per 731 days: the largest fall that gave as many or more
    on the practice days."""
    found: dict[int, float] = {}
    for fall in FALLS if scale is None else SWINGS:
        count = trade(coin, falls(coin, fall, 0, days, scale), 0.01, 0.5, 0, days)[1]
        found |= {w: fall for w in wanted if w not in found and count >= w * days / DAYS}
        if len(found) == len(wanted):
            break
    return {w: found.get(w, fall) for w in wanted}


def dsl(scaled: bool) -> str:
    """The same strategy in the project's language."""
    size = "fall * stdev(close, 480) / sma(close, 480)" if scaled else "fall"
    return f"""dsl 1
strategy small_wins
timeframe 1h
let fall = ??(0.04..4.00, default 0.08)
long when close < (1 - {size}) * ago(close, 24)
exit long when close > 3 * ago(close, 24)
stoploss 50%
take_profit 0.5%
"""


def accepted() -> str:
    return f"the parser accepts them: {[parse(dsl(s)).warmup for s in (False, True)]}"


def selfcheck() -> None:
    """By hand: bought at 90 after a fall from 100, worth 81 at midnight, out at +1% a day later."""
    close = [100.0] * 24 + [90.0] * 23 + [81.0] + [90.0] * 24
    high = close[:50] + [92.0] + close[51:]
    signals = falls((close, high, close), 0.05, 0, 3)
    assert signals == list(range(24, 48))
    days, count = trade((close, high, close), signals, 0.01, 0.5, 0, 3)
    assert count == 1 and [round(d, 9) for d in days] == [0, -0.1, 0.11]
    days, count = trade((close, high, close), signals, 0.01, 0.05, 0, 3)
    # stopped in hour 47, but the price is still lower than 24 h ago: it buys again at 81, and wins
    assert count == 2 and [round(d, 9) for d in days] == [0, round(-0.05 - 2 * COST, 9), 0.01]
    print("trade() agrees with the calculation by hand")


if __name__ == "__main__":
    selfcheck()
