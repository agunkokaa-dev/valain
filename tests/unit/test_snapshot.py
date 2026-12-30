import json
from datetime import UTC, datetime
from pathlib import Path

import polars as pl
import pytest
from futures_data import H, clean, read, write

from valain.data_guard import snapshot as module
from valain.data_guard.dataset_hash import dataset_hash
from valain.data_guard.snapshot import freeze, main, verify_snapshot
from valain.engine.base import is_real

START = int(datetime(2026, 1, 1, tzinfo=UTC).timestamp() * 1000)
FIRST = START - 48 * H
P = "XYZ_USDT_USDT"


@pytest.fixture
def raw(tmp_path: Path) -> Path:
    """Three days up to 2026-01-02; the mark price starts 9 hours late, like BTC's."""
    futures = clean(tmp_path / "raw" / "futures", P, days=3, start=FIRST)
    mark = futures / f"{P}-1h-mark.feather"
    write(mark, read(mark).filter(pl.col("date") >= FIRST + 9 * H))
    return tmp_path / "raw"


def test_freeze_trims_splits_and_names_the_folder_by_its_hash(tmp_path: Path, raw: Path) -> None:
    snap = freeze(raw, ["XYZUSDT"], tmp_path / "snapshots")
    assert snap.name == dataset_hash(snap)
    verify_snapshot(snap)
    for f in (snap / "futures").iterdir():
        d = read(f)["date"]
        assert d.min() == (FIRST + 16 * H if "funding" in f.name else FIRST + 9 * H), f.name
        assert START - 8 * H <= d.max() < START, f.name  # type: ignore[operator]
    doc = json.loads((tmp_path / "snapshots" / f"{snap.name}.json").read_text())
    assert doc["pairs"] == {"XYZUSDT": "2025-12-30 09:00"}
    assert doc["holdout_start"] == "2026-01-01 00:00"
    # nothing else is left behind, and no holdout is written unless asked for
    assert {p.name for p in tmp_path.iterdir()} == {"raw", "snapshots"}
    assert len(list((tmp_path / "snapshots").iterdir())) == 2


def test_the_record_is_written_letter_by_letter(tmp_path: Path, raw: Path) -> None:
    """The forward tests share this code (L.8), and must not change what is written here."""
    path = raw / "futures" / f"{P}-5m-futures.feather"
    write(path, read(path).filter(pl.col("date") != FIRST + 20 * H))
    for made_up, more in ((False, ""), (True, ',\n  "made_up": true')):
        snap = freeze(
            raw, ["XYZUSDT"], tmp_path / str(made_up), tmp_path / f"cut{made_up}", made_up
        )
        late = dataset_hash(tmp_path / f"cut{made_up}" / snap.name)
        assert snap.with_name(f"{snap.name}.json").read_bytes().decode() == (
            f'{{\n  "snapshot": "{snap.name}",\n  "holdout": "{late}",\n'
            '  "holdout_start": "2026-01-01 00:00",\n  "hash_scheme": "valain-dataset-v1",\n'
            '  "pairs": {\n    "XYZUSDT": "2025-12-30 09:00"\n  },\n'
            '  "warnings": {\n    "XYZUSDT": [\n      {\n        "dataset": "candles 5m",\n'
            '        "check": "gap (missing candles)",\n        "rows": 1\n      }\n    ]\n  }'
            f"{more}\n}}\n"
        )


