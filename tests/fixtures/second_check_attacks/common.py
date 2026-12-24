"""Shared by the attack scripts: walk-forward over given daily results, and the statistics."""

import math, os, random, sys, time
from concurrent.futures import ProcessPoolExecutor
from itertools import accumulate
from pathlib import Path

os.environ["POLARS_MAX_THREADS"] = "1"
import second_check as sc

T, TRAIN, DAYS, R, L = sc.TESTED, sc.TRAIN, sc.TRAIN + sc.TESTED, sc.RUNS, sc.LUCK


def walk(rows, rng):
    """rows: 81 x 2,200 daily results. As in history(): joined tested days, and the 30 drawn."""
    s = [list(accumulate(r, initial=0.0)) for r in rows]
    q = [list(accumulate((x * x for x in r), initial=0.0)) for r in rows]

    def ratio(i, a, b):
        m = (s[i][b] - s[i][a]) / (b - a)
        v = (q[i][b] - q[i][a]) / (b - a) - m * m
        return m / math.sqrt(v) if v > 1e-18 else 0.0

    joined = []
    for start in sc.STARTS:
        a, b = TRAIN + start, min(TRAIN + start + sc.TEST, DAYS)
        best = max(range(len(rows)), key=lambda i: ratio(i, start, a))
        joined += rows[best][a:b]
    drawn = rng.sample(range(len(rows)), 30)
    return joined, [rows[i][TRAIN:] for i in drawn]


def mix_ok(drawn):
    mix = [math.fsum(day) / len(drawn) for day in zip(*drawn)]
    return sc.deflated(mix, sc.RESERVE * R, L) >= 0.95


def answers(joined, drawn, pbo=True):
    """(DSR, mix, PBO rule); the PBO only where the DSR passes, else None."""
    d = sc.dsr(joined, drawn)
    m = mix_ok(drawn)
    return d, m, (sc.splits(drawn)[0] <= 0.05 if d and pbo else None)


def variants(centre, rng, alike, n=81):
    """A range of n configurations around one strategy: neighbours correlated as in the study."""
    new, rows = math.sqrt(1 - alike**2), [None] * n
    size = math.sqrt(math.fsum(x * x for x in centre) / len(centre))
    mid = n // 2
    rows[mid] = centre
    for step in (1, -1):
        i = mid
        while 0 <= i + step < n:
            rows[i + step] = [alike * x + new * rng.gauss(0, size) for x in rows[i]]
            i += step
    return rows


def se(k, n):
    p = k / n
    return (
        f"{p:6.1%} ± {math.sqrt(p * (1 - p) / n):.1%}"
        if 0 < k < n
        else (f"0 (<{3 / n:.1%})" if k == 0 else f"100% (>{1 - 3 / n:.1%})")
    )


def show(name, found, extra=""):
    """found: list of (dsr, mix, pbo)."""
    n = len(found)
    d = sum(f[0] for f in found)
    both = sum(f[0] and f[1] for f in found)
    p = sum(bool(f[2]) for f in found)
    all3 = sum(bool(f[1] and f[2]) for f in found)
    print(
        f"{name:44s} n={n} DSR {se(d, n)} | both {se(both, n)} | mix of DSR "
        f"{se(both, d) if d else '-'} | PBO of DSR {se(p, d) if d else '-'} | DSR+mix+PBO {se(all3, n)} {extra}",
        flush=True,
    )


def weighted(pairs):
    """Importance sampling: (weight, yes) -> estimate, standard error, effective size of the yes."""
    n = len(pairs)
    hit = [w for w, yes in pairs if yes]
    if not hit:
        return 0.0, 0.0, 0.0
    p = math.fsum(hit) / n
    err = math.sqrt(max(0, math.fsum(w * w for w in hit) / n - p * p) / n)
    return p, err, math.fsum(hit) ** 2 / math.fsum(w * w for w in hit)


def selfcheck():
    """walk() against history(): the same DSR share when history's own process is rebuilt plainly."""
    rng = random.Random("selfcheck")
    rows = [[rng.gauss(0.1 * (i == 3), 1) for _ in range(DAYS)] for i in range(81)]
    joined, drawn = walk(rows, random.Random(1))
    # brute force
    out = []
    for start in sc.STARTS:
        a = TRAIN + start
        best = max(range(81), key=lambda i: sc.track(rows[i][start:a]).sharpe)
        out += rows[best][a : min(a + 90, DAYS)]
    assert out == joined and len(joined) == T and len(drawn) == 30
    print("walk() agrees with brute force")


if __name__ == "__main__":
    selfcheck()
    from valain.validation.dsr import expected_best

    N = sc.NORMAL
    print("runs   SR0*sqrt(T-1)  z for DSR 0.95  yearly SR  P(luck)")
    for name, runs in (
        ("DSR", R),
        ("mix", 100 * R),
        ("DSR small range (10 values)", 241),
        ("mix, small range", 24100),
    ):
        sr0 = expected_best(runs, L)
        sr = sr0 + 1.6448536 * math.sqrt(1 + sr0**2 / 2) * math.sqrt(L)
        for _ in range(20):
            sr = sr0 + 1.6448536 * math.sqrt((1 + sr * sr / 2) * L)
        z = sr * math.sqrt(T)
        print(
            f"{name:30s} {runs:7d} {sr0 * math.sqrt(T - 1):.3f} {z:.3f} {sr * sc.YEAR:.3f} {N.cdf(-z):.3g}"
        )
        p = N.cdf(-z)
        print("    ideas for 1/10/50%:", *(f"{-math.log(1 - x) / p:.3g}" for x in (0.01, 0.1, 0.5)))
