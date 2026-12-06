"""Outils communs aux tests : bot fictif jetable (config + base sqlite au format freqtrade)."""
import json
import shutil
import sqlite3
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path

TRADING = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(TRADING))
sys.path.insert(0, str(TRADING / "agents"))

PAIRES = ["BTC/USDT", "ETH/USDT", "SOL/USDT", "BNB/USDT"]
COURS = {"BTC/USDT": 80000.0, "ETH/USDT": 2300.0, "SOL/USDT": 100.0, "BNB/USDT": 700.0}


class BotJetable:
    """Dossier temporaire : regles_controle.json + config + base d'un bot « agents » de test."""

    def __init__(self, capital=50, mise_max=12, positions_max=4, dry_run=True):
        self.dossier = Path(tempfile.mkdtemp(prefix="bot-test-"))
        self.config_path = self.dossier / "bot" / "config.json"
        self.base_path = self.dossier / "bot" / "tradesv3.dryrun.sqlite"
        self.config_path.parent.mkdir()
        self.config = {"dry_run": dry_run, "dry_run_wallet": capital, "trading_mode": "spot",
                       "stake_currency": "USDT", "max_open_trades": positions_max,
                       "exchange": {"name": "binance", "key": "", "secret": "", "pair_whitelist": PAIRES}}
        self.ecrire_config()
        self.regles = {"peremption_minutes": 15, "avance_max_secondes": 60, "perte_cumulee_max_pct": 10,
                       "bots": {"agents": {"config": "bot/config.json", "base": "bot/tradesv3.dryrun.sqlite",
                                           "mise_max_usdt": mise_max, "mise_min_usdt": 6,
                                           "positions_max": positions_max, "paires": PAIRES}}}
        self.regles_path = self.dossier / "regles.json"
        self.regles_path.write_text(json.dumps(self.regles), encoding="utf-8")
        self.journal = self.dossier / "controle.jsonl"
        self.arret = self.dossier / "arret.json"
        con = sqlite3.connect(self.base_path)
        con.execute("CREATE TABLE trades (id INTEGER PRIMARY KEY, pair TEXT, is_open BOOLEAN, "
                    "stake_amount REAL, open_rate REAL, amount REAL, close_profit_abs REAL)")
        con.commit()
        con.close()

    def ecrire_config(self):
        self.config_path.write_text(json.dumps(self.config), encoding="utf-8")

    def ajouter_trade(self, paire, mise, ouvert=True, prix=None, profit=None):
        prix = prix or COURS[paire]
        con = sqlite3.connect(self.base_path)
        con.execute("INSERT INTO trades (pair, is_open, stake_amount, open_rate, amount, close_profit_abs) "
                    "VALUES (?, ?, ?, ?, ?, ?)", (paire, 1 if ouvert else 0, mise, prix, mise / prix, profit))
        con.commit()
        con.close()

    def nettoyer(self):
        shutil.rmtree(self.dossier, ignore_errors=True)


def maintenant():
    return datetime.now(timezone.utc).replace(microsecond=0)


def proposition(**modifs):
    p = {"id": "test-0001-abcd", "cree_le": maintenant().isoformat(), "bot": "agents",
         "action": "acheter", "paire": "BTC/USDT", "mise_usdt": 10.0,
         "justification": "test", "source": "agents"}
    p.update(modifs)
    return p
