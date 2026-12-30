import re
from datetime import UTC, date, datetime
from pathlib import Path

import polars as pl
import pytest
from futures_data import clean

from valain.data_guard import audit, delisted, funding, quality
from valain.data_guard.holdout import (
    HOLDOUT_END,
    HOLDOUT_START,
    check_no_holdout,
    split_folder,
)
from valain.data_guard.new_days import freeze_days
from valain.data_guard.snapshot import freeze

M = 60_000
START, END = (int(datetime(y, 1, 1, tzinfo=UTC).timestamp() * 1000) for y in (2026, 2027))
F = Path("futures") / "X_USDT_USDT-1m-futures.feather"


def write(path: Path, times: list[int | None]) -> pl.DataFrame:
    path.parent.mkdir(parents=True, exist_ok=True)
    df = pl.DataFrame({"date": times, "close": [float(i) for i in range(len(times))]})
    df = df.with_columns(pl.col("date").cast(pl.Datetime("ms", "UTC")))
    df.write_ipc(path)
    return df


def test_the_dates_are_those_the_human_set() -> None:
    """D-011 and D-036: change them only with the human."""
    assert HOLDOUT_START == datetime(2026, 1, 1, tzinfo=UTC)
    assert HOLDOUT_END == datetime(2027, 1, 1, tzinfo=UTC)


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


def test_days_from_2027_on_are_in_neither_half(tmp_path: Path) -> None:
    times = [START - M, START, END - M, END, END + M]
    write(tmp_path / "all" / F, times)
    write(tmp_path / "year" / F, times[:3])
    for raw in ("all", "year"):
        split_folder(tmp_path / raw, tmp_path / f"{raw}-r", tmp_path / f"{raw}-h")
    assert pl.read_ipc(tmp_path / "all-r" / F)["close"].to_list() == [0.0]
    assert pl.read_ipc(tmp_path / "all-h" / F)["close"].to_list() == [1.0, 2.0]
    for half in ("r", "h"):  # and they change no byte of either
        a, b = ((tmp_path / f"{raw}-{half}" / F).read_bytes() for raw in ("all", "year"))
        assert a == b


@pytest.mark.parametrize(
    ("time", "refused"), [(START - M, False), (START, True), (END - M, True), (END, False)]
)
def test_every_minute_of_2026_is_refused(tmp_path: Path, time: int, refused: bool) -> None:
    write(tmp_path / F, [time])
    if not refused:
        return check_no_holdout(tmp_path)
    with pytest.raises(
        ValueError, match="1 rows in the holdout period, from 2026-01-01 until 2027"
    ):
        check_no_holdout(tmp_path)


def test_days_from_before_and_after_the_holdout_are_never_together(tmp_path: Path) -> None:
    write(tmp_path / "one" / F, [START - M, END])
    write(tmp_path / "two" / "a.feather", [START - M])
    write(tmp_path / "two" / "b.feather", [END, END + M])
    write(tmp_path / "two" / "c.feather", [START - M])
    for folder, files in (("one", (F.name, F.name)), ("two", ("c.feather", "b.feather"))):
        why = "{} has days from before the holdout, and .*{} has days from 2027-01-01 on"
        with pytest.raises(ValueError, match=why.format(*files)):
            check_no_holdout(tmp_path / folder)
    write(tmp_path / "two" / "d.feather", [START])  # and with a day of 2026 as well
    with pytest.raises(ValueError, match="d.feather: 1 rows in the holdout period"):
        check_no_holdout(tmp_path / "two")


def test_check_finds_a_single_leaked_row(tmp_path: Path) -> None:
    write(tmp_path / "ok.feather", [START - M])
    check_no_holdout(tmp_path)
    write(tmp_path / "sub" / "leak.feather", [START - M, START])
    with pytest.raises(ValueError, match="leak.feather: 1 rows in the holdout period"):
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
    services = re.split("\n  (?:download|new-days):\n", text.split("\nservices:\n")[1])
    freqtrade, download, new_days = (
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
    assert new_days == {"./config"}  # and data/forward/<number>, from the adapter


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
    with pytest.raises(ValueError, match="refusing to read the holdout"):
        day = date(2027, 1, 1)
        freeze_days(raw.parent, ["XYZUSDT"], day, day, tmp_path / "snapshots")
    assert delisted.main(["--vision", str(tmp_path), "--raw", str(raw.parent)]) == 1
    assert "refusing to read the holdout" in capsys.readouterr().out
