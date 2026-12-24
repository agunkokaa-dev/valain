from datetime import UTC, datetime
from pathlib import Path

import polars as pl
import pytest
from futures_data import clean

from valain.data_guard import audit, delisted, funding, quality
from valain.data_guard.holdout import HOLDOUT_START, check_no_holdout, split_folder
from valain.data_guard.snapshot import freeze

M = 60_000
START = int(datetime(2026, 1, 1, tzinfo=UTC).timestamp() * 1000)
F = Path("futures") / "X_USDT_USDT-1m-futures.feather"


def write(path: Path, times: list[int | None]) -> pl.DataFrame:
    path.parent.mkdir(parents=True, exist_ok=True)
    df = pl.DataFrame({"date": times, "close": [float(i) for i in range(len(times))]})
    df = df.with_columns(pl.col("date").cast(pl.Datetime("ms", "UTC")))
    df.write_ipc(path)
    return df


def test_split_date_is_the_one_the_human_set() -> None:
    assert HOLDOUT_START == datetime(2026, 1, 1, tzinfo=UTC)  # D-011: change only with the human


def test_split_cuts_exactly_at_the_date_and_loses_nothing(tmp_path: Path) -> None:
    src, res, hold = (tmp_path / d for d in ("raw", "research", "holdout"))
    df = write(src / F, [START - 2 * M, START - M, START, START + M])
    split_folder(src, res, hold)
    a, b = pl.read_ipc(res / F), pl.read_ipc(hold / F)
    assert a["close"].to_list() == [0.0, 1.0]  # the last research candle opens at 23:59
    assert b["close"].to_list() == [2.0, 3.0]  # a row exactly at the date is holdout
    assert pl.concat([a, b]).equals(df) and a.schema == df.schema
    check_no_holdout(res)
    assert sorted(p.name for p in tmp_path.iterdir()) == ["holdout", "raw", "research"]


def test_check_finds_a_single_leaked_row(tmp_path: Path) -> None:
    write(tmp_path / "ok.feather", [START - M])
    check_no_holdout(tmp_path)
    write(tmp_path / "sub" / "leak.feather", [START - M, START])
    with pytest.raises(ValueError, match="leak.feather: 1 rows on or after 2026-01-01"):
        check_no_holdout(tmp_path)


def test_check_refuses_what_it_cannot_check(tmp_path: Path) -> None:
    write(tmp_path / "null" / "x.feather", [START - M, None])
    with pytest.raises(ValueError, match="without a date"):
        check_no_holdout(tmp_path / "null")
    (tmp_path / "json").mkdir()
    (tmp_path / "json" / "x.json").write_text("[]")
    with pytest.raises(ValueError, match="only .feather"):
        check_no_holdout(tmp_path / "json")
    write(tmp_path / "holdout" / "x.feather", [START])
    with pytest.raises(ValueError, match="refusing to read the holdout"):
        check_no_holdout(tmp_path / "holdout")


def test_split_never_overwrites_or_nests(tmp_path: Path) -> None:
    src = tmp_path / "raw"
    write(src / F, [START - M, START])
    (tmp_path / "old").mkdir()
    with pytest.raises(FileExistsError, match="never overwritten"):
        split_folder(src, tmp_path / "research", tmp_path / "old")
    with pytest.raises(ValueError, match="must not contain each other"):
        split_folder(src, tmp_path / "research", tmp_path / "research" / "holdout")
    with pytest.raises(ValueError, match="must not contain each other"):
        split_folder(src, tmp_path / "same", tmp_path / "same")


def test_freqtrade_never_mounts_the_holdout_or_any_real_data() -> None:
    """The container can only use a --datadir that is mounted, so this covers every one of them."""
    text = (Path(__file__).parents[2] / "freqtrade" / "docker-compose.yml").read_text("utf-8")
    services = text.split("\nservices:\n")[1].split("\n  download:\n")
    freqtrade, download = (
        {ln.strip()[2:].split(":")[0] for ln in s.splitlines() if ln.strip().startswith("- ")}
        for s in services
    )
    assert freqtrade == {
        "./config",
        "../build",
        "../build/results",
        "../tests/fixtures",
    }
    assert download == {"./config", "../data/raw"}


def test_no_data_tool_opens_the_holdout(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    raw, out = clean(tmp_path / "data" / "Holdout" / "abc" / "futures", "XYZ_USDT_USDT", 2), "out"
    for tool, args in (
        (quality, ["--data", str(raw)]),
        (funding, ["--data", str(raw)]),
        (audit, ["--freqtrade", str(raw), "--vision", str(tmp_path)]),
    ):
        with pytest.raises(ValueError, match="refusing to read the holdout"):
            tool.main([*args, "--out", str(tmp_path / out), "XYZUSDT"])
    with pytest.raises(ValueError, match="refusing to read the holdout"):
        freeze(raw.parent, ["XYZUSDT"], tmp_path / "snapshots")
    assert delisted.main(["--vision", str(tmp_path), "--raw", str(raw.parent)]) == 1
    assert "refusing to read the holdout" in capsys.readouterr().out
