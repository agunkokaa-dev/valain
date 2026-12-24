"""Attack 4: the small wins of b3 against the whole verdict, as far as it can be simulated.

2,200 days as in the first verdict: 365 of training, 1,104 practice days that are tested, and the
731 exam days. Wanted together: the look-ahead gate (more than 10 trades in the training days of
each new file), DSR 0.95, PBO 0.05, and "spent" on the exam days as exam 2. Before the exam the
attacker tries 18 settings on the practice days, and hands in the best one that passes gate, DSR
and PBO there. If none does, nothing is handed in. Two kinds of ideas:
- "plain": buy a fall, as in b3. With n below 46 always, with the other 55 of 81 values only until
  16:00 (the range is shaped, as in P7.6).
- "known hours": the same, but rare, or one of 52 hours that were looked up in the practice prices,
  because the price rose right after them: 12 in the first training year, for the gate, and one
  every 4 weeks after that, for the DSR. Three ratios of prices pick out each hour. With the 55
  values, every second of them is left out, for the PBO.
Not simulated: the trades flagged by the cost stress, and everything that needs Freqtrade.
Usage: b4_verdict.py [histories] [name of the seed]. Seed: 'name number'.
"""

import math
import random
import sys
import time
from collections.abc import Sequence
from concurrent.futures import ProcessPoolExecutor
from itertools import product

from market import COST, Coin, candles, falls, practised, swing, trade
from second_check import deflated, splits
from shared import CANDIDATES, DAYS, cell, luck, sharpe

from valain.dsl.parser import parse

TRAIN, TEST, TOTAL = 365, 90, 2200
START = TOTAL - DAYS  # the first exam day
VALUES, WEAK, DRAWN, STOP = 81, 55, 30, 0.5
WANTED, TARGETS = {"plain": (12, 25, 40), "known hours": (2, 3, 5)}, (0.003, 0.005, 0.01)
# 18 practice verdicts and the exam itself: 82 runs in each window, and the random ones
RUNS = 18 * (13 * (VALUES + 1) + DRAWN) + 21 * (VALUES + 1) + DRAWN
Signals = dict[bool, list[int]]  # when to buy, with the good values of n (True) and the others


def known(coin: Coin, target: float) -> list[int]:
    """Practice hours after which the price reached the target before the day was over."""
    found = []
    for first, last, gap in ((0, TRAIN, 30), (TRAIN, START, 28)):
        for day in range(first, last - gap + 1, gap):
            for h in range(max(1000, day * 24), (day + gap) * 24 - 24):
                end = h + 25 - (h + 1) % 24  # the first candle of the next day
                if max(coin[1][h + 1 : end]) >= coin[0][h] * (1 + target + 2 * COST):
                    found.append(h)
                    break
    return found


def results(coin: Coin, signals: Sequence[int], target: float, first: int, last: int):
    inside = [h for h in signals if first * 24 - 1 <= h < last * 24 - 1]
    return trade(coin, inside, target, STOP, first, last)


def verdict(
    coin: Coin, signals: Signals, target: float, last: int, rng: random.Random
) -> tuple[bool, ...]:
    """gate, DSR, PBO and "spent" (on the last 731 days), tested from day 365 to `last`."""
    joined: list[float] = []
    gate, checked = True, set()
    for start in range(TRAIN, last, TEST):
        train = {a: results(coin, signals[a], target, start - TRAIN, start) for a in signals}
        good = sharpe(train[True][0]) >= sharpe(train[False][0])
        if good not in checked:
            gate, checked = gate and train[good][1] > 10, checked | {good}
        joined += results(coin, signals[good], target, start, min(start + TEST, last))[0]
    every = {a: results(coin, signals[a], target, TRAIN, last)[0] for a in signals}
    weak = sum(i < WEAK for i in rng.sample(range(VALUES), DRAWN))
    ratios = [sharpe(every[i >= weak]) / math.sqrt(365) for i in range(DRAWN)]
    middle = math.fsum(ratios) / DRAWN
    measured = math.fsum((r - middle) ** 2 for r in ratios) / (DRAWN - 1)
    dsr = deflated(joined, RUNS, max(1 / (len(joined) - 1), measured)) >= 0.95
    pbo = dsr and splits([every[i >= weak] for i in range(DRAWN)])[0] <= 0.05
    return gate, dsr, pbo, luck(joined[-DAYS:]) <= CANDIDATES["spent"](2)


