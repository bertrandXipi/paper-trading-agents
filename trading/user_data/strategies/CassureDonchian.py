"""Cassure (méthode « tortues ») : achat au-dessus du plus haut des N dernières heures, vente sous le plus bas des M dernières."""
from pandas import DataFrame

from freqtrade.strategy import CategoricalParameter, IStrategy


class CassureDonchian(IStrategy):
    INTERFACE_VERSION = 3
    timeframe = "1h"
    can_short = False
    minimal_roi = {"0": 10}
    stoploss = -0.10
    startup_candle_count = 510
    process_only_new_candles = True

    entree = CategoricalParameter([24, 48, 96, 168, 240, 336, 504], default=48, space="buy")
    sortie = CategoricalParameter([12, 24, 48, 96, 168, 240], default=24, space="sell")

    def populate_indicators(self, dataframe: DataFrame, metadata: dict) -> DataFrame:
        # shift(1) : on compare à la fenêtre passée, jamais à la bougie en cours
        for n in self.entree.range:
            dataframe[f"haut{n}"] = dataframe["high"].rolling(n).max().shift(1)
        for m in self.sortie.range:
            dataframe[f"bas{m}"] = dataframe["low"].rolling(m).min().shift(1)
        return dataframe

    def populate_entry_trend(self, dataframe: DataFrame, metadata: dict) -> DataFrame:
        dataframe.loc[(dataframe["close"] > dataframe[f"haut{self.entree.value}"])
                      & (dataframe["volume"] > 0), "enter_long"] = 1
        return dataframe

    def populate_exit_trend(self, dataframe: DataFrame, metadata: dict) -> DataFrame:
        dataframe.loc[(dataframe["close"] < dataframe[f"bas{self.sortie.value}"])
                      & (dataframe["volume"] > 0), "exit_long"] = 1
        return dataframe
