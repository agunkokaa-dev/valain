"""P4.3, P4.4: generated strategies do what dsl.md says, in the pinned Freqtrade.

Synthetic data only (Rules D5, I2). Run: make test-integration
"""

import json
import os
import re
import shutil
import subprocess
import sys
import time
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from pathlib import Path
from types import SimpleNamespace

import polars as pl
import pytest
from dsl_reference import Reference, hit, simulate
from ft import MARKETS, ROOT, backtests
from futures_data import H, M, lively, read

from valain.costs.equity import equity
from valain.costs.fragility import LOSS, MISSED, STOPPED, reprice
from valain.costs.funding import real_funding
from valain.costs.impact import market_impact
from valain.data_guard.snapshot import freeze
from valain.dsl import codegen
from valain.dsl.parser import Strategy, parse
from valain.engine import freqtrade_adapter
from valain.engine.base import Config, Timerange, Trade
from valain.engine.freqtrade_adapter import Freqtrade
from valain.registry.trials import Registry

SPEC = (ROOT / "docs" / "spec" / "dsl.md").read_text("utf-8")
EXAMPLES = {b.split()[3]: b for b in re.findall(r"```\n(dsl 1.*?)```", SPEC, re.S)}
START, DAYS = datetime(2025, 11, 1, tzinfo=UTC), 60
PAIR = ("--pairs", "BTC/USDT:USDT", "--data-format-ohlcv", "feather")
BASE = ROOT / "build" / "p43"  # mounted read-only at /ft/build/p43

# Trades all the time, on both sides, and ends the trades in every possible way. After 12:00 an
# entry signal for the other side often comes while a position is open.
BUSY = """dsl 1
strategy busy
timeframe 1h
long when close > ago(close, 1)
short when close < ago(close, 1)
exit long when close < ago(close, 3) and hour < 12
exit short when close > ago(close, 3) and hour < 12
stoploss 0.8%
take_profit 0.7%
max_hold 4h
leverage 3
"""

# Every function, operator and kind of data that the examples leave out, and missing values:
# the volume is zero now and then.
ODD = """dsl 1
strategy odd
timeframe 5m
let n = ??(2..9, default 4)
let k = ??(-0.5..3.0, default 1.5)
let rate  = volume / volume@1h
let ratio = sma(volume, 3) / volume
let calm  = not (stdev(close@1h, n) / close@1h > 0.004) or ago(hour < 9, n)
let wild  = max(atr(n)@1h, atr(n)) > k * abs(open@1h - ema(ema(low, n), 5))
long when (calm or rate > 0.1) and crosses_below(rsi(volume@1h, 3), 5 * n + 25)
short when not (ratio < 1.2 and rate < 0.2) and wild and rsi(funding_rate, 2) >= 50
exit long when highest(high@1h, 3) - high < -(low - lowest(low@1h, n)) or ema(rate, 2) > 0.13
exit short when min(ratio, k) <= 1 / 2 or not wild and weekday > 3
stoploss 5%
"""


@pytest.fixture(scope="module")
def data(tmp_path_factory: pytest.TempPathFactory) -> Path:
    shutil.rmtree(BASE, ignore_errors=True)
    (BASE / "strategies").mkdir(parents=True)
    raw = tmp_path_factory.mktemp("raw")
    lively(raw / "futures", "BTC_USDT_USDT", DAYS, ms(START))
    snapshot = freeze(raw, ["BTCUSDT"], BASE / "snapshots", made_up=True)
    shutil.copytree(snapshot, BASE / "data")
    return snapshot


def ms(t: datetime) -> int:
    return int(t.timestamp() * 1000)


def candles(kind: str, end: datetime = START + timedelta(days=DAYS)) -> pl.DataFrame:
    df = read(BASE / "data" / "futures" / f"BTC_USDT_USDT-{kind}.feather")
    return df.filter(pl.col("date") < ms(end))


def reference(s: Strategy, end: datetime = START + timedelta(days=DAYS)) -> Reference:
    kinds = (f"{s.timeframe}-futures", "1h-futures", "1h-funding_rate")
    return Reference(s, *(candles(k, end) for k in kinds))


