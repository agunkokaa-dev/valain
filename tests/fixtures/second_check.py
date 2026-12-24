"""P7.6: what does a second check add once the Deflated Sharpe Ratio (DSR) has passed?

Made-up daily results only, no Freqtrade, no market data. The design, with the cases, the
candidates and the criteria, is in docs/spec/second-check.md.
Usage: python tests/fixtures/second_check.py [folder for the raw results]
"""

import json
import math
import os
import random
import sys
import time
from collections.abc import Sequence
from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass
from functools import cache
from itertools import accumulate, combinations
from pathlib import Path
from statistics import NormalDist, variance

import polars as pl

from valain.validation import verdict as rule
from valain.validation.dsr import deflated_sharpe, track

YEAR = math.sqrt(365)
VALUES = 81  # configurations in the range
TRAIN, TEST, TESTED = 365, 90, 1835  # days, as in the first verdict on real data
STARTS = range(0, TESTED, TEST)  # 21 windows, the last one of 35 days
RUNS = len(STARTS) * (VALUES + 1) + rule.CONFIGURATIONS  # in the registry: 1,752
LUCK = 1 / (TESTED - 1)  # variance of a daily Sharpe ratio without skill
RESERVE = 100  # candidate "mix": as if this many times as many runs had been made
MOST, LEAST = 0.01, 0.80  # criteria (a) and (b)
BLOCK, LIMIT = 2000, 200_000  # histories are added in blocks until there are enough, see enough()
CANDIDATES = ("PBO", "loss", "DSR alone", "mix")
NORMAL = NormalDist()


@dataclass(frozen=True)
class Case:
    name: str
    alike: float  # correlation of neighbours
    skill: float = 0  # yearly Sharpe ratio of the best configuration, after costs
    kind: str = "everywhere"  # how the others compare with it, see edge()
    tilt: float = 0  # how lucky the histories are drawn; the weights make up for it
    fat: bool = False  # Student's t with 3 degrees of freedom instead of normal
    every: int = 0  # days between two big losses, on average; 0: none
    hidden: int = 1  # ideas tried outside the registry, of which this one did best


CLOSE, LOOSE = 0.997, 0.92
NO_SKILL = (
    Case("no skill, variants closely related", CLOSE, tilt=5.2),
    Case("no skill, variants loosely related", LOOSE, tilt=5.2),
    Case("no skill, variants nearly the same, other costs", 0.999, kind="costs", tilt=5.2),
    Case("no skill, fat tails", CLOSE, tilt=5.2, fat=True),
    Case("no skill, a big loss every year on average", CLOSE, every=365),
    Case("no skill, a big loss every 5 years on average", CLOSE, every=TESTED),
    Case("no skill, half of the range is hopeless", CLOSE, kind="half", tilt=6.2),
    Case("no skill, 9 in 10 are hopeless", CLOSE, kind="most", tilt=5.8),
    Case("no skill, best of 1,000,000 hidden ideas", CLOSE, tilt=5.2, hidden=1_000_000),
)
SKILL = tuple(
    Case(
        f"skill of {skill} {'everywhere' if kind == 'everywhere' else 'in the middle'}, "
        f"{'closely' if alike == CLOSE else 'loosely'} related",
        alike,
        skill,
        kind,
        0 if kind == "everywhere" else 3,
    )
    for kind in ("everywhere", "middle")
    for skill in (2.5, 3.5)
    for alike in (CLOSE, LOOSE)
)
PREMIUM = 3.5  # yearly Sharpe ratio of a strategy with rare big losses, as long as there is none


def edge(case: Case, i: int) -> float:
    """The true yearly Sharpe ratio of configuration i after costs."""
    return {
        "everywhere": case.skill,
        "middle": case.skill * (1 - abs(i - 40) / 40),  # nothing left at both ends
        "costs": -i / 80,  # down to -1
        "half": 0.0 if i < 41 else -1.0,
        "most": 0.0 if i < 8 else -1.0,
    }[case.kind]


