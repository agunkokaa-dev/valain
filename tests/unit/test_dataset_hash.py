import hashlib
import math
import shutil
from pathlib import Path

import polars as pl
import pytest

from valain.data_guard.dataset_hash import dataset_hash


def write(path: Path, close: float = 1.5) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    n = 5000
    df = pl.DataFrame({"date": range(n), "close": [1.0] * (n - 1) + [close], "volume": [2.0] * n})
    df.with_columns(pl.col("date").cast(pl.Datetime("ms", "UTC"))).write_ipc(path)


def test_hash_follows_the_written_rule(tmp_path: Path) -> None:
    """Locks the rule: this expected value is built by hand, not with the module's code."""
    (tmp_path / "futures").mkdir()
    (tmp_path / "futures" / "a.txt").write_bytes(b"abc")
    (tmp_path / "b.txt").write_bytes(b"")
    abc = "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad"  # FIPS 180 example
    nothing = "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"
    text = (
        f'{{"files":{{"b.txt":"{nothing}","futures/a.txt":"{abc}"}},"scheme":"valain-dataset-v1"}}'
    )
    assert dataset_hash(tmp_path) == hashlib.sha256(text.encode()).hexdigest()


def test_same_data_same_hash(tmp_path: Path) -> None:
    write(tmp_path / "one" / "futures" / "x.feather")
    write(tmp_path / "two" / "futures" / "x.feather")  # written again, elsewhere
    shutil.copytree(tmp_path / "one", tmp_path / "copy")
    assert len({dataset_hash(tmp_path / d) for d in ("one", "two", "copy")}) == 1


def test_any_change_gives_a_new_hash(tmp_path: Path) -> None:
    root, x = tmp_path / "d", tmp_path / "d" / "x.feather"
    write(x)
    seen = [dataset_hash(root)]
    write(x, close=math.nextafter(1.5, 2))  # one candle, the smallest possible change
    seen.append(dataset_hash(root))
    x.rename(root / "y.feather")
    seen.append(dataset_hash(root))
    (root / "extra.txt").write_bytes(b"")
    seen.append(dataset_hash(root))
    assert len(set(seen)) == 4


def test_refuses_holdout_links_and_empty_folders(tmp_path: Path) -> None:
    write(tmp_path / "data" / "holdout" / "x.feather")
    for root in (tmp_path / "data" / "holdout", tmp_path / "data"):
        with pytest.raises(ValueError, match="holdout"):
            dataset_hash(root)
    (tmp_path / "empty").mkdir()
    with pytest.raises(ValueError, match="no files"):
        dataset_hash(tmp_path / "empty")
    with pytest.raises(ValueError, match="not a folder"):
        dataset_hash(tmp_path / "missing")


def test_unreadable_folder_fails(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    write(tmp_path / "x.feather")

    def denied(path: object) -> None:
        raise PermissionError("denied")

    monkeypatch.setattr("os.scandir", denied)
    with pytest.raises(PermissionError):
        dataset_hash(tmp_path)


def test_refuses_symlinks(tmp_path: Path) -> None:
    write(tmp_path / "d" / "x.feather")
    try:
        (tmp_path / "d" / "link").symlink_to(tmp_path / "d" / "x.feather")
    except OSError:
        pytest.skip("this Windows account may not create symlinks; CI on Linux runs this test")
    with pytest.raises(ValueError, match="is a link"):
        dataset_hash(tmp_path / "d")
