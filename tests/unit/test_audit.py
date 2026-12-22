"""P1.4 audit on made-up data. No network, no Freqtrade, no exchange data."""

import zipfile
from datetime import UTC, datetime
from pathlib import Path

import pytest

from valain.data_guard import __main__ as cli
from valain.data_guard import archive
from valain.data_guard.audit import (
    HOUR_MS,
    Candle,
    Funding,
    compare_candles,
    compare_funding,
)


def candle(hour: int, close: float = 1.0, volume: float = 5.0) -> Candle:
    return Candle(hour * HOUR_MS, 1.0, 2.0, 0.5, close, volume)


def test_gap_and_mismatch_are_reported() -> None:
    a = [candle(0), candle(1), candle(4), candle(5, close=1.5)]
    b = [candle(h) for h in range(6)]
    report = compare_candles(a, b, step=HOUR_MS, listed=0)
    assert report.a.gaps.missing == 2
    assert report.only_b.first == [(2 * HOUR_MS, 3 * HOUR_MS)]
    assert report.only_b.missing == 2
    assert (report.compared, report.mismatched) == (4, 1)
    assert report.examples == [(5 * HOUR_MS, "close", 1.5, 1.0)]


def test_different_download_dates_are_not_gaps() -> None:
    a = [candle(h) for h in range(2, 8)]
    b = [candle(h) for h in range(0, 5)]
    report = compare_candles(a, b, step=HOUR_MS, listed=0)
    assert (report.only_a.missing, report.only_b.missing) == (0, 0)
    assert (report.a_beyond_b, report.b_beyond_a) == (3, 2)


def test_ghost_candles_after_delisting_are_not_compared() -> None:
    b = [candle(0), candle(1), candle(2, volume=0), candle(3, volume=0)]
    report = compare_candles([], b, step=HOUR_MS, listed=0, last_traded=1 * HOUR_MS)
    assert report.b.after_delisting == 2
    assert report.b.zero_volume == 0
    assert report.a.rows == 0
    assert report.b_beyond_a == 2


def test_nan_and_duplicates_do_not_pass() -> None:
    a = [candle(0, close=float("nan")), candle(0)]
    report = compare_candles(a, [candle(0)], step=HOUR_MS, listed=0)
    assert report.mismatched == 1
    assert report.a.out_of_order == 1


def test_funding_hole_interval_change_and_ghost() -> None:
    def event(hour: int, interval: int | None = None) -> Funding:
        return Funding(hour * HOUR_MS + (3 if interval else 0), 0.0001, interval)

    archived = [event(0, 8), event(8, 8), event(12, 4), event(20, 4), event(24, 4)]
    downloaded = [event(h) for h in (0, 8, 12, 20, 24, 40)]
    report = compare_funding(downloaded, archived, listed=0, last_traded=24 * HOUR_MS)
    assert report.compared == 5  # millisecond offsets do not matter
    assert report.b.holes == [(12 * HOUR_MS, 20 * HOUR_MS)]
    assert [hours for _, hours in report.a.spacing] == [8, 4, 8, 4]
    assert report.a.after_delisting == 1
    assert not report.only_a and not report.only_b


def _zip(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(path, "w") as out:
        out.writestr(path.stem + ".csv", text)


def test_archive_reader_skips_header_holdout_and_covered_days(tmp_path: Path) -> None:
    row = "3600000,1,2,0.5,1.5,7,0,0,0,0,0,0\n"
    klines = tmp_path / "klines"
    _zip(klines / "XUSDT-1h-1970-01.zip", "open_time,open,high,low,close,volume\n" + row)
    _zip(klines / "XUSDT-1h-1970-01-01.zip", row)
    _zip(tmp_path / "markPriceKlines" / "XUSDT-1h-1970-01.zip", row)
    _zip(tmp_path / "holdout" / "XUSDT-1h-1971-01.zip", row)
    files = archive.find_files(tmp_path, "XUSDT", "1h")
    assert files == [klines / "XUSDT-1h-1970-01.zip"]
    assert list(archive.read_candles(files)) == [Candle(3600000, 1, 2, 0.5, 1.5, 7)]
    assert len(archive.find_files(tmp_path, "XUSDT", "1h", mark=True)) == 1
    with pytest.raises(archive.ArchiveError):
        archive.find_files(tmp_path / "holdout", "XUSDT", "1h")


def test_bad_checksum_fails(tmp_path: Path) -> None:
    path = tmp_path / "XUSDT-1h-1970-01.zip"
    _zip(path, "3600000,1,2,0.5,1.5,7\n")
    path.with_name(path.name + ".CHECKSUM").write_text("0" * 64 + f"  {path.name}\n")
    with pytest.raises(archive.ArchiveError, match="checksum"):
        list(archive.read_candles([path]))


def test_pair_without_data_fails_loudly(tmp_path: Path) -> None:
    (tmp_path / "archive").mkdir()
    code = cli.main(
        ["--raw", str(tmp_path / "raw"), "--archive", str(tmp_path / "archive"),
         "--out", str(tmp_path / "reports"), "--pair", "SXP"]
    )  # fmt: skip
    assert code == 1
    report = (tmp_path / "reports" / "p1.4-audit-SXPUSDT.md").read_text()
    assert "MISSING DATA" in report


def test_long_stretch_after_many_gaps_counts_once() -> None:
    hours = list(range(0, 30, 2))  # 14 one-hour holes, more than are listed
    a = [candle(h) for h in hours] + [candle(40)]
    b = [candle(h) for h in range(41)]
    report = compare_candles(a, b, step=HOUR_MS, listed=0)
    assert report.only_b.missing == 25
    assert report.only_b.stretches == 15


def test_delisted_pair_with_a_cut_off_archive_is_flagged(tmp_path: Path) -> None:
    start = int(datetime(2020, 7, 21, tzinfo=UTC).timestamp() * 1000)
    row = f"{start},1,2,0.5,1.5,7\n"
    _zip(tmp_path / "archive" / "SXPUSDT-1h-2020-07.zip", row)
    cli.main(
        ["--raw", str(tmp_path / "raw"), "--archive", str(tmp_path / "archive"),
         "--out", str(tmp_path / "reports"), "--pair", "SXP"]
    )  # fmt: skip
    report = (tmp_path / "reports" / "p1.4-audit-SXPUSDT.md").read_text()
    assert "Candles 1h: archive ends early, 2020-07-21 00:00" in report
    assert "Candles 1h: archive starts late" not in report
