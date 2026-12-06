"""Stratégie du bot « agents » : n'a AUCUN signal propre. Elle n'entre et ne sort que sur une proposition
acceptée par le contrôle déterministe (boîte aux lettres, voir boite_agents.py). Argent fictif uniquement.

Canal unique : trading/appliquer.py dépose la proposition ; la stratégie revérifie tout dans le conteneur
(arrêt d'urgence, journal du contrôle intact, même identifiant et même empreinte, fraîcheur) avant d'agir.
"""
import logging
import sys
from pathlib import Path

from pandas import DataFrame

from freqtrade.strategy import IStrategy

sys.path.insert(0, str(Path(__file__).resolve().parent))
import boite_agents  # noqa: E402

UD = Path("/freqtrade/user_data")
BOITE = UD / "boite"
JOURNAL = UD / "journaux" / "controle.jsonl"
ARRET = UD / "etat" / "arret_urgence.json"
log = logging.getLogger(__name__)


class ApplicationAgents(IStrategy):
    INTERFACE_VERSION = 3
    timeframe = "1h"
    can_short = False
    minimal_roi = {"0": 10}
    stoploss = -0.10
    startup_candle_count = 1
    process_only_new_candles = False  # relire la boîte à chaque tour (toutes les 5 s)
    use_exit_signal = True

    def bot_loop_start(self, current_time, **kwargs):
        BOITE.mkdir(exist_ok=True)
        self._valides, rejets = boite_agents.propositions_valides(BOITE, JOURNAL, ARRET, current_time)
        for r in rejets:
            log.info("Boîte agents : %s", r)

    def _pour(self, paire, action):
        return next((p for p in getattr(self, "_valides", []) if p["paire"] == paire and p["action"] == action), None)

    def populate_indicators(self, dataframe: DataFrame, metadata: dict) -> DataFrame:
        return dataframe

    def populate_entry_trend(self, dataframe: DataFrame, metadata: dict) -> DataFrame:
        dataframe["enter_long"] = 0
        p = self._pour(metadata["pair"], "acheter")
        if p and len(dataframe):
            dataframe.loc[dataframe.index[-1], "enter_long"] = 1
            dataframe.loc[dataframe.index[-1], "enter_tag"] = p["id"]
        return dataframe

    def populate_exit_trend(self, dataframe: DataFrame, metadata: dict) -> DataFrame:
        dataframe["exit_long"] = 0
        return dataframe

    def custom_stake_amount(self, pair, current_time, current_rate, proposed_stake, min_stake, max_stake,
                            leverage, entry_tag, side, **kwargs):
        p = next((x for x in getattr(self, "_valides", []) if x["id"] == entry_tag), None)
        return float(p["mise_usdt"]) if p else 0.0  # 0 = pas de trade

    def confirm_trade_entry(self, pair, order_type, amount, rate, time_in_force, current_time, entry_tag,
                            side, **kwargs):
        valides, _ = boite_agents.propositions_valides(BOITE, JOURNAL, ARRET, current_time)
        p = next((x for x in valides if x["id"] == entry_tag and x["paire"] == pair and x["action"] == "acheter"), None)
        if p is None:
            log.warning("Boîte agents : entrée %s %s refusée à la confirmation", pair, entry_tag)
            return False
        boite_agents.marquer_appliquee(BOITE, p, f"entrée {pair} {amount:g} @ {rate:g}", current_time)
        return True

    def custom_exit(self, pair, trade, current_time, current_rate, current_profit, **kwargs):
        valides, _ = boite_agents.propositions_valides(BOITE, JOURNAL, ARRET, current_time)
        p = next((x for x in valides if x["paire"] == pair and x["action"] == "vendre"), None)
        if p is None:
            return None
        boite_agents.marquer_appliquee(BOITE, p, f"sortie {pair} @ {current_rate:g}", current_time)
        return f"agents:{p['id']}"[:64]
