"""P2.2: the universe has delisted pairs, and their files come from the archive without ghosts."""

import json
from datetime import UTC, datetime, timedelta
from pathlib import Path

import polars as pl
import pytest
from test_audit import write_zip

from valain.data_guard import delisted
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


# Traded for 30 hours, delisted, launched again after 60 hours, and delisted for good after 80.
LIVES = (Period(START, at(29, 59)), Period(at(60), at(79, 59)))


@pytest.fixture
def vision(tmp_path: Path) -> Path:
    """Four days of XYZ in the archive's format, with flat candles while it is delisted."""
    root = tmp_path / "vision" / "futures/um"
    alive = [h for h in range(96) if h < 30 or 60 <= h < 80]
    for tf, minutes in (("1m", 1), ("5m", 5), ("1h", 60)):
        for day in range(4):
            rows = []
            for i in range(24 * 60 // minutes):
                t = T0 + (day * 24 * 60 + i * minutes) * M
                volume = minutes if (t - T0) // H in alive else 0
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
        assert not [t for t in time if 30 * 60 <= t < 60 * 60]
        found[path.name.split("-", 1)[1]] = len(time), max(t for t in time if t < 3600), time[-1]
    assert found == {  # rows, last minute of the first life, last minute of all
        "1m-futures.feather": (3000, 1799, 4799),
        "5m-futures.feather": (600, 1795, 4795),
        "1h-futures.feather": (50, 1740, 4740),
        "1h-mark.feather": (50, 1740, 4740),
        "1h-funding_rate.feather": (6, 1440, 4320),
    }
    assert [i for i in check_pair(futures, "XYZUSDT") if i.severity == "ERROR"] == []
    snapshot = freeze(tmp_path / "raw", ["XYZUSDT"], tmp_path / "snapshots")
    assert len(list((snapshot / "futures").iterdir())) == 5


def test_other_trading_times_than_listed_are_errors(tmp_path: Path, vision: Path) -> None:
    there = "2025-11-03 00:00 to 2025-11-04 05:59, 2025-11-05 12:00 to 2025-11-06 07:59, not as"
    for wrong in (
        (Period(START, at(79, 59)),),  # hides the first delisting
        (Period(at(1), LIVES[0].delisted), LIVES[1]),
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
    ("path", "keep", "match"),
    [
        ("daily/klines/XYZUSDT/5m/*-06.zip", 0, "candles 5m ends at 2025-11-05 23:55"),
        ("monthly/klines/XYZUSDT/1h/*.zip", 0, "candles 1h doesn't start by 2025-11-03 00:00"),
        ("monthly/fundingRate/XYZUSDT/*.zip", 3, "funding ends at 2025-11-03 16:00, not at 2025"),
        ("daily/markPriceKlines/XYZUSDT/1h/*.zip", 40, "mark price 1h doesn't start by 2025-11-05"),
    ],
)
def test_an_incomplete_archive_is_an_error(
    tmp_path: Path, vision: Path, path: str, keep: int, match: str
) -> None:
    (file,) = (vision / "futures/um").glob(path)
    if keep:  # only the first rows
        funding = "funding" in path
        rows = [
            f"{T0 + n * 8 * H},8,0.0001\n" if funding else f"{T0 + n * H},5,6,4,5,0,0,0,0,0,0,0\n"
            for n in range(keep)
        ]
        write_zip(file, "".join(rows))
    else:
        file.unlink()
    with pytest.raises(ValueError, match=match):
        make_files("XYZUSDT", LIVES, vision, tmp_path / "raw")
    assert not (tmp_path / "raw").exists()


def test_what_is_missing_in_the_holdout_period_is_a_warning(
    tmp_path: Path, vision: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(delisted, "HOLDOUT_START", at(70))  # as for AERGO's last month of funding
    (file,) = (vision / "futures/um").glob("monthly/fundingRate/XYZUSDT/*.zip")
    write_zip(file, "".join(f"{T0 + h * H},8,0.0001\n" for h in range(0, 65, 8)))
    assert make_files("XYZUSDT", LIVES, vision, tmp_path / "raw") == [
        "XYZUSDT: funding ends at 2025-11-05 16:00, not at 2025-11-06 07:59"
    ]


def test_a_broken_universe_file_is_an_error(tmp_path: Path) -> None:
    file = tmp_path / "universe.json"
    a, b, c = "2025-01-01 00:00", "2025-02-01 00:00", "2025-03-01 00:00"
    for symbol, rows in (
        ("XYZUSDT", [[b, a]]),
        ("XYZUSDT", [[a, None], [b, c]]),
        ("XYZUSDT", [[a, c], [b, None]]),
        ("XYZUSDT", []),
        ("XYZBUSD", [[a, b]]),
    ):
        file.write_text(json.dumps({symbol: rows}))
        with pytest.raises(ValueError, match=f"{symbol} is not a USDT pair with sensible dates"):
            universe(file)


def test_the_audit_says_when_it_compares_the_archive_with_itself() -> None:
    result = Result(
        "funding", "", [], True, pl.DataFrame({"time": [0], "f": [True], "v": [True], "d": [False]})
    )
    assert "agreement proves nothing" in report("SXPUSDT", [result])
    assert "agreement proves nothing" not in report("BTCUSDT", [result])


def test_the_command(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["--vision", str(tmp_path), "--raw", str(tmp_path / "raw")]) == 1
    assert "ERROR: SXPUSDT: no candles 1m" in capsys.readouterr().out
