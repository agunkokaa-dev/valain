"""Did the pick stay on top? (P9.7) The place of each window's winner among the fixed settings of
the verdict, on the test days after it was picked.

For a person to read. No check of the verdict uses it, and nothing of it is saved: it comes from the
JSON of the verdict. Rules and limits: docs/spec/verdict-rule.md §4.
"""

import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import date
from statistics import fmean
from typing import Any

from valain.validation.dsr import MIN_DAYS, sharpe

FEW = 5  # windows; under that no average


@dataclass(frozen=True)
class Pick:
    """The winner of one window."""

    test: tuple[str, str]  # first and last day
    params: Mapping[str, float]
    others: int  # fixed settings that it is compared with
    place: float  # 0 behind all of them, 1 ahead of all


def place(winner: float, others: Sequence[float]) -> float:
    """The share of the others that did worse. A tie counts half."""
    return sum((x < winner) + (x == winner) / 2 for x in others) / len(others)


def picks(doc: Mapping[str, Any]) -> tuple[list[Pick], int]:
    """Of each window, by the Sharpe ratio on its test days; and how many windows were left out
    because they have too few days for one. doc: what validation.verdict.results() returns.

    ValueError, as a sentence for a person, if there is nothing to compare.
    """
    first, last = map(date.fromisoformat, doc["tested"])
    fixed, days = doc["configurations"], [d["normal"] for d in doc["days"]]
    if not fixed or len(days) != (last - first).days + 1:
        raise ValueError(
            "The test broke off before the fixed settings had run, so there is nothing to compare "
            "the picks with."
        )
    found = []
    for w in doc["windows"]:
        a, b = ((date.fromisoformat(day) - first).days for day in w["test"])
        if b + 1 - a < MIN_DAYS:
            continue
        # A search draws the fixed settings first, so the winner is often one of them.
        others = [sharpe(c["days"][a : b + 1]) for c in fixed if c["params"] != w["params"]]
        if not others:
            raise ValueError("The rules have only one setting, so there is nothing to compare.")
        where = place(sharpe(days[a : b + 1]), others)
        found.append(Pick((w["test"][0], w["test"][1]), w["params"], len(others), where))
    if not found:
        raise ValueError(f"No window has the {MIN_DAYS} days that a Sharpe ratio takes.")
    return found, len(doc["windows"]) - len(found)


def average(found: Sequence[Pick]) -> tuple[float, float] | None:
    """The average place, and how far from 0.5 luck alone takes it in 95% of the cases. None with
    too few windows.

    Without any skill each of the m + 1 places is equally likely: a variance of (m + 2) / 12m. It
    takes the windows as independent, so it is only a rough guide.
    """
    if len(found) < FEW:
        return None
    spread = math.sqrt(math.fsum((p.others + 2) / (12 * p.others) for p in found))
    return fmean(p.place for p in found), 1.96 * spread / len(found)
