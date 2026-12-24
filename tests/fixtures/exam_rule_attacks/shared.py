"""Shared by the attacks of P7.10: what the three rules say about one result, and how it is shown.

Every script runs with src, tests/fixtures and tests/fixtures/second_check_attacks on the path.
"""

import math
import os
from collections.abc import Iterable, Sequence

os.environ["POLARS_MAX_THREADS"] = "1"  # each process works on a history of its own

from exam_rule import CANDIDATES, DAYS, YEAR, error, luck  # noqa: E402

PRACTICE = 1461  # days: 2020 to 2023
NUMBERS = (1, 2, 5, 20)
HEAD = (
    f"{'':46s} | exam 2: spent (0.83%) divided (2.50%) deflated (1.52%) | spent at 1 (2.5%), "
    "5 (0.17%), 20 (0.012%)"
)


def sharpe(days: Sequence[float]) -> float:
    """Per year; 0 without trades."""
    mean = math.fsum(days) / len(days)
    spread = math.sqrt(math.fsum((x - mean) ** 2 for x in days) / len(days))
    return mean / spread * YEAR if spread > 1e-12 else 0.0


def cell(share: float, n: int) -> str:
    if n and share in (0, 1):  # then the standard error says nothing
        return f"0 (<{3 / n:.2%})" if share == 0 else f"100% (>{1 - 3 / n:.1%})"
    return f"{share:.2%}" + (f" ± {error(share, n):.2%}" if n else "")


def row(name: str, found: Iterable[tuple[float, float]], n: int = 0) -> str:
    """found: (chance of luck, how often it comes up). n: histories; 0 if worked out exactly."""
    found = list(found)

    def passed(rule: str, exam: int) -> str:
        level = CANDIDATES[rule](exam)
        return cell(math.fsum(w for p, w in found if p <= level), n)

    second = " ".join(f"{passed(rule, 2):16s}" for rule in ("spent", "divided", "deflated"))
    others = ", ".join(passed("spent", k) for k in (1, 5, 20))
    return f"{name:46s} | {second} | {others}"


def simulated(name: str, chances: Sequence[float]) -> str:
    return row(name, [(p, 1 / len(chances)) for p in chances], len(chances))


__all__ = ["CANDIDATES", "DAYS", "HEAD", "PRACTICE", "YEAR", "cell", "luck", "row", "sharpe"]
__all__ += ["simulated"]