def warmup(path: Path) -> int:
    return int(re.findall(r"startup_candle_count = (\d+)", path.read_text("utf-8"))[0])


@pytest.mark.parametrize(
    ("example", "twin"),
    [("trend_pullback", "TrendPullbackTwin"), ("funding_fade", "FundingFadeTwin")],
)
def test_same_backtest_as_the_hand_written_twin(data: Path, example: str, twin: str) -> None:
    s = parse(EXAMPLES[example])
    path = codegen.write(s, BASE / "strategies")
    shutil.copy(ROOT / "tests" / "fixtures" / "strategies" / f"{twin}.py", path.parent)
    results = backtests(
        *(f"p43-{example}", [path.stem, twin], "/ft/build/p43/strategies", "/ft/build/p43/data"),
        # From day 12 on, because the twin doesn't wait until its 1h average has warmed up.
        *("--timeframe", s.timeframe, "--timerange", "20251113-", *PAIR),
    )
    ours, theirs = (results[name]["trades"] for name in (path.stem, twin))
    assert len(ours) >= 10
    assert ours == theirs


def replay(s: Strategy, hours: pl.DataFrame, t: Trade, worse: float) -> str:
    """How the trade would have ended if its entry price had been worse by this fraction."""
    side = -1 if t.is_short else 1
    entry = t.open_price * (1 + side * worse)
    stop = entry * (1 - side * float(s.stoploss) / 100)
    target = entry * (1 + side * float(s.take_profit or "inf") / 100)
    target *= (1 + side * t.fee_open) / (1 - side * t.fee_close)
    closed = ms(t.close_time)
    for h in hours.filter(pl.col("date") >= ms(t.open_time)).iter_rows(named=True):
        if h["date"] == closed and h["open"] == t.close_price:
            return "the same"
        if h["date"] > closed:
            return MISSED
        if hit(side, stop, h["high"], h["low"]):
            return "the same" if t.exit_reason == "stop_loss" else STOPPED
        if hit(-side, target, h["high"], h["low"]):
            return "the same" if h["date"] == closed else "too early"
    return "no end"


def test_trades_follow_the_spec(data: Path, tmp_path: Path) -> None:
    """The whole path: text, parser, generator, engine, trades; against dsl.md §2 by hand."""
    s, end = parse(BUSY), datetime(2025, 12, 28, tzinfo=UTC)
    path = codegen.write(s, tmp_path)
    config = Config(data, ("BTCUSDT",), "1h", 1, 100.0, 1000.0)
    results = Freqtrade(MARKETS).run(path, config, Timerange(START, end), tmp_path / "registry")
    tier, tiers = {"maintenanceMarginRate": 0.004, "info": {"cum": "0"}}, tmp_path / "tiers.json"
    tiers.write_text(json.dumps({"BTC/USDT:USDT": [tier]}), encoding="utf-8")
    hours = candles("1h-futures")
    normal, double = (r.trades[0].fee_open for r in results)
    assert double == pytest.approx(2 * normal)
    assert len(results[0].trades) > 500
    for result, fee in zip(results, (normal, double), strict=True):
        want = simulate(s, reference(s, end), warmup(path) + 1, fee)
        got = [
            (ms(t.open_time), ms(t.close_time), t.is_short, t.exit_reason) for t in result.trades
        ]
        assert got == [w[:4] for w in want]
        assert {w[3] for w in want} >= {"exit_signal", "stop_loss", "roi"}
        prices = [t.close_price for t in result.trades]
        assert prices == pytest.approx([w[4] for w in want], abs=0.0011)  # one tick
        assert {t.leverage for t in result.trades} == {3.0}
        impacts = market_impact(result.trades, config)
        assert len(impacts) == len(result.trades)
        assert all(i.open > 0 and i.close > 0 and i.cost > 0 for i in impacts)
        # Raises unless Freqtrade charged every trade exactly what the funding events say (P6.2).
        funding = real_funding(result.trades, config)
        assert all(f <= t.funding + 1e-6 for f, t in zip(funding, result.trades, strict=True))
        assert sum(funding) < sum(t.funding for t in result.trades)  # payments at the open, close
        # The flagged trades (P6.4) are those that a replay ends another way.
        repriced = reprice(result.trades, s, config, tiers)
        assert {STOPPED, MISSED} <= {r.change for r in repriced}
        for r, i in zip(repriced, impacts, strict=True):
            assert replay(s, hours, r.trade, 0) == "the same"
            way = replay(s, hours, r.trade, i.open)
            assert r.change == way or (way == "the same" and r.change in ("", LOSS))
            assert (r.change == LOSS) <= (r.trade.profit > 0 >= r.profit)
        # The equity curve (P6.5) ends with all profits. With the engine's own profits instead of
        # those after real costs, that is the engine's own final balance.
        period = Timerange(START, end)
        curve = equity(repriced, config, period)
        assert curve.height == 58  # 57 days
        assert curve["equity"][-1] == pytest.approx(1000 + sum(r.profit for r in repriced))
        own = equity([replace(r, profit=r.trade.profit) for r in repriced], config, period)
        assert own["equity"][-1] == pytest.approx(result.metrics["final_balance"])
        assert curve["equity"][-1] < own["equity"][-1]


