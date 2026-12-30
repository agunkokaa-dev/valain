"""L.6: which pass mark should a real forward test have? 365 days, at most two tests.

Made-up results only, no Freqtrade, no market data, nothing in a registry. The design, with the
marks, the cases and the criteria, is in docs/spec/forward-rule.md.
Usage: python tests/fixtures/forward_rule.py [folder for the raw results]
"""

import json
import math
import random
import sys
import time
from collections.abc import Sequence
from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass
from functools import cache
from pathlib import Path

from exam_rule import NO_SKILL as DAILY
from exam_rule import YEAR, Case, days, error, luck

from valain.validation.dsr import NORMAL

DAYS = 365
TESTS = 40_000  # per case
LEVEL = 0.025  # the luck that the human accepted for each of the two tests (D-046)
KEPT = 0.80  # of the good strategies that pass the plain mark, so many must still pass
STOP = 3.0  # a full stop loss in the cases made of days, whose standard deviation is 1
SKEWED_STOP = 19 / math.sqrt(19.25)  # that case has a large loss of its own


@dataclass(frozen=True)
class Mark:
    luck: float  # the chance of luck may be at most this
    trades: int = 0  # the fewest trades that count
    stop: bool = False  # it must still pass if one more trade had lost its full stop


MARKS = {
    "2.5%": Mark(0.025),
    "2.5%, 30": Mark(0.025, 30),
    "2.5%, 50": Mark(0.025, 50),
    "1%, 30": Mark(0.01, 30),
    "0.5%, 30": Mark(0.005, 30),
    "2.5%, stop": Mark(0.025, stop=True),
    "2.5%, 30, stop": Mark(0.025, 30, stop=True),
    "1%, 30, stop": Mark(0.01, 30, stop=True),
}
PLAIN = "2.5%"


@dataclass(frozen=True)
class Bets:
    """Single trades: each one wins its target or loses its stop."""

    name: str
    target: float
    stop: float
    trades: int  # a year: exactly so many without skill, on average with skill
    skill: float = 0  # true yearly Sharpe ratio after costs


RATIOS = ((50, 1), (3, 1), (1, 1), (1, 3), (1, 10), (1, 50), (0.3, 50))
COUNTS = (5, 12, 20, 30, 50, 100, 200)
BETS = tuple(Bets(f"{t:g}:{s:g}, {n} trades", t, s, n) for t, s in RATIOS for n in COUNTS)
NO_SKILL: tuple[Case | Bets, ...] = (*DAILY, *BETS)
UNSEEN = tuple(c for c in DAILY if c.kind == "hidden")  # no look at 365 days can see these

SKILLS = (1, 1.5, 2, 3)
WIDE = "1:3, about 50 trades"  # reported, but doesn't decide: wide stops are what a mark may punish
SKILL: tuple[Case | Bets, ...] = (
    *(Case(f"normal days, {s:g}", s) for s in SKILLS),
    *(Case(f"fat tails, {s:g}", s, "fat") for s in SKILLS),
    *(
        Bets(f"{t}:{stop}, about 50 trades, {s:g}", t, stop, 50, s)
        for t, stop in ((3, 1), (1, 1), (1, 3))
        for s in SKILLS
    ),
)
ASKED = tuple(c for c in SKILL if c.skill == 2 and not c.name.startswith(WIDE))


@cache
def win_chance(case: Bets) -> float:
    """How often a trade wins: a fair bet without skill, else what the true Sharpe ratio needs."""
    low, high = case.stop / (case.target + case.stop), 1.0
    share = case.trades / DAYS  # of the days have a trade
    for _ in range(50 if case.skill else 0):
        p = (low + high) / 2
        mean = share * (p * case.target - (1 - p) * case.stop)
        square = share * (p * case.target**2 + (1 - p) * case.stop**2)
        reached = mean / math.sqrt(square - mean**2) * YEAR >= case.skill
        low, high = (low, p) if reached else (p, high)
    return low


def one_test(case: Case | Bets, rng: random.Random) -> tuple[list[float], int, float]:
    """The daily results of one test, the number of its trades, and its full stop loss."""
    if isinstance(case, Case):
        found = days(case, rng)[:DAYS]  # exam_rule.py makes 731 days
        stop = SKEWED_STOP if case.kind == "skewed" else STOP
        return found, sum(x != 0 for x in found), stop
    if case.skill:
        when = [d for d in range(DAYS) if rng.random() < case.trades / DAYS]
    else:
        when = [rng.randrange(DAYS) for _ in range(case.trades)]
    found, chance = [0.0] * DAYS, win_chance(case)
    for day in when:
        found[day] += case.target if rng.random() < chance else -case.stop
    return found, len(when), case.stop


def chances(results: Sequence[float], stop: float) -> tuple[float, float]:
    """The chance of luck, and the same if one more trade had lost its full stop on a day more."""
    plain = luck(results)
    return plain, max(plain, luck([*results, -stop]))


def passes(mark: Mark, trades: int, plain: float, stopped: float) -> bool:
    return trades >= mark.trades and (stopped if mark.stop else plain) <= mark.luck


def block(args: tuple[Case | Bets, int, int]) -> list[tuple[int, float, float]]:
    """Trades and chances of luck of some tests. Seed of a test: the case and its number."""
    case, first, last = args
    found = []
    for number in range(first, last):
        results, trades, stop = one_test(case, random.Random(f"forward rule {case.name} {number}"))
        found.append((trades, *chances(results, stop)))
    return found


