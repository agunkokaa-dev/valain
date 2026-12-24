"""Attack 5: choose exam 2 after exam 1, without ever opening the prices of the exam days.

Exam 1 is an idea without skill: long above the average of n hours, short below it (or the other
way round, its mirror), on the prices of a2_market.py, after costs. What the next exam can know:
- "answer": only whether exam 1 earned (NOT PROVEN) or lost (FAIL). If it lost: hand in the mirror.
  If it earned: hand in an idea that has nothing to do with it.
- "report": the saved results (.json) hold the days of 30 random configurations. Hand in the best
  of them, or the best of them and their mirrors, as an idea of its own.
Usage: b5_reports.py [histories]. Seed: 'b5 number'.
"""

import random
import sys
import time
from concurrent.futures import ProcessPoolExecutor
from statistics import mean

import a2_market as old
import polars as pl
from shared import DAYS, HEAD, luck, sharpe, simulated

old.HOURS = DAYS * 24
NAMES = (
    "an idea nobody chose (control)",
    "answer only: the mirror if exam 1 lost",
    "report, narrow range: best of 30",
    "report, narrow range: best of 30 and mirrors",
    "report, wide range: best of 30",
    "report, wide range: best of 30 and mirrors",
)


def one(number: int) -> list[tuple[float, float]]:
    rng = random.Random(f"b5 {number}")
    price, other = old.prices(rng), old.prices(rng)

    def results(p: pl.Series, n: int) -> tuple[list[float], list[float]]:
        side = (2 * (p > p.rolling_mean(n)).cast(pl.Int32) - 1)[old.WARM : -1]
        return old.earned(p, side)[0], old.earned(p, -side)[0]

    first, mirror = results(price, 200)
    unrelated = results(other, 200)[0]
    handed_in = [first, mirror if sum(first) < 0 else unrelated]
    for values in (range(160, 241), range(20, 2401, 20)):
        tried = [results(price, n) for n in rng.sample(values, 30)]
        handed_in.append(max((t[0] for t in tried), key=sharpe))
        handed_in.append(max((x for t in tried for x in t), key=sharpe))
    return [(luck(x), sharpe(x)) for x in handed_in]


if __name__ == "__main__":
    n, began = int(sys.argv[1]), time.time()
    print(HEAD)
    with ProcessPoolExecutor(4) as pool:
        every = list(pool.map(one, range(n), chunksize=10))
    for name, found in zip(NAMES, zip(*every, strict=True), strict=True):
        p, ratio = zip(*found, strict=True)
        print(f"{simulated(name, p)} | Sharpe ratio on the exam days {mean(ratio):+.2f}")
    print(f"{time.time() - began:.0f} s")
