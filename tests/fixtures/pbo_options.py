"""The two tables of D-030: how often the PBO, and an alternative to it, accept luck and skill.

Made-up numbers only, no Freqtrade. Takes about 10 minutes.
Usage: python tests/fixtures/pbo_options.py
"""

import math
import random
from collections.abc import Sequence
from concurrent.futures import ProcessPoolExecutor
from itertools import combinations

from planted_edge import VALUES, path

from valain.validation import verdict as rule
from valain.validation.dsr import track
from valain.validation.pbo import pbo

TRENDS = (0.0, 0.006, 0.010, 0.0175, 0.035, 0.07)  # per day
YEAR = math.sqrt(365)
# How alike neighbours are among 81 configurations, and the yearly Sharpe ratio of number i
CASES = {
    "no skill": (0.92, lambda i: 0.0),
    "no skill, half of the range loses": (0.92, lambda i: 0.0 if i < 41 else -3.0),
    "no skill, 9 in 10 lose": (0.92, lambda i: 0.0 if i < 8 else -3.0),
    "no skill, all nearly the same": (0.999, lambda i: -0.3 * i / 80),
    "skill of 2.5 in the middle, less to both sides": (0.92, lambda i: 2.5 - abs(i - 40) / 16),
    "the same skill of 2.5 everywhere": (0.92, lambda i: 2.5),
}


def loss(trials: Sequence[Sequence[float]], blocks: int = 16) -> float:
    """Probability of loss (Bailey and others, section 3.2), over the same splits as the PBO.

    The share of the splits in which the best trial of one half earns nothing in the other.
    """
    days = len(trials[0])
    cuts = [days * i // blocks for i in range(blocks + 1)]
    parts = [[t[a:b] for a, b in zip(cuts, cuts[1:], strict=False)] for t in trials]
    sums = [[(sum(p), sum(x * x for x in p)) for p in t] for t in parts]
    bad = splits = 0
    for half in combinations(range(blocks), blocks // 2):
        size = sum(cuts[i + 1] - cuts[i] for i in half)
        scores = []
        for blocks_of in sums:
            mean = sum(blocks_of[i][0] for i in half) / size
            spread = sum(blocks_of[i][1] for i in half) / size - mean**2
            scores.append(mean / math.sqrt(spread) if spread > 0 else 0.0)
        best = sums[scores.index(max(scores))]
        bad += sum(best[i][0] for i in range(blocks) if i not in half) <= 0
        splits += 1
    return bad / splits


def history(seed: int, trend: float) -> tuple[list[float], bool, bool, bool]:
    """One of the 40 histories of P7.5, with another trend."""
    tries, dsr, odds, _ = path(seed, trend)
    drawn = [tries[n][365:] for n in random.Random(seed).sample(VALUES, rule.CONFIGURATIONS)]
    return tries[60], dsr >= rule.MIN_DSR, odds <= rule.MAX_PBO, loss(drawn) <= 0.05


def returns(name: str, seed: int) -> tuple[bool, bool]:
    """Daily returns of 81 configurations over 1,835 days, of which 30 are drawn."""
    alike, skill = CASES[name]
    rng = random.Random(f"{name} {seed}")
    rows = [[rng.gauss(0, 1) for _ in range(1835)]]
    for _ in VALUES[1:]:
        rows.append([alike * x + math.sqrt(1 - alike**2) * rng.gauss(0, 1) for x in rows[-1]])
    picks = rng.sample(range(len(VALUES)), rule.CONFIGURATIONS)
    drawn = [[x + skill(i) / YEAR for x in rows[i]] for i in picks]
    earned = [t for t in drawn if sum(t) > 0]
    odds = pbo(earned) if len(earned) >= rule.MIN_EARNED else math.nan
    return odds <= rule.MAX_PBO, loss(drawn) <= 0.05


if __name__ == "__main__":
    with ProcessPoolExecutor(14) as pool:
        for trend in TRENDS:
            found = list(pool.map(history, range(101, 141), [trend] * 40))
            true = track([x for days, *_ in found for x in days]).sharpe * YEAR
            met = [sum(f[i] for f in found) for i in (1, 2, 3)]
            both = [sum(f[1] and f[i] for f in found) for i in (2, 3)]
            print(f"{trend:.2%}: true Sharpe ratio {true:.1f} (n = 60). Of 40: DSR {met[0]}, PBO")
            print(
                f"  {met[1]}, loss {met[2]}, DSR and PBO {both[0]}, DSR and loss {both[1]}",
                flush=True,
            )
        for name in CASES:
            hits = list(pool.map(returns, [name] * 100, range(100)))
            now, other = (sum(h[i] for h in hits) for i in (0, 1))
            print(f"{name}: PBO {now}%, loss {other}%", flush=True)