def test_signals_follow_the_spec_and_never_look_ahead(data: Path) -> None:
    folder = BASE / "signals" / "strategies"
    folder.mkdir(parents=True)
    shutil.copytree(data, folder.parent / "data")
    strategies = [parse(text) for text in (*EXAMPLES.values(), BUSY, ODD)]
    paths = [codegen.write(s, folder) for s in strategies]
    # The check itself must work: this copy reads later candles.
    text = paths[0].read_text("utf-8").replace(".shift(n)", ".shift(-n)")
    (folder / "cheat.py").write_text(text.replace(paths[0].stem, "cheat"), encoding="utf-8")

    cuts = [ms(START) + d * 24 * H + m * M for d, m in ((20, 0), (33, 25), (47, 485), (55, 55))]
    done = subprocess.run(
        [
            *("docker", "compose", "-f", "freqtrade/docker-compose.yml", "run", "--rm", "-T"),
            *("--entrypoint", "python", "freqtrade", "-W", "error"),
            *("/ft/fixtures/run_signals.py", "/ft/build/p43/signals", *map(str, cuts)),
        ],
        cwd=ROOT,
        stdout=subprocess.PIPE,
        check=True,
    )
    result = json.loads(done.stdout.splitlines()[-1])
    assert result.pop("cheat")["changed"]
    assert {name: r["changed"] for name, r in result.items()} == {p.stem: [] for p in paths}

    for s, path in zip(strategies, paths, strict=True):
        ref = reference(s)
        rules = {
            r: set(on_candles(ref.rule(r))) if r in s.rules else set()
            for r in ("long", "short", "exit long", "exit short")
        }
        want = {
            "enter_long": rules["long"] - rules["short"] - rules["exit long"],
            "enter_short": rules["short"] - rules["long"] - rules["exit short"],
            "exit_long": rules["exit long"],
            "exit_short": rules["exit short"],
        }
        assert result[path.stem]["on"] == {column: sorted(rows) for column, rows in want.items()}
        used = [r.replace("exit ", "exit_") if "exit" in r else f"enter_{r}" for r in s.rules]
        assert all(want[column] for column in used), f"{s.name} proves nothing on this data"


def on_candles(rule: list[bool]) -> list[int]:
    return [i for i, true in enumerate(rule) if true]


