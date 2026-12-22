import zipfile
from pathlib import Path

import polars as pl
import pytest

from valain.data_guard.audit import Result, audit_dataset, gaps, read_zip, report, runs

M = 60_000
HEADER = "open_time,open,high,low,close,volume,close_time,quote_volume,count,tbv,tbqv,ignore\n"


def kline(t: int, close: float = 1.0, volume: float = 5.0) -> str:
    return f"{t},1,2,0.5,{close},{volume},{t + M - 1},0,0,0,0,0\n"


def write_zip(path: Path, text: str) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(path, "w") as zf:
        zf.writestr(path.with_suffix(".csv").name, text)
    return path


def write_ft(path: Path, times: list[int], closes: list[float]) -> None:
    n = len(times)
    pl.DataFrame(
        {
            "date": pl.Series(times).cast(pl.Datetime("ms", "UTC")),
            "open": [1.0] * n,
            "high": [2.0] * n,
            "low": [0.5] * n,
            "close": closes,
            "volume": [5.0] * n,
        }
    ).write_ipc(path)


def test_read_zip_with_and_without_header(tmp_path: Path) -> None:
    cols = ["open", "high", "low", "close", "volume"]
    a = read_zip(write_zip(tmp_path / "a.zip", HEADER + kline(0)), "klines", cols)
    b = read_zip(write_zip(tmp_path / "b.zip", kline(0)), "klines", cols)
    assert a.equals(b)
    assert a.row(0) == (0, 1.0, 2.0, 0.5, 1.0, 5.0)


def test_read_zip_rounds_funding_jitter_and_rejects_microseconds(tmp_path: Path) -> None:
    text = "calc_time,funding_interval_hours,last_funding_rate\n28800003,8,0.0001\n"
    f = read_zip(write_zip(tmp_path / "f.zip", text), "fundingRate", ["funding_rate"])
    assert f.rows() == [(28_800_000, 0.0001)]
    with pytest.raises(ValueError, match="milliseconds"):
        read_zip(write_zip(tmp_path / "us.zip", kline(10**15)), "klines", ["open"])


def test_runs_and_gaps() -> None:
    rows = pl.DataFrame({"time": [0, 1, 2, 3, 5], "f": [True, False, False, True, False]})
    assert runs(rows, ~pl.col("f")) == [(1, 2, 2), (5, 5, 1)]
    assert gaps(pl.Series([0, 1, 4, 5]), 1) == [(2, 3, 2)]


def test_audit_dataset_finds_every_kind_of_difference(tmp_path: Path) -> None:
    cols = ["open", "high", "low", "close", "volume"]
    ft = tmp_path / "X_USDT_USDT-1m-futures.feather"
    # Freqtrade: minutes 0-3 and 6; close differs at minute 1; minutes 4-5 missing in both.
    write_ft(ft, [0, M, 2 * M, 3 * M, 6 * M], [1.0, 9.0, 1.0, 1.0, 1.0])
    base = tmp_path / "vision/futures/um"
    # Vision: monthly is truncated after minute 2 and has a filler candle at minute 2 (daily wins);
    # daily has minutes 2-3, 6, and 7 (ghost candle).
    filler = kline(2 * M, close=7.0, volume=0)
    write_zip(base / "monthly/klines/XUSDT/1m/XUSDT-1m-1970-01.zip", kline(0) + kline(M) + filler)
    daily = kline(2 * M) + kline(3 * M) + kline(6 * M) + kline(7 * M, volume=0)
    write_zip(base / "daily/klines/XUSDT/1m/XUSDT-1m-1970-01-01.zip", HEADER + daily)

    r = audit_dataset(ft, tmp_path / "vision", "XUSDT", "candles 1m", "klines", "1m", cols)

    assert r.ft_file and r.conflicts == 1
    assert r.differ == {"open": 0, "high": 0, "low": 0, "close": 1, "volume": 0}
    assert r.examples["close"] == [(M, 9.0, 1.0)]
    assert runs(r.rows, pl.col("v") & ~pl.col("f")) == [(7 * M, 7 * M, 1)]
    assert runs(r.rows, pl.col("f") & ~pl.col("v")) == []
    assert runs(r.rows, pl.col("d")) == [(M, M, 1)]
    assert gaps(r.rows["time"], M) == [(4 * M, 5 * M, 2)]
    assert r.last_volume == {"f": 6 * M, "v": 6 * M}
    text = report("XUSDT", [r])
    assert "| candles 1m | 5 | 6 | 5 | 0 | 1 | 1 | 2 |" in text


def test_missing_freqtrade_file_is_reported(tmp_path: Path) -> None:
    base = tmp_path / "futures/um"
    write_zip(base / "monthly/klines/XUSDT/1h/XUSDT-1h-1970-01.zip", kline(0))
    r = audit_dataset(tmp_path / "none.feather", tmp_path, "XUSDT", "c", "klines", "1h", ["open"])
    assert isinstance(r, Result) and not r.ft_file
    assert "**no file**" in report("XUSDT", [r])
