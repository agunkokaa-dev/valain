"""P6.3: liquidation by mark price, against Binance's own example and hand calculations."""

import json
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from pathlib import Path

import polars as pl
import pytest
from futures_data import write

from valain.costs.liquidation import Liquidation, liquidation_price, liquidations
from valain.data_guard.dataset_hash import dataset_hash
from valain.engine.base import Config, Trade

D = datetime(2025, 12, 1, tzinfo=UTC)
H, M5 = timedelta(hours=1), timedelta(minutes=5)
# 100 coins at 100 USDT with 10x leverage: 1,000 USDT of margin. At 1% maintenance margin, a long is
# liquidated at (10,000 - 1,000) / (100 * 0.99) and a short at (10,000 + 1,000) / (100 * 1.01).
LONG_PRICE, SHORT_PRICE = 9000 / 99, 11000 / 101  # 90.91 and 108.91
LONG = Trade("XYZUSDT", False, D + 2 * H, D + 9 * H, 100, 101, 100, 10, 0.0005, 0.0005, 0, 0, "x")
SHORT = replace(LONG, is_short=True)
LOST = -(1000 + 10_000 * 0.0005)  # the margin and the entry fee


def test_binances_own_example() -> None:
    """From its help article b3c689c1f50a44cabb3a84e663b81d93. The account there has more positions,
    so what they leave of the balance takes the place of the isolated margin."""
    eth = 1_535_443.01 - 71_200.81144 - 56_354.57
    price = liquidation_price(1_456.84, 3_683.979, eth, False, [(0.10, 135_365)])
    assert price == pytest.approx(1_153.26, abs=0.005)
    btc = 1_535_443.01 - 356_512.508 - 448_192.89
    price = liquidation_price(32_481.98, 109.488, btc, False, [(0.025, 16_300)])
    assert price == pytest.approx(26_316.89, abs=0.005)


def test_bigger_positions_need_more_margin() -> None:
    tiers = [(0.01, 0.0), (0.02, 100.0)]  # from 10,000 USDT on: 1% of the first 10,000, then 2%
    assert liquidation_price(100, 50, 500, False, tiers) == pytest.approx(4500 / 49.5)  # tier 1
    # 20,000 USDT with 2,000 of margin. At this price they are worth 18,265 and need 2% - 100.
    price = liquidation_price(100, 200, 2000, False, tiers)
    assert price == pytest.approx((20_000 - 2000 - 100) / (200 * 0.98))
    assert 2000 + 200 * (price - 100) == pytest.approx(0.02 * 200 * price - 100)
    price = liquidation_price(100, 200, 2000, True, tiers)
    assert 2000 + 200 * (100 - price) == pytest.approx(0.02 * 200 * price - 100)


