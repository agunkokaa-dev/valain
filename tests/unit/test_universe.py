"""P2.2: the universe has delisted pairs, and their files come from the archive without ghosts."""

import json
import zipfile
from datetime import UTC, datetime, timedelta
from pathlib import Path

import polars as pl
import pytest
from test_audit import write_zip

from valain.data_guard import audit, delisted
from valain.data_guard.audit import Result, report
from valain.data_guard.delisted import main, make_files
from valain.data_guard.quality import check_pair
from valain.data_guard.snapshot import freeze
from valain.data_guard.universe import Period, universe

M, H = 60_000, 3_600_000
START = datetime(2025, 11, 3, tzinfo=UTC)
T0 = int(START.timestamp() * 1000)
ROOT = Path(__file__).resolve().parents[2]


def at(hours: int, minutes: int = 0) -> datetime:
    return START + timedelta(hours=hours, minutes=minutes)


# Listed at 02:15, delisted at 30:00 sharp, launched again at 60:00, delisted for good at 80:00.
LIVES = (Period(at(2, 15), at(30)), Period(at(60), at(80)))


@pytest.fixture
def vision(tmp_path: Path) -> Path:
    """Four days of XYZ in the archive's format, with flat candles while it is delisted."""
    root = tmp_path / "vision" / "futures/um"
    traded = {*range(135, 30 * 60 + 1), *range(60 * 60, 80 * 60 + 1)}  # minutes
    for tf, minutes in (("1m", 1), ("5m", 5), ("1h", 60)):
        for day in range(4):
            rows = []
            for first in range(day * 1440, (day + 1) * 1440, minutes):
                if first + minutes <= 135:
                    continue  # not listed yet
                volume = len(traded.intersection(range(first, first + minutes)))
                t = T0 + first * M
                rows.append(f"{t},5,6,4,5,{volume},{t + minutes * M - 1},0,0,0,0,0\n")
            # The first day comes from a monthly file, the others from daily ones.
            kind, date = ("monthly", "2025-11") if day == 0 else ("daily", f"2025-11-0{day + 3}")
            write_zip(
                root / kind / "klines/XYZUSDT" / tf / f"XYZUSDT-{tf}-{date}.zip", "".join(rows)
            )
    mark = "".join(f"{T0 + h * H},5,6,4,5,0,0,0,0,0,0,0\n" for h in range(96))
    write_zip(root / "daily/markPriceKlines/XYZUSDT/1h/XYZUSDT-1h-2025-11-03.zip", mark)
    funding = "".join(f"{T0 + h * H + 3},8,0.0001\n" for h in range(0, 96, 8))
    write_zip(root / "monthly/fundingRate/XYZUSDT/XYZUSDT-fundingRate-2025-11.zip", funding)
    return tmp_path / "vision"


def test_the_universe_lists_active_and_delisted_pairs_with_dates() -> None:
    assert {
        symbol: [
            f"{t:%Y-%m-%d %H:%M}" if t else None for p in lives for t in (p.listed, p.delisted)
        ]
        for symbol, lives in universe().items()
    } == {
        "BTCUSDT": ["2019-09-08 17:57", None],
        "SOLUSDT": ["2020-09-14 07:00", None],
        "WIFUSDT": ["2024-01-18 14:15", None],
        "SXPUSDT": ["2020-07-21 09:00", "2025-12-05 09:00"],
        "AERGOUSDT": [
            *("2024-09-10 12:15", "2025-03-27 09:00"),
            *("2025-04-16 11:00", "2026-07-23 23:59"),
        ],
    }
    # The same pairs as in the config of the raw download.
    config = json.loads((ROOT / "freqtrade/config/binance-futures.json").read_text("utf-8"))
    names = [s.removesuffix("USDT") + "/USDT:USDT" for s in universe()]
    assert config["exchange"]["pair_whitelist"] == names


