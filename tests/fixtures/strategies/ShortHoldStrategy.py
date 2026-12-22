"""Hand-written test strategy for the P3.2 adapter test only. Never enters a verdict (Rule I3).

Holds one 2x short from 2025-12-30 01:00 to 12:00 (signals sit one 5m candle earlier).
"""

from freqtrade.strategy import IStrategy
from pandas import DataFrame, Timestamp


class ShortHoldStrategy(IStrategy):
    INTERFACE_VERSION = 3
    timeframe = "5m"
    can_short = True
    minimal_roi = {"0": 100}
    stoploss = -0.99
    startup_candle_count = 0

    def leverage(self, *args: object, **kwargs: object) -> float:
        return 2.0

    def populate_indicators(self, dataframe: DataFrame, metadata: dict) -> DataFrame:
        return dataframe

    def populate_entry_trend(self, dataframe: DataFrame, metadata: dict) -> DataFrame:
        signal = Timestamp("2025-12-30 00:55", tz="UTC")
        dataframe.loc[dataframe["date"] == signal, "enter_short"] = 1
        return dataframe

    def populate_exit_trend(self, dataframe: DataFrame, metadata: dict) -> DataFrame:
        signal = Timestamp("2025-12-30 11:55", tz="UTC")
        dataframe.loc[dataframe["date"] == signal, "exit_short"] = 1
        return dataframe
