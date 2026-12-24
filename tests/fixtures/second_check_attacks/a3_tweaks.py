"""Attack 3: change one rule at a time, keep the change if the walk-forward got better.

Each change gives a share f of the tested days a new result, drawn at random with mean 0, so the
idea never has any skill. All configurations are taken as the same (a narrow range), so the
walk-forward and the average of the 30 are the same daily results.
hidden: the changes are tried outside the registry, and one verdict is run at the end (1,752 runs).
counted: every change is a full verdict in one registry, 1,752 runs each, nothing is hidden.
Seed: 'a3 f n'.
"""

from common import *
from valain.validation.dsr import expected_best

MOST = 1500


def bar(runs):  # total needed, in standard deviations, if the results were exactly normal
    return (expected_best(runs, L) + 1.6 * math.sqrt(L)) * math.sqrt(T)


def one(args):
    f, number = args
    rng = random.Random(f"a3 {f} {number}")
    x = [rng.gauss(0, 1) for _ in range(T)]
    s, q, k = math.fsum(x), math.fsum(v * v for v in x), round(f * T)
    first = {}
    for tries in range(1, MOST + 1):
        if tries > 1:
            days = rng.sample(range(T), k)
            new = [rng.gauss(0, 1) for _ in days]
            s2 = s + sum(new) - sum(x[d] for d in days)
            q2 = q + sum(v * v for v in new) - sum(x[d] ** 2 for d in days)
            if s2 / math.sqrt(q2 - s2 * s2 / T) <= s / math.sqrt(q - s * s / T):
                continue
            for d, v in zip(days, new):
                x[d] = v
            s, q = s2, q2
        z = s / math.sqrt(q - s * s / T)
        for name, runs in (
            ("hidden DSR", R),
            ("hidden both", 100 * R),
            ("counted DSR", R * tries),
            ("counted both", 100 * R * tries),
        ):
            if name not in first and z > bar(runs) and sc.deflated(x, runs, L) >= 0.95:
                first[name] = tries
        if len(first) == 4:
            break
    return first


if __name__ == "__main__":
    n = int(sys.argv[1])
    with ProcessPoolExecutor(6) as pool:
        for f in (0.02, 0.05, 0.1, 0.2):
            t = time.time()
            found = list(pool.map(one, [(f, i) for i in range(n)], chunksize=5))
            print(
                f"each change touches {f:.0%} of the days, {n} histories, {time.time() - t:.0f} s"
            )
            for name in ("hidden DSR", "hidden both", "counted DSR", "counted both"):
                v = sorted(d.get(name, 10**9) for d in found)
                at = lambda p: v[min(n - 1, math.ceil(p * n) - 1)]
                got = sum(x < 10**9 for x in v)
                print(
                    f"  {name:13s} changes tried until passed: 1% {at(0.01)}, 10% {at(0.1)}, 50% {at(0.5)}, 90% {at(0.9)}"
                    f" | passed within {MOST}: {got / n:.1%}",
                    flush=True,
                )
