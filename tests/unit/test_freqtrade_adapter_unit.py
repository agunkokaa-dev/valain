import json
import subprocess
import zipfile
from collections.abc import Iterator
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest
from futures_data import clean

from valain.data_guard.snapshot import freeze
from valain.engine import freqtrade_adapter
from valain.engine.base import Config, Epoch, Result, Timerange
from valain.engine.freqtrade_adapter import Freqtrade
from valain.registry.trials import Registry

START, END = datetime(2025, 12, 1, tzinfo=UTC), datetime(2025, 12, 3, tzinfo=UTC)
PAIRS = ["XYZ/USDT:USDT"]
RESULTS = "/freqtrade/user_data/hyperopt_results"


class Docker:
    """Stands in for subprocess: writes what Freqtrade would, one part each time it is asked."""

    def __init__(self, code: int, pairlist: list[str], parts: tuple[bytes, ...] = ()) -> None:
        self.code, self.pairlist, self.parts = code, pairlist, list(parts)
        self.returncode: int | None = None
        self.removed: list[str] = []

    def __call__(self, cmd: list[str], stdout: Any, **_: Any) -> Docker:
        self.cmd = cmd
        mounts = [a for flag, a in zip(cmd, cmd[1:], strict=False) if flag == "-v"]
        host = {}
        for m in mounts:
            source, _, target = m.replace(":ro", "").rpartition(":")
            host[target] = Path(source)
        inputs = {"config.json", "strategies/Some.py", "snapshot"}
        self.results = next(p for t, p in host.items() if t in ("/ft/run/results", RESULTS))
        assert {t.removeprefix("/ft/run/") for t in host if host[t] != self.results} == inputs
        assert len([m for m in mounts if m.endswith(":ro")]) == 3
        conf = json.loads(host["/ft/run/config.json"].read_text())
        assert conf["dry_run"] is True and set(conf["exchange"]) == {"name", "pair_whitelist"}
        assert "futures_funding_rate" not in conf  # Rule D4
        assert conf["entry_pricing"]["use_order_book"] is True  # Binance futures needs it
        stdout.write(b"some Freqtrade error")
        stdout.flush()
        return self

    def wait(self) -> None:
        stats = {"trades": [], "pairlist": self.pairlist, "total_trades": 0, "trailing_stop": False}
        with zipfile.ZipFile(self.results / "r.zip", "w") as zf:
            zf.writestr("r.json", json.dumps({"strategy": {"Some": stats}}))
        (self.results / ".last_result.json").write_text('{"latest_backtest": "r.zip"}')
        self.returncode = self.code

    def poll(self) -> int | None:
        if self.parts:
            with (self.results / "strategy_Some.fthypt").open("ab") as f:
                f.write(self.parts.pop(0))
        elif self.returncode is None:
            self.returncode = self.code
        return self.returncode

    def rm(self, cmd: list[str], **_: Any) -> None:
        assert cmd[:3] == ["docker", "rm", "-f"]
        self.removed.append(cmd[3])
        self.returncode = 137


@pytest.fixture
def config(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Config:
    clean(tmp_path / "raw" / "futures", "XYZ_USDT_USDT", 2, int(START.timestamp() * 1000))
    (tmp_path / "Some.py").write_text("")
    monkeypatch.setattr(freqtrade_adapter.time, "sleep", lambda _: None)
    snap = freeze(tmp_path / "raw", ["XYZUSDT"], tmp_path / "snapshots")
    return Config(snap, ("XYZUSDT",), "5m", 1, 100.0, 1000.0)


def use(docker: Docker, tmp: Path, monkeypatch: pytest.MonkeyPatch) -> tuple[Any, ...]:
    monkeypatch.setattr(subprocess, "Popen", docker)
    monkeypatch.setattr(subprocess, "run", docker.rm)
    return tmp / "Some.py", Timerange(START, END), tmp / "registry"


def run(
    config: Config, tmp: Path, monkeypatch: pytest.MonkeyPatch, code: int, pairs: list[str]
) -> Result:
    strategy, timerange, registry = use(Docker(code, pairs), tmp, monkeypatch)
    return Freqtrade().run(strategy, config, timerange, registry)


def tune(docker: Docker, config: Config, tmp: Path, mp: pytest.MonkeyPatch) -> Iterator[Epoch]:
    strategy, timerange, registry = use(docker, tmp, mp)
    return Freqtrade().hyperopt(strategy, config, timerange, registry, epochs=9, seed=5)


def line(n: int, pairlist: list[str] = PAIRS) -> bytes:
    stats = {"trades": [], "pairlist": pairlist, "total_trades": n}
    doc = {"loss": 0.5, "params_dict": {"p_n": n}, "results_metrics": stats}
    return json.dumps(doc).encode() + b"\n"


def test_a_run_without_trades_is_a_valid_result(
    config: Config, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    result = run(config, tmp_path, monkeypatch, 0, PAIRS)
    assert result.trades == () and result.metrics == {"total_trades": 0}


def test_a_dropped_pair_is_an_error(
    config: Config, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    with pytest.raises(ValueError, match="skipped.*XYZ/USDT:USDT"):
        run(config, tmp_path, monkeypatch, 0, [])
    with pytest.raises(ValueError, match="skipped.*XYZ/USDT:USDT"):
        list(tune(Docker(0, [], (line(1, []),)), config, tmp_path, monkeypatch))


def test_a_failed_run_shows_freqtrades_output(
    config: Config, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    with pytest.raises(RuntimeError, match="some Freqtrade error"):
        run(config, tmp_path, monkeypatch, 2, PAIRS)


def test_epochs_are_read_while_freqtrade_writes_them(
    config: Config, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    text = b"".join(line(n) for n in range(5))
    cuts = [0, 3, len(line(0)), len(line(0)) * 3 + 10, len(text)]  # also in the middle of a line
    parts = tuple(text[a:b] for a, b in zip(cuts, cuts[1:], strict=False))
    docker = Docker(1, PAIRS, parts)  # and fails after the fifth
    epochs = tune(docker, config, tmp_path, monkeypatch)
    assert [next(epochs).params["p_n"] for _ in range(5)] == [0, 1, 2, 3, 4]
    with pytest.raises(RuntimeError, match="some Freqtrade error"):
        next(epochs)
    log = Registry(tmp_path / "registry" / "dev" / "trials.jsonl").verify()
    ends = [e["body"] for e in log if e["event"] == "finish"]
    assert [e["status"] for e in ends] == ["ok"] * 5 + ["failed"]
    assert ends[4]["result"]["metrics"] == {"total_trades": 4, "loss": 0.5}
    assert docker.cmd[docker.cmd.index("--random-state") + 1] == "5" and not docker.removed


def test_the_container_never_outlives_the_run(
    config: Config, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    docker = Docker(0, PAIRS, (line(1), line(2)))
    epochs = tune(docker, config, tmp_path, monkeypatch)
    next(epochs)
    epochs.close()  # type: ignore[attr-defined]
    assert docker.removed == [docker.cmd[docker.cmd.index("--name") + 1]]
