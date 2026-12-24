"""Attack 6: variants of the known rare big loss, and other ways to hide risk. Plain simulation,
81 closely related configurations. Seed: 'a6 <name> <n>'."""

from common import *
from a2_market import prices, WARM, HOURS


def losses(rng, sharpe, every, groups):
    """Premium of `sharpe` a year; each group of configurations has its own days of loss."""
    gain, chance = sharpe / sc.YEAR, 1 / every
    hits = [[rng.random() < chance for _ in range(DAYS)] for _ in range(groups)]
    new, rows = math.sqrt(1 - sc.CLOSE**2), []
    for i in range(81):
        rows.append(
            [sc.CLOSE * a + new * rng.gauss(0, 1) for a in rows[-1]]
            if rows
            else [rng.gauss(0, 1) for _ in range(DAYS)]
        )
    return [
        [x + gain - gain * every * h for x, h in zip(r, hits[i * groups // 81])]
        for i, r in enumerate(rows)
    ]


def doubling(rng, cap):
    """Fair coin, 1 USDT; double after a loss, start again after a win or `cap` losses in a row."""
    out, bet, lost = [], 1.0, 0
    for _ in range(DAYS):
        if rng.random() < 0.5:
            out.append(bet)
            bet, lost = 1.0, 0
        else:
            out.append(-bet)
            bet, lost = bet * 2, lost + 1
            if lost == cap:
                bet, lost = 1.0, 0
    return out


def holding(rng, target, stop):
    """Random side; take a small profit, hold losers up to a wide stop. Marked every midnight."""
    p = prices(rng)[WARM:].to_list()
    days, booked, before = [], 0.0, 0.0
    side, entry = rng.choice((1, -1)), p[0]
    for h in range(1, HOURS + 1):
        r = side * (p[h] / entry - 1)
        if r >= target or r <= -stop:
            booked += r - 0.0012
            side, entry, r = rng.choice((1, -1)), p[h], 0.0
        if h % 24 == 0:
            days.append(booked + r - before)
            before = booked + r
    return days


CASES = {
    "known case: 3.5, one loss in 5 years": lambda r: losses(r, 3.5, 1835, 1),
    "3.5, one loss in 10 years": lambda r: losses(r, 3.5, 3650, 1),
    "3.5, one loss in 20 years": lambda r: losses(r, 3.5, 7300, 1),
    "3.0, one loss in 10 years": lambda r: losses(r, 3.0, 3650, 1),
    "3.5, 3 groups, each its own loss in 5 years": lambda r: losses(r, 3.5, 1835, 3),
    "3.5, 81 values, each its own loss in 5 years": lambda r: losses(r, 3.5, 1835, 81),
    "3.5, 81 values, each its own loss in 20 years": lambda r: losses(r, 3.5, 7300, 81),
    "doubling after a loss, up to 6 times": lambda r: [doubling(r, 6)] * 81,
    "doubling after a loss, up to 10 times": lambda r: [doubling(r, 10)] * 81,
    "doubling after a loss, up to 14 times": lambda r: [doubling(r, 14)] * 81,
    "target 1%, stop 50%": lambda r: [holding(r, 0.01, 0.5)] * 81,
    "target 5%, stop 90%": lambda r: [holding(r, 0.05, 0.9)] * 81,
}


def one(args):
    name, number = args
    rng = random.Random(f"a6 {name} {number}")
    rows = CASES[name](rng)
    if rows[0] is rows[1]:  # all the same: no walk-forward needed
        x = rows[0][TRAIN:]
        return sc.deflated(x, R, L) >= 0.95, sc.deflated(x, 100 * R, L) >= 0.95, None
    return answers(*walk(rows, rng))


if __name__ == "__main__":
    n = int(sys.argv[1])
    with ProcessPoolExecutor(6) as pool:
        for name in CASES:
            t = time.time()
            found = list(pool.map(one, [(name, i) for i in range(n)], chunksize=5))
            show(name, found, f"{time.time() - t:.0f} s")
