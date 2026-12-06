"""Stratégie de départ volontairement simple, pour valider la chaîne en argent fictif.

Achat : tendance haussière (EMA 50 > EMA 200) et repli (RSI < 35).
Vente : RSI > 70, ou stop à -6 %, ou objectifs de gain dégressifs (minimal_roi).
Ce n'est pas une stratégie « gagnante » : c'est la référence à battre par les suivantes.
"""
import talib.abstract as ta
from pandas import DataFrame

from freqtrade.strategy import IStrategy


class TendanceRsi(IStrategy):
    INTERFACE_VERSION = 3
    timeframe = "1h"
    can_short = False
    minimal_roi = {"0": 0.06, "720": 0.03, "1440": 0.01}
    stoploss = -0.06
    trailing_stop = False
    startup_candle_count = 200
    process_only_new_candles = True

    def populate_indicators(self, dataframe: DataFrame, metadata: dict) -> DataFrame:
        dataframe["ema50"] = ta.EMA(dataframe, timeperiod=50)
        dataframe["ema200"] = ta.EMA(dataframe, timeperiod=200)
        dataframe["rsi"] = ta.RSI(dataframe, timeperiod=14)
        return dataframe

    def populate_entry_trend(self, dataframe: DataFrame, metadata: dict) -> DataFrame:
        dataframe.loc[
            (dataframe["ema50"] > dataframe["ema200"])
            & (dataframe["rsi"] < 35)
            & (dataframe["volume"] > 0),
            "enter_long",
        ] = 1
        return dataframe

    def populate_exit_trend(self, dataframe: DataFrame, metadata: dict) -> DataFrame:
        dataframe.loc[(dataframe["rsi"] > 70) & (dataframe["volume"] > 0), "exit_long"] = 1
        return dataframe
