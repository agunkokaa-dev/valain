"""Freqtrade adapter (P3.2): runs the pinned Freqtrade in Docker through its CLI (Rules F2, F4).

Each run gets its own container without network (P3.5) that sees only the strategy file, the
verified snapshot, the saved market list, a margin table if one is given (D-026), a generated config
without keys (Rule S1) and an empty results folder. It is stopped if the run is.
"""

import csv
import hashlib
import json
import math
import re
import subprocess
import sys
import tempfile
import time
import zipfile
from collections.abc import Generator, Iterator, Sequence
from contextlib import contextmanager
from dataclasses import dataclass, replace
from datetime import UTC, date, datetime, timedelta
from itertools import zip_longest
from pathlib import Path
from typing import Any
from uuid import uuid4

from valain.data_guard.quality import STEP
from valain.data_guard.universe import universe
from valain.engine.base import BiasCheck, Config, Engine, Epoch, Result, Timerange, Trade

# What a hyperopt optimises: the Sharpe ratio of the daily results, like the verdict (P7.2)
LOSS = "SharpeHyperOptLossDaily"
# How much a value may change when only the strategy's own warm-up is loaded (D-016)
MAX_DRIFT = 0.01
COMPOSE = Path(__file__).resolve().parents[3] / "freqtrade" / "docker-compose.yml"
# Freqtrade's margin table: a data file, so ours may be laid over it (Rule F1)
TIERS = "/freqtrade/freqtrade/exchange/binance_leverage_tiers.json"
NEVER = 4_102_444_800_000  # the year 2100, in ms
NO_DOCKER = (
    "Docker isn't installed, or this program can't find it: install Docker, start it and try again"
)
ANSWERS = 20.0  # seconds that Docker gets to say that it is there


def ready() -> str:
    """Whether Docker answers. Starts no container. "" if it does, else what the human has to do."""
    if sys.platform == "win32":
        hidden = subprocess.CREATE_NO_WINDOW
    else:
        hidden = 0
    try:
        ran = subprocess.run(
            ["docker", "version", "--format", "{{.Server.Version}}"],
            stdin=subprocess.DEVNULL,
            capture_output=True,
            timeout=ANSWERS,
            creationflags=hidden,
        )
    except FileNotFoundError:
        return "Docker isn't installed, or this program can't find it. Install Docker Desktop"
    except OSError, subprocess.TimeoutExpired:
        return "Docker doesn't answer. Open Docker Desktop, or start it again"
    if ran.returncode and b"permission denied" in ran.stderr.lower():
        return (
            "Docker refuses this program: permission denied. Open Docker Desktop, or on Linux add "
            "yourself to the group docker"
        )
    return "Docker is closed. Open Docker Desktop" if ran.returncode else ""


def _pair(symbol: str) -> str:
    return symbol.removesuffix("USDT") + "/USDT:USDT"


def _delistings(config: Config) -> dict[str, list[list[int]]]:
    """What a generated strategy needs (dsl/codegen.py): when the last candle before each delisting
    opens, and the first one after the next launch."""
    lives, step = universe(), STEP[config.timeframe]

    def candle(t: datetime) -> int:
        return int(t.timestamp()) * 1000 // step * step

    return {
        _pair(p): [
            [candle(a.delisted), candle(b.listed) if b else NEVER]
            for a, b in zip_longest(lives[p], lives[p][1:])
            if a.delisted
        ]
        for p in config.pairs
        if p in lives
    }


def _trade(t: dict[str, Any]) -> Trade:
    return Trade(
        pair=t["pair"].split("/")[0] + "USDT",
        is_short=t["is_short"],
        open_time=datetime.fromtimestamp(t["open_timestamp"] / 1000, UTC),
        close_time=datetime.fromtimestamp(t["close_timestamp"] / 1000, UTC),
        open_price=t["open_rate"],
        close_price=t["close_rate"],
        amount=t["amount"],
        leverage=t["leverage"],
        fee_open=t["fee_open"],
        fee_close=t["fee_close"],
        funding=t["funding_fees"],
        profit=t["profit_abs"],
        exit_reason=t["exit_reason"],
    )


