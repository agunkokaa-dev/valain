"""Compare two sources of the same series (P1.4). Pure functions, no I/O.

Times are UTC epoch milliseconds, candle times are open times. Candle series are merged
as streams, so memory stays flat on years of 1m data.
"""

from collections.abc import Iterable, Iterator
from dataclasses import dataclass, field
from typing import NamedTuple

PRICE_REL_TOL = 1e-9
VOLUME_REL_TOL = 1e-6
RATE_ABS_TOL = 1e-12
EXAMPLES = 10
MINUTE_MS = 60_000
HOUR_MS = 3_600_000


class Candle(NamedTuple):
    ts: int
    open: float
    high: float
    low: float
    close: float
    volume: float


class Funding(NamedTuple):
    ts: int
    rate: float
    interval_hours: int | None = None


@dataclass
class Ranges:
    """Missing stretches: how many steps in total, and the first few (from, to) pairs."""

    missing: int = 0
    stretches: int = 0
    first: list[tuple[int, int]] = field(default_factory=list)
    last_end: int | None = None

    def add(self, start: int, end: int, step: int) -> None:
        """Add one missing timestamp range, merging it with the previous one if adjacent."""
        self.missing += (end - start) // step + 1
        adjacent = self.last_end is not None and self.last_end + step == start
        self.last_end = end
        if not adjacent:
            self.stretches += 1
            if len(self.first) < EXAMPLES:
                self.first.append((start, end))
        elif self.stretches == len(self.first):
            self.first[-1] = (self.first[-1][0], end)


@dataclass
class Series:
    """What one source holds on its own."""

    rows: int = 0
    first: int | None = None
    last: int | None = None
    out_of_order: int = 0
    before_listing: int = 0
    after_delisting: int = 0
    off_grid: int = 0
    zero_volume: int = 0
    trailing_zero_volume: int = 0
    gaps: Ranges = field(default_factory=Ranges)


@dataclass
class CandleReport:
    a: Series
    b: Series
    compared: int = 0
    mismatched: int = 0
    max_rel_diff: dict[str, float] = field(default_factory=dict)
    examples: list[tuple[int, str, float, float]] = field(default_factory=list)
    # Timestamps one source lacks while the other has them, between its first and last row.
    only_a: Ranges = field(default_factory=Ranges)
    only_b: Ranges = field(default_factory=Ranges)
    # Rows outside the other source's first..last span (different start or download date).
    a_beyond_b: int = 0
    b_beyond_a: int = 0


def _scan(
    rows: Iterable[Candle], series: Series, step: int, start: int, end: int | None, volume: bool
) -> Iterator[Candle]:
    """Record one source's own defects and yield its rows inside the trading window."""
    previous: int | None = None
    for row in rows:
        series.rows += 1
        if row.ts < start:
            series.before_listing += 1
            continue
        if end is not None and row.ts > end:
            series.after_delisting += 1
            continue
        if row.ts % step:
            series.off_grid += 1
        if previous is not None and row.ts <= previous:
            series.out_of_order += 1
            continue
        if previous is not None and row.ts - previous > step:
            series.gaps.add(previous + step, row.ts - step, step)
        previous = row.ts
        if series.first is None:
            series.first = row.ts
        series.last = row.ts
        if volume and row.volume == 0:
            series.zero_volume += 1
            series.trailing_zero_volume += 1
        else:
            series.trailing_zero_volume = 0
        yield row


def _rel_diff(x: float, y: float) -> float:
    scale = max(abs(x), abs(y))
    return abs(x - y) / scale if scale else 0.0


def _compare_row(x: Candle, y: Candle, report: CandleReport, volume: bool) -> None:
    report.compared += 1
    names = (
        ("open", "high", "low", "close", "volume") if volume else ("open", "high", "low", "close")
    )
    bad = False
    for name in names:
        left, right = getattr(x, name), getattr(y, name)
        diff = _rel_diff(left, right)
        # NaN compares false with everything, so test for "not within tolerance".
        if not diff <= (VOLUME_REL_TOL if name == "volume" else PRICE_REL_TOL):
            bad = True
            report.max_rel_diff[name] = max(report.max_rel_diff.get(name, 0.0), diff)
            if len(report.examples) < EXAMPLES:
                report.examples.append((x.ts, name, left, right))
    report.mismatched += bad


