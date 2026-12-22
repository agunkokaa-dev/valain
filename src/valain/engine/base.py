"""Engine interface (P3.1): the only way the rest of the code runs a backtest (Rule F4).

Engine.run() holds the rules every engine must obey and logs every run in the trial registry
(Rules I1, I2); an engine only implements _run().
Nothing here is specific to Freqtrade: pairs are exchange symbols such as BTCUSDT.
"""

import hashlib
import json
import math
from abc import ABC, abstractmethod
from collections.abc import Mapping
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import final

from valain.data_guard.holdout import HOLDOUT_START
from valain.data_guard.snapshot import verify_snapshot
from valain.registry.trials import Registry

REAL_SNAPSHOTS = Path(__file__).resolve().parents[3] / "data" / "snapshots"


@dataclass(frozen=True)
class Config:
    snapshot: Path  # data/snapshots/<hash>
    pairs: tuple[str, ...]
    timeframe: str
    max_open_trades: int
    stake_amount: float  # USDT per trade
    wallet: float  # starting balance in USDT


@dataclass(frozen=True)
class Timerange:
    start: datetime  # included, UTC
    end: datetime  # excluded, UTC


@dataclass(frozen=True)
class Trade:
    pair: str
    is_short: bool
    open_time: datetime
    close_time: datetime
    open_price: float
    close_price: float
    amount: float  # in the base coin
    leverage: float
    fee_open: float  # as a fraction of the traded value
    fee_close: float
    funding: float  # USDT over the whole trade: received > 0, paid < 0
    profit: float  # USDT, after fees and funding
    exit_reason: str


@dataclass(frozen=True)
class Result:
    engine: str  # name and version, for the record (Rule I5)
    trades: tuple[Trade, ...]
    metrics: Mapping[str, float]  # as the engine reports them; verdicts use the trades


def _iso(t: datetime) -> str:
    return t.astimezone(UTC).isoformat().replace("+00:00", "Z")


class Engine(ABC):
    @final
    def run(self, strategy: Path, config: Config, timerange: Timerange, registry: Path) -> Result:
        """Backtest one strategy file on a verified snapshot. Raises ValueError on any breach.

        registry: the folder with main/ and dev/. Runs on real snapshots are logged in main, all
        others in dev. Input that is refused before the engine starts is not a trial.
        """
        if not timerange.start < timerange.end <= HOLDOUT_START:
            raise ValueError(f"{timerange} is empty or reaches into the holdout ({HOLDOUT_START})")
        if not strategy.is_file():
            raise ValueError(f"no strategy file at {strategy}")
        verify_snapshot(config.snapshot)
        record = config.snapshot.with_name(f"{config.snapshot.name}.json")
        known = json.loads(record.read_text("utf-8"))["pairs"]
        if not config.pairs or (unknown := set(config.pairs) - set(known)):
            raise ValueError(
                f"pairs {sorted(unknown) if config.pairs else '(none)'} are not in "
                f"snapshot {config.snapshot.name}"
            )

        real = config.snapshot.resolve().is_relative_to(REAL_SNAPSHOTS)
        log = Registry(registry / ("main" if real else "dev") / "trials.jsonl")
        settings = asdict(config)
        del settings["snapshot"]
        trial = log.start(
            {
                "kind": "backtest",
                "strategy": {
                    "name": strategy.stem,
                    "sha256": hashlib.sha256(strategy.read_bytes()).hexdigest(),
                },
                "config": settings,
                "snapshot": config.snapshot.name,
                "timerange": [_iso(timerange.start), _iso(timerange.end)],
            }
        )
        try:
            result = self._checked_run(strategy, config, timerange)
        except BaseException as e:  # Ctrl+C too: an aborted run is still a trial
            log.finish(trial, "failed", {"error": f"{type(e).__name__}: {e}"[-1000:]})
            raise
        trades = json.dumps([asdict(t) for t in result.trades], sort_keys=True, default=_iso)
        log.finish(
            trial,
            "ok",
            {
                "engine": result.engine,
                "metrics": {k: v if math.isfinite(v) else None for k, v in result.metrics.items()},
                "trades": len(result.trades),
                "trades_sha256": hashlib.sha256(trades.encode("utf-8")).hexdigest(),
            },
        )
        return result

    def _checked_run(self, strategy: Path, config: Config, timerange: Timerange) -> Result:
        result = self._run(strategy, config, timerange)
        for t in result.trades:
            if t.pair not in config.pairs:
                raise ValueError(f"{result.engine} traded a pair it was not given: {t}")
            if not timerange.start <= t.open_time <= t.close_time <= timerange.end:
                raise ValueError(f"{result.engine} traded outside {timerange}: {t}")
        return result

    @abstractmethod
    def _run(self, strategy: Path, config: Config, timerange: Timerange) -> Result:
        """Run the backtest. Called only by run(), after its checks."""
