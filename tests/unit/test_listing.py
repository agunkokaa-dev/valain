"""P2.8: the market list and margin table with the delisted pairs, from made-up data."""

import hashlib
import json
from pathlib import Path

import polars as pl
import pytest
from futures_data import clean

from valain.costs.liquidation import _tiers
from valain.data_guard.listing import TIERS, decimals, write_files
from valain.data_guard.snapshot import freeze

PAIRS = ["BTCUSDT", "SXPUSDT", "AERGOUSDT"]
FIXTURE = Path(__file__).parents[1] / "fixtures" / "binance_markets.json"


@pytest.mark.parametrize(
    ("values", "n"),
    [
        ([1.0, 250.0], 0),
        ([0.1, 1234.5], 1),
        ([0.3281, 12.0], 4),
        ([0.1 + 0.2, 0.7], 1),  # 0.30000000000000004
        ([123456789.3, 1.0], 1),
        ([0.00001234], 8),
        ([1 / 3], 9),
    ],
)
def test_decimals(values: list[float], n: int) -> None:
    assert decimals(pl.Series(values)) == n


@pytest.fixture(scope="module")
def snapshot(tmp_path_factory: pytest.TempPathFactory) -> Path:
    raw = tmp_path_factory.mktemp("raw")
    for pair in PAIRS:
        clean(raw / "futures", f"{pair.removesuffix('USDT')}_USDT_USDT", 2, 1_760_000_400_000)
    return freeze(raw, PAIRS, raw / "snapshots", made_up=True)


@pytest.fixture
def folder(tmp_path: Path) -> Path:
    (tmp_path / "binance-2026-01-01.json").write_text('{"symbols": []}')  # an older one
    (tmp_path / "binance-2026-02-01.json").write_bytes(FIXTURE.read_bytes())
    own = {"BTC/USDT:USDT": [], "AERGO/USDT:USDT": ["its own"]}
    (tmp_path / "margin-tiers.json").write_text(json.dumps(own))
    return tmp_path


def test_the_delisted_pairs_are_added_and_nothing_else_changes(
    snapshot: Path, folder: Path
) -> None:
    before = {p: p.read_bytes() for p in folder.iterdir()}
    new = write_files(snapshot, folder)
    assert [p.name for p in new] == [
        "binance-2026-02-01_with-delisted.json",
        "margin-tiers_with-delisted.json",
    ]
    assert {p: p.read_bytes() for p in before} == before
    # The server takes the last file of each kind.
    assert sorted(folder.glob("binance-*.json"))[-1] == new[0]
    assert sorted(folder.glob("margin-tiers*.json"))[-1] == new[1]

    old, markets = (json.loads(b.read_text("utf-8")) for b in (FIXTURE, new[0]))
    added = markets["symbols"][len(old["symbols"]) :]
    markets["symbols"] = markets["symbols"][: len(old["symbols"])]
    assert markets == old and [m["symbol"] for m in added] == ["SXPUSDT", "AERGOUSDT"]
    sxp = added[0]
    assert set(old["symbols"][0]) == set(sxp) and sxp["baseAsset"] == "SXP"
    size = {f["filterType"]: f for f in sxp["filters"]}
    # The made-up prices have three decimals, and the volumes are whole numbers.
    assert size["PRICE_FILTER"]["tickSize"] == "0.001" and sxp["pricePrecision"] == 3
    assert size["LOT_SIZE"]["stepSize"] == size["LOT_SIZE"]["minQty"] == "1"
    assert size["MIN_NOTIONAL"]["notional"] == "5"

    tiers = json.loads(new[1].read_text("utf-8"))
    assert tiers["AERGO/USDT:USDT"] == ["its own"] and tiers["BTC/USDT:USDT"] == []
    assert tiers["SXP/USDT:USDT"] == json.loads(TIERS.read_text("utf-8"))["tiers"]["SXP/USDT:USDT"]
    # Again, and with a newer market list, whose SXP is listed but no longer trades.
    assert write_files(snapshot, folder) == new
    old["symbols"].insert(0, {"symbol": "SXPUSDT", "status": "SETTLING"})
    (folder / "binance-2026-03-01.json").write_text(json.dumps(old))
    newer = json.loads(write_files(snapshot, folder)[0].read_text("utf-8"))["symbols"]
    assert [m["status"] for m in newer if m["symbol"] == "SXPUSDT"] == ["TRADING"]
    new[0].write_text("other")
    (folder / "binance-2026-03-01.json").unlink()
    with pytest.raises(ValueError, match="binance-2026-02-01_with-delisted.json exists already"):
        write_files(snapshot, folder)
    assert new[0].read_text() == "other" and not list(folder.glob("*.part"))


def test_a_full_disk_leaves_no_half_file(
    snapshot: Path, folder: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    write = Path.write_text

    def full(self: Path, text: str, *args: str, **kwargs: str) -> int:
        write(self, text[:100], *args, **kwargs)
        raise OSError("No space left on device")

    before = sorted(folder.glob("*.json"))
    with monkeypatch.context() as m, pytest.raises(OSError, match="No space"):
        m.setattr(Path, "write_text", full)
        write_files(snapshot, folder)
    assert sorted(folder.glob("*.json")) == before
    assert len(write_files(snapshot, folder)) == 2  # and it can go on afterwards


def test_nothing_is_written_when_something_is_wrong(snapshot: Path, folder: Path) -> None:
    here = sorted(folder.iterdir())
    raw = folder / "raw"
    clean(raw / "futures", "SXP_USDT_USDT", 2, 1_760_000_400_000)
    without = freeze(raw, ["SXPUSDT"], folder / "snapshots", made_up=True)
    with pytest.raises(ValueError, match="AERGOUSDT is not in"):
        write_files(without, folder)
    part = next((without / "futures").glob("*1m-futures.feather"))
    part.write_bytes(part.read_bytes() + b" ")
    with pytest.raises(ValueError, match="was changed after freezing"):
        write_files(without, folder)
    (folder / "margin-tiers.json").unlink()
    with pytest.raises(ValueError, match="make markets margin-tiers"):
        write_files(snapshot, folder)
    assert [p for p in sorted(folder.iterdir()) if p.suffix == ".json"] == [
        p for p in here if p.name != "margin-tiers.json"
    ]


def test_the_margin_table_is_one_that_joins_up() -> None:
    """Each tier starts where the last one ends, and its deduction follows from the rates."""
    doc = json.loads(TIERS.read_text("utf-8"))
    assert "freqtrade:2025.11@sha256:ea479552" in doc["source"]["image"]
    assert set(doc["tiers"]) == {"SXP/USDT:USDT", "AERGO/USDT:USDT"}
    for name, tiers in doc["tiers"].items():
        assert len(_tiers(doc["tiers"], name.partition("/")[0] + "USDT")) == len(tiers) >= 8
        floor = rate = less = 0.0
        for t in tiers:
            assert t["minNotional"] == floor and t["maintenanceMarginRate"] > rate
            less += floor * (t["maintenanceMarginRate"] - rate)
            assert float(t["info"]["cum"]) == pytest.approx(less, abs=0.01)
            floor, rate = t["maxNotional"], t["maintenanceMarginRate"]
    # As it was extracted. A change needs a new source.
    text = json.dumps(doc["tiers"], sort_keys=True)
    assert (
        hashlib.sha256(text.encode()).hexdigest()
        == "fdb31f275b64520021de691a8bb0e174157707eb86d090b80fea910ef3842bb2"
    )
