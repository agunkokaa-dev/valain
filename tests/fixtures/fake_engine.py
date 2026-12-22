"""A fake engine for tests: returns the trades it is given and remembers its calls."""

from pathlib import Path

from valain.engine.base import Config, Engine, Result, Timerange, Trade


class FakeEngine(Engine):
    def __init__(self, *trades: Trade) -> None:
        self.trades = trades
        self.calls: list[tuple[Path, Config, Timerange]] = []

    def _run(self, strategy: Path, config: Config, timerange: Timerange) -> Result:
        self.calls.append((strategy, config, timerange))
        return Result("fake 1", self.trades, {"profit": sum(t.profit for t in self.trades)})