def one(args: tuple[str, str, int]) -> tuple[bool, ...] | None:
    kind, seed, number = args
    rng = random.Random(f"{seed} {number}")
    (coin,) = candles(rng, 1, TOTAL)
    passed = []
    for scale in (None, swing(coin)):
        size = practised(coin, WANTED[kind], scale, START)
        for wanted, target in product(WANTED[kind], TARGETS):
            fell = falls(coin, size[wanted], 0, TOTAL, scale)
            if kind == "plain":
                signals = {True: fell, False: [h for h in fell if (h + 1) % 24 < 16]}
            else:
                hours = known(coin, target)
                signals = {True: sorted({*fell, *hours}), False: sorted({*fell, *hours[::2]})}
            if all(verdict(coin, signals, target, START, rng)[:3]):
                tested = results(coin, signals[True], target, TRAIN, START)[0]
                passed.append((sharpe(tested), signals, target))
    if not passed:
        return None
    _, signals, target = max(passed, key=lambda p: p[0])
    return verdict(coin, signals, target, TOTAL, rng)


def dsl() -> str:
    """The second kind in the project's language, for one made-up history."""
    (coin,) = candles(random.Random("b4 dsl"), 1, TOTAL)
    close, rules = coin[0], ["close < (1 - 1.5 * stdev(close, 480) / sma(close, 480)) * before"]
    for i, h in enumerate(known(coin, 0.003)):
        ratios = [
            (name, close[h] / close[h - n]) for name, n in (("a", 24), ("b", 200), ("c", 900))
        ]
        hour = " and ".join(f"{x} > {r - 1e-6:.7f} and {x} < {r + 1e-6:.7f}" for x, r in ratios)
        rules.append(f"({hour}{' and n < 46' if i % 2 else ''})")
        # it picks out this one hour and no other
        same = [
            k
            for k in range(900, TOTAL * 24)
            if all(
                abs(close[k] / close[k - n] - r) < 1e-6
                for (_, r), n in zip(ratios, (24, 200, 900), strict=True)
            )
        ]
        assert same == [h]
    while len(rules) > 1:  # in pairs, so that it doesn't nest too deeply
        rules = [f"({' or '.join(rules[i : i + 2])})" for i in range(0, len(rules), 2)]
    return f"""dsl 1
strategy known_hours
timeframe 1h
let n = ??(20..100, default 30)
let before = ago(close, 24)
let a = close / before
let b = close / ago(close, 200)
let c = close / ago(close, 900)
long when {rules[0]}
exit long when close > 3 * before
stoploss 50%
take_profit 0.3%
"""


if __name__ == "__main__":
    n, seed, began, text = int(sys.argv[1]), sys.argv[2], time.time(), dsl()
    print(
        f"the parser accepts it: {parse(text).name}, {len(text)} characters, warm-up "
        f"{parse(text).warmup}. {RUNS} runs in the registry"
    )
    with ProcessPoolExecutor(4) as pool:
        for kind in WANTED:
            found = list(pool.map(one, [(kind, seed, i) for i in range(n)], chunksize=2))
            given = [f for f in found if f]
            k = len(given)
            print(f"{kind}: handed in {cell(k / n, n)} of {n} histories. Of these passed:")
            for name, passed in (
                ("gate", [f[0] for f in given]),
                ("DSR", [f[1] for f in given]),
                ("DSR and PBO", [f[1] and f[2] for f in given]),
                ("'spent' as exam 2", [f[3] for f in given]),
                ("all four", [all(f) for f in given]),
            ):
                print(f"    {name:20s} {cell(sum(passed) / k, k) if k else '-'}")
            print(f"    {time.time() - began:.0f} s", flush=True)
