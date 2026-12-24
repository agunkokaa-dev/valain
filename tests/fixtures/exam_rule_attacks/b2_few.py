"""Attack 2: few trades. Worked out exactly, no simulation.

Every trade begins and ends within one day, on a day of its own. It wins `target` or loses `stop`,
after costs. The price is fair: the chance to win is just so large that a trade earns 0 before
costs and -0.12% after them.
"""

import math
from collections.abc import Iterator

from shared import DAYS, HEAD, luck, row

COST = 0.12  # percent of the position, for both orders


def outcomes(n: int, target: float, stop: float) -> Iterator[tuple[float, float]]:
    """(chance of luck by the formula, how often this really comes up without skill)."""
    win = (stop - COST) / (target + stop)
    for k in range(n + 1):
        days = [target] * k + [-stop] * (n - k) + [0.0] * (DAYS - n)
        yield luck(days), math.comb(n, k) * win**k * (1 - win) ** (n - k)


if __name__ == "__main__":
    print("What the formula says if every trade wins the same, against 1 in 2^n for a coin:")
    for n in (1, 2, 3, 4, 5, 6, 8, 10):
        print(f"  {n:2} trades: chance of luck {luck([1.0] * n + [0.0] * (DAYS - n)):.5%}", end="")
        print(f", a coin {0.5**n:.3%}")
    for target, stop in ((2, 2), (2, 6), (2, 20), (1, 50), (6, 2), (20, 2)):
        print(f"\ntarget {target}%, stop {stop}%\n{HEAD}")
        for n in (1, 2, 3, 4, 6, 10, 20, 40, 80, 150, 300, 700):
            print(row(f"{n} trades", outcomes(n, target, stop)))
