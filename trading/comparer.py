#!/usr/bin/env python3
"""Compare les stratégies : réglage (hyperopt) sur la 1re période, jugement sur la 2e, jamais vue.

Usage :
  python3 -I trading/comparer.py               # réglage + backtests
  python3 -I trading/comparer.py --sans-reglage  # backtests seuls, paramètres figés (*.json)
Écrit sortie/comparatif.md, sortie/comparatif.json et journalise chaque commande.
"""
import json
import subprocess
import sys
import zipfile
from datetime import datetime
from pathlib import Path

ICI = Path(__file__).resolve().parent
RESULTATS = ICI / "user_data" / "backtest_results"
STRATEGIES = ICI / "user_data" / "strategies"
JOURNAL = ICI / "sortie" / "comparatif_commandes.log"

REGLAGE = "20241025-20260425"
TEST = "20260425-20261025"
# Règle de sélection fixée dans README.md avant tout résultat.
TRADES_MIN = 30
# (nom, à régler ?) — TendanceRsi est la stratégie du bot en marche : on ne la règle jamais,
# sinon hyperopt écrirait un TendanceRsi.json qui changerait le bot au prochain redémarrage.
CANDIDATES = [
    ("TendanceRsi", False),
    ("CroisementEma", True),
    ("CassureDonchian", True),
    ("RetourBollinger", True),
    ("FiltreTendance", True),
]
CONFIGS = ["--config", "/freqtrade/user_data/config.json",
           "--config", "/freqtrade/user_data/config-comparatif.json"]


def lancer(args):
    commande = ["docker", "compose", "run", "--rm", "--no-deps", "freqtrade", *args]
    with JOURNAL.open("a", encoding="utf-8") as j:
        j.write(f"{datetime.now():%Y-%m-%d %H:%M:%S}  {' '.join(args)}\n")
    fin = subprocess.run(commande, cwd=ICI, capture_output=True, text=True)
    if fin.returncode != 0:
        sys.exit(f"Échec : {' '.join(args)}\n{fin.stdout[-2000:]}\n{fin.stderr[-2000:]}")
    return fin.stdout


def regler(nom):
    # hyperopt refuse un espace sans paramètre : on ne passe que ceux déclarés dans la stratégie.
    code = (STRATEGIES / f"{nom}.py").read_text(encoding="utf-8")
    espaces = [e for e in ("buy", "sell") if f'space="{e}"' in code]
    lancer(["hyperopt", *CONFIGS, "--strategy", nom, "--timerange", REGLAGE,
            "--hyperopt-loss", "SharpeHyperOptLoss", "--spaces", *espaces,
            "--epochs", "150", "--random-state", "42", "-j", "4"])
    # hyperopt écrit le meilleur essai dans strategies/<nom>.json, que backtesting relit ensuite.
    if not (STRATEGIES / f"{nom}.json").exists():
        sys.exit(f"hyperopt n'a pas écrit {nom}.json")


def backtest(nom, periode):
    lancer(["backtesting", *CONFIGS, "--strategy", nom, "--timerange", periode, "--export", "trades"])
    dernier = json.loads((RESULTATS / ".last_result.json").read_text())["latest_backtest"]
    with zipfile.ZipFile(RESULTATS / dernier) as z:
        nom_json = next(n for n in z.namelist() if n.endswith(".json") and not n.endswith("_config.json"))
        s = json.loads(z.read(nom_json))["strategy"][nom]
    return {"resultat": s["profit_total"] * 100, "detention": s["market_change"] * 100,
            "perte_max": s["max_drawdown_account"] * 100, "trades": s["total_trades"],
            "gagnants": s["wins"], "profit_factor": s.get("profit_factor"),
            "debut": s["backtest_start"][:10], "fin": s["backtest_end"][:10], "fichier": dernier}


def verdict(t):
    raisons = []
    if t["resultat"] <= 0:
        raisons.append("résultat ≤ 0")
    if t["resultat"] <= t["detention"]:
        raisons.append("pas mieux que la détention")
    if t["trades"] < TRADES_MIN:
        raisons.append(f"moins de {TRADES_MIN} trades")
    return ("retenue", "") if not raisons else ("écartée", ", ".join(raisons))