def test_every_hyperopt_epoch_is_a_trial_with_its_own_values(data: Path, tmp_path: Path) -> None:
    """P4.4. Only 4 combinations exist, so Freqtrade can't run the 6 epochs it is asked for."""
    text = """dsl 1
strategy tuned
timeframe 5m
let n = ??(9..10, default 10)
let k = ??(0.99..1.00, default 1.00)
long when close > k * ema(close@1h, n)
exit long when close < ema(close@1h, n)
stoploss 5%
"""
    path = codegen.write(parse(text), tmp_path)
    config = Config(data, ("BTCUSDT",), "5m", 1, 100.0, 1000.0)
    end, registry = datetime(2025, 11, 20, tzinfo=UTC), tmp_path / "registry"
    epochs = []
    for epoch in Freqtrade(MARKETS).hyperopt(
        path, config, Timerange(START, end), registry, epochs=6, seed=1
    ):
        epochs.append(epoch)
        log = Registry(registry / "dev" / "trials.jsonl").verify()
        assert len(log) == 2 * len(epochs)  # logged before we see it

    trials = [e["body"] for e in log if e["event"] == "start"]
    assert len(trials) == len(epochs) == len({tuple(e.params.items()) for e in epochs})
    assert 2 <= len(epochs) <= 4
    assert all(t["kind"] == "hyperopt" and t["epochs"] == 6 for t in trials)
    results = [e["body"]["result"] for e in log if e["event"] == "finish"]
    for epoch, result in zip(epochs, results, strict=True):
        n, k = epoch.params["p_n"], epoch.params["p_k"]
        assert result["params"] == {"p_n": n, "p_k": k}
        same = parse(text.replace("default 10)", f"default {n})").replace("1.00)", f"{k:.2f})"))
        want = simulate(
            same, reference(same, end), warmup(path) + 1, epoch.result.trades[0].fee_open
        )
        got = [(ms(t.open_time), ms(t.close_time)) for t in epoch.result.trades]
        assert got == [w[:2] for w in want]
        assert result["trades"] == len(want) > 5


def test_a_stopped_hyperopt_leaves_no_container(
    data: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    own = f"stopped{os.getpid()}"
    monkeypatch.setattr(freqtrade_adapter, "uuid4", lambda: SimpleNamespace(hex=own))
    text = EXAMPLES["ema_cross"]
    path = codegen.write(parse(text), tmp_path)
    config = Config(data, ("BTCUSDT",), "1h", 1, 100.0, 1000.0)
    timerange = Timerange(START, datetime(2025, 12, 20, tzinfo=UTC))
    epochs = Freqtrade(MARKETS).hyperopt(path, config, timerange, tmp_path / "r", 16, seed=1)
    next(epochs)
    names = ["docker", "ps", "-a", "--filter", f"name=valain-{own}", "--format", "{{.Names}}"]
    assert subprocess.run(names, capture_output=True, check=True).stdout
    epochs.close()
    assert not subprocess.run(names, capture_output=True, check=True).stdout
    log = Registry(tmp_path / "r" / "dev" / "trials.jsonl").verify()
    assert [e["body"]["status"] for e in log if e["event"] == "finish"][-1] == "failed"


def test_a_killed_process_leaves_no_container(data: Path, tmp_path: Path) -> None:
    """Freqtrade must not go on without anybody who logs its epochs (Rule I1)."""
    path = codegen.write(parse(EXAMPLES["channel_breakout"]), tmp_path)
    name = f"valain-killed{os.getpid()}"
    child = f"""
import sys, types
from datetime import UTC, datetime
from pathlib import Path
from valain.engine import freqtrade_adapter
from valain.engine.base import Config, Timerange
freqtrade_adapter.uuid4 = lambda: types.SimpleNamespace(hex={name.removeprefix("valain-")!r})
config = Config(Path({str(data)!r}), ("BTCUSDT",), "1h", 1, 100.0, 1000.0)
days = Timerange(datetime.fromisoformat({START.isoformat()!r}), datetime(2025, 12, 20, tzinfo=UTC))
strategy, registry = Path({str(path)!r}), Path({str(tmp_path / "r")!r})
engine = freqtrade_adapter.Freqtrade(Path({str(MARKETS)!r}))
for epoch in engine.hyperopt(strategy, config, days, registry, 80, 1):
    print("epoch", flush=True)
"""

    def containers() -> str:
        cmd = ["docker", "ps", "-a", "--filter", f"name={name}", "--format", "{{.Names}}"]
        return subprocess.run(cmd, capture_output=True, check=True, text=True).stdout

    env = {**os.environ, "PYTHONPATH": str(ROOT / "src")}
    process = subprocess.Popen([sys.executable, "-c", child], stdout=subprocess.PIPE, env=env)
    assert process.stdout is not None and process.stdout.readline().strip() == b"epoch"
    assert name in containers()
    process.kill()
    process.wait()
    deadline = time.monotonic() + 20  # all 80 epochs take much longer
    while containers():
        assert time.monotonic() < deadline, "the container still runs"
        time.sleep(0.5)
