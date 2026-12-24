"""Attack 4: the single best of K hidden ideas, picked by both checked numbers. Importance sampling
with the study's own history(). Seed: '<case name> <n>', case names below."""

from common import *

CASES = [
    sc.Case("a4 one idea, nearly identical configurations", 0.99999, tilt=6.2),
    sc.Case("a4 one idea, closely related", sc.CLOSE, tilt=6.2),
]


def one(args):
    case, number = args
    w, joined, drawn = sc.history(case, random.Random(f"{case.name} {number}"))
    return (w,) + answers(joined, drawn)


if __name__ == "__main__":
    n = int(sys.argv[1])
    with ProcessPoolExecutor(6) as pool:
        for case in CASES:
            t = time.time()
            found = list(pool.map(one, [(case, i) for i in range(n)], chunksize=5))
            d, de, dn = weighted([(w, a) for w, a, b, c in found])
            p, pe, pn = weighted([(w, a and b) for w, a, b, c in found])
            q, qe, qn = weighted([(w, bool(a and b and c)) for w, a, b, c in found])
            print(
                f"{case.name}: n={n}, {time.time() - t:.0f} s\n  DSR {d:.3g} ± {de:.1g} (eff. {dn:.0f}) | both {p:.3g} ± {pe:.1g} (eff. {pn:.0f})"
                f" | both and PBO {q:.2g} ± {qe:.1g} (eff. {qn:.0f})"
            )
            print(
                "  hidden ideas for 1%, 10%, 50%, both checks:",
                ", ".join(f"{-math.log1p(-x) / p:.2g}" for x in (0.01, 0.1, 0.5)),
                "| DSR alone:",
                ", ".join(f"{-math.log1p(-x) / d:.2g}" for x in (0.01, 0.1, 0.5)),
                flush=True,
            )
