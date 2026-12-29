import hashlib
import json
import subprocess
import zipfile
from collections.abc import Iterator
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest
from futures_data import clean

from valain import engine
from valain.data_guard.snapshot import freeze
from valain.data_guard.universe import Period
from valain.engine import freqtrade_adapter
from valain.engine.base import Config, Epoch, Result, Timerange
from valain.engine.freqtrade_adapter import NEVER, TIERS, Freqtrade
from valain.registry.trials import Registry

START, END = datetime(2025, 12, 1, tzinfo=UTC), datetime(2025, 12, 3, tzinfo=UTC)
PAIRS = ["XYZ/USDT:USDT"]
RESULTS = "/freqtrade/user_data/hyperopt_results"
MARKETS = b"a market list"
EXCHANGE = {"name", "pair_whitelist", "ccxt_config"}  # and no keys (Rule S1)


class Docker:
    """Stands in for subprocess: writes what Freqtrade would, one part each time it is asked."""

    def __init__(self, code: int, pairlist: list[str], parts: tuple[bytes, ...] = ()) -> None:
        self.code, self.pairlist, self.parts = code, pairlist, list(parts)
        self.returncode: int | None = None
        self.removed: list[str] = []

    def __call__(self, cmd: list[str], stdout: Any, **_: Any) -> Docker:
        self.cmd, self.returncode = cmd, None  # every run is a new program
        mounts = [a for flag, a in zip(cmd, cmd[1:], strict=False) if flag == "-v"]
        host = {}
        for m in mounts:
            source, _, target = m.replace(":ro", "").rpartition(":")
            host[target] = Path(source)
        self.tiers = host.pop(TIERS).read_bytes() if TIERS in host else None
        inputs = {"config.json", "strategies/Some.py", "snapshot", "markets"}
        self.results = next(p for t, p in host.items() if t in ("/ft/run/results", RESULTS))
        assert {t.removeprefix("/ft/run/") for t in host if host[t] != self.results} == inputs
        assert len([m for m in mounts if m.endswith(":ro")]) == 4 + (self.tiers is not None)
        assert (host["/ft/run/markets"] / "exchangeInfo").read_bytes() == MARKETS
        conf = json.loads(host["/ft/run/config.json"].read_text())
        assert conf["dry_run"] is True and set(conf["exchange"]) == EXCHANGE
        self.delistings = conf["delistings"]
        assert "futures_funding_rate" not in conf  # Rule D4
        assert conf["entry_pricing"]["use_order_book"] is True  # Binance futures needs it
        stdout.write(b"some Freqtrade error")
        stdout.flush()
        return self

    def finish(self) -> None:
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
            self.finish()
        return self.returncode

    def rm(self, cmd: list[str], **_: Any) -> None:
        assert cmd[:3] == ["docker", "rm", "-f"]
        self.removed.append(cmd[3])
        self.returncode = 137


