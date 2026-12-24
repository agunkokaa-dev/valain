"""Attack 3: buy a fall within 24 hours, take a small win, and sit out losses with a wide stop.

On prices without an edge (market.py), one coin, after costs. How large the fall must be is set on
the practice days alone, so that about the wanted number of trades comes out. "fixed": in percent.
"scaled": against the swings of the last 20 days, so the trades come more evenly. The stop is 50%.
Nothing sees the exam days.
Usage: b3_wins.py [histories] [name of the seed]. Seed: 'name number'.
"""

import math
import random
import sys
import time
from concurrent.futures import ProcessPoolExecutor
from itertools import product
from statistics import mean, stdev

from market import COST, accepted, candles, falls, practised, swing, trade
from shared import DAYS, HEAD, PRACTICE, luck, simulated

KINDS, WANTED, TARGETS = ("fixed", "scaled"), (3, 6, 12, 25, 60, 150), (0.003, 0.01, 0.04)
STOP, END = 0.5, PRACTICE + DAYS


def one(args: tuple[str, int]) -> list[tuple[float, float, int, int]]:
    (coin,) = candles(random.Random("{} {}".format(*args)), 1, END)
    found = []
    for kind in KINDS:
        scale = swing(coin) if kind == "scaled" else None
        for fall in practised(coin, WANTED, scale).values():
            signals = falls(coin, fall, PRACTICE, END, scale)
            for target in TARGETS:
                days, trades = trade(coin, signals, target, STOP, PRACTICE, END)
                found.append((luck(days), math.fsum(days), trades, sum(map(bool, days))))
    return found


if __name__ == "__main__":
    n, seed, began = int(sys.argv[1]), sys.argv[2], time.time()
    print(accepted(), HEAD, sep="\n")
    with ProcessPoolExecutor(4) as pool:
        every = list(pool.map(one, [(seed, i) for i in range(n)], chunksize=5))
    settings = product(KINDS, WANTED, TARGETS)
    for (kind, wanted, target), found in zip(settings, zip(*every, strict=True), strict=True):
        p, net, trades, active = zip(*found, strict=True)
        gross = [x + 2 * COST * k for x, k in zip(net, trades, strict=True)]
        print(
            f"{simulated(f'{kind} fall, ~{wanted} trades, target {target:.1%}', p)} | "
            f"{mean(trades):.0f} trades, result on {mean(active):.0f} days, "
            f"before costs {mean(gross):+.3f} ± {stdev(gross) / math.sqrt(n):.3f}"
        )
    print(f"{time.time() - began:.0f} s")