def shares(rows: Sequence[tuple[int, float, float]]) -> dict[str, float]:
    """The share of the tests that pass, per mark."""
    return {name: sum(passes(m, *r) for r in rows) / len(rows) for name, m in MARKS.items()}


def missed(share: float) -> bool:
    """More than 2.5%, by more than two standard errors: noise doesn't decide."""
    return share > LEVEL + 2 * error(LEVEL, TESTS)


def tables(found: dict[str, dict[str, float]]) -> str:
    head = " | ".join(MARKS)
    lines = [f"| No skill | {head} | ± up to |", "|---" * (len(MARKS) + 2) + "|"]
    for case in NO_SKILL:
        row = found[case.name].values()
        cells = [f"**{x:.2%}**" if missed(x) else f"{x:.2%}" for x in row]
        worst = max(error(x, TESTS) for x in row)
        lines.append(f"| {case.name} | {' | '.join(cells)} | {worst:.2%} |")
    lines += ["", f"| Skill | {head} | ± up to |", "|---" * (len(MARKS) + 2) + "|"]
    for case in SKILL:
        row = found[case.name].values()
        worst = max(error(x, TESTS) for x in row)
        lines.append(f"| {case.name} | {' | '.join(f'{x:.1%}' for x in row)} | {worst:.1%} |")

    counted = [found[c.name] for c in NO_SKILL if c not in UNSEEN]
    luckiest = {m: max(row[m] for row in counted) for m in MARKS}
    average = {m: math.fsum(row[m] for row in counted) / len(counted) for m in MARKS}
    met = {m: sum(not missed(row[m]) for row in counted) for m in MARKS}
    kept = {m: [found[c.name][m] / found[c.name][PLAIN] for c in ASKED] for m in MARKS}
    skilled = {m: sum(x >= KEPT for x in kept[m]) for m in MARKS}
    good = {m: met[m] == len(counted) and skilled[m] == len(ASKED) for m in MARKS}
    leader = min(
        (m for m in MARKS if skilled[m] == len(ASKED)), key=lambda m: (luckiest[m], average[m])
    )
    lines += ["", f"| Criteria | {head} |", "|---" * (len(MARKS) + 1) + "|"]
    for title, cells in (
        (f"(a) cases met, of {len(counted)}", [str(met[m]) for m in MARKS]),
        ("(a) the worst case", [f"{luckiest[m]:.1%}" for m in MARKS]),
        ("(a) the average case", [f"{average[m]:.2%}" for m in MARKS]),
        (f"(b) cases met, of {len(ASKED)}", [str(skilled[m]) for m in MARKS]),
        ("(b) kept, in the worst case", [f"{min(kept[m]):.0%}" for m in MARKS]),
        ("Good enough", ["yes" if good[m] else "no" for m in MARKS]),
        ("Leads", ["**yes**" if m == leader else "" for m in MARKS]),
    ):
        lines.append(f"| {title} | {' | '.join(cells)} |")
    return "\n".join(lines)


def expected() -> str:
    """Worked out from the normal distribution and by counting, before any run."""
    lines = ["| Mark | Sharpe ratio needed | 1, 1.5, 2 and 3 pass | Luck, dependent days |"]
    lines += ["|---" * 4 + "|"]
    spread = math.sqrt((1 + 0.3) / (1 - 0.3))  # of a sum of days with a correlation of 0.3
    for name in ("2.5%", "1%, 30", "0.5%, 30", "2.5%, stop", "1%, 30, stop"):
        mark = MARKS[name]
        stop = STOP if mark.stop else 0
        z = NORMAL.inv_cdf(1 - mark.luck)
        need = (stop + z * math.sqrt(DAYS + stop**2)) / math.sqrt(DAYS)
        power = ", ".join(f"{NORMAL.cdf(s - need):.0%}" for s in SKILLS)  # DAYS are one year
        lines.append(f"| {name} | {need:.2f} | {power} | {NORMAL.cdf(-need / spread):.1%} |")
    lines += ["", f"| No loss at all | {' | '.join(f'{n} trades' for n in COUNTS)} |"]
    lines += ["|---" * (len(COUNTS) + 1) + "|"]
    for target, stop in RATIOS[2:]:
        chance = stop / (target + stop)
        cells = " | ".join(f"{chance**n:.1%}" for n in COUNTS)
        lines.append(f"| {target:g}:{stop:g} | {cells} |")
    return "\n".join(lines)


def main(folder: Path) -> None:
    folder.mkdir(parents=True, exist_ok=True)
    found, began, size = {}, time.time(), 1000
    with ProcessPoolExecutor(4) as pool:
        for number, case in enumerate((*NO_SKILL, *SKILL), 1):
            parts = [(case, i, min(i + size, TESTS)) for i in range(0, TESTS, size)]
            rows = [row for part in pool.map(block, parts) for row in part]
            found[case.name] = shares(rows)
            raw = [(n, round(plain, 5), round(stopped, 5)) for n, plain, stopped in rows]
            text = json.dumps({"case": case.name, "shares": found[case.name], "tests": raw})
            (folder / f"{number:02}.json").write_text(text, encoding="utf-8")
            print(f"{case.name}: {time.time() - began:.0f} s", flush=True)
    text = tables(found)
    (folder / "tables.md").write_text(text + "\n", encoding="utf-8")
    print(text)


if __name__ == "__main__":
    main(Path(sys.argv[1] if len(sys.argv) > 1 else "reports/forward-rule"))
