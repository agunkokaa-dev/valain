"""Attack 7: 20 exams in a row with ideas that are alike, all on the same exam days.

Criterion (a) allows 5% of such people to pass at least one of the 20. Prices without an edge, one
coin, after costs. Nothing is chosen by looking at an exam.
- "average": long above the average of 100, 200, ... 2,000 hours, short below it (as in b5).
- "small wins": b3 with a target of 0.3% and falls of 20 sizes, the rarest first. The practice
  days only say where the sizes begin (3 trades per 731 days) and end (12 trades).
Usage: b7_twenty.py [histories]. Seed: 'b7 number'.
"""

import random
import sys
import time
from collections.abc import Sequence
from concurrent.futures import ProcessPoolExecutor

import a2_market as old
import polars as pl
from market import candles, falls, practised, swing, trade
from shared import CANDIDATES, DAYS, PRACTICE, cell, luck

EXAMS = 20
old.HOURS = DAYS * 24


def average(number: int) -> list[float]:
    price = old.prices(random.Random(f"b7 {number}"))
    found = []
    for n in range(100, 2001, 100):
        side = 2 * (price > price.rolling_mean(n)).cast(pl.Int32) - 1
        found.append(luck(old.earned(price, side[old.WARM : -1])[0]))
    return found


def small_wins(number: int) -> list[float]:
    end = PRACTICE + DAYS
    (coin,) = candles(random.Random(f"b7 {number}"), 1, end)
    scale = swing(coin)
    rare, often = practised(coin, (3, 12), scale).values()
    found = []
    for k in range(EXAMS):
        fall = rare + (often - rare) * k / (EXAMS - 1)
        signals = falls(coin, fall, PRACTICE, end, scale)
        found.append(luck(trade(coin, signals, 0.003, 0.5, PRACTICE, end)[0]))
    return found


def once(people: Sequence[Sequence[float]], rule: str) -> str:
    level = CANDIDATES[rule]
    passed = sum(any(p <= level(k) for k, p in enumerate(exams, 1)) for exams in people)
    return cell(passed / len(people), len(people))


if __name__ == "__main__":
    n, began = int(sys.argv[1]), time.time()
    print("At least one of 20 exams passed (criterion (a) allows 5%):")
    with ProcessPoolExecutor(4) as pool:
        for name, idea in (("average", average), ("small wins", small_wins)):
            people = list(pool.map(idea, range(n), chunksize=5))
            shares = ", ".join(f"{rule} {once(people, rule)}" for rule in CANDIDATES)
            print(f"{name:12s} {shares} | {time.time() - began:.0f} s", flush=True)