def parametres(nom):
    fichier = STRATEGIES / f"{nom}.json"
    if not fichier.exists():
        return "défaut du code"
    p = json.loads(fichier.read_text())["params"]
    return ", ".join(f"{k}={v}" for espace in ("buy", "sell") for k, v in p.get(espace, {}).items())


def main():
    sans_reglage = "--sans-reglage" in sys.argv
    JOURNAL.parent.mkdir(exist_ok=True)
    with JOURNAL.open("a", encoding="utf-8") as j:
        j.write(f"\n=== {datetime.now():%Y-%m-%d %H:%M:%S} comparer.py {'--sans-reglage' if sans_reglage else ''}\n")

    lignes = []
    for nom, a_regler in CANDIDATES:
        if a_regler and not sans_reglage:
            print(f"… réglage {nom} sur {REGLAGE}", flush=True)
            regler(nom)
        print(f"… backtests {nom}", flush=True)
        r, t = backtest(nom, REGLAGE), backtest(nom, TEST)
        etat, pourquoi = verdict(t)
        lignes.append({"strategie": nom, "parametres": parametres(nom),
                       "reglage": r, "test": t, "verdict": etat, "raison": pourquoi})

    (ICI / "sortie" / "comparatif.json").write_text(json.dumps(lignes, indent=1, ensure_ascii=False))
    ecrire_md(lignes, sans_reglage)
    for l in lignes:
        print(f"{l['strategie']:16} test {l['test']['resultat']:+7.2f} % "
              f"(détention {l['test']['detention']:+.2f} %) → {l['verdict']}")


def ecrire_md(lignes, sans_reglage):
    t0 = lignes[0]["test"]
    l = ["# Comparatif des stratégies", "",
         f"Généré le {datetime.now():%d/%m/%Y %H:%M}"
         + (" (paramètres figés, sans nouveau réglage)." if sans_reglage else "."), "",
         f"- Période de réglage : {lignes[0]['reglage']['debut']} → {lignes[0]['reglage']['fin']} "
         "(paramètres cherchés ici).",
         f"- Période de test : {t0['debut']} → {t0['fin']} (jamais vue au réglage, seule à juger).",
         "- Capital fictif 1000 USDT, jusqu'à 8 positions de 1/8, frais Binance inclus.",
         f"- Retenue si, en test : résultat > 0, > détention du panier, et ≥ {TRADES_MIN} trades.", "",
         "## Période de test (celle qui juge)", "",
         "| stratégie | résultat | détention | perte max | trades | gagnants | verdict |",
         "|---|---|---|---|---|---|---|"]
    for x in sorted(lignes, key=lambda x: -x["test"]["resultat"]):
        t = x["test"]
        v = x["verdict"] + (f" ({x['raison']})" if x["raison"] else "")
        l.append(f"| {x['strategie']} | {t['resultat']:+.2f} % | {t['detention']:+.2f} % "
                 f"| {t['perte_max']:.1f} % | {t['trades']} | {t['gagnants']} | {v} |")
    l += ["", "## Période de réglage (pour mémoire : flatteuse par construction)", "",
          "| stratégie | résultat | détention | perte max | trades | paramètres |",
          "|---|---|---|---|---|---|"]
    for x in lignes:
        r = x["reglage"]
        l.append(f"| {x['strategie']} | {r['resultat']:+.2f} % | {r['detention']:+.2f} % "
                 f"| {r['perte_max']:.1f} % | {r['trades']} | {x['parametres']} |")
    retenues = [x["strategie"] for x in lignes if x["verdict"] == "retenue"]
    l += ["", "## Conclusion", "",
          (f"Retenue(s) : {', '.join(retenues)}. À confirmer en argent fictif avant toute autre étape."
           if retenues else
           "Aucune stratégie ne bat la détention sur la période de test : aucune n'est retenue."), ""]
    (ICI / "sortie" / "comparatif.md").write_text("\n".join(l), encoding="utf-8")


if __name__ == "__main__":
    main()
