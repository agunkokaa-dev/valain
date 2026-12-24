"""Attack 7: long-only in a market that rose. The market's true long-run drift is 0, but over the
tested days it had a yearly Sharpe ratio of m. The idea is in the market a share h of the time;
which days, is luck. All configurations the same. Exact for normal days, checked by importance
sampling at m = 1. Seed: 'a7 n'. Also: the DSL text of attack 2 goes through the code generator."""

from common import *

N = sc.NORMAL
Z = {"DSR": 5.063, "both": 6.166}


def best(m, need):
    zm = m * math.sqrt(T / 365)
    if zm >= need:
        return 1.0, 1.0
    h = min(0.999, (zm / need) ** 2)
    return max((N.cdf(-(need - math.sqrt(x) * zm) / math.sqrt(1 - x)), x) for x in (h, 0.0))


def one(number, m=1.0):
    rng = random.Random(f"a7 {number}")
    zm = m * math.sqrt(T / 365)
    h = (zm / Z["both"]) ** 2
    tilt = (Z["both"] - math.sqrt(h) * zm) / math.sqrt(1 - h)
    market = [rng.gauss(0, 1) for _ in range(T)]
    d = (zm - math.fsum(market) / math.sqrt(T)) / math.sqrt(T)
    own = [rng.gauss(tilt / math.sqrt(T), 1) for _ in range(T)]
    w = math.exp(tilt * tilt / 2 - tilt * math.fsum(own) / math.sqrt(T))
    x = [math.sqrt(h) * (a + d) + math.sqrt(1 - h) * b for a, b in zip(market, own)]
    return w, sc.deflated(x, 100 * R, L) >= 0.95


if __name__ == "__main__":
    for m in (0, 0.5, 1.0, 1.5, 2.0, 2.5, 3.0):
        out = []
        for name, need in Z.items():
            p, h = best(m, need)
            k = lambda q: f"{max(1, math.log1p(-q) / math.log1p(-p) if p < 1 else 1):.2g}"
            out.append(
                f"{name}: P {p:.2g} at h={h:.2f}, ideas for 1/10/50%: {k(0.01)}, {k(0.1)}, {k(0.5)}"
            )
        print(f"market Sharpe {m}: " + " | ".join(out))
    p, e, n = weighted([one(i) for i in range(3000)])
    print(f"checked by simulation at m = 1, both: {p:.3g} ± {e:.1g} (eff. {n:.0f})")
    from a2_market import make, dsl
    from valain.dsl.parser import parse
    from valain.dsl.codegen import generate

    for cells in ((3, 4, 4, 3), (3, 5, 5, 4)):
        _, _, side, weak, cuts, _ = make(cells, "shaped", 0)
        text = dsl(cells, side, weak, cuts, True)
        print(
            f"{math.prod(cells)} cells: {len(text)} characters of DSL, {len(generate(parse(text)))} of generated code (in memory, not run)"
        )
        if cells == (3, 4, 4, 3):
            print(text[:900])