def test_an_interrupted_freeze_can_be_repeated(
    tmp_path: Path, raw: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    folder = tmp_path / "snapshots"

    def stop(*_: object, **__: object) -> None:
        raise OSError("No space left on device")

    real, seen = dataset_hash, []

    def stop_after_the_copy(path: Path) -> str | None:
        seen.append(path)
        return stop() if len(seen) == 3 else real(path)

    for place, name, broken in (
        (module, "dataset_hash", stop_after_the_copy),
        (Path, "rename", stop),
        (Path, "write_text", stop),
    ):
        with monkeypatch.context() as patch:
            patch.setattr(place, name, broken)
            with pytest.raises(OSError, match="No space left"):
                freeze(raw, ["XYZUSDT"], folder)
        assert not list(folder.glob("*.json"))  # it doesn't look finished
    snap = freeze(raw, ["XYZUSDT"], folder)
    assert sorted(p.name for p in folder.iterdir()) == [snap.name, f"{snap.name}.json"]


def test_only_made_up_data_says_so(tmp_path: Path, raw: Path) -> None:
    for name, made_up in (("real", False), ("made-up", True)):
        snap = freeze(raw, ["XYZUSDT"], tmp_path / name, made_up=made_up)
        doc = json.loads(snap.with_name(f"{snap.name}.json").read_text("utf-8"))
        assert doc.get("made_up") is (True if made_up else None)
        assert is_real(snap) is not made_up
    snap.with_name(f"{snap.name}.json").unlink()
    assert is_real(snap)  # in doubt it counts
    # Real data can't hide behind a folder that was frozen as made up.
    snap = freeze(raw, ["XYZUSDT"], tmp_path / "both", made_up=True)
    with pytest.raises(ValueError, match="exists already, but not with made_up=False"):
        freeze(raw, ["XYZUSDT"], tmp_path / "both")
    assert freeze(raw, ["XYZUSDT"], tmp_path / "both", made_up=True) == snap


def test_holdout_cut_matches_the_hash_recorded_at_the_freeze(tmp_path: Path, raw: Path) -> None:
    snap = freeze(raw, ["XYZUSDT"], tmp_path / "snapshots")
    again = freeze(raw, ["XYZUSDT"], tmp_path / "snapshots", cut_holdout=tmp_path / "vault")
    assert again == snap
    doc = json.loads((tmp_path / "snapshots" / f"{snap.name}.json").read_text())
    assert dataset_hash(tmp_path / "vault" / snap.name) == doc["holdout"]
    with pytest.raises(FileExistsError):
        freeze(raw, ["XYZUSDT"], tmp_path / "snapshots", cut_holdout=tmp_path / "vault")


def test_days_from_2027_on_in_the_download_change_nothing(tmp_path: Path, raw: Path) -> None:
    snap = freeze(raw, ["XYZUSDT"], tmp_path / "snapshots")
    record = snap.with_name(f"{snap.name}.json")
    before = record.read_bytes()
    record.unlink()  # so that it is written again
    later = clean(tmp_path / "later", P, days=2, start=START + 365 * 24 * H)
    for file in later.iterdir():
        path = raw / "futures" / file.name
        write(path, pl.concat([read(path), read(file)]))
    assert freeze(raw, ["XYZUSDT"], tmp_path / "snapshots") == snap
    assert record.read_bytes() == before  # with the hash of the holdout in it


def test_raw_data_changed_after_the_freeze_is_refused(tmp_path: Path, raw: Path) -> None:
    freeze(raw, ["XYZUSDT"], tmp_path / "snapshots")
    path = raw / "futures" / f"{P}-1m-futures.feather"
    write(path, read(path)[:-1])  # one candle fewer, in the holdout period
    with pytest.raises(ValueError, match="different holdout period"):
        freeze(raw, ["XYZUSDT"], tmp_path / "snapshots", cut_holdout=tmp_path / "vault")
    assert not (tmp_path / "vault").exists()


def test_changed_snapshot_is_detected(tmp_path: Path, raw: Path) -> None:
    snap = freeze(raw, ["XYZUSDT"], tmp_path / "snapshots")
    path = snap / "futures" / f"{P}-1h-mark.feather"
    write(path, read(path)[:-1])
    with pytest.raises(ValueError, match="changed after freezing"):
        verify_snapshot(snap)


def test_bad_or_missing_data_freezes_nothing(
    tmp_path: Path, raw: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    args = ["--raw", str(raw), "--snapshots", str(tmp_path / "snapshots")]
    assert main([*args, "XYZUSDT", "ABCUSDT"]) == 1
    assert "ABCUSDT: no data" in capsys.readouterr().out
    path = raw / "futures" / f"{P}-5m-futures.feather"
    d = read(path)
    write(path, pl.concat([d, d[200:201]]).sort("date"))
    assert main([*args, "XYZUSDT"]) == 1
    assert "XYZUSDT: candles 5m: duplicate timestamp" in capsys.readouterr().out
    assert not (tmp_path / "snapshots").exists()
