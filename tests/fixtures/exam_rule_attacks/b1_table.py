"""Attack 1: the table of P7.6 (a2_market.py), but read off the practice days only.

Prices without an edge, one coin, 1h candles, 1,461 practice days and then 731 exam days. For each
group of past hours the table says which way the price went, and that is traded, after costs.
"exam": the same table read off the exam days themselves. It shows what the rules can't stop.
Usage: b1_table.py [histories]. Seed: 'b1 cells number'.
"""

import math
import random
import sys
import time
from concurrent.futures import ProcessPoolExecutor
from statistics import mean, stdev

import a2_market as old
import polars as pl
from shared import DAYS, HEAD, PRACTICE, luck, sharpe, simulated

old.HOURS = (PRACTICE + DAYS) * 24  # its prices() and earned() work with this many hours
Cells = tuple[int, int, int, int]


def one(args: tuple[Cells, str, int]) -> tuple[float, ...]:
    cells, read, number = args
    price = old.prices(random.Random(f"b1 {cells} {number}"))
    seen = slice(0, PRACTICE * 24) if read == "practice" else slice(PRACTICE * 24, None)
    past = {n: price.rolling_mean(n) for n in (200, 500, 800, 2400)}
    values = (
        price / past[200],
        past[200] / past[800],
        past[800] / past[2400],
        price.rolling_std(500, ddof=0) / past[500],
    )
    group = pl.Series([0] * old.HOURS)
    for value, k in zip(values, cells, strict=True):
        now = value[old.WARM : -1]
        group = group * k + old.bins(now, [now[seen].quantile(i / k) for i in range(1, k)])
    step = (price[old.WARM + 1 :] - price[old.WARM : -1]) / price[old.WARM : -1]
    f = pl.DataFrame({"group": group, "r": step, "came": group != group.shift(1)})[seen]
    side = [0] * math.prod(cells)
    for i, r, came in f.group_by("group").agg(pl.col("r").sum(), pl.col("came").sum()).iter_rows():
        side[i] = 0 if abs(r) < old.COST * came else (1 if r > 0 else -1)
    position = pl.Series(side).gather(group)
    days, _ = old.earned(price, position)
    before = position.shift(1, fill_value=0)
    orders = ((position != before) * (position.abs() + before.abs()))[PRACTICE * 24 :].sum()
    exam = days[PRACTICE:]
    return luck(exam), sharpe(days[:PRACTICE]), sharpe(exam), sum(exam), orders * old.COST


if __name__ == "__main__":
    n, began = int(sys.argv[1]), time.time()
    print(HEAD)
    with ProcessPoolExecutor(5) as pool:
        for read, cells, histories in (
            ("practice", (2, 3, 3, 3), n),
            ("practice", (3, 4, 4, 3), n),
            ("practice", (3, 5, 5, 4), n),
            ("exam", (3, 5, 5, 4), 200),
        ):
            tasks = [(cells, read, i) for i in range(histories)]
            p, practice, exam, net, costs = zip(*pool.map(one, tasks, chunksize=10), strict=True)
            print(simulated(f"{math.prod(cells)} groups, read off the {read} days", p))
            gross = [a + b for a, b in zip(net, costs, strict=True)]
            print(
                f"    yearly Sharpe ratio: practice days {mean(practice):+.2f}, exam days "
                f"{mean(exam):+.2f}. Exam result per USDT of stake: {mean(net):+.3f} after costs "
                f"of {mean(costs):.3f}, so {mean(gross):+.3f} ± "
                f"{stdev(gross) / math.sqrt(histories):.3f} before. {time.time() - began:.0f} s",
                flush=True,
            )
