"""Détention filtrée : on détient tant que le cours est au-dessus de sa moyenne longue et qu'elle monte, on sort dessous."""
from pandas import DataFrame

from freqtrade.strategy import CategoricalParameter, IStrategy


class FiltreTendance(IStrategy):
    INTERFACE_VERSION = 3
    timeframe = "1h"
    can_short = False
    minimal_roi = {"0": 10}
    stoploss = -0.15
    startup_candle_count = 1464  # plus longue moyenne (1440) + pente sur 24 h
    process_only_new_candles = True

    moyenne = CategoricalParameter([168, 336, 500, 720, 1000, 1440], default=336, space="buy")
    marge = CategoricalParameter([0.0, 0.02, 0.04, 0.06], default=0.02, space="sell")

    def populate_indicators(self, dataframe: DataFrame, metadata: dict) -> DataFrame:
        for n in self.moyenne.range:
            dataframe[f"sma{n}"] = dataframe["close"].rolling(n).mean()
        return dataframe

    def populate_entry_trend(self, dataframe: DataFrame, metadata: dict) -> DataFrame:
        sma = dataframe[f"sma{self.moyenne.value}"]
        dataframe.loc[(dataframe["close"] > sma) & (sma > sma.shift(24))
                      & (dataframe["volume"] > 0), "enter_long"] = 1
        return dataframe

    def populate_exit_trend(self, dataframe: DataFrame, metadata: dict) -> DataFrame:
        sma = dataframe[f"sma{self.moyenne.value}"]
        dataframe.loc[(dataframe["close"] < sma * (1 - self.marge.value))
                      & (dataframe["volume"] > 0), "exit_long"] = 1
        return dataframe
