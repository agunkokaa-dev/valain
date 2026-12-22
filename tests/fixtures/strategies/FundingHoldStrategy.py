"""Hand-written test strategy for the P1.5 funding test only. Never enters a verdict (Rule I3).

Holds one long from 2026-01-01 00:00 to 2026-01-05 00:00. Backtests fill at the open of the
candle after the signal, so the signals sit one 5m candle earlier.
"""

from freqtrade.strategy import IStrategy
from pandas import DataFrame, Timestamp

ENTRY_SIGNAL = Timestamp("2025-12-31 23:55", tz="UTC")
EXIT_SIGNAL = Timestamp("2026-01-04 23:55", tz="UTC")


class FundingHoldStrategy(IStrategy):
    INTERFACE_VERSION = 3
    timeframe = "5m"
    can_short = True
    minimal_roi = {"0": 100}
    stoploss = -0.99
    startup_candle_count = 0

    def populate_indicators(self, dataframe: DataFrame, metadata: dict) -> DataFrame:
        return dataframe

    def populate_entry_trend(self, dataframe: DataFrame, metadata: dict) -> DataFrame:
        dataframe.loc[dataframe["date"] == ENTRY_SIGNAL, "enter_long"] = 1
        return dataframe

    def populate_exit_trend(self, dataframe: DataFrame, metadata: dict) -> DataFrame:
        dataframe.loc[dataframe["date"] == EXIT_SIGNAL, "exit_long"] = 1
        return dataframe
