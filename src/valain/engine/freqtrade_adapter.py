"""Freqtrade adapter (P3.2): runs the pinned Freqtrade in Docker through its CLI (Rules F2, F4).

Each run gets its own container that sees only the strategy file, the verified snapshot, a
generated config without keys (Rule S1) and an empty results folder. It is stopped if the run is.
"""

import json
import re
import subprocess
import tempfile
import time
import zipfile
from collections.abc import Generator, Iterator
from contextlib import contextmanager
from dataclasses import dataclass, replace
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from uuid import uuid4

from valain.engine.base import Config, Engine, Epoch, Result, Timerange, Trade

# What a hyperopt optimises: the Sharpe ratio of the daily results, like the verdict (P7.2)
LOSS = "SharpeHyperOptLossDaily"
COMPOSE = Path(__file__).resolve().parents[3] / "freqtrade" / "docker-compose.yml"


def _pair(symbol: str) -> str:
    return symbol.removesuffix("USDT") + "/USDT:USDT"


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


@dataclass(frozen=True)
class _Run:
    process: subprocess.Popen[bytes]
    results: Path
    output: Path

    def check(self, complete: bool) -> None:
        """Raise with the end of Freqtrade's output if the run failed or its result is missing."""
        if self.process.returncode != 0 or not complete:
            text = self.output.read_text("utf-8", errors="replace")
            raise RuntimeError(f"Freqtrade failed:\n{text[-3000:]}")


class Freqtrade(Engine):
    def __init__(self, exchange: str = "binance") -> None:
        """exchange: where Freqtrade gets its market list, fees and leverage tiers."""
        self.exchange = exchange

    def _run(self, strategy: Path, config: Config, timerange: Timerange) -> Result:
        """The strategy class must be named after its file."""
        results = "/ft/run/results"
        args = ["--backtest-directory", results, "--export", "trades", "--cache", "none"]
        with self._started("backtesting", strategy, config, timerange, results, args) as run:
            run.process.wait()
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
                "name": self.exchange,
                "pair_whitelist": [_pair(p) for p in config.pairs],
            },
            "pairlists": [{"method": "StaticPairList"}],
            "entry_pricing": price,
            "exit_pricing": price,
        }
        # Freqtrade includes the candle at the end of its range; ours is excluded.
        start, end = int(timerange.start.timestamp()), int(timerange.end.timestamp()) - 1
        with tempfile.TemporaryDirectory() as tmp:
            conf, folder = Path(tmp) / "config.json", Path(tmp) / "results"
            conf.write_text(json.dumps(ft_config), encoding="utf-8")
            folder.mkdir()
            folder.chmod(0o777)  # the container runs as another user
            name = f"valain-{uuid4().hex}"
            cmd = ["docker", "compose", "-f", str(COMPOSE), "run", "--rm", "-T", "--name", name]
            for source, target in [
                (conf, "/ft/run/config.json:ro"),
                (strategy.resolve(), f"/ft/run/strategies/{strategy.name}:ro"),
                (config.snapshot.resolve(), "/ft/run/snapshot:ro"),
                (folder, results),
            ]:
                cmd += ["-v", f"{source}:{target}"]
            cmd += ["freqtrade", command, "--config", "/ft/run/config.json"]
            cmd += ["--strategy", strategy.stem, "--strategy-path", "/ft/run/strategies"]
            cmd += ["--datadir", "/ft/run/snapshot", "--timerange", f"{start}-{end}", *args]
            with (Path(tmp) / "output.txt").open("w+b") as output:
                process = subprocess.Popen(cmd, stdout=output, stderr=subprocess.STDOUT)
                try:
                    yield _Run(process, folder, Path(output.name))
                finally:
                    while process.poll() is None:  # again if it was still being created
                        subprocess.run(["docker", "rm", "-f", name], capture_output=True)
                        time.sleep(0.5)

    def _result(self, stats: dict[str, Any], config: Config, how: str = "") -> Result:
        image = re.search(r"freqtradeorg/freqtrade:\S+", COMPOSE.read_text("utf-8"))
        assert image is not None
        # Freqtrade only logs a warning when it drops a pair (delisted, or no data in the range).
        if dropped := {_pair(p) for p in config.pairs} - set(stats["pairlist"]):
            raise ValueError(f"Freqtrade on {self.exchange} skipped {sorted(dropped)} (Rule D4)")
        return Result(
            engine=f"{image[0]} on {self.exchange}{how}",
            trades=tuple(_trade(t) for t in stats["trades"]),
            metrics={
                k: v
                for k, v in stats.items()
                if isinstance(v, (int, float)) and not isinstance(v, bool)
            },
        )
