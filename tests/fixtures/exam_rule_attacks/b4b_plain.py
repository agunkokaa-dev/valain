"""Attack 4, a look inside: which check stops the "plain" ideas on the practice days?

The 18 settings of b4 on each history, judged on the 1,104 tested practice days.
Usage: b4b_plain.py [histories]. Seed: 'b4b number'.
"""

import random
import sys
import time
from concurrent.futures import ProcessPoolExecutor
from itertools import product

from b4_verdict import START, TARGETS, TOTAL, WANTED, verdict
from market import candles, falls, practised, swing


def one(number: int) -> list[tuple[bool, ...]]:
    rng = random.Random(f"b4b {number}")
    (coin,) = candles(rng, 1, TOTAL)
    found = []
    for scale in (None, swing(coin)):
        size = practised(coin, WANTED["plain"], scale, START)
        for wanted, target in product(WANTED["plain"], TARGETS):
            fell = falls(coin, size[wanted], 0, TOTAL, scale)
            signals = {True: fell, False: [h for h in fell if (h + 1) % 24 < 16]}
            found.append(verdict(coin, signals, target, START, rng)[:3])
    return found


if __name__ == "__main__":
    n, began = int(sys.argv[1]), time.time()
    with ProcessPoolExecutor(4) as pool:
        every = [v for found in pool.map(one, range(n), chunksize=2) for v in found]
    k = len(every)
    print(
        f"{n} histories, {k} settings: gate passed by {sum(g for g, _, _ in every) / k:.1%}, "
        f"DSR by {sum(d for _, d, _ in every) / k:.1%}, "
        f"gate and DSR by {sum(g and d for g, d, _ in every) / k:.1%}, "
        f"DSR and PBO by {sum(p for *_, p in every) / k:.1%}. {time.time() - began:.0f} s"
    )
