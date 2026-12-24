"""P7.10: which rule on the exam days alone tells skill from luck, if each new exam raises the bar?

Made-up daily results only, no Freqtrade, no market data, nothing in a registry. The design, with
the cases, the candidates and the criteria, is in docs/spec/exam-rule.md.
Usage: python tests/fixtures/exam_rule.py [folder for the raw results]
"""

import json
import math
import random
import sys
import time
from collections.abc import Callable, Sequence
from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass
from pathlib import Path

from valain.data_guard.holdout import EXAM_START, HOLDOUT_START
from valain.validation.dsr import NORMAL, deflated_sharpe, expected_best, track

YEAR = math.sqrt(365)
DAYS = (HOLDOUT_START - EXAM_START).days  # 731 exam days
EXAMS = 20
LEVEL = 0.05  # what luck may do: the same 5% as the DSR's limit of 0.95 (D-005)
POWER = 0.80
ASKED = (2, 5, 10)  # exam numbers at which skill is asked for; number 1 was the first real verdict
GROUPS, SKILLED = 10_000, 40_000  # people who take 20 exams without skill; exams with skill
PREMIUM = 3.5  # yearly Sharpe ratio of a strategy that hides a big loss, until the loss comes

# How small the chance of luck must be at exam number k
CANDIDATES: dict[str, Callable[[int], float]] = {
    "divided": lambda k: LEVEL / k,
    "spent": lambda k: LEVEL / (k * (k + 1)),
    "deflated": lambda k: 1 - NORMAL.cdf(NORMAL.inv_cdf(1 - LEVEL) + expected_best(k, 1.0)),
}


@dataclass(frozen=True)
class Case:
    name: str
    skill: float = 0  # true yearly Sharpe ratio after costs
    kind: str = "normal"
    every: int = 0  # days between two big losses, on average


NO_SKILL = (
    Case("normal days"),
    Case("fat tails", kind="fat"),
    Case("trades on 1 day in 10", kind="rare"),
    Case("small gains, a larger loss every 20 days", kind="skewed"),
    Case("each day depends on the day before (0.3)", kind="dependent"),
    Case("a hidden big loss, every year on average", kind="hidden", every=365),
    Case("a hidden big loss, every 5 years on average", kind="hidden", every=1825),
)
SKILL = tuple(
    Case(
        f"true Sharpe ratio {skill:g}, {'fat tails' if kind == 'fat' else 'normal days'}",
        skill,
        kind,
    )
    for kind in ("normal", "fat")
    for skill in (1, 1.5, 2, 2.5)
)


def days(case: Case, rng: random.Random) -> list[float]:
    """The daily results of one exam. Apart from the big losses, their standard deviation is 1."""
    mean, gauss = case.skill / YEAR, rng.gauss
    if case.kind == "fat":  # Student's t with 3 degrees of freedom has a variance of 3
        return [
            mean + gauss(0, 1) / math.sqrt(3 * rng.gammavariate(1.5, 2 / 3)) for _ in range(DAYS)
        ]
    if case.kind == "rare":
        return [gauss(0, 1) if rng.random() < 0.1 else 0.0 for _ in range(DAYS)]
    if case.kind == "skewed":  # 19 wins of 1 pay for one loss of 19
        size = math.sqrt(19 + 0.25)
        return [((-19 if rng.random() < 0.05 else 1) + gauss(0, 0.5)) / size for _ in range(DAYS)]
    if case.kind == "dependent":
        found, new = [gauss(0, 1)], math.sqrt(1 - 0.3**2)
        while len(found) < DAYS:
            found.append(0.3 * found[-1] + new * gauss(0, 1))
        return found
    if case.kind == "hidden":  # the loss takes all that was earned between two of them
        gain = PREMIUM / YEAR
        return [
            gain + gauss(0, 1) - (gain * case.every if rng.random() < 1 / case.every else 0)
            for _ in range(DAYS)
        ]
    return [gauss(mean, 1) for _ in range(DAYS)]


def luck(changes: Sequence[float]) -> float:
    """The chance of so good a result if the true Sharpe ratio is 0: one-sided, after costs.

    The same formula as in the DSR, with one trial, so skewness and fat tails are allowed for.
    """
    try:
        return 1 - deflated_sharpe(track(changes), 1, 1.0)
    except ValueError:  # no Sharpe ratio, so no pass
        return 1.0


def passes(p: float, exam: int) -> list[bool]:
    return [p <= level(exam) for level in CANDIDATES.values()]


def block(args: tuple[Case, int, int]) -> list[list[float]]:
    """The chances of luck in some groups of 20 exams. Seed of a group: the case and its number."""
    case, first, last = args
    found = []
    for number in range(first, last):
        rng = random.Random(f"exam rule {case.name} {number}")
        found.append([luck(days(case, rng)) for _ in range(EXAMS)])
    return found


