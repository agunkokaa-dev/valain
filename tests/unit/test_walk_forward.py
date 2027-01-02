"""P7.1: the windows cover the period, and no training sees a day that is tested later."""

from datetime import UTC, datetime, timedelta

import pytest

from valain.data_guard.holdout import HOLDOUT_END, HOLDOUT_START
from valain.engine.base import Timerange
from valain.validation.walk_forward import DAY, Window, windows


def day(month: int, day: int, hour: int = 0) -> datetime:
    return datetime(2024, month, day, hour, tzinfo=UTC)


def test_windows_by_hand() -> None:
    period = Timerange(day(1, 1), day(1, 31))  # 30 days
    assert windows(period, 14 * DAY, 7 * DAY) == (
        Window(Timerange(day(1, 1), day(1, 15)), Timerange(day(1, 15), day(1, 22))),
        Window(Timerange(day(1, 8), day(1, 22)), Timerange(day(1, 22), day(1, 29))),
        Window(Timerange(day(1, 15), day(1, 29)), Timerange(day(1, 29), day(1, 31))),  # the rest
    )


def test_windows_cover_the_period_without_leakage() -> None:
    def days(t: Timerange) -> list[datetime]:
        return [t.start + i * DAY for i in range((t.end - t.start).days)]

    for length in range(2, 40):
        period = Timerange(day(2, 1), day(2, 1) + length * DAY)
        for train in range(1, length):
            for test in range(1, 15):
                found = windows(period, train * DAY, test * DAY)
                tested = [d for w in found for d in days(w.test)]
                assert days(found[0].train) + tested == days(period)  # each day once, in order
                for w in found:
                    assert w.train.end == w.test.start
                    assert w.train.end - w.train.start == train * DAY
                    assert w.train.start >= period.start


@pytest.mark.parametrize(
    ("start", "end", "train", "test", "message"),
    [
        (day(1, 1), day(1, 31), timedelta(0), DAY, "whole days"),
        (day(1, 1), day(1, 31), DAY, -DAY, "whole days"),
        (day(1, 1), day(1, 31), DAY, timedelta(hours=36), "whole days"),
        (day(1, 1, 11), day(1, 31), DAY, DAY, "midnight"),
        (day(1, 1), day(1, 31, 1), DAY, DAY, "midnight"),
        (day(1, 1), day(1, 31), 30 * DAY, DAY, "not longer than the 30 days"),
        (day(1, 31), day(1, 1), DAY, DAY, "not longer"),
        (day(1, 1), HOLDOUT_START + DAY, DAY, DAY, "holdout"),
        (HOLDOUT_END, HOLDOUT_END + 9 * DAY, DAY, DAY, "holdout .* or beyond it"),
    ],
)
def test_refused(
    start: datetime, end: datetime, train: timedelta, test: timedelta, message: str
) -> None:
    with pytest.raises(ValueError, match=message):
        windows(Timerange(start, end), train, test)


def test_the_last_window_may_end_where_the_holdout_starts() -> None:
    period = Timerange(HOLDOUT_START - 3 * DAY, HOLDOUT_START)
    assert windows(period, DAY, DAY)[-1].test.end == HOLDOUT_START
