"""Deflated Sharpe Ratio (P7.2): how sure is it that a result isn't just the luckiest of many tries?

Bailey and Lopez de Prado (2014), "The Deflated Sharpe Ratio", equation 2. Every Sharpe ratio here
is per day and after real costs. Rules and limits: docs/spec/verdict-rule.md §2.
"""

import math
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from statistics import NormalDist
from typing import Any

import polars as pl

from valain.data_guard.quality import DAY

NORMAL = NormalDist()
EULER_GAMMA = 0.5772156649015329
MIN_DAYS = 30  # with fewer, the normal approximation in the formula doesn't hold


@dataclass(frozen=True)
class Track:
    """What the formula needs to know about one result."""

    days: int
    sharpe: float  # per day, not per year
    skewness: float  # 0 for normal returns
    kurtosis: float  # 3 for normal returns


def count_trials(entries: Iterable[Mapping[str, Any]]) -> int:
    """All runs in a trial registry (Registry.verify()), failed and aborted ones too (Rule I1)."""
    return sum(e["event"] == "start" for e in entries)


def daily_changes(curve: pl.DataFrame) -> list[float]:
    """What the account won or lost each day, in USDT, from costs.equity.equity().

    For several test windows, join these lists, never the curves: each curve starts at the wallet.
    """
    if (curve["time"].diff()[1:] != DAY).any():
        raise ValueError("the equity curve must consist of whole days, from midnight to midnight")
    return curve["equity"].diff()[1:].to_list()


def track(changes: Sequence[float]) -> Track:
    """The figures of one result from its daily changes, days without trades included.

    The stake is a fixed amount, so changes in USDT give the same ratios as changes in percent of
    the starting balance.
    """
    days = len(changes)
    if days < MIN_DAYS:
        raise ValueError(f"{days} days are too few for a Sharpe ratio, it needs {MIN_DAYS}")
    if not all(c is not None and math.isfinite(c) for c in changes):
        raise ValueError("a daily change is missing or not a number")
    mean = math.fsum(changes) / days
    m2, m3, m4 = (math.fsum((c - mean) ** k for c in changes) / days for k in (2, 3, 4))
    if math.sqrt(m2) <= 1e-9 * max(map(abs, changes)):  # differences by rounding don't count
        raise ValueError("the account changed by the same amount every day: no Sharpe ratio")
    return Track(days, mean / math.sqrt(m2), m3 / m2**1.5, m4 / m2**2)


def sharpe(changes: Sequence[float]) -> float:
    """Per day; 0 without a single trade, as in the PBO."""
    return track(changes).sharpe if any(changes) else 0.0


def expected_best(trials: int, variance: float) -> float:
    """The daily Sharpe ratio that the best of so many tries reaches by luck alone (SR0).

    variance: of the daily Sharpe ratios of the trials, after real costs. How it is measured: D-024.
    """
    if not trials or trials < 1:
        raise ValueError("the trial count is missing: the registry has no trials")
    if not 0 < variance < math.inf:
        raise ValueError(f"the variance of the trials' Sharpe ratios can't be {variance}")
    if trials == 1:
        return 0.0  # nothing to choose from; the formula starts at two
    z = NORMAL.inv_cdf
    return math.sqrt(variance) * (
        (1 - EULER_GAMMA) * z(1 - 1 / trials) + EULER_GAMMA * z(1 - 1 / (trials * math.e))
    )


def deflated_sharpe(result: Track, trials: int, variance: float) -> float:
    """The probability, 0 to 1, that the true Sharpe ratio is above zero after so many tries."""
    sr = result.sharpe
    error = 1 - result.skewness * sr + (result.kurtosis - 1) / 4 * sr**2
    if not error > 1e-9:
        raise ValueError(f"no DSR: the error of the Sharpe ratio can't be worked out for {result}")
    z = (sr - expected_best(trials, variance)) * math.sqrt((result.days - 1) / error)
    return NORMAL.cdf(z)
