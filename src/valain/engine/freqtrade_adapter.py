"""Freqtrade adapter (P3.2): runs the pinned Freqtrade in Docker through its CLI (Rules F2, F4).

Each run gets its own container that sees only the strategy file, the verified snapshot, a
generated config without keys (Rule S1) and an empty results folder.
"""

import json
import re
import subprocess
import tempfile
import zipfile
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from valain.engine.base import Config, Engine, Result, Timerange, Trade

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


class Freqtrade(Engine):
    def __init__(self, exchange: str = "binance") -> None:
        """exchange: where Freqtrade gets its market list, fees and leverage tiers."""
        self.exchange = exchange

    def _run(self, strategy: Path, config: Config, timerange: Timerange) -> Result:
        """The strategy class must be named after its file."""
        image = re.search(r"freqtradeorg/freqtrade:\S+", COMPOSE.read_text("utf-8"))
        assert image is not None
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
            conf, results = Path(tmp) / "config.json", Path(tmp) / "results"
            conf.write_text(json.dumps(ft_config), encoding="utf-8")
            results.mkdir()
            results.chmod(0o777)  # the container runs as another user
            cmd = ["docker", "compose", "-f", str(COMPOSE), "run", "--rm", "-T"]
            for source, target in [
                (conf, "config.json:ro"),
                (strategy.resolve(), f"strategies/{strategy.name}:ro"),
                (config.snapshot.resolve(), "snapshot:ro"),
                (results, "results"),
            ]:
                cmd += ["-v", f"{source}:/ft/run/{target}"]
            cmd += ["freqtrade", "backtesting", "--config", "/ft/run/config.json"]
            cmd += ["--strategy", strategy.stem, "--strategy-path", "/ft/run/strategies"]
            cmd += ["--datadir", "/ft/run/snapshot", "--timerange", f"{start}-{end}"]
            cmd += ["--backtest-directory", "/ft/run/results", "--export", "trades"]
            cmd += ["--cache", "none"]
            done = subprocess.run(
                cmd,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                encoding="utf-8",
                errors="replace",
            )
            last = results / ".last_result.json"
            if done.returncode != 0 or not last.is_file():
                raise RuntimeError(f"Freqtrade failed:\n{done.stdout[-3000:]}")
            name = json.loads(last.read_text("utf-8"))["latest_backtest"]
            with zipfile.ZipFile(results / name) as zf:
                doc = json.loads(zf.read(name.removesuffix(".zip") + ".json"))
        stats = doc["strategy"][strategy.stem]

        # Freqtrade only logs a warning when it drops a pair (delisted, or no data in the range).
        if dropped := {_pair(p) for p in config.pairs} - set(stats["pairlist"]):
            raise ValueError(f"Freqtrade on {self.exchange} skipped {sorted(dropped)} (Rule D4)")
        return Result(
            engine=f"{image[0]} on {self.exchange}",
            trades=tuple(_trade(t) for t in stats["trades"]),
            metrics={
                k: v
                for k, v in stats.items()
                if isinstance(v, (int, float)) and not isinstance(v, bool)
            },
        )
