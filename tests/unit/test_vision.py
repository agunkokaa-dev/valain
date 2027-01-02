import hashlib
from pathlib import Path

import pytest

from valain.data_guard import vision

K = "data/futures/um/monthly/klines/BTCUSDT/1h/BTCUSDT-1h-"
D = "data/futures/um/daily/klines/BTCUSDT/1h/BTCUSDT-1h-"


def test_parse_listing() -> None:
    xml = "<IsTruncated>true</IsTruncated><Key>a.zip</Key><Key>a.zip.CHECKSUM</Key>"
    assert vision.parse_listing(xml) == (["a.zip", "a.zip.CHECKSUM"], True)
    assert vision.parse_listing("<IsTruncated>false</IsTruncated>") == ([], False)


def test_plan_keeps_all_monthly_and_daily_zips() -> None:
    # daily files of a month that also has a monthly file are kept: monthly files can be truncated
    monthly = [K + "2026-11.zip", K + "2026-11.zip.CHECKSUM", K + "2026-10.zip"]
    daily = [D + "2026-11-30.zip", D + "2026-12-01.zip", D + "2026-12-01.zip.CHECKSUM"]
    assert vision.plan(monthly, daily) == [
        D + "2026-11-30.zip",
        D + "2026-12-01.zip",
        K + "2026-10.zip",
        K + "2026-11.zip",
    ]


def test_no_file_from_2027_on_is_downloaded(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """D-036: those days are for forward tests only."""
    names = ("2025-01.zip", "2026-12.zip", "2027-01.zip", "2028-03.zip")
    days = ("2026-12-31.zip", "2027-01-01.zip")
    there = {"monthly": [K + n for n in names], "daily": [D + d for d in days]}
    monkeypatch.setattr(vision, "DATASETS", [("klines", "1h")])
    monkeypatch.setattr(vision, "list_keys", lambda prefix: there[prefix.split("/")[3]])
    asked: list[str] = []
    monkeypatch.setattr(vision, "download_one", lambda key, _: asked.append(key) or "new")
    assert vision.main(["--out", str(tmp_path), "--workers", "1", "BTCUSDT"]) == 0
    assert asked == [D + "2026-12-31.zip", K + "2025-01.zip", K + "2026-12.zip"]


def test_month_rejects_unknown_key() -> None:
    with pytest.raises(ValueError):
        vision.month("data/futures/um/monthly/klines/BTCUSDT/1h/readme.zip")


def test_parse_checksum() -> None:
    digest = "ab" * 32
    assert vision.parse_checksum(f"{digest}  x.zip\n", "x.zip") == digest
    with pytest.raises(ValueError):
        vision.parse_checksum(f"{digest}  other.zip", "x.zip")
    with pytest.raises(ValueError):
        vision.parse_checksum("not-a-hash  x.zip", "x.zip")


def _fake_fetch(files: dict[str, bytes]) -> object:
    return lambda url, tries=6: files[url]


def test_download_one_verifies_and_skips(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    key = K + "2026-10.zip"
    body = b"zip bytes"
    url = vision.FILE_URL + key
    good = f"{hashlib.sha256(body).hexdigest()}  BTCUSDT-1h-2026-10.zip".encode()
    monkeypatch.setattr(vision, "fetch", _fake_fetch({url: body, url + ".CHECKSUM": good}))

    assert vision.download_one(key, tmp_path) == "new"
    dest = tmp_path / key.removeprefix("data/")
    assert dest.read_bytes() == body
    assert vision.download_one(key, tmp_path) == "same"


def test_download_one_rejects_bad_hash(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    key = K + "2026-10.zip"
    url = vision.FILE_URL + key
    bad = f"{'0' * 64}  BTCUSDT-1h-2026-10.zip".encode()
    monkeypatch.setattr(vision, "fetch", _fake_fetch({url: b"tampered", url + ".CHECKSUM": bad}))

    with pytest.raises(RuntimeError, match="SHA-256 mismatch"):
        vision.download_one(key, tmp_path)
    assert not list(tmp_path.rglob("*.zip"))