def _drift(text: str) -> dict[str, float] | None:
    """From the output of recursive-analysis: the values that change when only the strategy's own
    warm-up is loaded, and by how much (NaN if missing or zero). None if it has no result."""
    if "No variance on indicator(s) found" in text:
        return {}
    lines = [line for line in text.splitlines() if line.strip()[:1] in ("│", "┃")]
    rows = [[cell.strip() for cell in re.split("[│┃]", line)[1:-1]] for line in lines]
    if not rows or not (own := [c.endswith("(from strategy)") for c in rows[0]]).count(True):
        return None
    values = {row[0]: row[own.index(True)] for row in rows[1:]}
    return {name: float(v.rstrip("%")) / 100 for name, v in values.items() if v != "-"}


def download_days(coins: Sequence[str], first: date, last: date, folder: Path) -> None:
    """See engine/__init__.py. The container sees only this folder, and can only download.

    Freqtrade goes on after the last row that is in the folder already. It also ends without an
    error if a coin or a part of the days is missing.
    """
    folder = folder.resolve()
    (folder / "futures").mkdir(parents=True, exist_ok=True)
    for path in (folder, folder / "futures"):
        path.chmod(0o777)  # the container runs as another user
    cmd = ["docker", "compose", "-f", str(COMPOSE), "run", "--rm", "-T"]
    cmd += [
        "-v",
        f"{folder}:/ft/forward",
        "new-days",
        "--config",
        "/ft/config/binance-futures.json",
    ]
    cmd += ["--datadir", "/ft/forward", "--include-inactive-pairs", "-t", "1m", "5m", "1h"]
    # Freqtrade ends at 00:00 of the second day.
    cmd += ["--timerange", f"{first:%Y%m%d}-{last + timedelta(days=1):%Y%m%d}"]
    cmd += ["--pairs", *map(_pair, coins)]
    try:
        done = subprocess.run(cmd, stdin=subprocess.DEVNULL)  # the human sees what it says
    except FileNotFoundError:
        raise RuntimeError(NO_DOCKER) from None
    if done.returncode != 0:
        raise RuntimeError(
            "the download failed, see the messages above. Check that Docker is running and that "
            "Binance can be reached, and run the same command again. If a file is broken, delete "
            f"{folder} first"
        )


@dataclass(frozen=True)
class _Run:
    process: subprocess.Popen[bytes]
    results: Path
    output: Path

    def wait(self) -> None:
        """In small steps: Windows lets nothing stop us while we wait for a program."""
        while self.process.poll() is None:
            time.sleep(0.2)

    def check(self, complete: bool) -> None:
        """Raise with the end of Freqtrade's output if the run failed or its result is missing."""
        if self.process.returncode != 0 or not complete:
            text = self.output.read_text("utf-8", errors="replace")
            if re.search("error during connect|connect to the docker (daemon|api)", text, re.I):
                raise RuntimeError(
                    "Docker isn't running or can't be reached: start it and try again.\n"
                    + text[-3000:]
                )
            raise RuntimeError(f"Freqtrade failed:\n{text[-3000:]}")


