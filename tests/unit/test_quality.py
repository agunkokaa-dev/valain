import math
import random
from collections.abc import Callable
from pathlib import Path

import polars as pl
import pytest

from valain.data_guard.quality import TRAILING, check_pair, main

M, H = 60_000, 3_600_000
DAYS = 3
P = "XYZ_USDT_USDT"
Frame = pl.DataFrame


def write(path: Path, df: Frame) -> None:
    df.with_columns(pl.col("date").cast(pl.Datetime("ms", "UTC"))).write_ipc(path)


def read(path: Path) -> Frame:
    return pl.read_ipc(path).with_columns(pl.col("date").cast(pl.Int64))


def aggregate(one: Frame, step: int) -> Frame:
    return (
        one.group_by((pl.col("date") // step * step).alias("date"), maintain_order=True)
        .agg(
            pl.col("open").first(),
            pl.col("high").max(),
            pl.col("low").min(),
            pl.col("close").last(),
            pl.col("volume").sum(),
        )
        .sort("date")
    )


def clean(tmp: Path) -> Path:
    """Three days of consistent 1m/5m/1h candles, 1h mark price and 8h funding."""
    rng = random.Random(7)
    rows, price = [], 100.0
    for i in range(DAYS * 1440):
        o, c = price, price * math.exp(rng.gauss(0, 0.001))
        hi, lo = max(o, c) * 1.0005, min(o, c) * 0.9995
        rows.append((i * M, o, hi, lo, c, float(rng.randint(1, 50))))
        price = c
    one = pl.DataFrame(
        rows, schema=["date", "open", "high", "low", "close", "volume"], orient="row"
    )
    write(tmp / f"{P}-1m-futures.feather", one)
    write(tmp / f"{P}-5m-futures.feather", aggregate(one, 5 * M))
    hour = aggregate(one, H)
    write(tmp / f"{P}-1h-futures.feather", hour)
    write(tmp / f"{P}-1h-mark.feather", hour.with_columns(volume=pl.lit(0.0)))
    funding = pl.DataFrame({"date": list(range(0, DAYS * 24 * H, 8 * H))}).with_columns(
        funding_rate=pl.lit(0.0001)
    )
    write(tmp / f"{P}-1h-funding_rate.feather", funding)
    return tmp


def corrupt(tmp: Path, kind: str, fn: Callable[[Frame], Frame]) -> None:
    path = tmp / f"{P}-{kind}.feather"
    write(path, fn(read(path)))


def checks(tmp: Path, severity: str) -> set[tuple[str, str]]:
    return {(i.dataset, i.check) for i in check_pair(tmp, "XYZUSDT") if i.severity == severity}


def test_clean_data_has_no_issues(tmp_path: Path) -> None:
    assert check_pair(clean(tmp_path), "XYZUSDT") == []


def _set(row: int, **values: float) -> Callable[[Frame], Frame]:
    def fn(df: Frame) -> Frame:
        idx = pl.int_range(pl.len())
        return df.with_columns(
            pl.when(idx == row).then(pl.lit(v)).otherwise(pl.col(k)).alias(k)
            for k, v in values.items()
        )

    return fn


CORRUPTIONS = [
    ("1m-futures", lambda d: pl.concat([d, d[100:101]]).sort("date"), "duplicate timestamp"),
    ("1m-futures", lambda d: pl.concat([d[1:2], d[:1], d[2:]]), "timestamps not sorted"),
    ("1m-futures", _set(10, date=10 * M + 30_000), "timestamp off the candle grid"),
    ("1m-futures", _set(10, volume=-1.0), "negative volume"),
    ("5m-futures", _set(3, high=1.0), "high below open/close or low above it"),
    ("1h-futures", _set(5, close=float("nan")), "missing or non-finite value"),
    ("1h-mark", _set(5, open=0.0, low=0.0), "price <= 0"),
]


@pytest.mark.parametrize(("kind", "fn", "check"), CORRUPTIONS)
def test_corrupted_file_fails(
    tmp_path: Path, kind: str, fn: Callable[[Frame], Frame], check: str
) -> None:
    corrupt(clean(tmp_path), kind, fn)
    dataset = {"futures": "candles " + kind[:2], "mark": "mark price 1h"}[kind.split("-")[1]]
    assert (dataset, check) in checks(tmp_path, "ERROR")


def test_missing_file_and_funding_before_mark_fail(tmp_path: Path) -> None:
    clean(tmp_path)
    (tmp_path / f"{P}-5m-futures.feather").unlink()
    corrupt(tmp_path, "1h-mark", lambda d: d.filter(pl.col("date") >= 9 * H))
    errors = checks(tmp_path, "ERROR")
    assert ("candles 5m", "no file") in errors
    assert ("funding", "event outside the mark-price data (Freqtrade drops it silently, §6)") in (
        errors
    )


def test_ghost_candles_after_delisting_fail(tmp_path: Path) -> None:
    clean(tmp_path)
    ghost = pl.col("date") >= (DAYS - 1) * 1440 * M  # last full day flat with zero volume
    corrupt(
        tmp_path,
        "1m-futures",
        lambda d: d.with_columns(
            pl.when(ghost).then(0.0).otherwise(pl.col("volume")).alias("volume")
        ),
    )
    issues = [i for i in check_pair(tmp_path, "XYZUSDT") if i.check == TRAILING]
    assert [(i.dataset, i.where) for i in issues] == [
        ("candles 1m", (((DAYS - 1) * 1440 * M, (DAYS * 1440 - 1) * M, 1440),))
    ]
    # the funding events of that day come after the last traded candle
    assert ("funding", "event after the last traded candle (ghost funding, §2.7)") in checks(
        tmp_path, "WARN"
    )


def test_warnings(tmp_path: Path) -> None:
    clean(tmp_path)
    corrupt(tmp_path, "1m-futures", lambda d: d.filter((pl.col("date") // M) % 2000 != 1500))
    corrupt(tmp_path, "1m-futures", _set(1000, volume=0.0))
    corrupt(tmp_path, "1m-futures", _set(2000, high=200.0))  # a wick spike
    corrupt(tmp_path, "1h-futures", _set(30, volume=1.0))
    corrupt(tmp_path, "1h-mark", lambda d: d.filter(pl.col("date") != 40 * H))
    corrupt(tmp_path, "1h-funding_rate", lambda d: d.filter(pl.col("date") != 32 * H))
    warns = checks(tmp_path, "WARN")
    assert warns >= {
        ("candles 1m", "gap (missing candles)"),
        ("candles 1m", "zero-volume candles"),
        ("candles 1m", "outlier move"),
        ("candles 1h", "differs from the aggregate of the 1m candles"),
        ("mark price 1h", "gap (missing candles)"),
        ("funding", "event in a mark-price gap (charged at the previous mark close)"),
        ("funding", "gap longer than both neighbouring gaps (missing event?)"),
    }
    assert checks(tmp_path, "ERROR") == set()


def test_main_fails_loudly_and_writes_a_report(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    data = tmp_path / "data"
    data.mkdir()
    clean(data)
    assert main(["--data", str(data), "--out", str(tmp_path / "out"), "XYZUSDT"]) == 0
    corrupt(data, "1m-futures", _set(10, volume=-1.0))
    assert main(["--data", str(data), "--out", str(tmp_path / "out"), "XYZUSDT"]) == 1
    assert "ERROR: quality check failed for XYZUSDT" in capsys.readouterr().out
    text = (tmp_path / "out" / "XYZUSDT.md").read_text(encoding="utf-8")
    assert text.startswith("# Quality XYZUSDT: FAIL (1 errors")