def history(case: Case, rng: random.Random) -> tuple[float, list[float], list[list[float]]]:
    """One walk-forward: its weight, its daily results, and those of the 30 random configurations.

    A result without skill that passes the DSR comes once in millions of tries. So the luck of the
    walk-forward (z, in standard deviations) is drawn from normal(tilt, 1), and the weight is how
    much more or less often that z comes up by itself. Given z, everything else is drawn exactly
    as it would be: the days of the walk-forward are normal with that total, and in each window the
    other configurations follow the chosen one as far as they are correlated with it.
    """
    days = TRAIN + TESTED
    old, new = case.alike, math.sqrt(1 - case.alike**2)
    noise = [[rng.gauss(0, 1) for _ in range(days)]]
    for _ in range(1, VALUES):
        noise.append([old * x + new * rng.gauss(0, 1) for x in noise[-1]])
    wild = [1 / math.sqrt(rng.gammavariate(1.5, 2 / 3)) if case.fat else 1.0 for _ in range(days)]

    z = rng.gauss(case.tilt, 1)
    weight = NORMAL.pdf(z) / NORMAL.pdf(z - case.tilt)
    if case.hidden > 1:  # the density of the best of so many
        weight *= case.hidden * NORMAL.cdf(z) ** (case.hidden - 1)
    own = [rng.gauss(0, 1) for _ in range(TESTED)]
    size = math.sqrt(math.fsum(s * s for s in wild[TRAIN:]))
    shift = (z - math.fsum(s * x for s, x in zip(wild[TRAIN:], own, strict=True)) / size) / size
    own = [x + s * shift for s, x in zip(wild[TRAIN:], own, strict=True)]

    common = [0.0] * days  # what all configurations earn and lose on the same day
    if case.every:
        chance, calm = 1 / case.every, rng.random() < 0.5  # half of the histories have no loss
        none = (1 - chance) ** TESTED
        weight *= 2 * (none if calm else 1 - none)
        hits = [rng.random() < chance for _ in range(days)]
        while any(hits[TRAIN:]) == calm:
            hits[TRAIN:] = [rng.random() < chance for _ in range(TESTED)]
        gain = PREMIUM / YEAR
        common = [gain - gain * case.every * hit for hit in hits]  # nothing is left on average

    mean = [edge(case, i) / YEAR for i in range(VALUES)]
    results: list[list[float]] = [[] for _ in range(VALUES)]
    sums, squares = ([[0.0] for _ in range(VALUES)] for _ in range(2))

    def add(a: int, b: int) -> None:
        for i, row in enumerate(noise):
            m = mean[i]
            found = [
                m + c + s * x for c, s, x in zip(common[a:b], wild[a:b], row[a:b], strict=True)
            ]
            results[i] += found
            sums[i] += list(accumulate(found, initial=sums[i][-1]))[1:]
            squares[i] += list(accumulate((x * x for x in found), initial=squares[i][-1]))[1:]

    def ratio(i: int, a: int, b: int) -> float:
        first = (sums[i][b] - sums[i][a]) / (b - a)
        return first / math.sqrt((squares[i][b] - squares[i][a]) / (b - a) - first**2)

    add(0, TRAIN)
    joined: list[float] = []
    for start in STARTS:
        a, b = TRAIN + start, min(TRAIN + start + TEST, days)
        best = max(range(VALUES), key=lambda i: ratio(i, start, a))
        change = [x - y for x, y in zip(own[start : b - TRAIN], noise[best][a:b], strict=True)]
        for i, row in enumerate(noise):
            share = case.alike ** abs(i - best)
            row[a:b] = [x + share * d for x, d in zip(row[a:b], change, strict=True)]
        add(a, b)
        joined += results[best][a:b]
    drawn = rng.sample(range(VALUES), rule.CONFIGURATIONS)
    return weight, joined, [results[i][TRAIN:] for i in drawn]


def dsr(joined: Sequence[float], drawn: Sequence[Sequence[float]]) -> bool:
    """Whether the walk-forward passes the DSR as in a verdict (D-024)."""
    if deflated(joined, RUNS, LUCK) < rule.MIN_DSR:  # a larger variance can only lower it
        return False
    measured = variance(track(t).sharpe for t in drawn)
    return deflated(joined, RUNS, max(LUCK, measured)) >= rule.MIN_DSR


def deflated(changes: Sequence[float], runs: int, spread: float) -> float:
    try:
        return deflated_sharpe(track(changes), runs, spread)
    except ValueError:  # no DSR, so no PASS
        return 0.0


