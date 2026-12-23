from datetime import UTC, datetime
from pathlib import Path

import polars as pl
import pytest

from valain.data_guard.funding import events, main, segments

H = 3_600_000


def series(hours: list[int]) -> pl.DataFrame:
    """Events at these hours, rate = 0.0001 x the hour (to follow rows)."""
    return pl.DataFrame({"time": [h * H for h in hours], "funding_rate": [h * 1e-4 for h in hours]})


def test_interval_changes_and_missing_event() -> None:
    # 8h, 8h, then 4h (change at 20), then 1h, with the 4h event at 32 missing
    hours = [0, 8, 16, 20, 24, 28, 36, 40, 41, 42, 43]
    ev = events(series(hours), last_trade=None)
    assert ev["interval_h"].to_list() == [8, 8, 8, 4, 4, 4, 4, 4, 1, 1, 1]
    assert ev["missing_before"].to_list() == [0, 0, 0, 0, 0, 0, 1, 0, 0, 0, 0]
    assert ev["rate"].to_list() == pytest.approx([h * 1e-4 for h in hours])
    assert segments(ev) == [(0, 16 * H, 8, 3), (20 * H, 40 * H, 4, 5), (41 * H, 43 * H, 1, 3)]


def test_a_pause_between_two_lives_has_no_missing_events() -> None:
    # AERGO: delisted on 2025-03-27 at 09:00, launched again on 2025-04-16 at 11:00.
    first = [int(datetime(2025, 3, 27, h, tzinfo=UTC).timestamp()) // 3600 for h in (0, 4, 8)]
    second = [int(datetime(2025, 4, 16, h, tzinfo=UTC).timestamp()) // 3600 for h in (13, 15, 17)]
    ev = events(series(first + second), None, "AERGOUSDT")
    assert ev["interval_h"].to_list() == [4, 4, 4, 2, 2, 2]
    assert ev["missing_before"].to_list() == [0] * 6
    with pytest.raises(ValueError, match="unexpected interval"):  # any other pair
        events(series(first + second), None, "XYZUSDT")


def test_ghost_events_dropped_and_jitter_floored() -> None:
    f = series([0, 8, 16, 24, 32]).with_columns(pl.col("time") + 3)  # a few ms of jitter
    ev = events(f, last_trade=16 * H + 59 * 60_000)
    assert ev["time"].to_list() == [0, 8 * H, 16 * H]


def test_unexpected_interval_fails() -> None:
    with pytest.raises(ValueError, match="unexpected interval.*3 h after"):
        events(series([0, 3, 6, 9]), last_trade=None)
    with pytest.raises(ValueError, match="at least two"):
        events(series([0]), last_trade=None)


def test_main_writes_table_and_report(tmp_path: Path) -> None:
    def write(name: str, df: pl.DataFrame) -> None:
        df.with_columns(pl.col("date").cast(pl.Datetime("ms", "UTC"))).write_ipc(tmp_path / name)

    f = series([0, 8, 16, 32, 40]).rename({"time": "date"})
    write("XYZ_USDT_USDT-1h-funding_rate.feather", f)
    write(
        "XYZ_USDT_USDT-1m-futures.feather",
        pl.DataFrame({"date": [0, 40 * H], "volume": [1.0, 1.0]}),
    )
    assert main(["--data", str(tmp_path), "--out", str(tmp_path / "out"), "XYZUSDT"]) == 0
    csv = (tmp_path / "out" / "XYZUSDT.csv").read_text().splitlines()
    assert csv[0] == "time,utc,rate,interval_h,missing_before"
    assert csv[4] == f"{32 * H},1970-01-02T08:00:00Z,0.0032,8,1"
    md = (tmp_path / "out" / "XYZUSDT.md").read_text(encoding="utf-8")
    assert "- Missing events: 1" in md and "| 1970-01-01 00:00 | 1970-01-02 16:00 | 8h | 5 |" in md
    assert main(["--data", str(tmp_path), "--out", str(tmp_path / "out"), "ABCUSDT"]) == 1

    split = int(datetime(2026, 1, 1, tzinfo=UTC).timestamp() * 1000) // H
    write(
        "NEW_USDT_USDT-1h-funding_rate.feather",
        series([split - 16, split - 8, split, split + 8]).rename({"time": "date"}),
    )
    write(
        "NEW_USDT_USDT-1m-futures.feather",
        pl.DataFrame({"date": [(split - 16) * H, (split + 8) * H], "volume": [1.0, 1.0]}),
    )
    assert main(["--data", str(tmp_path), "--out", str(tmp_path / "out"), "NEWUSDT"]) == 0
    rows = (tmp_path / "out" / "NEWUSDT.csv").read_text().splitlines()[1:]
    assert [row.split(",")[1][:10] for row in rows] == ["2025-12-31", "2025-12-31"]