def summary(case: Case, groups: Sequence[Sequence[float]]) -> dict[str, object]:
    """Per candidate: the share that passes at each exam number, and at least one of the 20."""
    every = sorted(p for g in groups for p in g)
    names = list(CANDIDATES)
    single = {
        name: [sum(p <= level(k) for p in every) / len(every) for k in range(1, EXAMS + 1)]
        for name, level in CANDIDATES.items()
    }
    once = [
        sum(any(passes(p, k)[i] for k, p in enumerate(g, 1)) for g in groups) / len(groups)
        for i in range(len(names))
    ]
    return {
        "case": case.name,
        "exams": len(every),
        "groups": len(groups),
        "single": single,
        "any": dict(zip(names, once, strict=True)),
    }


def error(share: float, n: int) -> float:
    return math.sqrt(share * (1 - share) / n)


def tables(found: dict[str, dict]) -> str:
    names = list(CANDIDATES)
    head = "| " + " | ".join(names) + " |"
    lines = [f"| No skill | {' | '.join(names)} |", "|---" * 4 + "|"]
    met = {name: [0, 0] for name in names}
    for case in NO_SKILL:
        s = found[case.name]
        cells = []
        for name in names:
            share = s["any"][name]
            met[name][0] += share <= LEVEL
            cells.append(f"{share:.1%} ± {error(share, s['groups']):.1%}")
        lines.append(f"| {case.name} | {' | '.join(cells)} |")
    for title, cases, numbers in (
        ("One exam without skill", NO_SKILL, (1, 2, 5, 10, 20)),
        ("Skill", SKILL, (1, 2, 5, 10, 20)),
    ):
        lines += ["", f"| {title} | Exam | {' | '.join(names)} |", "|---" * 5 + "|"]
        for case in cases:
            s = found[case.name]
            for k in numbers:
                shares = [s["single"][name][k - 1] for name in names]
                digits = 2 if case in NO_SKILL else 0
                lines.append(
                    f"| {case.name} | {k} | {' | '.join(f'{x:.{digits}%}' for x in shares)} |"
                )
                if case.skill >= 2 and k in ASKED:
                    for name, share in zip(names, shares, strict=True):
                        met[name][1] += share >= POWER
    asked = sum(c.skill >= 2 for c in SKILL) * len(ASKED)
    lines += ["", f"| Criteria met {head}", "|---" * 4 + "|"]
    lines += [f"| (a) luck, of {len(NO_SKILL)} | {' | '.join(str(met[n][0]) for n in names)} |"]
    lines += [f"| (b) skill, of {asked} | {' | '.join(str(met[n][1]) for n in names)} |"]
    worst = [min(met[n][0] / len(NO_SKILL), met[n][1] / asked) for n in names]
    lines += [f"| the smaller share | {' | '.join(f'{x:.0%}' for x in worst)} |"]
    return "\n".join(lines).replace("met | |", "met |")


def bar(candidate: str, exam: int) -> float:
    """The yearly Sharpe ratio that normal days need in an exam, about."""
    return NORMAL.inv_cdf(1 - CANDIDATES[candidate](exam)) / math.sqrt(DAYS - 1) * YEAR


def expected() -> str:
    """Worked out from the normal distribution alone, before any run."""
    names = list(CANDIDATES)
    lines = [f"| Exam | {' | '.join(names)} |", "|---" * 4 + "|"]
    for k in (1, 2, 3, 5, 10, 20):
        cells = []
        for name, level in CANDIDATES.items():
            power = [
                NORMAL.cdf(s / YEAR * math.sqrt(DAYS - 1) - NORMAL.inv_cdf(1 - level(k)))
                for s in (1, 1.5, 2, 2.5)
            ]
            cells.append(
                f"{level(k):.2%}, {bar(name, k):.1f}: {', '.join(f'{x:.0%}' for x in power)}"
            )
        lines.append(f"| {k} | {' | '.join(cells)} |")
    for n in (5, EXAMS):
        together = [
            1 - math.prod(1 - level(k) for k in range(1, n + 1)) for level in CANDIDATES.values()
        ]
        lines.append(f"| all of 1 to {n}, by luck | {' | '.join(f'{x:.1%}' for x in together)} |")
    return "\n".join(lines)


def main(folder: Path) -> None:
    folder.mkdir(parents=True, exist_ok=True)
    print(expected(), flush=True)
    found, began = {}, time.time()
    with ProcessPoolExecutor(6) as pool:
        for case in (*NO_SKILL, *SKILL):
            groups = GROUPS if case in NO_SKILL else SKILLED // EXAMS
            size = 50
            parts = [(case, i, min(i + size, groups)) for i in range(0, groups, size)]
            rows = [g for part in pool.map(block, parts) for g in part]
            found[case.name] = summary(case, rows)
            path = folder / f"{len(found):02}.json"
            path.write_text(json.dumps({**found[case.name], "luck": rows}), encoding="utf-8")
            print(f"{case.name}: {time.time() - began:.0f} s", flush=True)
    print(tables(found))


if __name__ == "__main__":
    main(Path(sys.argv[1] if len(sys.argv) > 1 else "build/exam-rule"))
