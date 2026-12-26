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
    new: tuple[str, ...] = ()  # coins that only the fixed settings could trade in these days


def place(winner: float, others: Sequence[float]) -> float:
    """The share of the others that did worse. A tie counts half."""
    return sum((x < winner) + (x == winner) / 2 for x in others) / len(others)


def picks(doc: Mapping[str, Any]) -> tuple[list[Pick], int]:
    """Of each window, by the Sharpe ratio on its test days; and how many windows were left out
    because there is none. doc: what validation.verdict.results() returns.

    ValueError, as a sentence for a person, if there is nothing to compare.
    """
    if doc["problems"] and doc["trials"]["variance_measured"] is None:  # it takes all settings
        why = " ".join(doc["problems"][0].split()).removesuffix(".")
        raise ValueError(f"Not known: it takes a complete test, and this one had a problem: {why}.")
    first = date.fromisoformat(doc["tested"][0])
    days, found = [d["normal"] for d in doc["days"]], []
    traded = {pair for w in doc["windows"] for pair in w["pairs"]}  # by the fixed settings too
    for w in doc["windows"]:
        start, end = w["test"]
        a, b = ((date.fromisoformat(day) - first).days for day in (start, end))
        if b + 1 - a < MIN_DAYS:
            continue
        # A search draws the fixed settings first, so the winner is often one of them.
        rest = [c["days"] for c in doc["configurations"] if c["params"] != w["params"]]
        try:
            own, *others = (_ratio(changes[a : b + 1]) for changes in (days, *rest))
        except ValueError:  # one had the same result every day
            continue
        # The walk-forward trades a coin once it has a whole training behind it.
        new = tuple(
            pair
            for pair, had in doc["coins"].items()
            if pair in traded - set(w["pairs"])
            and had["first"][:10] <= end
            and had["last"][:10] >= start
        )
        found.append(Pick((start, end), w["params"], len(others), place(own, others), new))
    if not found:
        raise ValueError(
            f"No window has a Sharpe ratio for all settings: it takes {MIN_DAYS} days that aren't "
            "all the same."
        )
    return found, len(doc["windows"]) - len(found)


def _ratio(changes: Sequence[float]) -> float:
    """Rounded, or equal trades would not be a tie: every window begins with the whole wallet, so
    adding up its account rounds differently from one that goes through all days."""
    return round(sharpe(changes), 9)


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