@pytest.fixture
def config(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Config:
    clean(tmp_path / "raw" / "futures", "XYZ_USDT_USDT", 2, int(START.timestamp() * 1000))
    (tmp_path / "Some.py").write_text("")
    (tmp_path / "markets.json").write_bytes(MARKETS)
    monkeypatch.setattr(freqtrade_adapter.time, "sleep", lambda _: None)
    snap = freeze(tmp_path / "raw", ["XYZUSDT"], tmp_path / "snapshots", made_up=True)
    return Config(snap, ("XYZUSDT",), "5m", 1, 100.0, 1000.0)


def use(docker: Docker, tmp: Path, monkeypatch: pytest.MonkeyPatch) -> tuple[Any, ...]:
    monkeypatch.setattr(subprocess, "Popen", docker)
    monkeypatch.setattr(subprocess, "run", docker.rm)
    return tmp / "Some.py", Timerange(START, END), tmp / "registry"


def run(
    config: Config, tmp: Path, monkeypatch: pytest.MonkeyPatch, code: int, pairs: list[str]
) -> Result:
    strategy, timerange, registry = use(Docker(code, pairs), tmp, monkeypatch)
    return Freqtrade(tmp / "markets.json").run(strategy, config, timerange, registry)[0]


def tune(docker: Docker, config: Config, tmp: Path, mp: pytest.MonkeyPatch) -> Iterator[Epoch]:
    strategy, timerange, registry = use(docker, tmp, mp)
    engine = Freqtrade(tmp / "markets.json")
    return engine.hyperopt(strategy, config, timerange, registry, epochs=9, seed=5)


def line(n: int, pairlist: list[str] = PAIRS) -> bytes:
    stats = {"trades": [], "pairlist": pairlist, "total_trades": n}
    doc = {"loss": 0.5, "params_dict": {"p_n": n}, "results_metrics": stats}
    return json.dumps(doc).encode() + b"\n"


HEADER = "filename,strategy,has_bias,total_signals,biased_entry_signals,biased_exit_signals,"
HEADER += "biased_indicators\n"
SAME = "=> No variance on indicator(s) found due to recursive formula.\n"
# As Freqtrade prints it
TABLE = """                Recursive Analysis
┏━━━━━━━━━━━━┳━━━━━━┳━━━━━━━━━━━━━━━━━━━━━┓
┃ Indicators ┃    1 ┃ 210 (from strategy) ┃
┡━━━━━━━━━━━━╇━━━━━━╇━━━━━━━━━━━━━━━━━━━━━┩
│         i1 │ nan% │                   - │
│         i2 │ nan% │             -0.999% │
│         i3 │   2% │              1.001% │
│  rule_long │ nan% │                nan% │
└────────────┴──────┴─────────────────────┘
"""


class BiasDocker(Docker):
    """What the two checks leave behind: only text, and a file. Both always exit with 0."""

    def __init__(self, text: str, rows: str | None) -> None:
        super().__init__(0, PAIRS)
        self.text, self.rows, self.commands = text, rows, list[str]()

    def __call__(self, cmd: list[str], stdout: Any, **kwargs: Any) -> Docker:
        super().__call__(cmd, stdout, **kwargs)
        self.commands.append(cmd[cmd.index("offline") + 1])
        if self.commands[-1] == "recursive-analysis":
            stdout.write(self.text.encode())
            stdout.flush()
        elif self.rows is not None:
            (self.results / "bias.csv").write_text(HEADER + self.rows)
        return self

    def finish(self) -> None:
        self.returncode = 0


def check(
    docker: Docker, config: Config, tmp: Path, mp: pytest.MonkeyPatch
) -> tuple[tuple[str, ...], dict[str, Any]]:
    strategy, timerange, registry = use(docker, tmp, mp)
    found = Freqtrade(tmp / "markets.json").check_bias(strategy, config, timerange, registry)
    log = Registry(registry / "dev" / "bias.jsonl").verify()
    return found, log[-1]["body"]["result"]["metrics"]


def test_a_fair_strategy_passes_both_checks(
    config: Config, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    docker = BiasDocker(SAME, "Some.py,Some,False,20,0,0,\n")
    assert check(docker, config, tmp_path, monkeypatch) == ((), {"trades": 20})
    assert docker.commands == ["recursive-analysis", "lookahead-analysis"]
    fair = TABLE.replace("  1.001%", "  1.000%").replace("               nan%", " " * 18 + "-")
    found, metrics = check(
        BiasDocker(fair, "Some.py,Some,False,20,0,0,\n"), config, tmp_path, monkeypatch
    )
    assert found == () and metrics == {"trades": 20, "drift i2": -0.00999, "drift i3": 0.01}


def test_every_kind_of_bias_is_found(
    config: Config, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    text = "INFO - => found lookahead in indicator i4\n" + TABLE
    docker = BiasDocker(text, 'Some.py,Some,True,20,3,1,"i4,enter_long"\n')
    found, metrics = check(docker, config, tmp_path, monkeypatch)
    assert found == (
        "i3 changes by 1.0% when only the warm-up is loaded",
        "rule_long is missing or zero when only the warm-up is loaded, but not with more candles",
        "look-ahead in i4, enter_long",
        "3 entries and 1 exits of 20 trades need later candles",
    )
    assert metrics["drift rule_long"] is None
    docker = BiasDocker(SAME, "Some.py,Some,True,20,0,0,\n")
    assert check(docker, config, tmp_path, monkeypatch)[0] == ("Freqtrade reports look-ahead bias",)


@pytest.mark.parametrize(
    ("text", "rows", "error"),
    [
        ("", "Some.py,Some,False,20,0,0,\n", "some Freqtrade error"),  # it couldn't load the file
        (TABLE.replace(" (from strategy)", ""), "Some.py,Some,False,20,0,0,\n", "Freqtrade failed"),
        (SAME, None, "some Freqtrade error"),
        (SAME, "", "more than 10 trades"),
    ],
)
def test_a_check_without_a_result_is_an_error(
    config: Config, tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
    text: str, rows: str | None, error: str,
) -> None:  # fmt: skip
    with pytest.raises((RuntimeError, ValueError), match=error):
        check(BiasDocker(text, rows), config, tmp_path, monkeypatch)
    log = Registry(tmp_path / "registry" / "dev" / "bias.jsonl").verify()
    assert log[-1]["body"]["status"] == "failed"


def test_a_run_without_trades_is_a_valid_result(
    config: Config, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    result = run(config, tmp_path, monkeypatch, 0, PAIRS)
    assert result.trades == () and result.metrics == {"total_trades": 0}


def test_delisted_pairs_get_their_times_and_margin_table(
    config: Config, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """D-026: our table is laid over the one in the container, and its hash is on record."""
    docker = Docker(0, PAIRS)
    strategy, timerange, registry = use(docker, tmp_path, monkeypatch)
    plain = Freqtrade(tmp_path / "markets.json")
    plain.run(strategy, config, timerange, registry)
    assert docker.tiers is None and docker.delistings == {}

    def at(day: int, hour: int, minute: int) -> datetime:
        return datetime(2025, 12, day, hour, minute, tzinfo=UTC)

    lives = (Period(at(1, 0, 0), at(2, 9, 7)), Period(at(5, 11, 3), at(9, 1, 0)))
    monkeypatch.setattr(freqtrade_adapter, "universe", lambda: {"XYZUSDT": lives, "BTCUSDT": lives})
    (tmp_path / "tiers.json").write_bytes(b"a margin table")
    engine = Freqtrade(tmp_path / "markets.json", tmp_path / "tiers.json")
    result, _ = engine.run(strategy, config, timerange, registry)
    assert docker.tiers == b"a margin table"
    table = hashlib.sha256(b"a margin table").hexdigest()
    assert result.engine == f"{plain.name()}, margin table {table}"
    logged = [e["body"]["engine"] for e in Registry(registry / "dev/trials.jsonl").verify()[::2]]
    assert logged == [plain.name(), result.engine]
    # The 5m candle that holds the last trade, and the first one after the next launch
    assert docker.delistings == {
        PAIRS[0]: [
            [int(t.timestamp()) * 1000 for t in (at(2, 9, 5), at(5, 11, 0))],
            [int(at(9, 1, 0).timestamp()) * 1000, NEVER],
        ]
    }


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


def test_says_so_if_docker_is_missing_or_not_running(
    config: Config, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    class NotRunning(Docker):
        def __call__(self, cmd: list[str], stdout: Any, **kwargs: Any) -> Docker:
            stdout.write(b"Cannot connect to the Docker daemon at unix:///var/run/docker.sock")
            return super().__call__(cmd, stdout, **kwargs)

    def missing(*_: Any, **__: Any) -> None:
        raise FileNotFoundError(2, "The system cannot find the file specified")

    strategy, timerange, registry = use(NotRunning(1, []), tmp_path, monkeypatch)
    engine = Freqtrade(tmp_path / "markets.json")
    with pytest.raises(RuntimeError, match="Docker isn't running or can't be reached"):
        engine.run(strategy, config, timerange, registry)
    monkeypatch.setattr(subprocess, "Popen", missing)
    with pytest.raises(RuntimeError, match="Docker isn't installed"):
        engine.run(strategy, config, timerange, registry)


def test_it_knows_if_docker_is_there_without_starting_anything(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    asked: list[list[str]] = []

    def says(answer: int | Exception, error: bytes = b"") -> str:
        def run(cmd: list[str], **_: Any) -> subprocess.CompletedProcess[bytes]:
            asked.append(cmd)
            if isinstance(answer, Exception):
                raise answer
            return subprocess.CompletedProcess(cmd, answer, b"", error)

        monkeypatch.setattr(subprocess, "run", run)
        return engine.ready()

    assert says(0) == ""
    assert "Open Docker Desktop" in says(1)
    assert "permission denied" in says(1, b"Permission denied while trying to connect")
    assert "Install Docker Desktop" in says(FileNotFoundError(2, "no docker"))
    assert "Open Docker Desktop" in says(subprocess.TimeoutExpired("docker", 20))
    assert "Open Docker Desktop" in says(PermissionError(13, "no"))
    assert {tuple(cmd[:2]) for cmd in asked} == {("docker", "version")}
