"""Probability of backtest overfitting (P7.3): does picking the best of many tries help at all?

Bailey, Borwein, Lopez de Prado and Zhu, "The Probability of Backtest Overfitting", algorithm 2.3
(CSCV, combinatorially symmetric cross-validation). Rules and limits: docs/spec/verdict-rule.md §3.
"""

import math
from collections.abc import Sequence
from itertools import combinations

BLOCKS = 16  # the paper's S: 12,870 ways to split the days into two halves


def pbo(trials: Sequence[Sequence[float]], blocks: int = BLOCKS) -> float:
    """How often, 0 to 1, the best trial of one half of the days is no better than the middle one
    of all trials in the other half.

    trials: for each trial its daily changes after real costs, all over the same days.
    """
    days = len(trials[0]) if trials else 0
    if len(trials) < 2 or any(len(t) != days for t in trials):
        raise ValueError("needs at least two trials, all over the same days")
    if blocks < 2 or blocks % 2 or days < 2 * blocks:
        raise ValueError(f"{days} days can't be cut into {blocks} blocks of 2 days or more")
    if not all(c is not None and math.isfinite(c) for t in trials for c in t):
        raise ValueError("a daily change is missing or not a number")
    borders = [i * days // blocks for i in range(blocks + 1)]  # no day is dropped
    parts = [slice(a, b) for a, b in zip(borders, borders[1:], strict=False)]
    sums = [[math.fsum(t[p]) for p in parts] for t in trials]
    squares = [[math.fsum(c * c for c in t[p]) for p in parts] for t in trials]

    def scores(half: Sequence[int]) -> list[float]:
        """Ranks the trials as their Sharpe ratios do; 0 for a trial that didn't trade."""
        found = []
        for s, z in zip(sums, squares, strict=True):
            q = sum([z[b] for b in half])
            # Rounded, so that equal trials are equal: the same one with another stake, for example.
            found.append(round(sum([s[b] for b in half]) / math.sqrt(q), 12) if q else 0.0)
        return found

    overfit = 0
    halves = list(combinations(range(blocks), blocks // 2))
    for chosen in halves:
        inside = scores(chosen)
        outside = scores([b for b in range(blocks) if b not in chosen])
        top = max(inside)
        # Among equals, the one that did worst outside, and the lowest of equal ranks.
        best = min(o for i, o in zip(inside, outside, strict=True) if i == top)
        rank = 1 + sum(o < best for o in outside)
        overfit += 2 * rank <= len(trials) + 1  # the paper's logit is zero or negative
    return overfit / len(halves)
