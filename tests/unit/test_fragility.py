"""P6.4: trades that would have ended another way at real prices, worked out by hand."""

from dataclasses import replace
from pathlib import Path

import pytest
from test_liquidation import LONG, D, H, snapshot

from valain.costs import fragility
from valain.costs.fragility import LIQUIDATED, LOSS, MISSED, STOPPED, Repriced, reprice, score
from valain.costs.impact import Impact
from valain.dsl.parser import parse
from valain.engine.base import Trade

# Every order gets a price that is 1% worse, so a long bought at 100 really paid 101: its stop is at
# 95.95 instead of 95, and its target at 106.16 (fees included) instead of 105.11. A short got 99:
# its stop is at 103.95 and its target at 93.96.
TEXT = """dsl 1
strategy level
timeframe 5m
long when close > open
short when close < open
stoploss 5%
take_profit 5%
max_hold 12h
leverage 10
"""
SIGNAL = replace(LONG, profit=50, exit_reason="exit_signal")  # from 02:00 to 09:00
TARGET = replace(SIGNAL, exit_reason="roi", close_price=105.1)
SHORT = replace(SIGNAL, is_short=True)


@pytest.fixture(autouse=True)
def one_percent(monkeypatch: pytest.MonkeyPatch) -> None:
    def impact(trades: list[Trade], _: object) -> tuple[Impact, ...]:
        return (Impact(0.01, 0.01, 20.0),) * len(trades)

    monkeypatch.setattr(fragility, "market_impact", impact)


@pytest.mark.parametrize(
    ("trade", "hour", "price", "change"),
    [
        (SIGNAL, 5, 96, ""),
        (SIGNAL, 5, 95.9, STOPPED),
        (SHORT, 5, 103.9, ""),
        (SHORT, 5, 104, STOPPED),
        (SIGNAL, 1, 95.9, ""),  # before it opened
        (SIGNAL, 2, 95.9, STOPPED),  # its first candle
        (SIGNAL, 9, 95.9, ""),  # it closed at the open of this candle
        (replace(SIGNAL, exit_reason="delisted"), 9, 95.9, STOPPED),  # settled at its close
        (replace(SIGNAL, exit_reason="delisted"), 10, 95.9, ""),
        (replace(SIGNAL, exit_reason="stop_loss", close_price=95), 5, 95.9, ""),  # the same loss
        (TARGET, 9, 106.1, MISSED),
        (TARGET, 9, 106.2, ""),
        (TARGET, 5, 95.9, STOPPED),
        (replace(TARGET, is_short=True, close_price=95), 9, 94, MISSED),
        (replace(TARGET, is_short=True, close_price=95), 9, 93.9, ""),
        # Freqtrade's "roi" after 12 hours is max_hold, at the open of the candle.
        (replace(TARGET, close_time=D + 14 * H), 14, 95.9, ""),
    ],
)
def test_another_exit(tmp_path: Path, trade: Trade, hour: int, price: float, change: str) -> None:
    data = snapshot(tmp_path, {}, {hour * H: price})
    assert reprice([trade], parse(TEXT), *data) == (Repriced(trade, trade.close_time, 30, change),)


def test_costs_turn_a_win_into_a_loss(tmp_path: Path) -> None:
    data = snapshot(tmp_path, {}, {}, rate=0.0001)  # at 08:00 a long pays 1 USDT, a short gets it
    wins = [replace(SIGNAL, profit=p, funding=-1) for p in (20.5, 20, -5)]
    assert [(r.profit, r.change) for r in reprice(wins, parse(TEXT), *data)] == [
        (pytest.approx(0.5), ""),
        (pytest.approx(0), LOSS),
        (pytest.approx(-25), ""),
    ]
    # Closed at 08:00 sharp, the short doesn't get the 1 USDT for certain (D-019).
    late = replace(SHORT, close_time=D + 8 * H, profit=20.5, funding=1)
    (r,) = reprice([late], parse(TEXT), *data)
    assert (r.profit, r.change) == (pytest.approx(-0.5), LOSS)


def test_the_liquidation_price_moves_too(tmp_path: Path) -> None:
    # Bought at 100, it is liquidated at 90.91 (test_liquidation.py); at 101, already at 91.82.
    (r,) = reprice([SIGNAL], parse(TEXT), *snapshot(tmp_path, {5: 91.5}, {}))
    assert (r.change, r.closed) == (LIQUIDATED, D + 5 * H)  # not at 09:00
    assert r.profit == pytest.approx(-1010 - 10_100 * 0.0005)  # the margin and the entry fee


def test_report_lists_the_flagged_trades() -> None:
    trades = [
        Repriced(SIGNAL, SIGNAL.close_time, 30, ""),
        Repriced(SHORT, SHORT.close_time, 30, STOPPED),
        Repriced(TARGET, D + 5 * H, -1234.5, LIQUIDATED),
        Repriced(SIGNAL, SIGNAL.close_time, 30, ""),
        Repriced(TARGET, TARGET.close_time, 30, STOPPED),
    ]
    assert score(trades) == 0.6
    text = fragility.report(trades)
    assert text.startswith("# Cost fragility: 60.0% (3 of 5 trades)\n")
    assert f"| {STOPPED} | 2 |\n| {LIQUIDATED} | 1 |\n" in text
    row = "| XYZUSDT | {} | 2025-12-01 02:00 | 2025-12-01 09:00 | 50.00 | {} | {} |"
    assert text.splitlines()[-3:] == [
        row.format("short", "30.00", STOPPED),
        row.format("long", "-1,234.50", LIQUIDATED),
        row.format("long", "30.00", STOPPED),
    ]
    with pytest.raises(ValueError, match="no trades"):
        score([])
