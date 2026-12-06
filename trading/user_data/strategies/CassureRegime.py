"""Cassure de Donchian, mais seulement quand BTC est au-dessus de sa moyenne longue (marché haussier).

Idée : les cassures paient en tendance et se font piéger en marché baissier ; le filtre BTC coupe
les entrées pendant les krachs (2022). La sortie reste la cassure basse, même si le filtre se coupe.
"""
from pandas import DataFrame

from freqtrade.strategy import CategoricalParameter, IStrategy, merge_informative_pair


class CassureRegime(IStrategy):
    INTERFACE_VERSION = 3
    timeframe = "1h"
    can_short = False
    minimal_roi = {"0": 10}
    stoploss = -0.10
    startup_candle_count = 2400
    process_only_new_candles = True

    entree = CategoricalParameter([24, 48, 96, 168, 240, 336, 504], default=168, space="buy")
    regime = CategoricalParameter([720, 1440, 2400], default=1440, space="buy")
    sortie = CategoricalParameter([12, 24, 48, 96, 168, 240], default=24, space="sell")

    def informative_pairs(self):
        return [("BTC/USDT", self.timeframe)]

    def populate_indicators(self, dataframe: DataFrame, metadata: dict) -> DataFrame:
        for n in self.entree.range:
            dataframe[f"haut{n}"] = dataframe["high"].rolling(n).max().shift(1)
        for m in self.sortie.range:
            dataframe[f"bas{m}"] = dataframe["low"].rolling(m).min().shift(1)
        btc = self.dp.get_pair_dataframe("BTC/USDT", self.timeframe)[["date", "close"]].copy()
        for r in self.regime.range:
            btc[f"haussier{r}"] = (btc["close"] > btc["close"].rolling(r).mean()).astype(int)
        btc = btc.drop(columns="close")
        dataframe = merge_informative_pair(dataframe, btc, self.timeframe, self.timeframe, ffill=True)
        return dataframe

    def populate_entry_trend(self, dataframe: DataFrame, metadata: dict) -> DataFrame:
        dataframe.loc[(dataframe["close"] > dataframe[f"haut{self.entree.value}"])
                      & (dataframe[f"haussier{self.regime.value}_{self.timeframe}"] == 1)
                      & (dataframe["volume"] > 0), "enter_long"] = 1
        return dataframe

    def populate_exit_trend(self, dataframe: DataFrame, metadata: dict) -> DataFrame:
        dataframe.loc[(dataframe["close"] < dataframe[f"bas{self.sortie.value}"])
                      & (dataframe["volume"] > 0), "exit_long"] = 1
        return dataframe
