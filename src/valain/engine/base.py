"""Engine interface (P3.1): the only way the rest of the code runs a backtest (Rule F4).

Engine.run() holds the rules every engine must obey; an engine only implements _run().
Nothing here is specific to Freqtrade: pairs are exchange symbols such as BTCUSDT.
"""

import json
from abc import ABC, abstractmethod
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import final

from valain.data_guard.holdout import HOLDOUT_START
from valain.data_guard.snapshot import verify_snapshot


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


class Engine(ABC):
    @final
    def run(self, strategy: Path, config: Config, timerange: Timerange) -> Result:
        """Backtest one strategy file on a verified snapshot. Raises ValueError on any breach."""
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
