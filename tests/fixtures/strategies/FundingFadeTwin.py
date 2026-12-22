"""Hand-written twin of `funding_fade` in dsl.md, for the P4.3 test only. Never enters a verdict
(Rule I3). Uses TA-Lib on purpose, not the generator's functions.
"""

import talib.abstract as ta
from freqtrade.persistence import Trade
from freqtrade.strategy import IStrategy
from pandas import DataFrame


class FundingFadeTwin(IStrategy):
    INTERFACE_VERSION = 3
    timeframe = "1h"
    can_short = True
    minimal_roi = {"4320": -1}
    stoploss = -0.06
    startup_candle_count = 248
    use_custom_roi = True

    def custom_roi(self, trade: Trade, **kwargs: object) -> float:
        """The price has to move 6%; funding, which Freqtrade adds to the profit, doesn't count."""
        return 0.06 + trade.funding_fees / trade.open_trade_value

    def populate_indicators(self, dataframe: DataFrame, metadata: dict) -> DataFrame:
        funding = self.dp.get_pair_dataframe(metadata["pair"], "1h", candle_type="funding_rate")
        dataframe = dataframe.merge(funding[["date", "funding_rate"]], on="date", how="left")
        dataframe["funding_rate"] = dataframe["funding_rate"].ffill()
        mean = ta.SMA(dataframe, timeperiod=48)
        dataframe["stretch"] = (dataframe["close"] - mean) / ta.ATR(dataframe, timeperiod=24)
        return dataframe

    def populate_entry_trend(self, dataframe: DataFrame, metadata: dict) -> DataFrame:
        costly = dataframe["funding_rate"] > 0.0005
        dataframe.loc[costly & (dataframe["stretch"] > 2), "enter_short"] = 1
        return dataframe

    def populate_exit_trend(self, dataframe: DataFrame, metadata: dict) -> DataFrame:
        done = (dataframe["funding_rate"] <= 0) | (dataframe["stretch"] < 0)
        dataframe.loc[done, "exit_short"] = 1
        return dataframe