@cache
def halves(blocks: int = 16) -> tuple[pl.Series, pl.Series]:
    """Every choice of half of the blocks, as two binary numbers: the first 8 blocks, the others."""
    ways = [sum(1 << b for b in way) for way in combinations(range(blocks), blocks // 2)]
    return pl.Series([w & 255 for w in ways]), pl.Series([w >> 8 for w in ways])


def sums(values: Sequence[float]) -> pl.Series:
    """What the chosen blocks add up to, for each choice in halves()."""
    added = []
    for part, chosen in zip((values[:8], values[8:]), halves(len(values)), strict=True):
        table = [0.0]
        for v in part:
            table += [x + v for x in table]
        added.append(pl.Series(table).gather(chosen))
    return added[0] + added[1]


def splits(trials: Sequence[Sequence[float]], blocks: int = 16) -> tuple[float, float]:
    """The PBO of the trials that earned something, and the probability of loss of all.

    The same as valain.validation.pbo.pbo() and loss() in pbo_options.py, 100 times as fast.
    """
    days = len(trials[0])
    cuts = [days * i // blocks for i in range(blocks + 1)]
    parts = [[t[a:b] for a, b in zip(cuts, cuts[1:], strict=False)] for t in trials]

    n = range(len(trials))
    earned = [i for i in n if math.fsum(trials[i]) > 0]
    total = [math.fsum(t) for t in trials]
    square = [math.fsum(x * x for x in t) for t in trials]
    both = pl.DataFrame(
        [
            sums([cuts[b + 1] - cuts[b] for b in range(blocks)]).alias("days"),
            *(sums([math.fsum(p) for p in parts[i]]).alias(f"s{i}") for i in n),
            *(sums([math.fsum(x * x for x in p) for p in parts[i]]).alias(f"q{i}") for i in n),
        ]
    )
    s, q = [pl.col(f"s{i}") for i in n], [pl.col(f"q{i}") for i in n]
    scores = both.select(
        *((s[i] / q[i].sqrt()).round(12).alias(f"in{i}") for i in earned),
        *(
            ((total[i] - s[i]) / (square[i] - q[i]).sqrt()).round(12).alias(f"out{i}")
            for i in earned
        ),
        *(
            (s[i] / pl.col("days") / (q[i] / pl.col("days") - (s[i] / pl.col("days")) ** 2).sqrt())
            .alias(f"ratio{i}")
            for i in n
        ),
        *((total[i] - s[i]).alias(f"rest{i}") for i in n),
    )  # fmt: skip
    # each step is a column of its own, or it would be worked out again for every trial
    scores = scores.with_columns(pl.max_horizontal(f"ratio{i}" for i in n).alias("top"))
    rest = pl.coalesce(
        pl.when(pl.col(f"ratio{i}") == pl.col("top")).then(pl.col(f"rest{i}")) for i in n
    )
    loss = float(scores.select((rest <= 0).mean()).item())
    if len(earned) < rule.MIN_EARNED:
        return math.nan, loss
    scores = scores.with_columns(pl.max_horizontal(f"in{i}" for i in earned).alias("top"))
    best = pl.min_horizontal(
        pl.when(pl.col(f"in{i}") == pl.col("top")).then(pl.col(f"out{i}")) for i in earned
    )
    scores = scores.with_columns(best.alias("best"))
    lower = ((pl.col(f"out{i}") < pl.col("best")).cast(pl.Int32) for i in earned)
    rank = 1 + pl.sum_horizontal(lower)
    return float(scores.select((2 * rank <= len(earned) + 1).mean()).item()), loss


def judge(drawn: Sequence[Sequence[float]]) -> tuple[bool, ...]:
    """What each of the candidates says about a result that has passed the DSR."""
    odds, loss = splits(drawn)
    mix = [math.fsum(day) / len(drawn) for day in zip(*drawn, strict=True)]
    return (
        odds <= rule.MAX_PBO,
        loss <= 0.05,
        True,
        deflated(mix, RESERVE * RUNS, LUCK) >= rule.MIN_DSR,
    )


def run(case: Case, number: int) -> tuple[float, tuple[bool, ...] | None]:
    """The weight of one history, and the answers of the candidates if it passes the DSR."""
    weight, joined, drawn = history(case, random.Random(f"{case.name} {number}"))
    return weight, judge(drawn) if dsr(joined, drawn) else None


@dataclass(frozen=True)
class Share:
    passed: float  # how often the DSR is passed at all
    accepted: float  # of those, how many the candidate accepts too
    error: float  # standard error of that share
    size: float  # as many histories of equal weight would be as exact


def share(found: Sequence[tuple[float, tuple[bool, ...] | None]], candidate: int) -> Share:
    passed = [(w, answers[candidate]) for w, answers in found if answers is not None]
    total = math.fsum(w for w, _ in passed)
    if not total:
        return Share(0, math.nan, math.nan, 0)
    accepted = math.fsum(w for w, yes in passed if yes) / total
    error = math.sqrt(math.fsum((w * (yes - accepted)) ** 2 for w, yes in passed)) / total
    size = total**2 / math.fsum(w * w for w, _ in passed)
    return Share(total / len(found), accepted, error, size)


def enough(case: Case) -> int:
    """How many histories of equal weight a case takes. Fewer: it is undecided, so not met."""
    return 400 if case.skill else 1000


def met(case: Case, s: Share, together: bool) -> bool:
    """Whether a candidate meets its criterion in this case: (a) without skill, (b) with skill.

    together: (a) counts all results without skill, not only those that got past the DSR.
    """
    if s.size < enough(case):
        return False
    if case.skill:
        return s.accepted >= LEAST
    return s.accepted * (s.passed if together else 1) <= MOST


def tally(table: Sequence[tuple[Case, Sequence[Share]]], together: bool) -> list[tuple[int, int]]:
    """For each candidate: in how many cases it meets (a), and in how many (b)."""
    return [
        (
            sum(met(c, shares[i], together) for c, shares in table if not c.skill),
            sum(met(c, shares[i], together) for c, shares in table if c.skill),
        )
        for i in range(len(CANDIDATES))
    ]


def cell(s: Share) -> str:
    if not s.size:
        return "none passed"
    if s.accepted == 0:  # then the standard error says nothing
        return f"0% (below {3 / s.size:.1%})"
    return f"{s.accepted:.1%} ± {s.error:.1%}"


def simulate(case: Case, pool: ProcessPoolExecutor) -> list[tuple[float, tuple[bool, ...] | None]]:
    """As many histories as it takes. Only their weights decide when it is enough."""
    found: list[tuple[float, tuple[bool, ...] | None]] = []
    while len(found) < LIMIT and share(found, 0).size < enough(case):
        numbers = range(len(found), len(found) + BLOCK)
        found += pool.map(run, [case] * BLOCK, numbers, chunksize=20)
    return found


def main(folder: Path) -> None:
    folder.mkdir(parents=True, exist_ok=True)
    os.environ["POLARS_MAX_THREADS"] = "1"  # each process works on a history of its own
    table = []
    with ProcessPoolExecutor(16) as pool:
        for case in NO_SKILL + SKILL:
            began = time.monotonic()
            path = folder / f"{case.name.replace(' ', '-').replace(',', '')}.json"
            if path.exists():  # finished before the program was interrupted
                found = json.loads(path.read_text("utf-8"))
            else:
                found = simulate(case, pool)
                path.write_text(json.dumps(found), encoding="utf-8")
            table.append((case, [share(found, i) for i in range(len(CANDIDATES))]))
            took = time.monotonic() - began
            print(f"{case.name}: {len(found)} histories, {took:.0f} s", file=sys.stderr, flush=True)
    print("Of the results that got past the DSR, how many the candidate accepts:\n")
    print("| Case | " + " | ".join(CANDIDATES) + " | Past the DSR | Effective histories |")
    print("|---" * (len(CANDIDATES) + 3) + "|")
    for case, shares in table:
        cells = " | ".join(map(cell, shares))
        print(f"| {case.name} | {cells} | {shares[0].passed:.2g} | {shares[0].size:,.0f} |")
    calm = [(c, s) for c, s in table if not c.every]
    for cases, name in ((table, "all cases"), (calm, "without the two cases of big losses")):
        for together in (False, True):
            print(f"\nMet, {name}, {'together with' if together else 'after'} the DSR:")
            for candidate, (a, b) in zip(CANDIDATES, tally(cases, together), strict=True):
                print(f"- {candidate}: (a) {a}, (b) {b}")


if __name__ == "__main__":
    main(Path(sys.argv[1] if len(sys.argv) > 1 else "reports/second-check"))