def compare_candles(
    a: Iterable[Candle],
    b: Iterable[Candle],
    *,
    step: int,
    listed: int,
    last_traded: int | None = None,
    volume: bool = True,
) -> CandleReport:
    """Merge two time-sorted candle streams and report gaps and mismatches."""
    start = listed - listed % step
    end = None if last_traded is None else last_traded - last_traded % step
    report = CandleReport(Series(), Series())
    left = _scan(a, report.a, step, start, end, volume)
    right = _scan(b, report.b, step, start, end, volume)
    x, y = next(left, None), next(right, None)
    seen_x = seen_y = False
    while x is not None or y is not None:
        if x is not None and y is not None and x.ts == y.ts:
            _compare_row(x, y, report, volume)
            seen_x = seen_y = True
            x, y = next(left, None), next(right, None)
        elif x is not None and (y is None or x.ts < y.ts):
            # Missing in b only if b has started and not yet ended.
            if y is not None and seen_y:
                report.only_a.add(x.ts, x.ts, step)
            else:
                report.a_beyond_b += 1
            seen_x = True
            x = next(left, None)
        else:
            assert y is not None
            if x is not None and seen_x:
                report.only_b.add(y.ts, y.ts, step)
            else:
                report.b_beyond_a += 1
            seen_y = True
            y = next(right, None)
    return report


@dataclass
class FundingSide:
    events: int = 0
    first: int | None = None
    last: int | None = None
    duplicates: int = 0
    before_listing: int = 0
    after_delisting: int = 0
    off_hour: int = 0
    # (from_ts, hours between events): one entry each time the spacing changes.
    spacing: list[tuple[int, float]] = field(default_factory=list)
    # (previous_ts, next_ts) wider than the stated interval. Archive data only.
    holes: list[tuple[int, int]] = field(default_factory=list)


@dataclass
class FundingReport:
    a: FundingSide
    b: FundingSide
    compared: int = 0
    only_a: list[int] = field(default_factory=list)
    only_b: list[int] = field(default_factory=list)
    rate_mismatches: list[tuple[int, float, float]] = field(default_factory=list)


def _funding_side(
    rows: Iterable[Funding], listed: int, last_traded: int | None
) -> tuple[FundingSide, dict[int, float]]:
    side = FundingSide()
    events: dict[int, Funding] = {}
    for row in rows:
        side.events += 1
        # Freqtrade floors funding timestamps to the minute, so compare at that grain.
        ts = row.ts - row.ts % MINUTE_MS
        if ts in events:
            side.duplicates += 1
        events[ts] = row._replace(ts=ts)

    inside: dict[int, float] = {}
    previous: Funding | None = None
    for ts in sorted(events):
        row = events[ts]
        if ts < listed:
            side.before_listing += 1
            continue
        if last_traded is not None and ts > last_traded:
            side.after_delisting += 1
            continue
        inside[ts] = row.rate
        side.off_hour += bool(ts % HOUR_MS)
        if side.first is None:
            side.first = ts
        side.last = ts
        if previous is not None:
            hours = (ts - previous.ts) / HOUR_MS
            if not side.spacing or side.spacing[-1][1] != hours:
                side.spacing.append((previous.ts, hours))
            stated = [i for i in (previous.interval_hours, row.interval_hours) if i]
            if stated and hours > max(stated):
                side.holes.append((previous.ts, ts))
        previous = row
    return side, inside


def compare_funding(
    a: Iterable[Funding],
    b: Iterable[Funding],
    *,
    listed: int,
    last_traded: int | None = None,
) -> FundingReport:
    """Compare two funding-event series. Differences count only where both have coverage."""
    side_a, events_a = _funding_side(a, listed, last_traded)
    side_b, events_b = _funding_side(b, listed, last_traded)
    report = FundingReport(side_a, side_b)
    if not events_a or not events_b:
        return report
    low = max(min(events_a), min(events_b))
    high = min(max(events_a), max(events_b))
    for ts in sorted(events_a.keys() | events_b.keys()):
        if ts in events_a and ts in events_b:
            report.compared += 1
            if not abs(events_a[ts] - events_b[ts]) <= RATE_ABS_TOL:
                report.rate_mismatches.append((ts, events_a[ts], events_b[ts]))
        elif low <= ts <= high:
            (report.only_a if ts in events_a else report.only_b).append(ts)
    return report
