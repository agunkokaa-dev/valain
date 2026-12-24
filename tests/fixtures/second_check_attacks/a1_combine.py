"""Attack 1: not the best of M hidden ideas, but the good ones traded together. Seed: 'a1 mode M n'."""

from operator import mul
from common import *

# mode: (true yearly Sharpe ratio of each idea, common share of the ideas, how combined, range)
MODES = {
    "add while it helps, SR 0": (0.0, 0.0, "greedy", "close"),
    "add while it helps, SR 0, loose range": (0.0, 0.0, "greedy", "loose"),
    "add while it helps, SR -0.5": (-0.5, 0.0, "greedy", "close"),
    "least squares, ideas correlated 0.3": (0.0, 0.3, "regress", "close"),
    "shaped range": (0.0, 0.0, "greedy", "shaped"),
}


def solve(a, b):
    n = len(b)
    a = [r[:] + [x] for r, x in zip(a, b)]
    for i in range(n):
        for j in range(i + 1, n):
            f = a[j][i] / a[i][i]
            a[j] = [y - f * x for x, y in zip(a[i], a[j])]
    x = [0.0] * n
    for i in reversed(range(n)):
        x[i] = (a[i][n] - math.fsum(a[i][k] * x[k] for k in range(i + 1, n))) / a[i][i]
    return x


def one(args):
    mode, m, number = args
    skill, common, how, shape = MODES[mode]
    rng = random.Random(f"a1 {mode} {m} {number}")
    mu = skill / sc.YEAR
    f = [rng.gauss(0, math.sqrt(common)) for _ in range(DAYS)] if common else [0.0] * DAYS
    own = math.sqrt(1 - common)
    ideas = [[mu + c + rng.gauss(0, own) for c in f] for _ in range(m)]
    tested = [x[TRAIN:] for x in ideas]  # chosen by the tested days only
    if how == "greedy":  # best first, equal shares, stop when the Sharpe ratio stops rising
        order = sorted(range(m), key=lambda i: -math.fsum(tested[i]))
        chosen, total, best = [], [0.0] * T, -9.0
        for i in order:
            new = list(map(float.__add__, total, tested[i]))
            mean = math.fsum(new) / T
            sr = mean / math.sqrt(math.fsum(map(mul, new, new)) / T - mean * mean)
            if sr <= best and chosen:
                break
            chosen.append(i)
            total, best = new, sr
        centre = [math.fsum(d) for d in zip(*(ideas[i] for i in chosen))]
    else:
        gram = [[0.0] * m for _ in range(m)]
        for i in range(m):
            for j in range(i + 1):
                gram[i][j] = gram[j][i] = sum(map(mul, tested[i], tested[j]))
        w = solve(gram, [math.fsum(t) for t in tested])
        centre = [math.fsum(map(mul, w, d)) for d in zip(*ideas)]
        chosen = w
    if shape == "shaped":  # 30 values close to the best; the other 51 use only 4 in 10 of the parts
        rows = variants(centre, rng, sc.CLOSE, 30)
        part = max(1, round(0.4 * len(chosen)))
        for _ in range(51):
            some = rng.sample(chosen, part)
            rows.append([math.fsum(d) for d in zip(*(ideas[i] for i in some))])
    else:
        rows = variants(centre, rng, {"close": sc.CLOSE, "loose": sc.LOOSE}[shape])
    joined, drawn = walk(rows, rng)
    return answers(joined, drawn) + (
        len(chosen),
        sc.track(joined).sharpe * sc.YEAR,
        sc.track(centre[:TRAIN]).sharpe * sc.YEAR,
    )


GRID = {
    "add while it helps, SR 0": (20, 30, 40, 50, 60, 80, 100, 120, 150, 200),
    "add while it helps, SR 0, loose range": (100, 200, 400),
    "add while it helps, SR -0.5": (100, 200, 400, 800),
    "least squares, ideas correlated 0.3": (10, 15, 20, 30, 40, 50, 60),
    "shaped range": (100, 150, 200, 300),
}

if __name__ == "__main__":
    n = int(sys.argv[1]) if len(sys.argv) > 1 else 400
    with ProcessPoolExecutor(6) as pool:
        for mode, grid in GRID.items():
            for m in grid:
                t = time.time()
                k = n if m <= 200 else n // 2
                found = list(pool.map(one, [(mode, m, i) for i in range(k)], chunksize=4))
                show(
                    f"{mode}, M={m}",
                    found,
                    f"| parts {sum(f[3] for f in found) / k:.0f}, SR "
                    f"{sum(f[4] for f in found) / k:.2f}, on untouched days {sum(f[5] for f in found) / k:+.2f}, {time.time() - t:.0f} s",
                )