def snapshot(
    folder: Path, mark: dict[int, float], traded: dict[timedelta, float], rate: float = 0.0
) -> tuple[Config, Path]:
    """Prices stand still at 100, except for the given extremes: mark by hour, traded by time."""

    def candles(step: timedelta, extremes: dict[timedelta, float]) -> pl.DataFrame:
        times = [i * step for i in range(24 * H // step)]
        at = [extremes.get(t, 100.0) for t in times]
        return pl.DataFrame(
            {
                "date": [int((D + t).timestamp() * 1000) for t in times],
                "open": [100.0] * len(times),
                "high": [max(100.0, x) for x in at],
                "low": [min(100.0, x) for x in at],
                "close": [100.0] * len(times),
                "volume": [1.0] * len(times),
            }
        )

    futures = folder / "new" / "futures"
    futures.mkdir(parents=True)
    hourly = candles(H, {h * H: x for h, x in mark.items()})
    funding = hourly.filter(pl.arange(0, 24) % 8 == 0)
    files = {
        "1m-futures": hourly,  # only its last time matters here
        "5m-futures": candles(M5, traded),
        "1h-mark": hourly,
        "1h-funding_rate": funding.select("date", funding_rate=pl.lit(rate)),
    }
    for kind, df in files.items():
        write(futures / f"XYZ_USDT_USDT-{kind}.feather", df)
    snap = (folder / "new").rename(folder / dataset_hash(folder / "new"))
    tiers = folder / "tiers.json"
    tier = {"maintenanceMarginRate": 0.01, "info": {"cum": "0"}}
    tiers.write_text(json.dumps({"XYZ/USDT:USDT": [tier]}), encoding="utf-8")
    return Config(snap, ("XYZUSDT",), "5m", 1, 1000.0, 10_000.0), tiers


def test_the_mark_price_decides(tmp_path: Path) -> None:
    # The mark price reaches both levels in hour 5; the traded price stays at 100.
    data = snapshot(tmp_path / "hit", {5: 90.9}, {})
    assert liquidations([LONG, SHORT], *data) == (
        Liquidation(D + 5 * H, pytest.approx(LONG_PRICE), pytest.approx(LOST)),
        None,
    )
    data = snapshot(tmp_path / "short", {5: 109, 6: 120}, {})
    assert liquidations([LONG, SHORT], *data) == (
        None,
        Liquidation(D + 5 * H, pytest.approx(SHORT_PRICE), pytest.approx(LOST)),
    )
    # A spike in the traded price alone liquidates nobody, and neither does a mark price just short.
    data = snapshot(tmp_path / "miss", {5: 90.92}, {5 * H: 50})
    assert liquidations([LONG], *data) == (None,)


def test_a_settled_trade_was_open_until_the_end_of_its_candle(tmp_path: Path) -> None:
    settled = replace(LONG, exit_reason="delisted")  # in the candle from 09:00 to 09:05
    last = {9 * H: 80.0}
    data = snapshot(tmp_path / "hit", {9: 80}, last)
    assert liquidations([LONG, settled], *data) == (
        None,
        Liquidation(LONG.close_time, pytest.approx(LONG_PRICE), pytest.approx(LOST)),
    )
    data = snapshot(tmp_path / "later", {9: 80}, {9 * H + M5: 80})
    assert liquidations([settled], *data) == (None,)


def test_hours_that_are_only_partly_in_the_trade(tmp_path: Path) -> None:
    # Open from 02:30 to 09:00. The mark price of hour 2 got there: before 02:30 or after?
    trade = replace(LONG, open_time=D + 2.5 * H)
    before = snapshot(tmp_path / "before", {2: 80}, {2 * H + 5 * M5: 80})
    assert liquidations([trade], *before) == (None,)
    after = snapshot(tmp_path / "after", {2: 80}, {2 * H + 6 * M5: 80})
    (found,) = liquidations([trade], *after)
    assert found is not None and found.time == trade.open_time
    # The same for the hour it closes in: a stop at 95 came first, one at 85 came too late.
    data = snapshot(tmp_path / "close", {9: 80}, {9 * H: 80})
    assert liquidations([replace(LONG, close_price=95)], *data) == (None,)
    (found,) = liquidations([replace(LONG, close_price=85)], *data)
    assert found is not None and found.time == D + 9 * H

    # An earlier spike in the traded price says nothing about the last hour.
    data = snapshot(tmp_path / "spike", {9: 80}, {5 * H: 80})
    assert liquidations([LONG], *data) == (None,)


def test_funding_uses_up_the_margin(tmp_path: Path) -> None:
    # At 08:00 the long pays 1% of 10,000 USDT, so 900 USDT are left: (10,000 - 900) / 99 = 91.92.
    data = snapshot(tmp_path, {5: 91.5}, {}, rate=0.01)
    (found,) = liquidations([replace(LONG, funding=-100)], *data)
    assert found is not None and found.price == pytest.approx(9100 / 99)
    assert found.profit == pytest.approx(LOST)  # the funding is part of the lost margin
    # What a short receives doesn't protect it.
    data = snapshot(tmp_path / "short", {5: 109}, {}, rate=0.01)
    (found,) = liquidations([replace(SHORT, funding=100)], *data)
    assert found is not None and found.price == pytest.approx(SHORT_PRICE)


def test_the_engines_own_liquidations_count(tmp_path: Path) -> None:
    data = snapshot(tmp_path, {}, {})
    trade = replace(LONG, exit_reason="liquidation", close_price=91.4)
    assert liquidations([trade], *data) == (
        Liquidation(trade.close_time, pytest.approx(LONG_PRICE), pytest.approx(LOST)),
    )


def test_missing_data_is_an_error(tmp_path: Path) -> None:
    config, tiers = snapshot(tmp_path, {}, {})
    tiers.write_text("{}", encoding="utf-8")
    with pytest.raises(ValueError, match="XYZUSDT has no maintenance margin"):
        liquidations([LONG], config, tiers)
    config, tiers = snapshot(tmp_path / "gap", {}, {})
    path = config.snapshot / "futures" / "XYZ_USDT_USDT-1h-mark.feather"
    pl.read_ipc(path.read_bytes()).filter(pl.arange(0, 24) != 5).write_ipc(path)
    snap = config.snapshot.rename(tmp_path / "gap" / dataset_hash(config.snapshot))
    with pytest.raises(ValueError, match="hours without a mark price"):
        liquidations([LONG], replace(config, snapshot=snap), tiers)
