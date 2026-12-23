"""P2.2: the universe has delisted pairs, and their files come from the archive without ghosts."""

import json
from datetime import UTC, datetime
from pathlib import Path

import polars as pl
import pytest
from test_audit import write_zip

from valain.data_guard.quality import check_pair
from valain.data_guard.snapshot import freeze
from valain.data_guard.universe import Pair, main, make_files, universe

M, H = 60_000, 3_600_000
START = datetime(2025, 11, 3, tzinfo=UTC)
T0 = int(START.timestamp() * 1000)
HOURS = 30  # traded; then ghost candles up to hour 72
ROOT = Path(__file__).resolve().parents[2]


def archive(root: Path) -> tuple[Pair, Path]:
    """Three days of XYZ in the archive's format. It traded for 30 hours, up to 05:59."""
    for tf, minutes in (("1m", 1), ("5m", 5), ("1h", 60)):
        for day in range(3):
            rows = []
            for i in range(24 * 60 // minutes):
                t = T0 + (day * 24 * 60 + i * minutes) * M
                volume = minutes if t < T0 + HOURS * H else 0
                rows.append(f"{t},5,6,4,5,{volume},{t + minutes * M - 1},0,0,0,0,0\n")
            name = f"XYZUSDT-{tf}-2025-11-0{day + 3}.zip"
            write_zip(root / f"futures/um/daily/klines/XYZUSDT/{tf}/{name}", "".join(rows))
    mark = "".join(f"{T0 + h * H},5,6,4,5,0,0,0,0,0,0,0\n" for h in range(72))
    write_zip(root / "futures/um/daily/markPriceKlines/XYZUSDT/1h/XYZUSDT-1h-2025-11-03.zip", mark)
    funding = "".join(f"{T0 + h * H + 3},8,0.0001\n" for h in range(0, 72, 8))
    path = root / "futures/um/monthly/fundingRate/XYZUSDT/XYZUSDT-fundingRate-2025-11.zip"
    write_zip(path, funding)
    return Pair(START, datetime(2025, 11, 4, 5, 59, tzinfo=UTC)), root


def test_the_universe_lists_active_and_delisted_pairs_with_dates() -> None:
    pairs = universe()
    assert [s for s, p in pairs.items() if p.delisted] == ["SXPUSDT", "AERGOUSDT"]
    assert [s for s, p in pairs.items() if not p.delisted] == ["BTCUSDT", "SOLUSDT", "WIFUSDT"]
    assert pairs["SXPUSDT"].delisted == datetime(2025, 12, 5, 9, 0, tzinfo=UTC)
    assert all(p.listed.tzinfo is UTC for p in pairs.values())
    # The same pairs as in the config of the raw download.
    config = json.loads((ROOT / "freqtrade/config/binance-futures.json").read_text("utf-8"))
    names = [s.removesuffix("USDT") + "/USDT:USDT" for s in pairs]
    assert config["exchange"]["pair_whitelist"] == names


def test_a_delisted_pair_can_be_frozen(tmp_path: Path) -> None:
    pair, vision = archive(tmp_path / "vision")
    make_files("XYZUSDT", pair, vision, tmp_path / "raw")
    futures = tmp_path / "raw" / "futures"
    ends = {}
    for path in futures.iterdir():
        df = pl.read_ipc(path)
        assert df.schema["date"] == pl.Datetime("ms", "UTC")
        ends[path.name.split("-", 1)[1]] = (df.height, df["date"].dt.epoch("ms").max())
    # Nothing after 05:59 on the second day, the last minute with a trade.
    assert ends == {
        "1m-futures.feather": (1800, T0 + 1799 * M),
        "5m-futures.feather": (360, T0 + 359 * 5 * M),
        "1h-futures.feather": (30, T0 + 29 * H),
        "1h-mark.feather": (30, T0 + 29 * H),
        "1h-funding_rate.feather": (4, T0 + 24 * H),
    }
    assert [i for i in check_pair(futures, "XYZUSDT") if i.severity == "ERROR"] == []
    snapshot = freeze(tmp_path / "raw", ["XYZUSDT"], tmp_path / "snapshots")
    assert len(list((snapshot / "futures").iterdir())) == 5


def test_wrong_dates_and_missing_data_are_errors(tmp_path: Path) -> None:
    pair, vision = archive(tmp_path / "vision")
    raw = tmp_path / "raw"
    for wrong in (Pair(START, START.replace(day=5)), Pair(START.replace(hour=1), pair.delisted)):
        with pytest.raises(ValueError, match="2025-11-03 00:00 to 2025-11-04 05:59, not as listed"):
            make_files("XYZUSDT", wrong, vision, raw)
    with pytest.raises(ValueError, match="no klines 1m in"):
        make_files("ABCUSDT", pair, vision, raw)
    with pytest.raises(ValueError, match="still trades"):
        make_files("XYZUSDT", Pair(START, None), vision, raw)
    assert not raw.exists()  # nothing half done


def test_a_broken_universe_file_is_an_error(tmp_path: Path) -> None:
    file = tmp_path / "universe.json"
    for symbol, end in (("XYZUSDT", "2024-01-01 00:00"), ("XYZBUSD", "2026-01-01 00:00")):
        file.write_text(json.dumps({symbol: {"listed": "2025-01-01 00:00", "delisted": end}}))
        with pytest.raises(ValueError, match=f"{symbol} is not a USDT pair with sensible dates"):
            universe(file)


def test_the_command(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert main([]) == 0
    assert capsys.readouterr().out.split() == list(universe())  # for the Makefile
    assert main(["--vision", str(tmp_path), "--raw", str(tmp_path / "raw")]) == 1
    assert "ERROR: SXPUSDT: no klines 1m" in capsys.readouterr().out
