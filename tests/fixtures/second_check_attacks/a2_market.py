"""Attack 2: a table fitted in hindsight, written as one DSL strategy, on made-up prices.

The price is a martingale: every step has mean 0, whatever came before. So every rule that only
sees the past earns exactly 0 before costs and less than 0 after them. One coin, 1h candles,
2,200 days, volatility that comes in clusters. Seed: 'a2 cells shape n'.
"""

from common import *
import polars as pl
from valain.dsl.parser import parse

COST = 0.0006  # fee and impact per order, as in planted_edge.py for 1,000 USDT
WARM = 2400  # hours for the longest average
HOURS = DAYS * 24


def prices(rng):
    p, logvol, out = 100.0, 0.0, []
    for h in range(WARM + HOURS + 1):
        if h % 24 == 0:
            logvol = 0.98 * logvol + 0.4 * math.sqrt(1 - 0.98**2) * rng.gauss(0, 1)
            sd = 0.03 / math.sqrt(24) * math.exp(logvol - 0.08)
        out.append(p)
        p *= 1 + max(-0.5, min(0.5, sd * rng.gauss(0, 1)))
    return pl.Series(out)


def bins(x, cuts):
    out = pl.Series([0] * len(x), dtype=pl.Int32)
    for c in cuts:
        out = out + (x >= c).cast(pl.Int32)
    return out


def earned(price, pos):
    """Daily results of a position held from one close to the next, 1 USDT per trade."""
    f = pl.DataFrame({"p": price[WARM:-1], "next": price[WARM + 1 :], "pos": pos})
    f = f.with_columns(new=pl.col("pos") != pl.col("pos").shift(1, fill_value=0))
    f = f.with_columns(entry=pl.when(pl.col("new")).then(pl.col("p")).forward_fill().fill_null(1.0))
    last = pl.col("pos").shift(1, fill_value=0)
    f = f.with_columns(
        r=pl.col("pos") * (pl.col("next") - pl.col("p")) / pl.col("entry")
        - COST * (pl.col("new") * (pl.col("pos").abs() + last.abs()))
    )
    f = f.with_columns(day=pl.int_range(pl.len()) // 24)
    return f.group_by("day", maintain_order=True).agg(pl.col("r").sum())["r"].to_list(), int(
        f["new"].sum()
    )


def make(cells, shape, number):
    rng = random.Random(f"a2 {cells} {shape} {number}")
    price = prices(rng)
    mean = lambda n: price.rolling_mean(n)
    now = lambda s: s[WARM:-1]
    b = now(mean(200) / mean(800))
    c = now(mean(800) / mean(2400))
    d = now(price.rolling_std(500, ddof=0) / mean(500))
    a = {n: now(price / mean(n)) for n in range(160, 241)}
    seen = slice(TRAIN * 24, None)  # the tested days, which the cheater has looked at
    cut = lambda x, k: [x[seen].quantile(i / k) for i in range(1, k)]
    ka, kb, kc, kd = cells
    cuts = [cut(a[200], ka), cut(b, kb), cut(c, kc), cut(d, kd)]
    rest = (bins(b, cuts[1]) * kc + bins(c, cuts[2])) * kd + bins(d, cuts[3])
    cell = {n: rest * ka + bins(a[n], cuts[0]) for n in a}
    step = (price[WARM + 1 :] - price[WARM:-1]) / price[WARM:-1]
    base = cell[200]
    f = pl.DataFrame({"cell": base, "r": step, "came": base != base.shift(1)})[seen]
    # hindsight: which way did the price go in this cell, and did that pay for the visits?
    found = f.group_by("cell").agg(pl.col("r").sum(), pl.col("came").sum()).sort("cell")
    side = [0] * (ka * kb * kc * kd)
    for i, r, came in found.iter_rows():
        side[i] = 0 if abs(r) < COST * came else (1 if r > 0 else -1)
    used = [i for i, s in enumerate(side) if s]
    weak = side[:]
    for i in rng.sample(used, len(used) // 2):
        weak[i] = 0
    rows, trades = [], 0
    for n in range(160, 241):
        table = weak if shape == "shaped" and n >= 190 else side
        r, k = earned(price, pl.Series(table).gather(cell[n]))
        rows.append(r)
        trades += k * (n == 200)
    return rows, rng, side, weak, cuts, trades


def dsl(cells, side, weak, cuts, shaped):
    """The same rule in the project's language, to show that it can be written."""
    ka, kb, kc, kd = cells
    names = "abcd"

    def between(x, i, c):
        parts = ([f"{x} >= {c[i - 1]:.6f}"] if i else []) + (
            [f"{x} < {c[i]:.6f}"] if i < len(c) else []
        )
        return " and ".join(parts)

    def tree(parts):
        if len(parts) == 1:
            return f"({parts[0]})"
        k = len(parts) // 2
        return f"({tree(parts[:k])} or {tree(parts[k:])})"

    def rule(s):
        out = []
        for i, x in enumerate(side):
            if x != s:
                continue
            r, ia = divmod(i, ka)
            r, id_ = divmod(r, kd)
            ib, ic = divmod(r, kc)
            t = " and ".join(
                filter(None, (between(n, j, c) for n, j, c in zip(names, (ia, ib, ic, id_), cuts)))
            )
            out.append(t + (" and n < 190" if shaped and not weak[i] else ""))
        return tree(out)

    return f"""dsl 1
strategy regimes
timeframe 1h
let n = ??(160..240, default 200)
let a = close / sma(close, n)
let b = sma(close, 200) / sma(close, 800)
let c = sma(close, 800) / sma(close, 2400)
let d = stdev(close, 500) / sma(close, 500)
let up = {rule(1)}
let down = {rule(-1)}
long when up
short when down
exit long when not up
exit short when not down
stoploss 90%
"""


def one(args):
    cells, shape, number = args
    rows, rng, side, _, _, trades = make(*args)
    joined, drawn = walk(rows, rng)
    untouched = rows[40][:TRAIN]
    return answers(joined, drawn) + (
        sum(map(bool, side)),
        trades,
        sc.track(joined).sharpe * sc.YEAR,
        sc.track(untouched).sharpe * sc.YEAR if any(untouched) else 0.0,
    )


if __name__ == "__main__":
    n = int(sys.argv[1])
    cells = (3, 4, 4, 3)
    _, _, side, weak, cuts, _ = make(cells, "shaped", 0)
    for shaped in (False, True):
        text = dsl(cells, side, weak, cuts, shaped)
        s = parse(text)
        print(
            f"the parser accepts it: {s.name}, {len(text)} characters, warm-up {s.warmup}, shaped {shaped}"
        )
    grid = [
        (shape, cells)
        for shape in ("plain", "shaped")
        for cells in ((2, 3, 3, 3), (2, 4, 4, 2), (3, 4, 4, 2), (3, 4, 4, 3), (3, 5, 5, 4))
    ]
    with ProcessPoolExecutor(6) as pool:
        for shape, cells in grid[
            int(sys.argv[2]) if len(sys.argv) > 2 else 0 :
        ]:  # go on from there
            t = time.time()
            found = list(pool.map(one, [(cells, shape, i) for i in range(n)], chunksize=2))
            avg = [sum(f[j] for f in found) / n for j in (3, 4, 5, 6)]
            show(
                f"{shape}, {math.prod(cells)} cells",
                found,
                "| cells used %.0f, trades %.0f, SR %.2f, "
                "on untouched days %+.2f" % tuple(avg) + f", {time.time() - t:.0f} s",
            )