def test_a_delisted_pair_can_be_frozen_without_ghosts(tmp_path: Path, vision: Path) -> None:
    assert make_files("XYZUSDT", LIVES, vision, tmp_path / "raw") == []
    futures = tmp_path / "raw" / "futures"
    found = {}
    for path in futures.iterdir():
        df = pl.read_ipc(path)
        assert df.schema["date"] == pl.Datetime("ms", "UTC") and df["date"].is_sorted()
        assert ("volume" in df.columns) is ("funding" not in path.name)
        time = ((df["date"].dt.epoch("ms") - T0) // M).to_list()
        assert not [t for t in time if 30 * 60 < t < 60 * 60]
        found[path.name.split("-", 1)[1]] = len(time), max(t for t in time if t < 3600), time[-1]
    assert found == {  # rows, last minute of the first life, last minute of all
        "1m-futures.feather": (1666 + 1201, 1800, 4800),
        "5m-futures.feather": (334 + 241, 1800, 4800),
        "1h-futures.feather": (29 + 21, 1800, 4800),
        "1h-mark.feather": (31 + 21, 1800, 4800),  # it starts before the listing
        "1h-funding_rate.feather": (4 + 3, 1440, 4800),
    }
    assert [i for i in check_pair(futures, "XYZUSDT") if i.severity == "ERROR"] == []
    snapshot = freeze(tmp_path / "raw", ["XYZUSDT"], tmp_path / "snapshots", made_up=True)
    assert len(list((snapshot / "futures").iterdir())) == 5


def test_other_trading_times_than_listed_are_errors(tmp_path: Path, vision: Path) -> None:
    there = "2025-11-03 02:15 to 2025-11-04 06:00, 2025-11-05 12:00 to 2025-11-06 08:00, not as"
    for wrong in (
        (Period(LIVES[0].listed, at(80)),),  # hides the first delisting
        (Period(START, LIVES[0].delisted), LIVES[1]),
        (LIVES[0], Period(at(60), at(90))),
    ):
        with pytest.raises(ValueError, match=there):
            make_files("XYZUSDT", wrong, vision, tmp_path / "raw")
    with pytest.raises(ValueError, match="no candles 1m in"):
        make_files("ABCUSDT", LIVES, vision, tmp_path / "raw")
    with pytest.raises(ValueError, match="still trades"):
        make_files("XYZUSDT", (Period(START, None),), vision, tmp_path / "raw")
    assert not (tmp_path / "raw").exists()  # nothing half done


@pytest.mark.parametrize(
    ("kind", "hours", "match"),
    [
        ("5m", (29, 31), "candles 5m has a hole from 2025-11-04 04:55 to 2025-11-04 06:05"),
        ("1h", (0, 3), "candles 1h has a hole from 2025-11-03 01:00 to 2025-11-03 03:00"),
        ("1h", (10, 11), "candles 1h has a hole from 2025-11-03 09:00 to 2025-11-03 11:00"),
        ("1h", (80, 81), "candles 1h has a hole from 2025-11-06 07:00 to 2025-11-06 09:00"),
        ("markPriceKlines", (60, 61), "mark price 1h has a hole from 2025-11-05 11:00"),
        ("markPriceKlines", (30, 31), "mark price 1h has a hole from 2025-11-04 05:00"),
        ("fundingRate", (16, 17), "funding has a hole from 2025-11-03 08:00 to 2025-11-04 00:00"),
        ("fundingRate", (24, 25), "funding has a hole from 2025-11-03 16:00 to 2025-11-04 06:00"),
        ("fundingRate", (64, 65), "funding has a hole from 2025-11-05 12:00 to 2025-11-06 00:00"),
    ],
)
def test_an_incomplete_archive_is_an_error(
    tmp_path: Path, vision: Path, kind: str, hours: tuple[int, int], match: str
) -> None:
    drop(vision, kind, *hours)
    with pytest.raises(ValueError, match=match):
        make_files("XYZUSDT", LIVES, vision, tmp_path / "raw")
    assert not (tmp_path / "raw").exists()


def drop(vision: Path, kind: str, start: int, end: int) -> None:
    """Remove the rows of these hours from one kind of file."""
    for file in (vision / "futures/um").rglob("*.zip"):
        if kind in file.parts:
            with zipfile.ZipFile(file) as zf:
                rows = zf.read(zf.namelist()[0]).decode().splitlines(keepends=True)
            hours = [(int(row.split(",")[0]) - T0) / H for row in rows]
            keep = [r for r, h in zip(rows, hours, strict=True) if not start <= round(h, 3) < end]
            write_zip(file, "".join(keep))


def test_a_hole_in_the_holdout_period_is_a_warning(
    tmp_path: Path, vision: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(delisted, "HOLDOUT_START", at(70))  # as for AERGO's last month of funding
    drop(vision, "fundingRate", 73, 96)
    assert make_files("XYZUSDT", LIVES, vision, tmp_path / "raw") == []
    drop(vision, "1h", 73, 75)
    assert make_files("XYZUSDT", LIVES, vision, tmp_path / "raw") == [
        f"XYZUSDT: {name} has a hole from 2025-11-06 00:00 to 2025-11-06 03:00"
        for name in ("candles 1h", "mark price 1h")
    ]


def test_a_day_without_a_trade_ends_a_period() -> None:
    # 1,439 minutes without a trade are a pause, 1,440 are a delisting, as in the quality check.
    assert delisted._lives([0, 1440 * M, 1441 * M]) == [(0, 1441 * M)]
    assert delisted._lives([0, M, 1442 * M]) == [(0, M), (1442 * M, 1442 * M)]
    assert delisted._lives([]) == []


def test_a_broken_universe_file_is_an_error(tmp_path: Path) -> None:
    file = tmp_path / "universe.json"
    a, b, c = "2025-01-01 00:00", "2025-02-01 00:00", "2025-03-01 00:00"
    for symbol, rows in (
        ("XYZUSDT", [[b, a]]),
        ("XYZUSDT", [[a, None], [b, c]]),
        ("XYZUSDT", [[a, c], [b, None]]),
        ("XYZUSDT", []),
        ("XYZUSDT", [[None, None]]),
        ("XYZUSDT", None),
        ("XYZUSDT", [["2025-01-01", None]]),
        ("XYZBUSD", [[a, b]]),
    ):
        file.write_text(json.dumps({symbol: rows}))
        with pytest.raises(ValueError, match=f"{symbol} is not a USDT pair with sensible dates"):
            universe(file)
    file.write_text(f'{{"XYZUSDT": [["{a}", null]], "XYZUSDT": [["{b}", null]]}}')
    with pytest.raises(ValueError, match="XYZUSDT is listed twice"):
        universe(file)
    file.write_text("{}")
    with pytest.raises(ValueError, match="has no pairs"):
        universe(file)


def test_the_audit_says_when_it_compares_the_archive_with_itself(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    result = Result(
        "funding", "", [], True, pl.DataFrame({"time": [0], "f": [True], "v": [True], "d": [False]})
    )
    assert "agreement proves nothing" in report("SXPUSDT", [result])
    assert "agreement proves nothing" not in report("BTCUSDT", [result])
    relaunched = {"XYZUSDT": (LIVES[0], Period(at(60), None))}  # trades again: a normal download
    monkeypatch.setattr(audit, "universe", lambda: relaunched)
    assert "agreement proves nothing" not in report("XYZUSDT", [result])


def test_the_command(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["--vision", str(tmp_path), "--raw", str(tmp_path / "raw")]) == 1
    assert "ERROR: SXPUSDT: no candles 1m" in capsys.readouterr().out
