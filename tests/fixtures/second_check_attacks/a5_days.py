"""Attack 5: days that break the assumptions of the DSR. One strategy, all configurations the same
(the walk-forward and the average of the 30 are then the same days). True mean 0 in every case.
Importance sampling; seed: 'a5 <name> <n>'."""

from common import *

BARS = (R, 100 * R)


def passed(x):
    return tuple(sc.deflated(x, n, L) >= 0.95 for n in BARS)


def normal(rng, tilt, vol=None, rho=0.0):
    """Days = vol x normal; a total of z standard deviations, z drawn from normal(tilt, 1)."""
    vol = vol(rng) if vol else [1.0] * T
    e = [rng.gauss(0, 1) for _ in range(T)]
    # with autocorrelation the total is driven by the sum of the innovations
    size = math.sqrt(math.fsum(v * v for v in vol))
    z = rng.gauss(tilt, 1)
    now = math.fsum(v * a for v, a in zip(vol, e)) / size
    e = [a + v * (z - now) / size for v, a in zip(vol, e)]
    x, last = [], rng.gauss(0, 1) if rho else 0.0
    for v, a in zip(vol, e):
        last = rho * last + math.sqrt(1 - rho * rho) * v * a
        x.append(last)
    return math.exp(tilt * tilt / 2 - tilt * z), x


def clustered(rng):
    h, out = rng.gauss(0, 0.8), []
    for _ in range(T):
        h = 0.99 * h + 0.8 * math.sqrt(1 - 0.99**2) * rng.gauss(0, 1)
        out.append(math.exp(h))
    return out


def student(rng):
    return [1 / math.sqrt(rng.gammavariate(1.5, 2 / 3)) for _ in range(T)]


def gamma(rng, tilt, a, sign):
    """sign -1: small gains, now and then a loss (skewness -2/sqrt(a)); +1 the reverse."""
    # tilt: the total under the new law, in standard deviations of the true one
    total = a * T + sign * tilt * math.sqrt(a * T)
    rate = a * T / total  # gamma(a) with this rate
    g = [rng.gammavariate(a, 1 / rate) for _ in range(T)]
    w = math.exp((rate - 1) * math.fsum(g) - a * T * math.log(rate))
    return w, [sign * (y - a) for y in g]


SPANS = [(i * 90, min(j * 90, T)) for i in range(21) for j in range(i + 1, 22)]


def period(rng, tilt):
    """The best of all 231 choices of a first and a last window; no trades outside of it."""
    a, b = rng.choice(SPANS)
    mu = tilt / math.sqrt(b - a)
    x = [rng.gauss(mu if a <= d < b else 0, 1) for d in range(T)]
    s = [0.0, *accumulate(x)]
    ratio = math.fsum(
        math.exp(tilt * (s[j] - s[i]) / math.sqrt(j - i) - tilt * tilt / 2) for i, j in SPANS
    ) / len(SPANS)
    ok = [False, False]
    for i, j in SPANS:
        if s[j] - s[i] > 4.5 * math.sqrt(j - i) and not all(ok):
            y = [0.0] * T
            y[i:j] = x[i:j]
            ok = [u or v for u, v in zip(ok, passed(y))]
    return 1 / ratio, ok


CASES = {
    "normal days": lambda r: normal(r, 5.9),
    "fat tails, Student t 3": lambda r: normal(r, 5.9, student),
    "volatility in long clusters": lambda r: normal(r, 5.9, clustered),
    "autocorrelation 0.1": lambda r: normal(r, 5.3, None, 0.1),
    "autocorrelation 0.3": lambda r: normal(r, 4.3, None, 0.3),
    "autocorrelation 0.5": lambda r: normal(r, 3.3, None, 0.5),
    "autocorrelation 0.8": lambda r: normal(r, 1.9, None, 0.8),
    "skewness +2": lambda r: gamma(r, 7.0, 1.0, 1),
    "skewness +9": lambda r: gamma(r, 9.0, 0.05, 1),
    "skewness -2": lambda r: gamma(r, 5.4, 1.0, -1),
    "skewness -4": lambda r: gamma(r, 5.0, 0.25, -1),
    "skewness -9": lambda r: gamma(r, 4.3, 0.05, -1),
    "skewness -20": lambda r: gamma(r, 3.0, 0.01, -1),
    "best of 231 periods": lambda r: period(r, 5.9),
}


def one(args):
    name, number = args
    w, x = CASES[name](random.Random(f"a5 {name} {number}"))
    return (w, *(x if name.startswith("best") else passed(x)))


if __name__ == "__main__":
    n = int(sys.argv[1])
    with ProcessPoolExecutor(6) as pool:
        for name in CASES:
            t = time.time()
            k = n // 4 if name.startswith("best") else n
            found = list(pool.map(one, [(name, i) for i in range(k)], chunksize=50))
            d, de, dn = weighted([(w, a) for w, a, b in found])
            p, pe, pn = weighted([(w, b) for w, a, b in found])
            # standard error of the share, as in second_check.share()
            tot = d * k
            q = p / d if d else 0
            err = (
                math.sqrt(math.fsum((w * (b - q)) ** 2 for w, a, b in found if a)) / tot
                if tot
                else 0
            )
            print(
                f"{name:28s} DSR {d:.3g} ± {de:.1g} (eff. {dn:.0f}) | both {p:.3g} ± {pe:.1g} (eff. {pn:.0f})"
                f" | mix of DSR {q:.2%} ± {err:.2%} | {time.time() - t:.0f} s",
                flush=True,
            )
