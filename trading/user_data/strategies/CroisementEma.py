"""Suivi de tendance : achat quand l'EMA rapide croise au-dessus de l'EMA lente, vente au croisement inverse."""
import talib.abstract as ta
from pandas import DataFrame

import freqtrade.vendor.qtpylib.indicators as qtpylib
from freqtrade.strategy import CategoricalParameter, IStrategy


class CroisementEma(IStrategy):
    INTERFACE_VERSION = 3
    timeframe = "1h"
    can_short = False
    minimal_roi = {"0": 10}  # pas d'objectif de gain : on sort sur signal
    stoploss = -0.10
    startup_candle_count = 500
    process_only_new_candles = True

    ema_rapide = CategoricalParameter([8, 12, 20, 30, 50], default=12, space="buy")
    ema_lente = CategoricalParameter([50, 80, 100, 150, 200, 300, 400], default=100, space="buy")

    def populate_indicators(self, dataframe: DataFrame, metadata: dict) -> DataFrame:
        for p in set(self.ema_rapide.range) | set(self.ema_lente.range):
            dataframe[f"ema{p}"] = ta.EMA(dataframe, timeperiod=p)
        return dataframe

    def populate_entry_trend(self, dataframe: DataFrame, metadata: dict) -> DataFrame:
        rapide, lente = dataframe[f"ema{self.ema_rapide.value}"], dataframe[f"ema{self.ema_lente.value}"]
        dataframe.loc[qtpylib.crossed_above(rapide, lente) & (dataframe["volume"] > 0), "enter_long"] = 1
        return dataframe

    def populate_exit_trend(self, dataframe: DataFrame, metadata: dict) -> DataFrame:
        rapide, lente = dataframe[f"ema{self.ema_rapide.value}"], dataframe[f"ema{self.ema_lente.value}"]
        dataframe.loc[qtpylib.crossed_below(rapide, lente) & (dataframe["volume"] > 0), "exit_long"] = 1
        return dataframe
