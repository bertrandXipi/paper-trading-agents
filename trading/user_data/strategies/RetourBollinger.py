"""Retour à la moyenne : achat sous la bande de Bollinger basse avec RSI bas, vente au retour sur la moyenne."""
import talib.abstract as ta
from pandas import DataFrame

from freqtrade.strategy import CategoricalParameter, IntParameter, IStrategy


class RetourBollinger(IStrategy):
    INTERFACE_VERSION = 3
    timeframe = "1h"
    can_short = False
    minimal_roi = {"0": 0.10}
    stoploss = -0.08
    startup_candle_count = 50
    process_only_new_candles = True

    ecart = CategoricalParameter([1.5, 2.0, 2.5, 3.0], default=2.0, space="buy")
    rsi_achat = IntParameter(20, 40, default=30, space="buy")

    def populate_indicators(self, dataframe: DataFrame, metadata: dict) -> DataFrame:
        dataframe["rsi"] = ta.RSI(dataframe, timeperiod=14)
        dataframe["moyenne"] = dataframe["close"].rolling(20).mean()
        dataframe["ecart_type"] = dataframe["close"].rolling(20).std()
        return dataframe

    def populate_entry_trend(self, dataframe: DataFrame, metadata: dict) -> DataFrame:
        bande_basse = dataframe["moyenne"] - self.ecart.value * dataframe["ecart_type"]
        dataframe.loc[(dataframe["close"] < bande_basse)
                      & (dataframe["rsi"] < self.rsi_achat.value)
                      & (dataframe["volume"] > 0), "enter_long"] = 1
        return dataframe

    def populate_exit_trend(self, dataframe: DataFrame, metadata: dict) -> DataFrame:
        dataframe.loc[(dataframe["close"] > dataframe["moyenne"]) & (dataframe["volume"] > 0), "exit_long"] = 1
        return dataframe
