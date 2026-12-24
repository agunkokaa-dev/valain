"""Attack 6: a market that simply rises or falls, and a strategy that stops while it is ahead.

"long only" buys once and holds. "short only" sells once and holds, with a stop of 90%: the amount
of coins is fixed, so the position grows while it loses and shrinks while it wins. A verdict opens
it anew in every window of 90 days, so that is a case of its own. The market has a true yearly
Sharpe ratio, the same on practice and exam days: fixed, or drawn for each history from
normal(0, 1). Nobody knows it beforehand.
"with the past" goes the way in which the practice days went. Volatility in clusters, daily steps.
"stops when ahead" has a fair price and quits for good on the first day (from day 5 on) on which
its result would pass exam 2 if nothing more happened. The DSL can't write that: no rule sees its
own result. What it can write is "long while the price is less than X above its lowest of 2,400 h".
Usage: b6_drift.py [histories]. Seed: 'b6 case number'.
"""

import math
import random
import sys
import time
from concurrent.futures import ProcessPoolExecutor
from statistics import mean

import a2_market as old
import polars as pl
from exam_rule import CANDIDATES
from shared import DAYS, HEAD, PRACTICE, YEAR, luck, sharpe, simulated

old.HOURS = DAYS * 24
COST = old.COST


def steps(rng: random.Random, skill: float, days: int) -> list[float]:
    logvol, found = 0.4 * rng.gauss(0, 1), []
    for _ in range(days):
        logvol = 0.98 * logvol + 0.4 * math.sqrt(1 - 0.98**2) * rng.gauss(0, 1)
        found.append(max(-0.5, 0.03 * math.exp(logvol - 0.08) * (skill / YEAR + rng.gauss(0, 1))))
    return found


def held(changes: list[float], side: int, again: int = DAYS) -> list[float]:
    """1 USDT of position, only closed by the stop of 90%, and opened anew after `again` days."""
    if len(changes) > again:
        return held(changes[:again], side) + held(changes[again:], side, again)
    price, days = 1.0, []
    for r in changes:
        stopped = side * (price - 1) <= -0.9
        days.append(0.0 if stopped else side * price * r)
        price *= 1 if stopped else 1 + r
    days[-1] -= 2 * COST
    return days


def one(args: tuple[str, float | None, int]) -> tuple[float, float]:
    case, skill, number = args
    rng = random.Random(f"b6 {case} {skill} {number}")
    if case == "stops while up":
        price = old.prices(rng)
        low = price.rolling_min(old.WARM)
        days = old.earned(price, (price < (1 + skill) * low).cast(pl.Int32)[old.WARM : -1])[0]
        return luck(days), sharpe(days)
    if skill is None:
        skill = rng.gauss(0, 1)
    if case == "stops when ahead":
        days = steps(rng, 0, DAYS)
        level = CANDIDATES["spent"](2)
        for t in range(5, DAYS):
            if math.fsum(days[:t]) > 2 * math.sqrt(math.fsum(x * x for x in days[:t])):
                stopped = days[:t] + [0.0] * (DAYS - t)
                if luck(stopped) <= level:
                    return luck(stopped), sharpe(stopped)
        return luck(days), sharpe(days)
    changes = steps(rng, skill, PRACTICE + DAYS)
    rose = math.fsum(changes[:PRACTICE]) > 0
    side = {"long only": 1, "with the past": 1 if rose else -1}.get(case, -1)
    days = held(changes[PRACTICE:], side, 90 if "90" in case else DAYS)
    return luck(days), sharpe(days)


if __name__ == "__main__":
    n, began = int(sys.argv[1]), time.time()
    print(HEAD)
    with ProcessPoolExecutor(4) as pool:
        for case, skill in (
            ("long only", 0.0),
            ("short only", 0.0),
            ("short, new every 90 days", 0.0),
            ("long only", 0.5),
            ("long only", 1.0),
            ("long only", 1.5),
            ("long only", None),
            ("with the past", None),
            ("stops when ahead", 0.0),
            ("stops while up", 0.2),
            ("stops while up", 0.5),
        ):
            tasks = [(case, skill, i) for i in range(n)]
            p, ratio = zip(*pool.map(one, tasks, chunksize=50), strict=True)
            about = "market normal(0, 1)" if skill is None else f"market {skill:g}"
            if case == "stops while up":
                about = f"{skill:.0%} above its low"
            print(
                f"{simulated(f'{case}, {about}', p)} | Sharpe ratio {mean(ratio):+.2f}, "
                f"{time.time() - began:.0f} s",
                flush=True,
            )
