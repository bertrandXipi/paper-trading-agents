#!/usr/bin/env python3
"""Validation en marche avant : régler sur 12 mois, tester sur les 6 suivants, glisser de 6 mois.

Usage :
  python3 -I trading/walkforward.py                 # réglages + backtests + analyse (~1 h)
  python3 -I trading/walkforward.py --analyse-seule # refait l'analyse sur les backtests déjà faits
Écrit sortie/walkforward.md et .json ; journalise chaque commande dans sortie/walkforward_commandes.log.
"""
import json
import shutil
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

ICI = Path(__file__).resolve().parent
RESULTATS = ICI / "user_data" / "backtest_results"
STRATEGIES = ICI / "user_data" / "strategies"
SORTIE = ICI / "sortie"
PARAMS = SORTIE / "walkforward_params"
RUNS = SORTIE / "walkforward_runs.json"
JOURNAL = SORTIE / "walkforward_commandes.log"
CONFIGS = ["--config", "/freqtrade/user_data/config.json",
           "--config", "/freqtrade/user_data/config-comparatif.json"]

# TendanceRsi (stratégie du bot) n'est jamais réglée : un TendanceRsi.json changerait le bot.
CANDIDATES = ["CassureDonchian", "CassureRegime", "CroisementEma", "FiltreTendance"]
DEBUTS_TEST = ["2022-01-01", "2022-07-01", "2023-01-01", "2023-07-01", "2024-01-01",
               "2024-07-01", "2025-01-01", "2025-07-01", "2026-01-01", "2026-07-01"]
FIN_DONNEES = "2026-10-25"
HEURE = 3600
# --essai : 1 stratégie, 1 fenêtre, 10 essais de réglage, pour vérifier la chaîne avant le vrai calcul.
ESSAI = "--essai" in sys.argv


def epoch(jour):
    return int(datetime.fromisoformat(jour).replace(tzinfo=timezone.utc).timestamp())


def moins_un_an(jour):
    d = datetime.fromisoformat(jour)
    return d.replace(year=d.year - 1).date().isoformat()


def fenetres():
    """Bornes en secondes. freqtrade inclut la bougie de fin : on s'arrête 1 h avant le début
    suivant, pour qu'aucune bougie ne soit commune au réglage et au test."""
    liste = []
    for i, debut in enumerate(DEBUTS_TEST):
        fin = DEBUTS_TEST[i + 1] if i + 1 < len(DEBUTS_TEST) else FIN_DONNEES
        f = {"nom": debut[:7],
             "reglage": (epoch(moins_un_an(debut)), epoch(debut) - HEURE),
             "test": (epoch(debut), epoch(fin) - HEURE)}
        assert f["reglage"][1] < f["test"][0], f"chevauchement réglage/test sur {f['nom']}"
        liste.append(f)
    return liste


def timerange(bornes):
    return f"{bornes[0]}-{bornes[1]}"


def lancer(args, entrypoint=None):
    # sortie/ est montée pour que l'analyse (dans le conteneur) lise les runs et écrive le rapport.
    commande = ["docker", "compose", "run", "--rm", "--no-deps", "-v", f"{SORTIE}:/freqtrade/sortie"]
    if entrypoint:
        commande += ["--entrypoint", entrypoint]
    commande += ["freqtrade", *args]
    with JOURNAL.open("a", encoding="utf-8") as j:
        j.write(f"{datetime.now():%Y-%m-%d %H:%M:%S}  {' '.join(args)}\n")
    fin = subprocess.run(commande, cwd=ICI, capture_output=True, text=True)
    if fin.returncode != 0:
        sys.exit(f"Échec : {' '.join(args)}\n{fin.stdout[-2000:]}\n{fin.stderr[-2000:]}")
    return fin.stdout


def regler(nom, f):
    code = (STRATEGIES / f"{nom}.py").read_text(encoding="utf-8")
    espaces = [e for e in ("buy", "sell") if f'space="{e}"' in code]
    (STRATEGIES / f"{nom}.json").unlink(missing_ok=True)
    lancer(["hyperopt", *CONFIGS, "--strategy", nom, "--timerange", timerange(f["reglage"]),
            "--hyperopt-loss", "SharpeHyperOptLoss", "--spaces", *espaces,
            "--epochs", "10" if ESSAI else "60", "--random-state", "42", "-j", "6"])
    produit = STRATEGIES / f"{nom}.json"
    if not produit.exists():
        sys.exit(f"hyperopt n'a pas écrit {nom}.json ({f['nom']})")
    PARAMS.mkdir(parents=True, exist_ok=True)
    shutil.copy(produit, PARAMS / f"{nom}_{f['nom']}.json")


def backtest(nom, f):
    lancer(["backtesting", *CONFIGS, "--strategy", nom, "--timerange", timerange(f["test"]),
            "--export", "trades"])
    return json.loads((RESULTATS / ".last_result.json").read_text())["latest_backtest"]


def main():
    SORTIE.mkdir(exist_ok=True)
    liste = fenetres()[:1] if ESSAI else fenetres()
    if "--analyse-seule" not in sys.argv:
        with JOURNAL.open("a", encoding="utf-8") as j:
            j.write(f"\n=== {datetime.now():%Y-%m-%d %H:%M:%S} walkforward.py\n")
        runs = {"fenetres": liste, "backtests": {}}
        for nom in (["CassureRegime"] if ESSAI else CANDIDATES):
            runs["backtests"][nom] = {}
            for f in liste:
                print(f"… {nom} {f['nom']} : réglage puis test", flush=True)
                regler(nom, f)
                runs["backtests"][nom][f["nom"]] = backtest(nom, f)
                RUNS.write_text(json.dumps(runs, indent=1))  # reprise possible si coupure
    # L'analyse a besoin de pandas : elle tourne dans le conteneur.
    print(lancer(["/freqtrade/user_data/analyse_wf.py"], entrypoint="python").strip())


if __name__ == "__main__":
    main()
