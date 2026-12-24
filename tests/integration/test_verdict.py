"""P7.4: the whole path to a verdict in the pinned Freqtrade.

Synthetic data only (Rules D5, I2), so it never gives a PASS. Run: make test-integration
"""

import json
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from ft import MARKETS
from futures_data import lively

from valain.data_guard.snapshot import freeze
from valain.dsl.codegen import write
from valain.dsl.parser import parse
from valain.engine.base import Config, Timerange
from valain.engine.freqtrade_adapter import Freqtrade
from valain.registry.trials import Registry
from valain.validation.verdict import CONFIGURATIONS, report, results, verdict

DAY = timedelta(days=1)
START = datetime(2025, 9, 1, tzinfo=UTC)
STRATEGY = parse("""dsl 1
strategy whole_path
timeframe 1h
let n = ??(2..30, default 4)
let k = ??(0.980..1.020, default 1.000)
long when close > k * ema(close, n) and funding_rate < 1
exit long when close < ema(close, n)
stoploss 5%
max_hold 6h
""")


def test_an_idea_gets_a_verdict(tmp_path: Path) -> None:
    lively(tmp_path / "raw" / "futures", "BTC_USDT_USDT", 64, int(START.timestamp() * 1000))
    snapshot = freeze(tmp_path / "raw", ["BTCUSDT"], tmp_path / "snapshots", made_up=True)
    tiers = tmp_path / "tiers.json"
    tier = {"maintenanceMarginRate": 0.004, "info": {"cum": "0"}}
    tiers.write_text(json.dumps({"BTC/USDT:USDT": [tier]}), encoding="utf-8")
    config = Config(snapshot, ("BTCUSDT",), "1h", 1, 100.0, 1000.0)
    engine, registry = Freqtrade(MARKETS), tmp_path / "registry"
    v = verdict(
        *(STRATEGY, engine, config, 3, 5, tiers, registry, tmp_path / "build"),
        train=30 * DAY,
        test=20 * DAY,
    )
    text = report(v)
    print(text)
    assert not v.passed and not v.blocked and len(v.steps) == 2
    assert v.dsr is not None and v.flagged is not None
    # With so few winners there may be no PBO. Then the report says so.
    assert v.pbo is not None or "configurations earned" in text
    assert v.steps[0].trades > 10 and v.costs["After real costs"].trades == sum(
        s.trades for s in v.steps
    )
    assert "freqtradeorg/freqtrade:2026.11@sha256:" in v.engine
    # The parts of a trade's result, from what the engine reports, lead back to its two prices.
    for t in results(v)["trades"]:  # type: ignore[attr-defined]
        moved = t["amount"] * (t["close_price"] - t["open_price"])
        assert t["before_costs"] == pytest.approx(moved, abs=1e-6)
        assert t["profit"] == pytest.approx(
            moved - t["fees"] + t["funding"] - t["impact"] + t["liquidation"], abs=1e-6
        )
    log = Registry(registry / "dev" / "trials.jsonl").verify()
    assert v.trials == len(log) // 2 >= 2 * (3 + 1) + 20

    # The configurations for the PBO are drawn at random: a search over other days, with other
    # results, draws exactly the same ones (D-027).
    def drawn(entries: list[dict]) -> list[dict]:
        ends = [e["body"]["result"] for e in entries if e["event"] == "finish"]
        return [r["params"] for r in ends if "params" in r][-CONFIGURATIONS:]

    other = Timerange(START, START + 12 * DAY)
    path = write(STRATEGY, tmp_path / "build")
    epochs = list(
        engine.hyperopt(path, replace(config, wallet=500.0), other, registry, CONFIGURATIONS, 5)
    )
    assert len(epochs) == CONFIGURATIONS
    assert drawn(log) == [dict(e.params) for e in epochs]
    assert len({tuple(e.params.values()) for e in epochs}) == CONFIGURATIONS