class Freqtrade(Engine):
    def __init__(self, markets: Path, tiers: Path | None = None) -> None:
        """markets: Binance's futures market list, as saved by `make markets` (D-013).

        tiers: a margin table to lay over the one in the image, which has no delisted pairs (D-026).
        """
        self.markets = markets.read_bytes()
        self.tiers = None if tiers is None else tiers.read_bytes()

    def _run(
        self, strategy: Path, config: Config, timerange: Timerange, fee: float | None
    ) -> Result:
        """The strategy class must be named after its file."""
        results = "/ft/run/results"
        args = ["--backtest-directory", results, "--export", "trades", "--cache", "none"]
        args += [] if fee is None else ["--fee", str(fee)]
        with self._started("backtesting", strategy, config, timerange, results, args) as run:
            run.wait()
            last = run.results / ".last_result.json"
            run.check(last.is_file())
            name = json.loads(last.read_text("utf-8"))["latest_backtest"]
            with zipfile.ZipFile(run.results / name) as zf:
                doc = json.loads(zf.read(name.removesuffix(".zip") + ".json"))
        return self._result(doc["strategy"][strategy.stem], config)

    def _hyperopt(
        self, strategy: Path, config: Config, timerange: Timerange, epochs: int, seed: int
    ) -> Generator[Epoch]:
        # shortcut: one epoch at a time (-j 1) saves memory, allow more jobs if it is too slow
        args = ["--epochs", str(epochs), "--random-state", str(seed), "-j", "1"]
        args += ["--spaces", "buy", "--hyperopt-loss", LOSS, "--disable-param-export"]
        results = "/freqtrade/user_data/hyperopt_results"  # where Freqtrade always puts them
        with self._started("hyperopt", strategy, config, timerange, results, args) as run:
            read, ended = 0, False
            while not ended:
                ended = run.process.poll() is not None  # before reading, so nothing is missed
                for log in run.results.glob("*.fthypt"):
                    with log.open("rb") as f:
                        f.seek(read)
                        new = f.read()
                    new = new[: new.rfind(b"\n") + 1]  # the last line may still be written
                    read += len(new)
                    for line in new.splitlines():
                        doc = json.loads(line)
                        result = self._result(doc["results_metrics"], config, f", {LOSS}")
                        metrics = {**result.metrics, "loss": doc["loss"]}
                        yield Epoch(doc["params_dict"], replace(result, metrics=metrics))
                if not ended:
                    time.sleep(1)
            run.check(True)

    def _check_bias(self, strategy: Path, config: Config, timerange: Timerange) -> BiasCheck:
        """Freqtrade's own two checks. Both end with exit code 0 whatever they find."""
        folder = "/ft/run/results"
        run_input = (strategy, config, timerange, folder)
        # It also tries the strategy's own warm-up. 24 candles of 1h always hold a funding event.
        with self._started("recursive-analysis", *run_input, ["--startup-candle", "24"]) as run:
            run.wait()
            text = run.output.read_text("utf-8", errors="replace")
            drift = _drift(text)
            run.check(drift is not None)
        assert drift is not None
        findings = [
            f"{name} is missing or zero when only the warm-up is loaded, but not with more candles"
            if math.isnan(change)
            else f"{name} changes by {change:.1%} when only the warm-up is loaded"
            for name, change in drift.items()
            if not abs(change) <= MAX_DRIFT
        ]
        early = re.findall(r"found lookahead in indicator (\S+)", text)

        # It writes a row only if it checked more than --minimum-trade-amount trades.
        args = ["--minimum-trade-amount", "10", "--targeted-trade-amount", "20"]
        args += ["--lookahead-analysis-exportfilename", f"{folder}/bias.csv"]
        with self._started("lookahead-analysis", *run_input, args) as run:
            run.wait()
            path = run.results / "bias.csv"
            run.check(path.is_file())
            rows = list(csv.DictReader(path.read_text("utf-8").splitlines()))
        if not rows:
            raise ValueError("the look-ahead check needs more than 10 trades in the time range")
        (row,) = rows
        trades, entries, exits = (
            int(row[k]) for k in ("total_signals", "biased_entry_signals", "biased_exit_signals")
        )
        early += [c for c in row["biased_indicators"].split(",") if c and c not in early]
        if early:
            findings.append(f"look-ahead in {', '.join(early)}")
        if entries or exits:
            findings.append(
                f"{entries} entries and {exits} exits of {trades} trades need later candles"
            )
        if row["has_bias"] != "False" and not findings:
            findings.append("Freqtrade reports look-ahead bias")
        return BiasCheck(
            engine=self._name(),
            findings=tuple(findings),
            metrics={"trades": trades, **{f"drift {name}": v for name, v in drift.items()}},
        )

    @contextmanager
    def _started(
        self,
        command: str,
        strategy: Path,
        config: Config,
        timerange: Timerange,
        results: str,
        args: list[str],
    ) -> Iterator[_Run]:
        """Freqtrade in its own container, which never outlives the block."""
        # Unused in backtests, but Freqtrade won't start for Binance futures without the order book.
        price = {"price_side": "same", "use_order_book": True, "order_book_top": 1}
        ft_config = {
            "trading_mode": "futures",
            "margin_mode": "isolated",
            "dry_run": True,
            "stake_currency": "USDT",
            "stake_amount": config.stake_amount,
            "dry_run_wallet": config.wallet,
            "max_open_trades": config.max_open_trades,
            "timeframe": config.timeframe,
            "dataformat_ohlcv": "feather",
            "exchange": {
                "name": "binance",
                "pair_whitelist": [_pair(p) for p in config.pairs],
                "ccxt_config": {  # the futures list only, from the container's own web server
                    "options": {"fetchMarkets": {"types": ["linear"]}},
                    "urls": {"api": {"fapiPublic": "http://127.0.0.1:8000"}},
                },
            },
            "pairlists": [{"method": "StaticPairList"}],
            "entry_pricing": price,
            "exit_pricing": price,
            "delistings": _delistings(config),  # not Freqtrade's: read by the generated strategy
        }
        # Freqtrade includes the candle at the end of its range; ours is excluded.
        start, end = int(timerange.start.timestamp()), int(timerange.end.timestamp()) - 1
        # Windows can't delete a file that a container still holds: that is no reason to fail.
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            conf, folder = Path(tmp) / "config.json", Path(tmp) / "results"
            conf.write_text(json.dumps(ft_config), encoding="utf-8")
            markets = Path(tmp) / "markets"
            markets.mkdir()
            (markets / "exchangeInfo").write_bytes(self.markets)
            extra = []
            if self.tiers is not None:
                (Path(tmp) / "tiers.json").write_bytes(self.tiers)
                extra = [(Path(tmp) / "tiers.json", f"{TIERS}:ro")]
            folder.mkdir()
            folder.chmod(0o777)  # the container runs as another user
            name = f"valain-{uuid4().hex}"
            cmd = ["docker", "compose", "-f", str(COMPOSE), "run", "--rm", "-T", "--name", name]
            for source, target in [
                (conf, "/ft/run/config.json:ro"),
                (strategy.resolve(), f"/ft/run/strategies/{strategy.name}:ro"),
                (config.snapshot.resolve(), "/ft/run/snapshot:ro"),
                (markets, "/ft/run/markets:ro"),
                (folder, results),
                *extra,
            ]:
                cmd += ["-v", f"{source}:{target}"]
            cmd += ["offline", command, "--config", "/ft/run/config.json"]
            cmd += ["--strategy", strategy.stem, "--strategy-path", "/ft/run/strategies"]
            cmd += ["--datadir", "/ft/run/snapshot", "--timerange", f"{start}-{end}", *args]
            with (Path(tmp) / "output.txt").open("w+b") as output:
                # The input is a lifeline, see docker-compose.yml. It must not be our own, because
                # the MCP server gets its messages there.
                try:
                    process = subprocess.Popen(
                        cmd, stdin=subprocess.PIPE, stdout=output, stderr=subprocess.STDOUT
                    )
                except FileNotFoundError:
                    raise RuntimeError(NO_DOCKER) from None
                try:
                    yield _Run(process, folder, Path(output.name))
                finally:
                    while process.poll() is None:  # again if it was still being created
                        rm = ["docker", "rm", "-f", name]
                        subprocess.run(rm, stdin=subprocess.DEVNULL, capture_output=True)
                        time.sleep(0.5)

    def _name(self) -> str:
        image = re.search(r"freqtradeorg/freqtrade:\S+", COMPOSE.read_text("utf-8"))
        assert image is not None
        name = f"{image[0]} on binance, market list {hashlib.sha256(self.markets).hexdigest()}"
        if self.tiers is not None:
            name += f", margin table {hashlib.sha256(self.tiers).hexdigest()}"
        return name

    def _result(self, stats: dict[str, Any], config: Config, how: str = "") -> Result:
        # Freqtrade only logs a warning when it drops a pair (not listed, or no data in the range).
        if dropped := {_pair(p) for p in config.pairs} - set(stats["pairlist"]):
            raise ValueError(f"Freqtrade skipped {sorted(dropped)} (Rule D4)")
        return Result(
            engine=f"{self._name()}{how}",
            trades=tuple(_trade(t) for t in stats["trades"]),
            metrics={
                k: v
                for k, v in stats.items()
                if isinstance(v, (int, float)) and not isinstance(v, bool)
            },
        )
