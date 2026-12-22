"""Hand-written twin of `trend_pullback` in dsl.md, for the P4.3 test only. Never enters a verdict
(Rule I3). Uses the usual Freqtrade tools (TA-Lib, @informative) on purpose, not the generator's.
"""

import talib.abstract as ta
from freqtrade.strategy import IStrategy, informative
from pandas import DataFrame


class TrendPullbackTwin(IStrategy):
    INTERFACE_VERSION = 3
    timeframe = "5m"
    minimal_roi = {"720": -1}
    stoploss = -0.03
    startup_candle_count = 264

    @informative("1h")
    def populate_indicators_1h(self, dataframe: DataFrame, metadata: dict) -> DataFrame:
        dataframe["trend"] = ta.EMA(dataframe, timeperiod=50)
        return dataframe

    def populate_indicators(self, dataframe: DataFrame, metadata: dict) -> DataFrame:
        dataframe["rsi"] = ta.RSI(dataframe, timeperiod=14)
        return dataframe

    def populate_entry_trend(self, dataframe: DataFrame, metadata: dict) -> DataFrame:
        up = (dataframe["rsi"] > 30) & (dataframe["rsi"].shift(1) <= 30)
        dataframe.loc[(dataframe["close"] > dataframe["trend_1h"]) & up, "enter_long"] = 1
        return dataframe

    def populate_exit_trend(self, dataframe: DataFrame, metadata: dict) -> DataFrame:
        done = (dataframe["rsi"] > 65) | (dataframe["close"] < dataframe["trend_1h"])
        dataframe.loc[done, "exit_long"] = 1
        return dataframe
