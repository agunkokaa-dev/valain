import json
import subprocess
import zipfile
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest
from futures_data import clean

from valain.data_guard.snapshot import freeze
from valain.engine.base import Config, Result, Timerange
from valain.engine.freqtrade_adapter import Freqtrade

START, END = datetime(2025, 12, 1, tzinfo=UTC), datetime(2025, 12, 3, tzinfo=UTC)


def run(tmp: Path, monkeypatch: pytest.MonkeyPatch, code: int, pairlist: list[str]) -> Result:
    """Run the adapter with a stand-in for Docker that writes an export without trades."""
    clean(tmp / "raw" / "futures", "XYZ_USDT_USDT", 2, int(START.timestamp() * 1000))
    snap = freeze(tmp / "raw", ["XYZUSDT"], tmp / "snapshots")
    strategy = tmp / "Some.py"
    strategy.write_text("")

    def docker(cmd: list[str], **_: Any) -> subprocess.CompletedProcess[str]:
        host = {c.split(":/ft/run/")[1]: Path(c.split(":/ft/run/")[0]) for c in cmd if ":/ft/" in c}
        assert set(host) == {"config.json:ro", "strategies/Some.py:ro", "snapshot:ro", "results"}
        conf = json.loads(host["config.json:ro"].read_text())
        assert conf["dry_run"] is True and set(conf["exchange"]) == {"name", "pair_whitelist"}
        assert "futures_funding_rate" not in conf  # Rule D4
        assert conf["entry_pricing"]["use_order_book"] is True  # Binance futures needs it
        stats = {"trades": [], "pairlist": pairlist, "total_trades": 0, "trailing_stop": False}
        with zipfile.ZipFile(host["results"] / "r.zip", "w") as zf:
            zf.writestr("r.json", json.dumps({"strategy": {"Some": stats}}))
        (host["results"] / ".last_result.json").write_text('{"latest_backtest": "r.zip"}')
        return subprocess.CompletedProcess(cmd, code, "some Freqtrade error")

    monkeypatch.setattr(subprocess, "run", docker)
    config = Config(snap, ("XYZUSDT",), "5m", 1, 100.0, 1000.0)
    return Freqtrade().run(strategy, config, Timerange(START, END), tmp / "registry")


def test_a_run_without_trades_is_a_valid_result(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    result = run(tmp_path, monkeypatch, 0, ["XYZ/USDT:USDT"])
    assert result.trades == () and result.metrics == {"total_trades": 0}


def test_a_dropped_pair_is_an_error(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    with pytest.raises(ValueError, match="skipped.*XYZ/USDT:USDT"):
        run(tmp_path, monkeypatch, 0, [])


def test_a_failed_run_shows_freqtrades_output(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    with pytest.raises(RuntimeError, match="some Freqtrade error"):
        run(tmp_path, monkeypatch, 2, ["XYZ/USDT:USDT"])
