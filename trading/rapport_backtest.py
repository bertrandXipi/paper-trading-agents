#!/usr/bin/env python3
"""Met en forme le dernier backtest freqtrade (sortie/backtest_brut.txt) dans sortie/backtest.md."""
import re
import sys
from pathlib import Path

ICI = Path(__file__).resolve().parent
brut = (ICI / "sortie" / "backtest_brut.txt").read_text(encoding="utf-8")
if "SUMMARY METRICS" not in brut:
    sys.exit("Pas de résumé dans backtest_brut.txt : le backtest a échoué.")

GARDER = {
    "Backtesting from": "Début", "Backtesting to": "Fin",
    "Total/Daily Avg Trades": "Trades (total / par jour)",
    "Starting balance": "Capital fictif de départ", "Final balance": "Capital final",
    "Total profit %": "Résultat du bot", "Market change": "Variation du marché (détention)",
    "Max % of account underwater": "Perte maximale depuis un sommet",
    "Profit factor": "Profit factor", "Mean profit p-value": "p-value du gain moyen",
    "Best trade": "Meilleur trade", "Worst trade": "Pire trade",
}
valeurs = {}
for ligne in brut.splitlines():
    m = re.match(r"│ (.+?)\s+│ (.+?)\s+│$", ligne)
    if m and m.group(1) in GARDER and GARDER[m.group(1)] not in valeurs:
        valeurs[GARDER[m.group(1)]] = m.group(2)

def pourcent(texte):
    return float(texte.rstrip("%"))

bot, marche = pourcent(valeurs["Résultat du bot"]), pourcent(valeurs["Variation du marché (détention)"])
verdict = ("le bot fait MIEUX que la détention" if bot > marche
           else "le bot fait MOINS BIEN que la détention")
l = ["# Backtest TendanceRsi — 90 jours", "",
     f"**Verdict : {verdict}** ({bot:+.2f} % contre {marche:+.2f} % pour le marché).", "",
     "| indicateur | valeur |", "|---|---|"]
l += [f"| {k} | {v} |" for k, v in valeurs.items()]
l += ["", "Lecture :",
      "- « Variation du marché » = moyenne de la variation des paires suivies sur la période (ce qu'aurait fait la détention).",
      "- Une p-value proche de 1 signifie que le gain moyen ne se distingue pas du hasard.",
      "- Un backtest se fait sur le passé : il ne prouve rien pour la suite, il sert à éliminer.", ""]
(ICI / "sortie" / "backtest.md").write_text("\n".join(l), encoding="utf-8")
print(f"backtest.md écrit : bot {bot:+.2f} % / marché {marche:+.2f} %")
