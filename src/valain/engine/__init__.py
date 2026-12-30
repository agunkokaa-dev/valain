"""The backtest engine behind an interface (Rule F4). See README.md."""

from collections.abc import Sequence
from datetime import date
from pathlib import Path

from valain.engine.base import Engine


def default(markets: Path, tiers: Path | None = None) -> Engine:
    """The engine that Valain uses. markets: the market list, as saved by `make markets`.

    tiers: a margin table in place of the engine's own, as `make listing` writes it (D-026).
    """
    from valain.engine.freqtrade_adapter import Freqtrade

    return Freqtrade(markets, tiers)


def download_days(coins: Sequence[str], first: date, last: date, folder: Path) -> None:
    """Download these days (UTC, both included) into folder/futures: candles of 1m, 5m and 1h,
    mark price and funding (L.8). Check the files afterwards: a missing coin is no error here."""
    from valain.engine import freqtrade_adapter

    freqtrade_adapter.download_days(coins, first, last, folder)


def ready() -> str:
    """What the human has to do before the engine can run, or "" if it could run now (P10.26)."""
    from valain.engine import freqtrade_adapter

    return freqtrade_adapter.ready()
