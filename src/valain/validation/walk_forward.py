"""Walk-forward windows (P7.1): train on some days, test on the days right after them, move on.

Rules and limits: docs/spec/verdict-rule.md §1.
"""

from dataclasses import dataclass
from datetime import timedelta

from valain.data_guard.holdout import HOLDOUT_START
from valain.engine.base import Timerange

DAY = timedelta(days=1)


@dataclass(frozen=True)
class Window:
    train: Timerange  # choose the parameters here
    test: Timerange  # then trade them here, once; starts where train ends


def windows(period: Timerange, train: timedelta, test: timedelta) -> tuple[Window, ...]:
    """Cut a period into windows, oldest first. Each day after the first `train` is tested once.

    The last test takes what is left, so it can be shorter. Raises ValueError unless all borders
    are at midnight UTC and the period is longer than `train` and ends before the holdout.
    """
    if min(train, test) < DAY or train % DAY or test % DAY:
        raise ValueError(f"train and test must be whole days, not {train} and {test}")
    # The holdout starts at midnight UTC as well.
    if any((HOLDOUT_START - t) % DAY for t in (period.start, period.end)):
        raise ValueError(f"{period} must start and end at midnight UTC")
    if period.end > HOLDOUT_START:
        raise ValueError(f"{period} reaches into the holdout ({HOLDOUT_START}) or beyond it")
    found, start = [], period.start + train
    while start < period.end:
        end = min(start + test, period.end)
        found.append(Window(Timerange(start - train, start), Timerange(start, end)))
        start = end
    if not found:
        raise ValueError(f"{period} is not longer than the {train.days} days of training")
    return tuple(found)
