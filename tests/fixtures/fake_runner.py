"""The real runner of jobs with a made-up engine instead of Docker, for test_jobs.py.

Usage: python fake_runner.py HOME NUMBER, as start.py calls the real one.
"""

import sys
import time
from collections.abc import Generator
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).parents[1] / "unit"))

from test_verdict import DAY, Scripted

from valain.engine.base import Epoch, Timerange
from valain.jobs import work
from valain.jobs.__main__ import main
from valain.validation import verdict


class Slow(Scripted):
    def _hyperopt(self, *args: Any) -> Generator[Epoch]:
        for epoch in super()._hyperopt(*args):
            time.sleep(0.15)
            yield epoch


def short(period: Timerange, *_: object) -> tuple[verdict.Window, ...]:
    a, b = period.start + 30 * DAY, period.start + 50 * DAY
    return (
        verdict.Window(Timerange(period.start, a), Timerange(a, b)),
        verdict.Window(Timerange(period.start + 20 * DAY, b), Timerange(b, period.end)),
    )


work.engine.default = lambda *_: Slow()
verdict.windows, verdict.CONFIGURATIONS = short, 12

if __name__ == "__main__":
    raise SystemExit(main())
