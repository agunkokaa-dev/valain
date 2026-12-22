"""P1.5: how the pinned Freqtrade charges funding when the interval changes (8h → 4h → 1h → 8h).

Synthetic data only (Rule D5), so the run is dev-only (Rule I2). Every funding event has a rate
that shows whether it was charged. BTC has a missing mark candle at a funding event; ETH's mark
data starts after the trade opens (like BTC's real Freqtrade download, data-guard.md §3.3).
Needs Docker and network (Gate's market list and leverage tiers, as for ft-smoke).
Run: make test-integration
"""

import json
import shutil
import subprocess
import zipfile
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest

ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / "build" / "p15"  # mounted read-only at /ft/build/p15
RESULTS = ROOT / "build" / "results" / "p15"  # mounted writable at /ft/results/p15
H = timedelta(hours=1)
DAY = timedelta(days=1)
T0 = datetime(2026, 1, 1, tzinfo=UTC)  # the trade opens here (FundingHoldStrategy)
T1 = datetime(2026, 1, 5, tzinfo=UTC)  # and closes here
START, END = T0 - 10 * H, T1 + 2 * H
PRICE, MARK = 100.0, 101.0  # mark differs from the last price, to show which one is used
NO_MARK = T0 + 3 * DAY + 8 * H  # BTC: a funding event whose mark candle is missing
BEFORE_GAP = 102.0  # BTC: close of the mark candle before NO_MARK
MARK_LATE = T0 + 12 * H  # ETH: first mark candle


def ms(t: datetime) -> int:
    return int(t.timestamp() * 1000)


def schedule() -> list[tuple[datetime, float]]:
    """Funding events as (time, rate)."""
    ev = [(T0 - 8 * H, 0.1)]  # before the trade
    ev += [(T0, 0.001)]  # exactly at the open
    ev += [(T0 + h * H, 0.0001) for h in (8, 16)]  # day 1: every 8h
    ev += [(T0 + DAY + h * H, 0.0002) for h in range(0, 24, 4)]  # day 2: every 4h
    ev += [(T0 + 2 * DAY + h * H, 0.0003) for h in range(24)]  # day 3: every 1h
    ev += [(T0 + 3 * DAY + h * H, 0.0004) for h in (0, 16)]  # day 4: every 8h ...
    ev += [(NO_MARK, 0.05)]  # ... and 08:00 without a mark candle
    ev += [(T1, 0.002)]  # exactly at the close
    return sorted(ev)


def candles(step: timedelta, price: float, start: datetime = START) -> list[list[float]]:
    rows, t = [], start
    while t <= END:
        rows.append([ms(t), price, price, price, price, 10.0])
        t += step
    return rows


def write_fixture() -> None:
    shutil.rmtree(DATA, ignore_errors=True)
    futures = DATA / "futures"
    futures.mkdir(parents=True)
    btc_mark = [r for r in candles(H, MARK) if r[0] != ms(NO_MARK)]
    btc_mark[[r[0] for r in btc_mark].index(ms(NO_MARK - H))][4] = BEFORE_GAP
    marks = {"BTC": btc_mark, "ETH": candles(H, MARK, start=MARK_LATE)}
    for base, mark in marks.items():
        files = {
            "5m-futures": candles(timedelta(minutes=5), PRICE),
            "1h-mark": mark,
            "1h-funding_rate": [[ms(t), r] for t, r in schedule()],
        }
        for kind, rows in files.items():
            (futures / f"{base}_USDT_USDT-{kind}.json").write_text(json.dumps(rows))


def run_backtest() -> dict[str, dict[str, Any]]:
    shutil.rmtree(RESULTS, ignore_errors=True)
    RESULTS.mkdir(parents=True)
    RESULTS.chmod(0o777)  # the container runs as uid 1000, CI's runner as another uid
    cmd = ["docker", "compose", "-f", "freqtrade/docker-compose.yml", "run", "--rm", "freqtrade"]
    cmd += ["backtesting", "--config", "/ft/config/funding-test.json"]
    cmd += ["--strategy", "FundingHoldStrategy", "--strategy-path", "/ft/fixtures/strategies"]
    cmd += ["--datadir", "/ft/build/p15", "--backtest-directory", "/ft/results/p15"]
    cmd += ["--export", "trades"]
    subprocess.run(cmd, cwd=ROOT, check=True)
    latest = json.loads((RESULTS / ".last_result.json").read_text())["latest_backtest"]
    with zipfile.ZipFile(RESULTS / latest) as zf:
        result = json.loads(zf.read(latest.removesuffix(".zip") + ".json"))
    trades = result["strategy"]["FundingHoldStrategy"]["trades"]
    return {t["pair"].split("/")[0]: t for t in trades}


def test_funding_follows_the_event_rows_across_interval_changes() -> None:
    write_fixture()
    trades = run_backtest()
    assert sorted(trades) == ["BTC", "ETH"]
    for t in trades.values():
        assert t["open_timestamp"] == ms(T0) and t["close_timestamp"] == ms(T1)
        assert not t["is_short"]

    # Hand calculation, per unit held. Events from open to close, both included:
    # 0.001 at the open, 2 x 0.0001 (8h), 6 x 0.0002 (4h), 24 x 0.0003 (1h), 2 x 0.0004 (8h),
    # 0.002 at the close = 0.0124, each at the mark price (101) ...
    regular = 0.001 + 2 * 0.0001 + 6 * 0.0002 + 24 * 0.0003 + 2 * 0.0004 + 0.002
    assert regular == pytest.approx(0.0124)
    # ... plus 0.05 at NO_MARK. BTC: its mark candle is missing, so Freqtrade fills it with the
    # previous close (102). ETH: the events before its first mark candle (0.001, 0.0001) are lost.
    expected = {
        "BTC": regular * MARK + 0.05 * BEFORE_GAP,  # 6.3524
        "ETH": (regular - 0.001 - 0.0001 + 0.05) * MARK,  # 6.1913
    }
    assert expected["BTC"] == pytest.approx(6.3524) and expected["ETH"] == pytest.approx(6.1913)
    for base, t in trades.items():
        per_unit = -t["funding_fees"] / t["amount"]  # longs pay positive rates
        assert per_unit == pytest.approx(expected[base], rel=1e-6), (base, per_unit)
