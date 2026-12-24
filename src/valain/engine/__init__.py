"""The backtest engine behind an interface (Rule F4). See README.md."""

from pathlib import Path

from valain.engine.base import Engine


def default(markets: Path) -> Engine:
    """The engine that Valain uses. markets: the market list, as saved by `make markets`."""
    from valain.engine.freqtrade_adapter import Freqtrade

    return Freqtrade(markets)
