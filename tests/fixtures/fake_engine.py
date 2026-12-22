"""A fake engine for tests: returns the trades it is given and remembers its calls."""

from collections.abc import Generator
from pathlib import Path

from valain.engine.base import BiasCheck, Config, Engine, Epoch, Result, Timerange, Trade


class FakeEngine(Engine):
    def __init__(self, *trades: Trade) -> None:
        self.trades = trades
        self.calls: list[tuple[Path, Config, Timerange]] = []
        self.findings: tuple[str, ...] = ()

    def _run(self, strategy: Path, config: Config, timerange: Timerange) -> Result:
        self.calls.append((strategy, config, timerange))
        return Result("fake 1", self.trades, {"profit": sum(t.profit for t in self.trades)})

    def _hyperopt(
        self, strategy: Path, config: Config, timerange: Timerange, epochs: int, seed: int
    ) -> Generator[Epoch]:
        """One epoch per trade, however many were asked for."""
        for n, trade in enumerate(self.trades[:epochs]):
            self.calls.append((strategy, config, timerange))
            yield Epoch({"p_n": n}, Result("fake 1", (trade,), {"loss": float("nan")}))

    def _check_bias(self, strategy: Path, config: Config, timerange: Timerange) -> BiasCheck:
        return BiasCheck("fake 1", self.findings, {"trades": 20, "drift i1": float("nan")})
